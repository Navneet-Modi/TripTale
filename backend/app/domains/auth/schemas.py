"""Pydantic schemas for the auth domain."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserProfile(BaseModel):
    """Authenticated user profile DTO."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    display_name: str
    avatar_url: str | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class UserSummary(BaseModel):
    """Read-only user summary DTO exposed across domains."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    display_name: str
    avatar_url: str | None = None


class TokenPair(BaseModel):
    """JWT access and refresh token pair."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in_seconds: int


class AuthResponse(BaseModel):
    """Response returned on successful authentication or refresh."""

    user: UserProfile
    tokens: TokenPair


class RegisterRequest(BaseModel):
    """Email/password account registration payload."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=120)


class LoginRequest(BaseModel):
    """Email/password login payload."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    """Refresh or logout payload."""

    refresh_token: str = Field(min_length=1)


class UpdateProfileRequest(BaseModel):
    """Profile update payload."""

    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    avatar_url: str | None = Field(default=None, max_length=2048)


class GoogleAuthUrlResponse(BaseModel):
    """Google OAuth authorization URL status payload."""

    configured: bool
    authorization_url: str | None = None
    state: str | None = None


class GoogleCallbackRequest(BaseModel):
    """Google OAuth authorization code exchange payload."""

    code: str = Field(min_length=1)
    state: str | None = None
