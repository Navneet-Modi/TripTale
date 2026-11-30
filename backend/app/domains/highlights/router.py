"""HTTP routes for the highlights domain."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from app.core.jobs import JobRunner, get_job_runner
from app.domains.auth.dependencies import get_current_user
from app.domains.auth.schemas import UserProfile
from app.domains.highlights.dependencies import get_highlights_service
from app.domains.highlights.schemas import (
    AutoReelRequest,
    ExportArtifactResponse,
    GenerateExportRequest,
    HighlightCollectionCreateRequest,
    HighlightCollectionResponse,
    HighlightCollectionUpdateRequest,
)
from app.domains.highlights.service import HighlightsService
from app.domains.media.dependencies import get_optional_current_user

router = APIRouter(prefix="/highlights", tags=["highlights"])


@router.get(
    "/trips/{trip_id}",
    response_model=list[HighlightCollectionResponse],
    operation_id="listTripHighlights",
)
async def list_trip_highlights(
    trip_id: UUID,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[HighlightsService, Depends(get_highlights_service)],
) -> list[HighlightCollectionResponse]:
    return await service.list_collections(trip_id=trip_id, user_id=current_user.id)


@router.post(
    "/trips/{trip_id}",
    response_model=HighlightCollectionResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="createHighlightCollection",
)
async def create_highlight_collection(
    trip_id: UUID,
    payload: HighlightCollectionCreateRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[HighlightsService, Depends(get_highlights_service)],
) -> HighlightCollectionResponse:
    return await service.create_collection(
        trip_id=trip_id,
        actor_id=current_user.id,
        payload=payload,
    )


@router.patch(
    "/{collection_id}",
    response_model=HighlightCollectionResponse,
    operation_id="updateHighlightCollection",
)
async def update_highlight_collection(
    collection_id: UUID,
    payload: HighlightCollectionUpdateRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[HighlightsService, Depends(get_highlights_service)],
) -> HighlightCollectionResponse:
    return await service.update_collection(
        collection_id=collection_id,
        actor_id=current_user.id,
        payload=payload,
    )


@router.delete(
    "/{collection_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="deleteHighlightCollection",
)
async def delete_highlight_collection(
    collection_id: UUID,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[HighlightsService, Depends(get_highlights_service)],
) -> Response:
    await service.delete_collection(collection_id=collection_id, actor_id=current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{collection_id}/exports",
    response_model=ExportArtifactResponse,
    status_code=status.HTTP_202_ACCEPTED,
    operation_id="generateHighlightExport",
)
async def generate_highlight_export(
    collection_id: UUID,
    payload: GenerateExportRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[HighlightsService, Depends(get_highlights_service)],
    job_runner: Annotated[JobRunner, Depends(get_job_runner)],
) -> ExportArtifactResponse:
    return await service.generate_export(
        collection_id=collection_id,
        actor_id=current_user.id,
        export_format=payload.export_format,
        job_runner=job_runner,
        platform=payload.platform,
        music_mood=payload.music_mood,
        audio_mode=payload.audio_mode,
        ai_provider=payload.ai_provider,
        studio_theme_id=payload.studio_theme_id,
    )


@router.post(
    "/trips/{trip_id}/auto-reel",
    response_model=HighlightCollectionResponse,
    status_code=status.HTTP_202_ACCEPTED,
    operation_id="autoCreateHighlightReel",
)
async def auto_create_highlight_reel(
    trip_id: UUID,
    payload: AutoReelRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[HighlightsService, Depends(get_highlights_service)],
    job_runner: Annotated[JobRunner, Depends(get_job_runner)],
) -> HighlightCollectionResponse:
    return await service.auto_create_and_render_reel(
        trip_id=trip_id,
        actor_id=current_user.id,
        payload=payload,
        job_runner=job_runner,
    )


@router.delete(
    "/artifacts/{artifact_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="deleteHighlightArtifact",
)
async def delete_highlight_artifact(
    artifact_id: UUID,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[HighlightsService, Depends(get_highlights_service)],
) -> Response:
    await service.delete_artifact(artifact_id=artifact_id, actor_id=current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/artifacts/{artifact_id}/download",
    operation_id="downloadHighlightArtifact",
)
async def download_highlight_artifact(
    artifact_id: UUID,
    service: Annotated[HighlightsService, Depends(get_highlights_service)],
    current_user: Annotated[UserProfile | None, Depends(get_optional_current_user)],
    exp: Annotated[int | None, Query()] = None,
    sig: Annotated[str | None, Query()] = None,
    inline: Annotated[bool, Query()] = False,
) -> Response:
    data, mime_type, filename = await service.read_artifact_bytes(
        artifact_id=artifact_id,
        user_id=current_user.id if current_user else None,
        exp=exp,
        sig=sig,
    )
    disposition = "inline" if (inline or mime_type == "video/mp4") else "attachment"
    return Response(
        content=data,
        media_type=mime_type,
        headers={"Content-Disposition": f'{disposition}; filename="{filename}"'},
    )
