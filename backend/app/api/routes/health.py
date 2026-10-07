from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.schemas.health import HealthRead

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthRead)
def health(settings: Annotated[Settings, Depends(get_settings)]) -> HealthRead:
    return HealthRead(status="ok", version=settings.app_version)
