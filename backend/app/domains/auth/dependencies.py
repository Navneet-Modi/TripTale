"""FastAPI dependencies for the auth domain."""

from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import UnauthorizedError
from app.core.security import decode_token
from app.core.storage import StorageBackend, get_storage_backend
from app.domains.auth.schemas import UserProfile
from app.domains.auth.service import (
    AuthService,
    GoogleOAuthProvider,
    HttpGoogleOAuthProvider,
)

_bearer_scheme = HTTPBearer(auto_error=False)


def get_google_oauth_provider() -> GoogleOAuthProvider:
    """Provide the configured Google OAuth provider (overridable in tests)."""
    return HttpGoogleOAuthProvider()


def get_auth_storage() -> StorageBackend:
    """Provide the configured storage backend for user avatars."""
    return get_storage_backend()


def get_auth_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageBackend, Depends(get_auth_storage)],
    google_provider: Annotated[GoogleOAuthProvider, Depends(get_google_oauth_provider)],
) -> AuthService:
    """Provide an AuthService bound to the current request session."""
    return AuthService(db=db, storage=storage, google_provider=google_provider)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> UserProfile:
    """Validate Bearer JWT access token and return the authenticated user."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Authentication credentials were not provided")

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
