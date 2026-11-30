"""FastAPI dependencies for the sharing domain."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.domains.auth.dependencies import get_auth_service
from app.domains.auth.service import AuthService
from app.domains.highlights.dependencies import get_highlights_service
from app.domains.highlights.service import HighlightsService
from app.domains.media.dependencies import get_media_service
from app.domains.media.service import MediaService
from app.domains.sharing.service import SharingService
from app.domains.timeline.dependencies import get_timeline_service
from app.domains.timeline.service import TimelineService
from app.domains.trips.dependencies import get_trips_service
from app.domains.trips.service import TripsService


def get_sharing_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    trips_service: Annotated[TripsService, Depends(get_trips_service)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    media_service: Annotated[MediaService, Depends(get_media_service)],
    timeline_service: Annotated[TimelineService, Depends(get_timeline_service)],
    highlights_service: Annotated[HighlightsService, Depends(get_highlights_service)],
) -> SharingService:
    """Provide a SharingService bound to the current request session and domain services."""
    return SharingService(
        db=db,
        trips_service=trips_service,
        auth_service=auth_service,
        media_service=media_service,
        timeline_service=timeline_service,
        highlights_service=highlights_service,
    )
