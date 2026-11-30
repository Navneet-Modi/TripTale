"""FastAPI dependencies for the trips domain."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.domains.auth.dependencies import get_auth_service
from app.domains.auth.service import AuthService
from app.domains.trips.service import TripsService


def get_trips_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> TripsService:
    """Provide a TripsService bound to the current request session."""
    return TripsService(db=db, auth_service=auth_service)
