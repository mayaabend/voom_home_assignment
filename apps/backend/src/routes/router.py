from http import HTTPStatus

from fastapi import APIRouter

from src.routes import articles, status
from src.routes.exception_handlers import ErrorResponse

api_router = APIRouter(
    prefix="/api",
    # FastAPI documents its own 422 format by default, which this app replaces.
    responses={HTTPStatus.UNPROCESSABLE_ENTITY.value: {"model": ErrorResponse}},
)
api_router.include_router(articles.router)
api_router.include_router(status.router)
