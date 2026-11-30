"""HTTP routes for the auth domain."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Response, UploadFile, status

from app.domains.auth.dependencies import get_auth_service, get_current_user
from app.domains.auth.schemas import (
    AuthResponse,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    UpdateProfileRequest,
    UserProfile,
)
from app.domains.auth.service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="registerUser",
)
async def register(
    payload: RegisterRequest,
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> AuthResponse:
    return await service.register(
        email=payload.email,
        password=payload.password,
        display_name=payload.display_name,
    )


@router.post("/login", response_model=AuthResponse, operation_id="loginUser")
async def login(
    payload: LoginRequest,
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> AuthResponse:
    return await service.login(email=payload.email, password=payload.password)


@router.post("/refresh", response_model=AuthResponse, operation_id="refreshSession")
async def refresh_session(
    payload: RefreshRequest,
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> AuthResponse:
    return await service.refresh_session(payload.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, operation_id="logoutUser")
async def logout(
    payload: RefreshRequest,
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> Response:
    await service.logout(payload.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserProfile, operation_id="getCurrentUserProfile")
async def get_me(
    current_user: Annotated[UserProfile, Depends(get_current_user)],
) -> UserProfile:
    return current_user


@router.patch("/me", response_model=UserProfile, operation_id="updateCurrentUserProfile")
async def update_me(
    payload: UpdateProfileRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> UserProfile:
    return await service.update_profile(current_user.id, payload)


@router.post("/me/avatar", response_model=UserProfile, operation_id="uploadCurrentUserAvatar")
async def upload_avatar(
    file: Annotated[UploadFile, File(...)],
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> UserProfile:
    data = await file.read()
    return await service.upload_avatar(current_user.id, data)


@router.get("/avatars/{user_id}/{filename}", operation_id="getAvatarImage")
async def get_avatar_image(
    user_id: UUID,
    filename: str,
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> Response:
    content = await service.read_avatar(user_id, filename)
    return Response(
        content=content,
        media_type="image/webp",
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )
