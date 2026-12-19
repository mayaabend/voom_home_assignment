from fastapi import APIRouter

from src.models.status import CollectionStatus
from src.routes.deps import DatabaseDependency, SettingsDependency
from src.services import status_service

router = APIRouter(prefix="/status", tags=["status"])


@router.get("")
async def get_status(db: DatabaseDependency, settings: SettingsDependency) -> CollectionStatus:
    return await status_service.get_collection_status(settings.sample_mode, db)
