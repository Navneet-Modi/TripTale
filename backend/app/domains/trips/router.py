"""HTTP routes for the trips domain."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from app.domains.auth.dependencies import get_current_user
from app.domains.auth.schemas import UserProfile
from app.domains.trips.dependencies import get_trips_service
from app.domains.trips.schemas import (
    TripCreateRequest,
    TripDetailResponse,
    TripInviteCreateRequest,
    TripInvitePreviewResponse,
    TripInviteResponse,
    TripMemberResponse,
    TripMemberRoleUpdateRequest,
    TripStatusFilter,
    TripSummaryResponse,
    TripUpdateRequest,
)
from app.domains.trips.service import TripsService

router = APIRouter(prefix="/trips", tags=["trips"])


@router.get("", response_model=list[TripSummaryResponse], operation_id="listTrips")
async def list_trips(
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TripsService, Depends(get_trips_service)],
    status_filter: Annotated[TripStatusFilter, Query(alias="status")] = "active",
) -> list[TripSummaryResponse]:
    return await service.list_trips(user_id=current_user.id, status_filter=status_filter)


@router.post(
    "",
    response_model=TripDetailResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="createTrip",
)
async def create_trip(
    payload: TripCreateRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TripsService, Depends(get_trips_service)],
) -> TripDetailResponse:
    return await service.create_trip(owner_id=current_user.id, payload=payload)


@router.get(
    "/invites/{code}",
    response_model=TripInvitePreviewResponse,
    operation_id="previewTripInvite",
)
async def preview_invite(
    code: str,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TripsService, Depends(get_trips_service)],
) -> TripInvitePreviewResponse:
    del current_user
    return await service.preview_invite(code)


@router.post(
    "/invites/{code}/accept",
    response_model=TripDetailResponse,
    operation_id="acceptTripInvite",
)
async def accept_invite(
    code: str,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TripsService, Depends(get_trips_service)],
) -> TripDetailResponse:
    return await service.accept_invite(code=code, user_id=current_user.id)


@router.get("/{trip_id}", response_model=TripDetailResponse, operation_id="getTripDetail")
async def get_trip_detail(
    trip_id: UUID,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TripsService, Depends(get_trips_service)],
) -> TripDetailResponse:
    return await service.get_trip_detail(trip_id=trip_id, user_id=current_user.id)


@router.patch("/{trip_id}", response_model=TripDetailResponse, operation_id="updateTrip")
async def update_trip(
    trip_id: UUID,
    payload: TripUpdateRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TripsService, Depends(get_trips_service)],
) -> TripDetailResponse:
    return await service.update_trip(trip_id=trip_id, user_id=current_user.id, payload=payload)


@router.post("/{trip_id}/archive", response_model=TripDetailResponse, operation_id="archiveTrip")
async def archive_trip(
    trip_id: UUID,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TripsService, Depends(get_trips_service)],
) -> TripDetailResponse:
    return await service.set_trip_status(
        trip_id=trip_id,
        user_id=current_user.id,
        target_status="archived",
    )


@router.post("/{trip_id}/restore", response_model=TripDetailResponse, operation_id="restoreTrip")
async def restore_trip(
    trip_id: UUID,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TripsService, Depends(get_trips_service)],
) -> TripDetailResponse:
    return await service.set_trip_status(
        trip_id=trip_id,
        user_id=current_user.id,
        target_status="active",
    )


@router.delete(
    "/{trip_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="deleteTrip",
)
async def delete_trip(
    trip_id: UUID,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TripsService, Depends(get_trips_service)],
) -> Response:
    await service.delete_trip(trip_id=trip_id, user_id=current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch(
    "/{trip_id}/members/{member_user_id}",
    response_model=list[TripMemberResponse],
    operation_id="updateTripMemberRole",
)
async def update_member_role(
    trip_id: UUID,
    member_user_id: UUID,
    payload: TripMemberRoleUpdateRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TripsService, Depends(get_trips_service)],
) -> list[TripMemberResponse]:
    return await service.update_member_role(
        trip_id=trip_id,
        actor_id=current_user.id,
        member_user_id=member_user_id,
        new_role=payload.role,
    )


@router.delete(
    "/{trip_id}/members/{member_user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="removeTripMember",
)
async def remove_member(
    trip_id: UUID,
    member_user_id: UUID,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TripsService, Depends(get_trips_service)],
) -> Response:
    await service.remove_member(
        trip_id=trip_id,
        actor_id=current_user.id,
        member_user_id=member_user_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{trip_id}/invites",
    response_model=TripInviteResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="createTripInvite",
)
async def create_invite(
    trip_id: UUID,
    payload: TripInviteCreateRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TripsService, Depends(get_trips_service)],
) -> TripInviteResponse:
    return await service.create_invite(
        trip_id=trip_id,
        actor_id=current_user.id,
        payload=payload,
    )


@router.get(
    "/{trip_id}/invites",
    response_model=list[TripInviteResponse],
    operation_id="listTripInvites",
)
async def list_invites(
    trip_id: UUID,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TripsService, Depends(get_trips_service)],
) -> list[TripInviteResponse]:
    return await service.list_invites(trip_id=trip_id, actor_id=current_user.id)


@router.delete(
    "/{trip_id}/invites/{invite_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="revokeTripInvite",
)
async def revoke_invite(
    trip_id: UUID,
    invite_id: UUID,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TripsService, Depends(get_trips_service)],
) -> Response:
    await service.revoke_invite(trip_id=trip_id, actor_id=current_user.id, invite_id=invite_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
