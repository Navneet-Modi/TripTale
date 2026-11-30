"""Service layer for the trips domain."""

import secrets
from collections.abc import Collection
from datetime import UTC, datetime, timedelta
from typing import cast
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationDomainError,
)
from app.core.security import build_signed_media_url
from app.domains.auth.service import AuthService
from app.domains.trips.models import Trip, TripInvite, TripMember
from app.domains.trips.schemas import (
    InviteRole,
    TripCreateRequest,
    TripDetailResponse,
    TripInviteCreateRequest,
    TripInvitePreviewResponse,
    TripInviteResponse,
    TripMemberResponse,
    TripRole,
    TripStatus,
    TripStatusFilter,
    TripSummaryResponse,
    TripUpdateRequest,
)


class TripsService:
    """Manages trips, member roles, RBAC checks, and invite links."""

    def __init__(self, db: AsyncSession, auth_service: AuthService) -> None:
        self.db = db
        self.auth_service = auth_service

    async def _get_trip_or_404(self, trip_id: UUID) -> Trip:
        trip = await self.db.scalar(select(Trip).where(Trip.id == trip_id))
        if trip is None:
            raise NotFoundError("Trip not found")
        return trip

    async def assert_trip_member(
        self,
        trip_id: UUID,
        user_id: UUID,
        allowed_roles: Collection[TripRole] | None = None,
    ) -> tuple[Trip, TripMember]:
        """Verify trip exists, user is a member, and optionally holds an allowed role."""
        trip = await self._get_trip_or_404(trip_id)
        membership = await self.db.scalar(
            select(TripMember).where(
                TripMember.trip_id == trip_id,
                TripMember.user_id == user_id,
            )
        )
        if membership is None:
            raise ForbiddenError("You do not have access to this trip")
        if allowed_roles is not None and membership.role not in allowed_roles:
            raise ForbiddenError("Your role in this trip does not permit this action")
        return trip, membership

    async def _build_summary(
        self,
        trip: Trip,
        my_role: TripRole,
        member_count: int | None = None,
    ) -> TripSummaryResponse:
        if member_count is None:
            count_val = await self.db.scalar(
                select(func.count(TripMember.id)).where(TripMember.trip_id == trip.id)
            )
            member_count = int(count_val or 0)

        cover_thumb_url = (
            build_signed_media_url(trip.cover_media_id, "thumb") if trip.cover_media_id else None
        )
        cover_display_url = (
            build_signed_media_url(trip.cover_media_id, "display") if trip.cover_media_id else None
        )

        return TripSummaryResponse(
            id=trip.id,
            owner_id=trip.owner_id,
            title=trip.title,
            description=trip.description,
            start_date=trip.start_date,
            end_date=trip.end_date,
            default_timezone=trip.default_timezone,
            cover_media_id=trip.cover_media_id,
            cover_thumb_url=cover_thumb_url,
            cover_display_url=cover_display_url,
            status=cast(TripStatus, trip.status),
            my_role=my_role,
            member_count=member_count,
            created_at=trip.created_at,
            updated_at=trip.updated_at,
        )

    async def _build_member_roster(self, trip_id: UUID) -> list[TripMemberResponse]:
        members = (
            await self.db.scalars(
                select(TripMember)
                .where(TripMember.trip_id == trip_id)
                .order_by(TripMember.joined_at.asc())
            )
        ).all()

        user_map = await self.auth_service.get_users_by_ids(m.user_id for m in members)
        roster: list[TripMemberResponse] = []
        for m in members:
            summary = user_map.get(m.user_id)
            roster.append(
                TripMemberResponse(
                    id=m.id,
                    trip_id=m.trip_id,
                    user_id=m.user_id,
                    email=summary.email if summary else "",
                    display_name=summary.display_name if summary else "Traveler",
                    avatar_url=summary.avatar_url if summary else None,
                    role=cast(TripRole, m.role),
                    joined_at=m.joined_at,
                )
            )
        return roster

    async def create_trip(self, owner_id: UUID, payload: TripCreateRequest) -> TripDetailResponse:
        clean_title = payload.title.strip()
        if not clean_title:
            raise ValidationDomainError("Trip title cannot be blank")

        trip = Trip(
            owner_id=owner_id,
            title=clean_title,
            description=payload.description.strip() if payload.description else None,
            start_date=payload.start_date,
            end_date=payload.end_date,
            default_timezone=payload.default_timezone,
            status="active",
        )
        self.db.add(trip)
        await self.db.flush()

        member = TripMember(trip_id=trip.id, user_id=owner_id, role="owner")
        self.db.add(member)
        await self.db.commit()
        await self.db.refresh(trip)

        summary = await self._build_summary(trip, my_role="owner", member_count=1)
        roster = await self._build_member_roster(trip.id)
        return TripDetailResponse(trip=summary, members=roster)

    async def list_trips(
        self,
        user_id: UUID,
        status_filter: TripStatusFilter = "active",
    ) -> list[TripSummaryResponse]:
        stmt = (
            select(Trip, TripMember.role)
            .join(TripMember, TripMember.trip_id == Trip.id)
            .where(TripMember.user_id == user_id)
            .order_by(Trip.updated_at.desc())
        )
        if status_filter != "all":
            stmt = stmt.where(Trip.status == status_filter)

        rows = (await self.db.execute(stmt)).all()
        if not rows:
            return []

        trip_ids = [trip.id for trip, _role in rows]
        counts_rows = (
            await self.db.execute(
                select(TripMember.trip_id, func.count(TripMember.id))
                .where(TripMember.trip_id.in_(trip_ids))
                .group_by(TripMember.trip_id)
            )
        ).all()
        counts_map = {trip_id: int(count) for trip_id, count in counts_rows}

        return [
            await self._build_summary(
                trip,
                my_role=cast(TripRole, role),
                member_count=counts_map.get(trip.id, 1),
            )
            for trip, role in rows
        ]

    async def get_trip_detail(self, trip_id: UUID, user_id: UUID) -> TripDetailResponse:
        trip, membership = await self.assert_trip_member(trip_id, user_id)
        roster = await self._build_member_roster(trip.id)
        summary = await self._build_summary(
            trip,
            my_role=cast(TripRole, membership.role),
            member_count=len(roster),
        )
        return TripDetailResponse(trip=summary, members=roster)

    async def update_trip(
        self,
        trip_id: UUID,
        user_id: UUID,
        payload: TripUpdateRequest,
    ) -> TripDetailResponse:
        trip, membership = await self.assert_trip_member(trip_id, user_id, allowed_roles={"owner"})

        fields_set = payload.model_fields_set
        if "title" in fields_set:
            if not payload.title or not payload.title.strip():
                raise ValidationDomainError("Trip title cannot be blank")
            trip.title = payload.title.strip()

        if "description" in fields_set:
            trip.description = payload.description.strip() if payload.description else None

        new_start = payload.start_date if "start_date" in fields_set else trip.start_date
        new_end = payload.end_date if "end_date" in fields_set else trip.end_date
        if new_start and new_end and new_end < new_start:
            raise ValidationDomainError("end_date cannot be earlier than start_date")
        trip.start_date = new_start
        trip.end_date = new_end

        if "default_timezone" in fields_set and payload.default_timezone is not None:
            trip.default_timezone = payload.default_timezone

        if "cover_media_id" in fields_set:
            trip.cover_media_id = payload.cover_media_id

        if "status" in fields_set and payload.status is not None:
            trip.status = payload.status

        await self.db.commit()
        await self.db.refresh(trip)

        roster = await self._build_member_roster(trip.id)
        summary = await self._build_summary(
            trip,
            my_role=cast(TripRole, membership.role),
            member_count=len(roster),
        )
        return TripDetailResponse(trip=summary, members=roster)

    async def set_trip_status(
        self,
        trip_id: UUID,
        user_id: UUID,
        target_status: TripStatus,
    ) -> TripDetailResponse:
        return await self.update_trip(
            trip_id=trip_id,
            user_id=user_id,
            payload=TripUpdateRequest(status=target_status),
        )

    async def delete_trip(self, trip_id: UUID, user_id: UUID) -> None:
        trip, _membership = await self.assert_trip_member(trip_id, user_id, allowed_roles={"owner"})
        await self.db.delete(trip)
        await self.db.commit()

    async def update_member_role(
        self,
        trip_id: UUID,
        actor_id: UUID,
        member_user_id: UUID,
        new_role: TripRole,
    ) -> list[TripMemberResponse]:
        trip, _actor_membership = await self.assert_trip_member(
            trip_id,
            actor_id,
            allowed_roles={"owner"},
        )

        target = await self.db.scalar(
            select(TripMember).where(
                TripMember.trip_id == trip_id,
                TripMember.user_id == member_user_id,
            )
        )
        if target is None:
            raise NotFoundError("Trip member not found")

        if target.role == "owner" and new_role != "owner":
            owner_count = await self.db.scalar(
                select(func.count(TripMember.id)).where(
                    TripMember.trip_id == trip_id,
                    TripMember.role == "owner",
                )
            )
            if int(owner_count or 0) <= 1:
                raise ValidationDomainError("Trip must retain at least one owner")

        target.role = new_role

        await self.db.commit()
        return await self._build_member_roster(trip_id)

    async def remove_member(
        self,
        trip_id: UUID,
        actor_id: UUID,
        member_user_id: UUID,
    ) -> None:
        _trip, actor_membership = await self.assert_trip_member(trip_id, actor_id)

        if actor_id != member_user_id and actor_membership.role != "owner":
            raise ForbiddenError("Only trip owners can remove other members")

        target = await self.db.scalar(
            select(TripMember).where(
                TripMember.trip_id == trip_id,
                TripMember.user_id == member_user_id,
            )
        )
        if target is None:
            raise NotFoundError("Trip member not found")

        if target.role == "owner":
            owner_count = await self.db.scalar(
                select(func.count(TripMember.id)).where(
                    TripMember.trip_id == trip_id,
                    TripMember.role == "owner",
                )
            )
            if int(owner_count or 0) <= 1:
                raise ValidationDomainError("Cannot remove the sole owner of a trip")

        await self.db.delete(target)
        await self.db.commit()

    async def create_invite(
        self,
        trip_id: UUID,
        actor_id: UUID,
        payload: TripInviteCreateRequest,
    ) -> TripInviteResponse:
        await self.assert_trip_member(trip_id, actor_id, allowed_roles={"owner"})

        invite = TripInvite(
            trip_id=trip_id,
            created_by=actor_id,
            code=secrets.token_urlsafe(12),
            role=payload.role,
            expires_at=datetime.now(UTC) + timedelta(hours=payload.expires_in_hours),
            max_uses=payload.max_uses,
        )
        self.db.add(invite)
        await self.db.commit()
        await self.db.refresh(invite)
        return TripInviteResponse.model_validate(invite)

    async def list_invites(self, trip_id: UUID, actor_id: UUID) -> list[TripInviteResponse]:
        await self.assert_trip_member(trip_id, actor_id, allowed_roles={"owner"})
        rows = (
            await self.db.scalars(
                select(TripInvite)
                .where(TripInvite.trip_id == trip_id)
                .order_by(TripInvite.created_at.desc())
            )
        ).all()
        return [TripInviteResponse.model_validate(row) for row in rows]

    async def revoke_invite(self, trip_id: UUID, actor_id: UUID, invite_id: UUID) -> None:
        await self.assert_trip_member(trip_id, actor_id, allowed_roles={"owner"})
        invite = await self.db.scalar(
            select(TripInvite).where(TripInvite.id == invite_id, TripInvite.trip_id == trip_id)
        )
        if invite is None:
            raise NotFoundError("Invite not found")
        if invite.revoked_at is None:
            invite.revoked_at = datetime.now(UTC)
            await self.db.commit()

    @staticmethod
    def _evaluate_invite_validity(invite: TripInvite) -> tuple[bool, str | None]:
        now = datetime.now(UTC)
        if invite.revoked_at is not None:
            return False, "This invite link has been revoked"
        if invite.expires_at <= now:
            return False, "This invite link has expired"
        if invite.max_uses is not None and invite.use_count >= invite.max_uses:
            return False, "This invite link has reached its maximum uses"
        return True, None

    async def preview_invite(self, code: str) -> TripInvitePreviewResponse:
        invite = await self.db.scalar(select(TripInvite).where(TripInvite.code == code))
        if invite is None:
            raise NotFoundError("Invite link not found")
        trip = await self._get_trip_or_404(invite.trip_id)
        is_valid, reason = self._evaluate_invite_validity(invite)
        return TripInvitePreviewResponse(
            code=invite.code,
            trip_id=trip.id,
            trip_title=trip.title,
            trip_description=trip.description,
            role=cast(InviteRole, invite.role),
            expires_at=invite.expires_at,
            is_valid=is_valid,
            invalid_reason=reason,
        )

    async def accept_invite(self, code: str, user_id: UUID) -> TripDetailResponse:
        invite = await self.db.scalar(select(TripInvite).where(TripInvite.code == code))
        if invite is None:
            raise NotFoundError("Invite link not found")

        is_valid, reason = self._evaluate_invite_validity(invite)
        if not is_valid:
            raise ValidationDomainError(reason or "Invite is no longer valid")

        existing = await self.db.scalar(
            select(TripMember).where(
                TripMember.trip_id == invite.trip_id,
                TripMember.user_id == user_id,
            )
        )
        if existing is not None:
            raise ConflictError(
                "You are already a member of this trip",
                error_code="already_member",
            )

        self.db.add(
            TripMember(
                trip_id=invite.trip_id,
                user_id=user_id,
                role=invite.role,
            )
        )
        invite.use_count += 1
        await self.db.commit()

        return await self.get_trip_detail(invite.trip_id, user_id)

    async def get_trip_summaries_by_ids(
        self,
        trip_ids: Collection[UUID],
        *,
        active_only: bool = True,
    ) -> dict[UUID, TripSummaryResponse]:
        """Cross-domain read interface returning trip summaries keyed by ID."""
        unique_ids = list(dict.fromkeys(trip_ids))
        if not unique_ids:
            return {}
        stmt = select(Trip).where(Trip.id.in_(unique_ids))
        if active_only:
            stmt = stmt.where(Trip.status == "active")
        trips = (await self.db.scalars(stmt)).all()
        if not trips:
            return {}

        counts_rows = (
            await self.db.execute(
                select(TripMember.trip_id, func.count(TripMember.id))
                .where(TripMember.trip_id.in_([t.id for t in trips]))
                .group_by(TripMember.trip_id)
            )
        ).all()
        counts = {row_id: int(cnt) for row_id, cnt in counts_rows}

        result: dict[UUID, TripSummaryResponse] = {}
        for trip in trips:
            result[trip.id] = await self._build_summary(
                trip,
                my_role="viewer",
                member_count=counts.get(trip.id, 1),
            )
        return result
