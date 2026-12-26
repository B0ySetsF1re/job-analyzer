"""Data access for the `invites` table."""

import uuid
from typing import Protocol

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Invite
from app.schemas import PaginationParams


class InviteRepositoryProtocol(Protocol):
    """What services may do with invites (≈ a TS `interface`, matched by shape)."""

    async def get(self, invite_id: uuid.UUID) -> Invite | None:
        """The invite with this id, or `None`."""
        ...

    async def get_redeemable(self, code_hash: str, email: str) -> Invite | None:
        """The unused, unexpired invite with this code hash bound to `email`, or `None`."""
        ...

    async def mark_used(self, invite_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        """Mark the invite used by `user_id` if it's still unused; return whether it was.

        A conditional UPDATE: of two concurrent registrations that both found the invite
        redeemable, only one gets `True`.
        """
        ...

    async def list_page(self, pagination: PaginationParams) -> tuple[list[Invite], int]:
        """One page of invites, newest first, and the total count across all pages."""
        ...

    async def add(self, invite: Invite) -> None:
        """Stage a new invite and flush, so DB-generated values (`id`) are set."""
        ...

    async def delete(self, invite: Invite) -> None:
        """Stage the invite's deletion."""
        ...


class InviteRepository:
    """`InviteRepositoryProtocol` on the request's `AsyncSession`. Never commits."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, invite_id: uuid.UUID) -> Invite | None:
        return await self.session.get(Invite, invite_id)

    async def get_redeemable(self, code_hash: str, email: str) -> Invite | None:
        return await self.session.scalar(
            select(Invite).where(
                Invite.code_hash == code_hash,
                Invite.used_at.is_(None),
                Invite.expires_at > func.now(),
                Invite.email == email,
            )
        )

    async def mark_used(self, invite_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        result = await self.session.execute(
            update(Invite)
            .where(Invite.id == invite_id, Invite.used_at.is_(None))
            .values(used_at=func.now(), used_by=user_id)
            .returning(Invite.id)
        )

        return result.scalar_one_or_none() is not None

    async def list_page(self, pagination: PaginationParams) -> tuple[list[Invite], int]:
        total = await self.session.scalar(select(func.count()).select_from(Invite))
        invites = await self.session.scalars(
            select(Invite)
            .order_by(Invite.created_at.desc(), Invite.id.desc())
            .limit(pagination.limit)
            .offset(pagination.offset)
        )

        return list(invites), total or 0

    async def add(self, invite: Invite) -> None:
        self.session.add(invite)

        await self.session.flush()

    async def delete(self, invite: Invite) -> None:
        await self.session.delete(invite)
