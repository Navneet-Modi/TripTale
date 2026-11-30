"""HTTP routes for the sharing & public Explore domain."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from app.domains.auth.dependencies import get_current_user
from app.domains.auth.schemas import UserProfile
from app.domains.media.schemas import SelectiveZipRequest
from app.domains.sharing.dependencies import get_sharing_service
from app.domains.sharing.schemas import (
    PublicExploreTripCard,
    PublicTripBundleResponse,
    TripShareSettingsResponse,
    TripShareSettingsUpdateRequest,
)
from app.domains.sharing.service import SharingService

router = APIRouter(prefix="/sharing", tags=["sharing"])


@router.get(
    "/trips/{trip_id}",
    response_model=TripShareSettingsResponse,
    operation_id="getTripShareSettings",
)
async def get_trip_share_settings(
    trip_id: UUID,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[SharingService, Depends(get_sharing_service)],
) -> TripShareSettingsResponse:
    return await service.get_settings(trip_id=trip_id, user_id=current_user.id)


@router.patch(
    "/trips/{trip_id}",
    response_model=TripShareSettingsResponse,
    operation_id="updateTripShareSettings",
)
async def update_trip_share_settings(
    trip_id: UUID,
    payload: TripShareSettingsUpdateRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[SharingService, Depends(get_sharing_service)],
) -> TripShareSettingsResponse:
    return await service.update_settings(
        trip_id=trip_id,
        actor_id=current_user.id,
        payload=payload,
    )


@router.get(
    "/explore",
    response_model=list[PublicExploreTripCard],
    operation_id="listPublicExploreTrips",
)
async def list_public_explore_trips(
    service: Annotated[SharingService, Depends(get_sharing_service)],
    limit: Annotated[int, Query(ge=1, le=60)] = 24,
) -> list[PublicExploreTripCard]:
    return await service.list_explore_trips(limit=limit)


@router.get(
    "/public/{slug}",
    response_model=PublicTripBundleResponse,
    operation_id="getPublicTripBySlug",
)
async def get_public_trip_by_slug(
    slug: str,
    service: Annotated[SharingService, Depends(get_sharing_service)],
) -> PublicTripBundleResponse:
    return await service.get_public_trip_bundle(slug=slug)


@router.post(
    "/public/{slug}/download-zip",
    operation_id="downloadPublicTripZip",
)
async def download_public_trip_zip(
    slug: str,
    payload: SelectiveZipRequest,
    service: Annotated[SharingService, Depends(get_sharing_service)],
) -> StreamingResponse:
    zip_filename, stream = await service.prepare_public_zip_stream(slug=slug, payload=payload)
    return StreamingResponse(
        stream,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{zip_filename}"'},
    )
