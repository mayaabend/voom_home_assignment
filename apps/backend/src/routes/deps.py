from typing import Annotated

import aiosqlite
import httpx
from fastapi import Depends, Request

from src.common.settings import Settings


def get_db(request: Request) -> aiosqlite.Connection:
    return request.app.state.db


def get_http(request: Request) -> httpx.AsyncClient:
    return request.app.state.http


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


DatabaseDependency = Annotated[aiosqlite.Connection, Depends(get_db)]
HttpDependency = Annotated[httpx.AsyncClient, Depends(get_http)]
SettingsDependency = Annotated[Settings, Depends(get_app_settings)]
