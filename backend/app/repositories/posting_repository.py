"""Data access for the `postings` table. Every read is scoped to one owner (`user_id`)."""

import uuid
from typing import Protocol

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Posting
from app.schemas import PaginationParams


class PostingRepositoryProtocol(Protocol):
    """What services may do with postings (≈ a TS `interface`, matched by shape)."""

    async def get(self, posting_id: uuid.UUID, user_id: uuid.UUID) -> Posting | None:
        """The posting with this id owned by `user_id`, or `None`.

        Another user's posting counts as missing, so callers can't tell it exists.
        """
        ...

    async def list_page(
        self, user_id: uuid.UUID, pagination: PaginationParams
    ) -> tuple[list[Posting], int]:
        """One page of `user_id`'s postings, newest first, and their total count."""
        ...

    async def add(self, posting: Posting) -> None:
        """Stage a new posting and flush, so DB-generated values (`id`, `status`) are set."""
        ...

    async def delete(self, posting: Posting) -> None:
        """Stage the posting's deletion."""
        ...


class PostingRepository:
    """`PostingRepositoryProtocol` on the request's `AsyncSession`. Never commits."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, posting_id: uuid.UUID, user_id: uuid.UUID) -> Posting | None:
        # Not `session.get(Posting, posting_id)`: that looks up by primary key only, so it
        # would return another user's posting.
        return await self.session.scalar(
            select(Posting).where(Posting.id == posting_id, Posting.user_id == user_id)
        )

    async def list_page(
        self, user_id: uuid.UUID, pagination: PaginationParams
    ) -> tuple[list[Posting], int]:
        owned = Posting.user_id == user_id

        total = await self.session.scalar(select(func.count()).select_from(Posting).where(owned))
        postings = await self.session.scalars(
            select(Posting)
            .where(owned)
            .order_by(Posting.created_at.desc(), Posting.id.desc())
            .limit(pagination.limit)
            .offset(pagination.offset)
        )

        return list(postings), total or 0

    async def add(self, posting: Posting) -> None:
        self.session.add(posting)

        await self.session.flush()

    async def delete(self, posting: Posting) -> None:
        await self.session.delete(posting)
