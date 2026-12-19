import json
import logging
from collections.abc import Iterator

import pytest
import structlog

from src.common.logger import configure_logging, get_logger


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    root_logger = logging.getLogger()
    original_handlers, original_level = root_logger.handlers[:], root_logger.level
    yield
    root_logger.handlers[:] = original_handlers
    root_logger.setLevel(original_level)
    structlog.contextvars.clear_contextvars()
    structlog.reset_defaults()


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


def test_httpx_does_not_log_request_urls(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")
    logging.getLogger("httpx").info("GET https://example.com/?q=private")
    assert capsys.readouterr().err == ""
