from typing import Annotated

import aiosqlite
from fastapi import Depends, Request

from src.common.settings import Settings


def get_db(request: Request) -> aiosqlite.Connection:
    return request.app.state.db


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


DatabaseDependency = Annotated[aiosqlite.Connection, Depends(get_db)]
SettingsDependency = Annotated[Settings, Depends(get_app_settings)]
