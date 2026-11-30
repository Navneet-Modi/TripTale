"""FastAPI dependencies for the timeline domain."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.domains.media.dependencies import get_media_service
from app.domains.media.service import MediaService
from app.domains.timeline.service import TimelineService
from app.domains.trips.dependencies import get_trips_service
from app.domains.trips.service import TripsService


def get_timeline_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    trips_service: Annotated[TripsService, Depends(get_trips_service)],
    media_service: Annotated[MediaService, Depends(get_media_service)],
) -> TimelineService:
    """Provide a TimelineService bound to the current request session."""
    return TimelineService(
        db=db,
        trips_service=trips_service,
        media_service=media_service,
    )
