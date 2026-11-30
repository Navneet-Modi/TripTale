"""FastAPI dependencies for the media domain."""

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import UnauthorizedError
from app.core.security import decode_token
from app.core.storage import StorageBackend, get_storage_backend
from app.domains.auth.dependencies import get_auth_service
from app.domains.auth.schemas import UserProfile
from app.domains.auth.service import AuthService
from app.domains.media.faces import FaceEngine, OpenCVFaceEngine
from app.domains.media.service import MediaService, NominatimPlaceGeocoder, PlaceGeocoder
from app.domains.trips.dependencies import get_trips_service
from app.domains.trips.service import TripsService

_optional_bearer = HTTPBearer(auto_error=False)
_shared_face_engine: OpenCVFaceEngine | None = None


def get_media_storage() -> StorageBackend:
    """Provide the configured storage backend for trip media (overridable in tests)."""
    return get_storage_backend()


def get_place_geocoder() -> PlaceGeocoder:
    """Provide the configured place geocoder (overridable in tests)."""
    return NominatimPlaceGeocoder()


def get_face_engine() -> FaceEngine:
    """Provide the local OpenCV YuNet + SFace engine (overridable in tests)."""
    global _shared_face_engine
    if _shared_face_engine is None:
        _shared_face_engine = OpenCVFaceEngine()
    return _shared_face_engine


def get_media_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageBackend, Depends(get_media_storage)],
    trips_service: Annotated[TripsService, Depends(get_trips_service)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    geocoder: Annotated[PlaceGeocoder, Depends(get_place_geocoder)],
    face_engine: Annotated[FaceEngine, Depends(get_face_engine)],
) -> MediaService:
    """Provide a MediaService bound to the current request session."""
    return MediaService(
        db=db,
        storage=storage,
        trips_service=trips_service,
        auth_service=auth_service,
        geocoder=geocoder,
        face_engine=face_engine,
    )


async def get_optional_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_optional_bearer)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> UserProfile | None:
    """Authenticate Bearer JWT when present, otherwise return None for signed-URL access."""
    if credentials is None:
        return None
    if credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Invalid authentication scheme")

    from uuid import UUID

    import jwt

    try:
        payload = decode_token(credentials.credentials)
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("Invalid or expired access token") from exc

    if payload.get("type") != "access" or not payload.get("sub"):
        raise UnauthorizedError("Invalid access token")

    try:
        user_id = UUID(str(payload["sub"]))
    except ValueError as exc:
        raise UnauthorizedError("Invalid token subject") from exc

    return await auth_service.get_active_user(user_id)
