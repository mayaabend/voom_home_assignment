from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from starlette.middleware.base import RequestResponseEndpoint
from structlog.contextvars import bound_contextvars

from src.common.logger import get_logger
from src.common.timing import elapsed_ms
from src.routes.exception_handlers import build_internal_error_response

REQUEST_ID_HEADER = "X-Request-ID"

logger = get_logger(__name__)


def register_request_logging(app: FastAPI) -> None:
    @app.middleware("http")
    async def log_request(request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = str(uuid4())
        started_at = perf_counter()
        # The query string is left out because it contains what people search for.
        method, path = request.method, request.url.path
        with bound_contextvars(request_id=request_id):
            try:
                response = await call_next(request)
            except Exception as error:
                # Answering here, not in an exception handler, lets 500s carry the request id.
                logger.exception(
                    "http.request_failed",
                    method=method,
                    path=path,
                    error_type=type(error).__name__,
                )
                response = build_internal_error_response()
            else:
                logger.info(
                    "http.request_completed",
                    method=method,
                    path=path,
                    status_code=response.status_code,
                    duration_ms=elapsed_ms(started_at),
                )
        response.headers[REQUEST_ID_HEADER] = request_id
        return response
