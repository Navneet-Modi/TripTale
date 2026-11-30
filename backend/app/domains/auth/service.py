"""Service layer for the auth domain including Google OAuth provider abstraction."""

import asyncio
import hashlib
import io
import secrets
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol
from urllib.parse import urlencode
from uuid import UUID, uuid4

import httpx
import jwt
from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import (
    ConflictError,
    NotFoundError,
    UnauthorizedError,
    ValidationDomainError,
)
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.core.storage import StorageBackend
from app.domains.auth.models import OAuthAccount, RefreshToken, User
from app.domains.auth.schemas import (
    AuthResponse,
    GoogleAuthUrlResponse,
    TokenPair,
    UpdateProfileRequest,
    UserProfile,
    UserSummary,
)

register_heif_opener()

MAX_AVATAR_BYTES = 8 * 1024 * 1024
MAX_AVATAR_DIMENSION = 512


@dataclass(frozen=True)
class GoogleUserInfo:
    """Normalized identity returned from a Google OAuth/OIDC exchange."""

    provider_subject: str
    email: str
    display_name: str
    avatar_url: str | None = None


class GoogleOAuthProvider(Protocol):
    """Testable abstraction for Google OAuth/OIDC code exchange."""

    def build_authorization_url(self, state: str) -> GoogleAuthUrlResponse:
        """Build the Google OAuth consent URL if configured."""

    async def exchange_code(self, code: str) -> GoogleUserInfo:
        """Exchange an authorization code for verified user identity."""


class HttpGoogleOAuthProvider:
    """Production Google OAuth2/OIDC provider backed by Google endpoints."""

    AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
    TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
    USERINFO_ENDPOINT = "https://openidconnect.googleapis.com/v1/userinfo"

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    def build_authorization_url(self, state: str) -> GoogleAuthUrlResponse:
        client_id = self._settings.google_client_id.strip()
        client_secret = self._settings.google_client_secret.strip()
        if not client_id or not client_secret:
            return GoogleAuthUrlResponse(configured=False, authorization_url=None, state=None)

        params = urlencode(
            {
                "client_id": client_id,
                "redirect_uri": self._settings.google_redirect_uri.strip(),
                "response_type": "code",
                "scope": "openid email profile",
                "access_type": "offline",
                "prompt": "select_account",
                "state": state,
            }
        )
        return GoogleAuthUrlResponse(
            configured=True,
            authorization_url=f"{self.AUTH_ENDPOINT}?{params}",
            state=state,
        )

    async def exchange_code(self, code: str) -> GoogleUserInfo:
        client_id = self._settings.google_client_id.strip()
        client_secret = self._settings.google_client_secret.strip()
        if not client_id or not client_secret:
            raise ValidationDomainError(
                "Google OAuth is not configured on this server",
                error_code="google_oauth_unconfigured",
            )

        async with httpx.AsyncClient(timeout=10.0) as client:
            token_resp = await client.post(
                self.TOKEN_ENDPOINT,
                data={
                    "code": code,
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "redirect_uri": self._settings.google_redirect_uri.strip(),
                    "grant_type": "authorization_code",
                },
            )
            if token_resp.status_code != 200:
                raise UnauthorizedError("Google authorization code exchange failed")

            access_token = token_resp.json().get("access_token")
            if not access_token:
                raise UnauthorizedError("Google token response missing access token")

            userinfo_resp = await client.get(
                self.USERINFO_ENDPOINT,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if userinfo_resp.status_code != 200:
                raise UnauthorizedError("Failed to fetch Google user profile")

            info = userinfo_resp.json()
            subject = info.get("sub")
            email = info.get("email")
            if not subject or not email:
                raise UnauthorizedError("Google profile missing required subject or email")

            return GoogleUserInfo(
                provider_subject=str(subject),
                email=str(email).strip().lower(),
                display_name=str(info.get("name") or email.split("@")[0]),
                avatar_url=info.get("picture"),
            )


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _process_avatar_sync(raw_bytes: bytes) -> bytes:
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            oriented = ImageOps.exif_transpose(img)
            rgb = oriented.convert("RGB")
            rgb.thumbnail((MAX_AVATAR_DIMENSION, MAX_AVATAR_DIMENSION), Image.Resampling.LANCZOS)
            out = io.BytesIO()
            rgb.save(out, format="WEBP", quality=85, method=4)
            return out.getvalue()
    except (UnidentifiedImageError, OSError) as exc:
        raise ValidationDomainError("Uploaded file is not a supported image") from exc


class AuthService:
    """Coordinates registration, login, token rotation, Google OAuth, and user profiles."""

    def __init__(
        self,
        db: AsyncSession,
        storage: StorageBackend | None = None,
        google_provider: GoogleOAuthProvider | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.db = db
        self.storage = storage
        self.settings = settings or get_settings()
        self.google_provider = google_provider or HttpGoogleOAuthProvider(self.settings)

    async def _issue_session(self, user: User) -> AuthResponse:
        jti = secrets.token_urlsafe(24)
        access_token = create_access_token(
            user.id,
            extra_claims={"email": user.email, "display_name": user.display_name},
        )
        refresh_token = create_refresh_token(user.id, jti=jti)
        expires_at = datetime.now(UTC) + timedelta(days=self.settings.refresh_token_expire_days)

        self.db.add(
            RefreshToken(
                user_id=user.id,
                token_hash=_hash_token(refresh_token),
                expires_at=expires_at,
            )
        )
        await self.db.commit()
        await self.db.refresh(user)

        return AuthResponse(
            user=UserProfile.model_validate(user),
            tokens=TokenPair(
                access_token=access_token,
                refresh_token=refresh_token,
                expires_in_seconds=self.settings.access_token_expire_minutes * 60,
            ),
        )

    async def register(self, email: str, password: str, display_name: str) -> AuthResponse:
        normalized_email = _normalize_email(email)
        existing = await self.db.scalar(select(User).where(User.email == normalized_email))
        if existing is not None:
            raise ConflictError(
                "An account with this email already exists",
                error_code="email_taken",
            )

        clean_name = display_name.strip()
        if not clean_name:
            raise ValidationDomainError("Display name cannot be blank")

        user = User(
            email=normalized_email,
            password_hash=hash_password(password),
            display_name=clean_name,
        )
        self.db.add(user)
        await self.db.flush()
        return await self._issue_session(user)

    async def login(self, email: str, password: str) -> AuthResponse:
        normalized_email = _normalize_email(email)
        user = await self.db.scalar(select(User).where(User.email == normalized_email))
        if user is None or not user.password_hash:
            raise UnauthorizedError("Invalid email or password")
        if not verify_password(password, user.password_hash):
            raise UnauthorizedError("Invalid email or password")
        if not user.is_active:
            raise UnauthorizedError("Account is inactive")

        return await self._issue_session(user)

    async def refresh_session(self, raw_refresh_token: str) -> AuthResponse:
        try:
            payload = decode_token(raw_refresh_token)
        except jwt.PyJWTError as exc:
            raise UnauthorizedError("Invalid or expired refresh token") from exc

        if payload.get("type") != "refresh" or not payload.get("sub"):
            raise UnauthorizedError("Invalid refresh token type")

        token_digest = _hash_token(raw_refresh_token)
        stored = await self.db.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == token_digest)
        )
        if stored is None:
            raise UnauthorizedError("Refresh token not recognized")

        now = datetime.now(UTC)
        if stored.revoked_at is not None:
            # Refresh token replay detected: revoke all active sessions for this user.
            await self.db.execute(
                update(RefreshToken)
                .where(RefreshToken.user_id == stored.user_id, RefreshToken.revoked_at.is_(None))
                .values(revoked_at=now)
            )
            await self.db.commit()
            raise UnauthorizedError("Refresh token has already been used or revoked")

        if stored.expires_at <= now:
            stored.revoked_at = now
            await self.db.commit()
            raise UnauthorizedError("Refresh token has expired")

        user = await self.db.scalar(select(User).where(User.id == stored.user_id))
        if user is None or not user.is_active:
            raise UnauthorizedError("User account is unavailable")

        stored.revoked_at = now
        return await self._issue_session(user)

    async def logout(self, raw_refresh_token: str) -> None:
        token_digest = _hash_token(raw_refresh_token)
        stored = await self.db.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == token_digest)
        )
        if stored is not None and stored.revoked_at is None:
            stored.revoked_at = datetime.now(UTC)
            await self.db.commit()

    def get_google_auth_url(self) -> GoogleAuthUrlResponse:
        state = secrets.token_urlsafe(24)
        return self.google_provider.build_authorization_url(state)

    async def authenticate_google(self, code: str) -> AuthResponse:
        identity = await self.google_provider.exchange_code(code)
        oauth_row = await self.db.scalar(
            select(OAuthAccount).where(
                OAuthAccount.provider == "google",
                OAuthAccount.provider_subject == identity.provider_subject,
            )
        )

        if oauth_row is not None:
            user = await self.db.scalar(select(User).where(User.id == oauth_row.user_id))
            if user is None or not user.is_active:
                raise UnauthorizedError("User account is unavailable")
            return await self._issue_session(user)

        normalized_email = _normalize_email(identity.email)
        user = await self.db.scalar(select(User).where(User.email == normalized_email))
        if user is None:
            user = User(
                email=normalized_email,
                password_hash=None,
                display_name=identity.display_name[:120] or normalized_email.split("@")[0],
                avatar_url=identity.avatar_url,
            )
            self.db.add(user)
            await self.db.flush()
        elif not user.avatar_url and identity.avatar_url:
            user.avatar_url = identity.avatar_url

        self.db.add(
            OAuthAccount(
                user_id=user.id,
                provider="google",
                provider_subject=identity.provider_subject,
                email=normalized_email,
            )
        )
        return await self._issue_session(user)

    async def get_active_user(self, user_id: UUID) -> UserProfile:
        user = await self.db.scalar(
            select(User).where(User.id == user_id, User.is_active.is_(True))
        )
        if user is None:
            raise UnauthorizedError("Authenticated user not found")
        return UserProfile.model_validate(user)

    async def get_users_by_ids(self, user_ids: Iterable[UUID]) -> dict[UUID, UserSummary]:
        """Cross-domain read-only directory lookup returning UserSummary DTOs."""
        ids = list(set(user_ids))
        if not ids:
            return {}
        rows = (await self.db.scalars(select(User).where(User.id.in_(ids)))).all()
        return {row.id: UserSummary.model_validate(row) for row in rows}

    async def update_profile(self, user_id: UUID, payload: UpdateProfileRequest) -> UserProfile:
        user = await self.db.scalar(select(User).where(User.id == user_id))
        if user is None:
            raise NotFoundError("User not found")

        if payload.display_name is not None:
            clean_name = payload.display_name.strip()
            if not clean_name:
                raise ValidationDomainError("Display name cannot be blank")
            user.display_name = clean_name

        if "avatar_url" in payload.model_fields_set:
            user.avatar_url = payload.avatar_url.strip() if payload.avatar_url else None

        await self.db.commit()
        await self.db.refresh(user)
        return UserProfile.model_validate(user)

    async def upload_avatar(self, user_id: UUID, data: bytes) -> UserProfile:
        if self.storage is None:
            raise RuntimeError("StorageBackend is required for avatar uploads")
        if not data:
            raise ValidationDomainError("Empty avatar file uploaded")
        if len(data) > MAX_AVATAR_BYTES:
            raise ValidationDomainError("Avatar image must be 8 MB or smaller")

        webp_bytes = await asyncio.to_thread(_process_avatar_sync, data)
        filename = f"{uuid4().hex}.webp"
        storage_key = f"avatars/{user_id}/{filename}"
        await self.storage.save_bytes(storage_key, webp_bytes, content_type="image/webp")

        user = await self.db.scalar(select(User).where(User.id == user_id))
        if user is None:
            raise NotFoundError("User not found")

        user.avatar_url = f"/api/v1/auth/avatars/{user_id}/{filename}"
        await self.db.commit()
        await self.db.refresh(user)
        return UserProfile.model_validate(user)

    async def read_avatar(self, user_id: UUID, filename: str) -> bytes:
        if self.storage is None:
            raise RuntimeError("StorageBackend is required to read avatars")
        if "/" in filename or "\\" in filename or ".." in filename:
            raise ValidationDomainError("Invalid avatar filename")

        storage_key = f"avatars/{user_id}/{filename}"
        if not await self.storage.exists(storage_key):
            raise NotFoundError("Avatar not found")
        return await self.storage.read_bytes(storage_key)
