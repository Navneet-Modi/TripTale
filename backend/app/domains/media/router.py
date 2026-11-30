"""HTTP routes for the media domain."""

import json
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import TypeAdapter, ValidationError

from app.core.exceptions import ValidationDomainError
from app.core.jobs import JobRunner, get_job_runner
from app.domains.auth.dependencies import get_current_user
from app.domains.auth.schemas import UserProfile
from app.domains.media.dependencies import get_media_service, get_optional_current_user
from app.domains.media.schemas import (
    AnalyzeFacesRequest,
    AnalyzeFacesResponse,
    BatchDeleteResponse,
    BatchMediaIdsRequest,
    BatchRescueRequest,
    ClientUploadMetadata,
    DuplicateDecisionRequest,
    FaceClusterResponse,
    MediaItemResponse,
    MediaUpdateRequest,
    MediaUploadBatchResponse,
    MediaVariantType,
    MergeFaceClustersRequest,
    PersonTagCreateRequest,
    PlaceSearchResult,
    ReverseGeocodeResponse,
    SelectiveZipRequest,
    UpdateFaceClusterRequest,
)
from app.domains.media.service import MediaService
from app.domains.trips.schemas import TripDetailResponse

router = APIRouter(prefix="/media", tags=["media"])

_metadata_list_adapter = TypeAdapter(list[ClientUploadMetadata])


@router.post(
    "/trips/{trip_id}/upload",
    response_model=MediaUploadBatchResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="uploadTripMedia",
)
async def upload_trip_media(
    trip_id: UUID,
    files: Annotated[list[UploadFile], File(...)],
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[MediaService, Depends(get_media_service)],
    job_runner: Annotated[JobRunner, Depends(get_job_runner)],
    client_metadata_json: Annotated[str | None, Form()] = None,
    keep_duplicates: Annotated[bool, Form()] = False,
    auto_remove_duplicates: Annotated[bool, Form()] = False,
) -> MediaUploadBatchResponse:
    parsed_meta: list[ClientUploadMetadata] | None = None
    if client_metadata_json:
        try:
            raw = json.loads(client_metadata_json)
            parsed_meta = _metadata_list_adapter.validate_python(raw)
        except (json.JSONDecodeError, ValidationError) as exc:
            raise ValidationDomainError("Invalid client_metadata_json payload") from exc

    files_payload: list[tuple[str, str, bytes]] = []
    for upload in files:
        content = await upload.read()
        files_payload.append(
            (
                upload.filename or "photo.jpg",
                upload.content_type or "application/octet-stream",
                content,
            )
        )

    return await service.upload_batch(
        trip_id=trip_id,
        user_id=current_user.id,
        files_payload=files_payload,
        job_runner=job_runner,
        client_metadata=parsed_meta,
        keep_duplicates=keep_duplicates,
        auto_remove_duplicates=auto_remove_duplicates,
    )


@router.get(
    "/trips/{trip_id}",
    response_model=list[MediaItemResponse],
    operation_id="listTripMedia",
)
async def list_trip_media(
    trip_id: UUID,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[MediaService, Depends(get_media_service)],
    rescue_only: Annotated[bool, Query()] = False,
    include_hidden: Annotated[bool, Query()] = True,
    story_user_id: Annotated[UUID | None, Query()] = None,
    uploader_id: Annotated[UUID | None, Query()] = None,
    face_cluster_id: Annotated[UUID | None, Query()] = None,
) -> list[MediaItemResponse]:
    return await service.list_trip_media(
        trip_id=trip_id,
        user_id=current_user.id,
        rescue_only=rescue_only,
        include_hidden=include_hidden,
        story_user_id=story_user_id,
        uploader_id=uploader_id,
        face_cluster_id=face_cluster_id,
    )


@router.patch(
    "/{media_id}",
    response_model=MediaItemResponse,
    operation_id="updateMediaItem",
)
async def update_media_item(
    media_id: UUID,
    payload: MediaUpdateRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[MediaService, Depends(get_media_service)],
) -> MediaItemResponse:
    return await service.update_media(
        media_id=media_id,
        user_id=current_user.id,
        payload=payload,
    )


@router.post(
    "/trips/{trip_id}/rescue/batch",
    response_model=list[MediaItemResponse],
    operation_id="batchRescueTripMedia",
)
async def batch_rescue_trip_media(
    trip_id: UUID,
    payload: BatchRescueRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[MediaService, Depends(get_media_service)],
) -> list[MediaItemResponse]:
    return await service.batch_rescue(
        trip_id=trip_id,
        user_id=current_user.id,
        payload=payload,
    )


@router.get(
    "/places/search",
    response_model=list[PlaceSearchResult],
    operation_id="searchPlaces",
)
async def search_places(
    q: Annotated[str, Query(min_length=2, max_length=200)],
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[MediaService, Depends(get_media_service)],
) -> list[PlaceSearchResult]:
    del current_user
    return await service.search_places(q)


@router.get(
    "/places/reverse",
    response_model=ReverseGeocodeResponse,
    operation_id="reverseGeocodePlace",
)
async def reverse_geocode_place(
    lat: Annotated[float, Query(ge=-90.0, le=90.0)],
    lon: Annotated[float, Query(ge=-180.0, le=180.0)],
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[MediaService, Depends(get_media_service)],
) -> ReverseGeocodeResponse:
    del current_user
    return await service.reverse_geocode(lat, lon)


@router.post(
    "/trips/{trip_id}/delete-batch",
    response_model=BatchDeleteResponse,
    operation_id="batchDeleteTripMedia",
)
async def batch_delete_trip_media(
    trip_id: UUID,
    payload: BatchMediaIdsRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[MediaService, Depends(get_media_service)],
) -> BatchDeleteResponse:
    return await service.delete_media_batch(
        trip_id=trip_id,
        user_id=current_user.id,
        media_ids=payload.media_ids,
    )


@router.post(
    "/{media_id}/tags",
    response_model=MediaItemResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="addMediaPersonTag",
)
async def add_media_person_tag(
    media_id: UUID,
    payload: PersonTagCreateRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[MediaService, Depends(get_media_service)],
) -> MediaItemResponse:
    return await service.add_person_tag(
        media_id=media_id,
        actor_id=current_user.id,
        payload=payload,
    )


@router.delete(
    "/{media_id}/tags/{tag_id}",
    response_model=MediaItemResponse,
    operation_id="removeMediaPersonTag",
)
async def remove_media_person_tag(
    media_id: UUID,
    tag_id: UUID,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[MediaService, Depends(get_media_service)],
) -> MediaItemResponse:
    return await service.remove_person_tag(
        media_id=media_id,
        tag_id=tag_id,
        actor_id=current_user.id,
    )


@router.post(
    "/trips/{trip_id}/download-zip",
    operation_id="downloadTripMediaZip",
)
async def download_trip_media_zip(
    trip_id: UUID,
    payload: SelectiveZipRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[MediaService, Depends(get_media_service)],
) -> StreamingResponse:
    zip_filename, stream = await service.prepare_zip_stream(
        trip_id=trip_id,
        user_id=current_user.id,
        media_ids=payload.media_ids,
        contributor_id=payload.contributor_id,
        include_tagged=payload.include_tagged,
        local_date=payload.local_date,
        archive_label=payload.archive_label,
    )
    return StreamingResponse(
        stream,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{zip_filename}"'},
    )


@router.post(
    "/{media_id}/duplicate-decision",
    response_model=MediaItemResponse | None,
    operation_id="resolveMediaDuplicate",
)
async def resolve_media_duplicate(
    media_id: UUID,
    payload: DuplicateDecisionRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[MediaService, Depends(get_media_service)],
) -> MediaItemResponse | None:
    return await service.resolve_duplicate(
        media_id=media_id,
        user_id=current_user.id,
        payload=payload,
    )


@router.post(
    "/{media_id}/set-cover",
    response_model=TripDetailResponse,
    operation_id="setTripCoverFromMedia",
)
async def set_trip_cover_from_media(
    media_id: UUID,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[MediaService, Depends(get_media_service)],
) -> TripDetailResponse:
    return await service.set_trip_cover(media_id=media_id, user_id=current_user.id)


@router.delete(
    "/{media_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="deleteMediaItem",
)
async def delete_media_item(
    media_id: UUID,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[MediaService, Depends(get_media_service)],
) -> Response:
    await service.delete_media(media_id=media_id, user_id=current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{media_id}/variants/{variant_type}",
    operation_id="getMediaVariant",
)
async def get_media_variant(
    media_id: UUID,
    variant_type: MediaVariantType,
    request: Request,
    service: Annotated[MediaService, Depends(get_media_service)],
    current_user: Annotated[UserProfile | None, Depends(get_optional_current_user)],
    exp: Annotated[int | None, Query()] = None,
    sig: Annotated[str | None, Query()] = None,
) -> Response:
    content, mime_type = await service.read_variant(
        media_id=media_id,
        variant_type=variant_type,
        user_id=current_user.id if current_user else None,
        exp=exp,
        sig=sig,
    )
    total = len(content)
    range_header = request.headers.get("range")
    if range_header and range_header.startswith("bytes=") and total > 0:
        spec = range_header[6:].split(",")[0].strip()
        start_s, _, end_s = spec.partition("-")
        try:
            start = int(start_s) if start_s else 0
            end = int(end_s) if end_s else total - 1
            start = max(0, min(start, total - 1))
            end = max(start, min(end, total - 1))
            chunk = content[start : end + 1]
            return Response(
                content=chunk,
                status_code=status.HTTP_206_PARTIAL_CONTENT,
                media_type=mime_type,
                headers={
                    "Accept-Ranges": "bytes",
                    "Content-Range": f"bytes {start}-{end}/{total}",
                    "Content-Length": str(len(chunk)),
                    "Cache-Control": "private, max-age=3600",
                },
            )
        except ValueError:
            pass

    return Response(
        content=content,
        media_type=mime_type,
        headers={
            "Accept-Ranges": "bytes",
            "Content-Length": str(total),
            "Cache-Control": "private, max-age=3600",
        },
    )


@router.get(
    "/trips/{trip_id}/face-clusters",
    response_model=list[FaceClusterResponse],
    operation_id="listTripFaceClusters",
)
async def list_trip_face_clusters(
    trip_id: UUID,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[MediaService, Depends(get_media_service)],
    include_dismissed: Annotated[bool, Query()] = False,
) -> list[FaceClusterResponse]:
    return await service.list_face_clusters(
        trip_id=trip_id,
        user_id=current_user.id,
        include_dismissed=include_dismissed,
    )


@router.post(
    "/trips/{trip_id}/analyze-faces",
    response_model=AnalyzeFacesResponse,
    operation_id="analyzeTripFaces",
)
async def analyze_trip_faces(
    trip_id: UUID,
    payload: AnalyzeFacesRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[MediaService, Depends(get_media_service)],
) -> AnalyzeFacesResponse:
    return await service.analyze_trip_faces(
        trip_id=trip_id,
        user_id=current_user.id,
        force_rescan=payload.force_rescan,
    )


@router.patch(
    "/trips/{trip_id}/face-clusters/{cluster_id}",
    response_model=list[FaceClusterResponse],
    operation_id="updateFaceCluster",
)
async def update_face_cluster(
    trip_id: UUID,
    cluster_id: UUID,
    payload: UpdateFaceClusterRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[MediaService, Depends(get_media_service)],
) -> list[FaceClusterResponse]:
    return await service.update_face_cluster(
        trip_id=trip_id,
        cluster_id=cluster_id,
        actor_id=current_user.id,
        payload=payload,
    )


@router.post(
    "/trips/{trip_id}/face-clusters/merge",
    response_model=list[FaceClusterResponse],
    operation_id="mergeFaceClusters",
)
async def merge_face_clusters(
    trip_id: UUID,
    payload: MergeFaceClustersRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[MediaService, Depends(get_media_service)],
) -> list[FaceClusterResponse]:
    return await service.merge_face_clusters(
        trip_id=trip_id,
        actor_id=current_user.id,
        payload=payload,
    )


@router.get(
    "/faces/{face_id}/crop",
    operation_id="getFaceCrop",
)
async def get_face_crop(
    face_id: UUID,
    service: Annotated[MediaService, Depends(get_media_service)],
    current_user: Annotated[UserProfile | None, Depends(get_optional_current_user)],
    exp: Annotated[int | None, Query()] = None,
    sig: Annotated[str | None, Query()] = None,
) -> Response:
    content, mime_type = await service.read_face_crop(
        face_id=face_id,
        user_id=current_user.id if current_user else None,
        exp=exp,
        sig=sig,
    )
    return Response(
        content=content,
        media_type=mime_type,
        headers={"Cache-Control": "private, max-age=3600"},
    )
