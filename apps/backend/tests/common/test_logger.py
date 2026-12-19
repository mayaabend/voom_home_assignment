import json
import logging

import pytest
import structlog

from src.common.logger import configure_logging, get_logger


def test_output_is_json_when_not_a_terminal(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")
    get_logger("test").info("app.started", is_sample_mode=True)
    log_entry = json.loads(capsys.readouterr().err)
    assert log_entry["event"] == "app.started"
    assert log_entry["is_sample_mode"] is True
    assert log_entry["level"] == "info"
    assert log_entry["timestamp"].endswith("Z")


def test_bound_ids_appear_on_every_line(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")
    with structlog.contextvars.bound_contextvars(fetch_id="fetch-1"):
        get_logger("first").info("ingestion.fetch_completed")
        logging.getLogger("third.party").warning("plain message")
    log_entries = [json.loads(line) for line in capsys.readouterr().err.splitlines()]
    assert [entry["fetch_id"] for entry in log_entries] == ["fetch-1", "fetch-1"]


def test_level_filters_lower_messages(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("WARNING")
    get_logger("test").info("app.started")
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("library_name", ["httpx", "httpx2", "httpcore", "aiosqlite", "anthropic"])
def test_libraries_do_not_log_private_details(
    library_name: str, capsys: pytest.CaptureFixture[str]
) -> None:
    configure_logging("DEBUG")
    logging.getLogger(library_name).info("GET https://example.com/?q=private")
    assert capsys.readouterr().err == ""


def test_server_messages_use_the_same_format(capsys: pytest.CaptureFixture[str]) -> None:
    server_logger = logging.getLogger("uvicorn.error")
    logging.getLogger("uvicorn").addHandler(logging.StreamHandler())
    configure_logging("INFO")
    server_logger.info("Application startup complete.")
    assert json.loads(capsys.readouterr().err)["event"] == "Application startup complete."
