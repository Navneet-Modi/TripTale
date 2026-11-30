"""HTTP routes for the timeline domain."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse

from app.domains.auth.dependencies import get_current_user
from app.domains.auth.schemas import UserProfile
from app.domains.timeline.dependencies import get_timeline_service
from app.domains.timeline.schemas import (
    ChapterCreateRequest,
    ChapterUpdateRequest,
    MergeStopsRequest,
    ReorderIdsRequest,
    SplitStopRequest,
    StopUpdateRequest,
    TimelineBuildRequest,
    TimelineDownloadZipRequest,
    TripPlaybackResponse,
    TripTimelineResponse,
)
from app.domains.timeline.service import TimelineService

router = APIRouter(prefix="/timeline", tags=["timeline"])


@router.get(
    "/trips/{trip_id}",
    response_model=TripTimelineResponse,
    operation_id="getTripTimeline",
)
async def get_trip_timeline(
    trip_id: UUID,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TimelineService, Depends(get_timeline_service)],
    story_user_id: Annotated[UUID | None, Query()] = None,
) -> TripTimelineResponse:
    return await service.get_timeline(
        trip_id=trip_id,
        user_id=current_user.id,
        story_user_id=story_user_id,
    )


@router.get(
    "/trips/{trip_id}/playback",
    response_model=TripPlaybackResponse,
    operation_id="getTripPlayback",
)
async def get_trip_playback(
    trip_id: UUID,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TimelineService, Depends(get_timeline_service)],
    story_user_id: Annotated[UUID | None, Query()] = None,
) -> TripPlaybackResponse:
    return await service.get_playback(
        trip_id=trip_id,
        user_id=current_user.id,
        story_user_id=story_user_id,
    )


@router.post(
    "/trips/{trip_id}/download-zip",
    operation_id="downloadTimelineZip",
)
async def download_timeline_zip(
    trip_id: UUID,
    payload: TimelineDownloadZipRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TimelineService, Depends(get_timeline_service)],
) -> StreamingResponse:
    zip_filename, stream = await service.prepare_timeline_zip(
        trip_id=trip_id,
        user_id=current_user.id,
        payload=payload,
    )
    return StreamingResponse(
        stream,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{zip_filename}"'},
    )


@router.post(
    "/trips/{trip_id}/build",
    response_model=TripTimelineResponse,
    operation_id="buildTripTimeline",
)
async def build_trip_timeline(
    trip_id: UUID,
    payload: TimelineBuildRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TimelineService, Depends(get_timeline_service)],
) -> TripTimelineResponse:
    return await service.build_timeline(trip_id=trip_id, user_id=current_user.id, payload=payload)


@router.patch(
    "/stops/{stop_id}",
    response_model=TripTimelineResponse,
    operation_id="updateTimelineStop",
)
async def update_timeline_stop(
    stop_id: UUID,
    payload: StopUpdateRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TimelineService, Depends(get_timeline_service)],
) -> TripTimelineResponse:
    return await service.update_stop(stop_id=stop_id, user_id=current_user.id, payload=payload)


@router.post(
    "/trips/{trip_id}/stops/merge",
    response_model=TripTimelineResponse,
    operation_id="mergeTimelineStops",
)
async def merge_timeline_stops(
    trip_id: UUID,
    payload: MergeStopsRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TimelineService, Depends(get_timeline_service)],
) -> TripTimelineResponse:
    return await service.merge_stops(trip_id=trip_id, user_id=current_user.id, payload=payload)


@router.post(
    "/stops/{stop_id}/split",
    response_model=TripTimelineResponse,
    operation_id="splitTimelineStop",
)
async def split_timeline_stop(
    stop_id: UUID,
    payload: SplitStopRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TimelineService, Depends(get_timeline_service)],
) -> TripTimelineResponse:
    return await service.split_stop(stop_id=stop_id, user_id=current_user.id, payload=payload)


@router.post(
    "/trips/{trip_id}/stops/reorder",
    response_model=TripTimelineResponse,
    operation_id="reorderTimelineStops",
)
async def reorder_timeline_stops(
    trip_id: UUID,
    payload: ReorderIdsRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TimelineService, Depends(get_timeline_service)],
) -> TripTimelineResponse:
    return await service.reorder_stops(trip_id=trip_id, user_id=current_user.id, payload=payload)


@router.post(
    "/trips/{trip_id}/chapters",
    response_model=TripTimelineResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="createTimelineChapter",
)
async def create_timeline_chapter(
    trip_id: UUID,
    payload: ChapterCreateRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TimelineService, Depends(get_timeline_service)],
) -> TripTimelineResponse:
    return await service.create_chapter(trip_id=trip_id, user_id=current_user.id, payload=payload)


@router.patch(
    "/chapters/{chapter_id}",
    response_model=TripTimelineResponse,
    operation_id="updateTimelineChapter",
)
async def update_timeline_chapter(
    chapter_id: UUID,
    payload: ChapterUpdateRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TimelineService, Depends(get_timeline_service)],
) -> TripTimelineResponse:
    return await service.update_chapter(
        chapter_id=chapter_id,
        user_id=current_user.id,
        payload=payload,
    )


@router.post(
    "/trips/{trip_id}/chapters/reorder",
    response_model=TripTimelineResponse,
    operation_id="reorderTimelineChapters",
)
async def reorder_timeline_chapters(
    trip_id: UUID,
    payload: ReorderIdsRequest,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TimelineService, Depends(get_timeline_service)],
) -> TripTimelineResponse:
    return await service.reorder_chapters(
        trip_id=trip_id,
        user_id=current_user.id,
        payload=payload,
    )


@router.delete(
    "/chapters/{chapter_id}",
    response_model=TripTimelineResponse,
    operation_id="deleteTimelineChapter",
)
async def delete_timeline_chapter(
    chapter_id: UUID,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TimelineService, Depends(get_timeline_service)],
) -> TripTimelineResponse:
    return await service.delete_chapter(chapter_id=chapter_id, user_id=current_user.id)


@router.post(
    "/trips/{trip_id}/chapters/auto-days",
    response_model=TripTimelineResponse,
    operation_id="autoGroupDayChapters",
)
async def auto_group_day_chapters(
    trip_id: UUID,
    current_user: Annotated[UserProfile, Depends(get_current_user)],
    service: Annotated[TimelineService, Depends(get_timeline_service)],
) -> TripTimelineResponse:
    return await service.auto_group_days(trip_id=trip_id, user_id=current_user.id)
