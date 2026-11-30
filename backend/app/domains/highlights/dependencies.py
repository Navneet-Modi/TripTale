"""FastAPI dependencies for the highlights domain."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.storage import StorageBackend
from app.domains.auth.dependencies import get_auth_service
from app.domains.auth.service import AuthService
from app.domains.highlights.service import HighlightsService
from app.domains.media.dependencies import get_media_service, get_media_storage
from app.domains.media.service import MediaService
from app.domains.timeline.dependencies import get_timeline_service
from app.domains.timeline.service import TimelineService
from app.domains.trips.dependencies import get_trips_service
from app.domains.trips.service import TripsService


def get_highlights_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageBackend, Depends(get_media_storage)],
    trips_service: Annotated[TripsService, Depends(get_trips_service)],
    media_service: Annotated[MediaService, Depends(get_media_service)],
    timeline_service: Annotated[TimelineService, Depends(get_timeline_service)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> HighlightsService:
    """Provide a HighlightsService bound to the current request session."""
    return HighlightsService(
        db=db,
        storage=storage,
        trips_service=trips_service,
        media_service=media_service,
        timeline_service=timeline_service,
        auth_service=auth_service,
    )
