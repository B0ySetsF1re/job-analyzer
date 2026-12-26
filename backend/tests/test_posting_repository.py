"""Tests for `PostingRepository` queries, against the Postgres test DB."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from app.repositories import PostingRepository
from app.schemas import PaginationParams
from tests.helpers import create_posting, create_user

pytestmark = pytest.mark.anyio

NOW = datetime.now(UTC)


async def make_owners(session: AsyncSession) -> tuple[User, User]:
    """Store two users: the caller and someone else."""
    return (
        await create_user(session, "owner@example.com"),
        await create_user(session, "other@example.com"),
    )


async def test_get_finds_own_posting(db_session: AsyncSession) -> None:
    owner, _ = await make_owners(db_session)
    posting = await create_posting(db_session, owner)
    repo = PostingRepository(db_session)

    found = await repo.get(posting.id, owner.id)

    assert found is posting


async def test_get_skips_other_users_posting(db_session: AsyncSession) -> None:
    owner, other = await make_owners(db_session)
    foreign = await create_posting(db_session, other)
    repo = PostingRepository(db_session)

    found = await repo.get(foreign.id, owner.id)

    assert found is None


async def test_get_returns_none_for_unknown_id(db_session: AsyncSession) -> None:
    owner, _ = await make_owners(db_session)
    repo = PostingRepository(db_session)

    found = await repo.get(uuid.uuid4(), owner.id)

    assert found is None


async def test_list_page_returns_own_postings_newest_first(db_session: AsyncSession) -> None:
    """`created_at` is set explicitly: within one test transaction `now()` is constant."""
    owner, other = await make_owners(db_session)
    older = await create_posting(db_session, owner, created_at=NOW - timedelta(hours=2))
    newer = await create_posting(db_session, owner, created_at=NOW - timedelta(hours=1))
    await create_posting(db_session, other)
    repo = PostingRepository(db_session)

    rows, total = await repo.list_page(owner.id, PaginationParams())

    assert rows == [newer, older]
    assert total == 2


async def test_list_page_applies_limit_offset_and_counts_all_own(db_session: AsyncSession) -> None:
    owner, other = await make_owners(db_session)
    created = [
        await create_posting(db_session, owner, created_at=NOW - timedelta(hours=5 - n))
        for n in range(5)  # created[0] is the oldest, created[4] the newest
    ]
    await create_posting(db_session, other)
    repo = PostingRepository(db_session)

    rows, total = await repo.list_page(owner.id, PaginationParams(limit=2, offset=1))

    assert rows == [created[3], created[2]]
    assert total == 5
