"""Tests for `UserRepository` queries, against the Postgres test DB."""

from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from app.repositories import UserRepository
from app.schemas import PaginationParams
from tests.helpers import create_user

pytestmark = pytest.mark.anyio


async def test_get_by_email_finds_the_user(db_session: AsyncSession) -> None:
    user = await create_user(db_session, "a@example.com")
    repo = UserRepository(db_session)

    found = await repo.get_by_email("a@example.com")
    missing = await repo.get_by_email("nobody@example.com")

    assert found is user
    assert missing is None


async def test_email_exists_reports_whether_an_account_has_the_email(
    db_session: AsyncSession,
) -> None:
    await create_user(db_session, "a@example.com")
    repo = UserRepository(db_session)

    exists = await repo.email_exists("a@example.com")
    missing = await repo.email_exists("nobody@example.com")

    assert exists is True
    assert missing is False


async def test_add_flushes_so_the_id_is_set(db_session: AsyncSession) -> None:
    user = User(email="new@example.com", password_hash="hash")
    repo = UserRepository(db_session)

    await repo.add(user)

    assert user.id is not None


async def test_delete_removes_the_user(db_session: AsyncSession) -> None:
    user = await create_user(db_session, "a@example.com")
    repo = UserRepository(db_session)

    await repo.delete(user)
    await db_session.flush()
    found = await repo.get(user.id)

    assert found is None


async def test_list_page_returns_newest_first_with_total(db_session: AsyncSession) -> None:
    # Explicit timestamps: inside one transaction `now()` is the same for every row.
    old = await create_user(
        db_session, "old@example.com", created_at=datetime(2026, 1, 1, tzinfo=UTC)
    )
    mid = await create_user(
        db_session, "mid@example.com", created_at=datetime(2026, 1, 2, tzinfo=UTC)
    )
    new = await create_user(
        db_session, "new@example.com", created_at=datetime(2026, 1, 3, tzinfo=UTC)
    )
    repo = UserRepository(db_session)

    first_page, total = await repo.list_page(PaginationParams(limit=2, offset=0))
    second_page, _ = await repo.list_page(PaginationParams(limit=2, offset=2))

    assert first_page == [new, mid]
    assert second_page == [old]
    assert total == 3
