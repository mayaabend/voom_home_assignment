from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from src.common.errors import AppError, ArticleNotFoundError


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


def build_error_response(status_code: int, code: str, message: str) -> JSONResponse:
    body = ErrorResponse(error=ErrorDetail(code=code, message=message))
    return JSONResponse(body.model_dump(), status_code=status_code)


def build_internal_error_response() -> JSONResponse:
    return build_error_response(
        HTTPStatus.INTERNAL_SERVER_ERROR, "internal_error", "Something went wrong"
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ArticleNotFoundError)
    async def handle_not_found(_: Request, error: AppError) -> JSONResponse:
        return build_error_response(HTTPStatus.NOT_FOUND, error.code, error.message)

    @app.exception_handler(RequestValidationError)
    async def handle_invalid_request(_: Request, error: RequestValidationError) -> JSONResponse:
        field_names = sorted({str(detail["loc"][-1]) for detail in error.errors()})
        return build_error_response(
            HTTPStatus.UNPROCESSABLE_ENTITY,
            "invalid_request",
            f"Invalid value for: {', '.join(field_names)}",
        )

    @app.exception_handler(HTTPException)
    async def handle_http_error(_: Request, error: HTTPException) -> JSONResponse:
        # "Not Found" becomes the code "not_found" and the message "Not found".
        phrase = HTTPStatus(error.status_code).phrase
        return build_error_response(
            error.status_code, phrase.lower().replace(" ", "_"), phrase.capitalize()
        )
