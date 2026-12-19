import logging
import sys

import structlog

# Below WARNING these log full URLs, request bodies, or SQL with its values, which can contain
# search text and names.
PRIVATE_LIBRARY_LOGGERS = ("httpx", "httpx2", "httpcore", "aiosqlite", "anthropic")


def configure_logging(level: str) -> None:
    shared_processors: list[structlog.typing.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
    ]
    output_processors: list[structlog.typing.Processor] = (
        [structlog.dev.ConsoleRenderer()]
        if sys.stderr.isatty()
        else [structlog.processors.format_exc_info, structlog.processors.JSONRenderer()]
    )

    # Libraries log through the standard module, so both paths share one handler and format.
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=shared_processors,
            processors=[
                structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                *output_processors,
            ],
        )
    )
    root_logger = logging.getLogger()
    root_logger.handlers = [handler]
    root_logger.setLevel(level)

    for library_name in PRIVATE_LIBRARY_LOGGERS:
        logging.getLogger(library_name).setLevel(logging.WARNING)

    # uvicorn installs its own plain-text handlers before this runs.
    for server_logger_name in ("uvicorn", "uvicorn.error"):
        server_logger = logging.getLogger(server_logger_name)
        server_logger.handlers = []
        server_logger.propagate = True

    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
    )


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    return structlog.stdlib.get_logger(name)
