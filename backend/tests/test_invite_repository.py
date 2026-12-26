"""Tests for `InviteRepository` queries, against the Postgres test DB."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Invite
from app.repositories import InviteRepository
from app.schemas import PaginationParams
from app.security import hash_invite_code
from tests.helpers import create_user

pytestmark = pytest.mark.anyio

EMAIL = "invited@example.com"
CODE_HASH = hash_invite_code("the-code")


def make_invite(**overrides: object) -> Invite:
    """Build an unsaved, redeemable invite for `EMAIL` with `CODE_HASH`."""
    fields: dict[str, object] = {
        "code_hash": CODE_HASH,
        "email": EMAIL,
        "expires_at": datetime.now(UTC) + timedelta(days=7),
    }

    return Invite(**(fields | overrides))


async def test_add_flushes_so_the_id_is_set(db_session: AsyncSession) -> None:
    invite = make_invite()
    repo = InviteRepository(db_session)

    await repo.add(invite)

    assert invite.id is not None


async def test_get_redeemable_finds_a_pending_invite(db_session: AsyncSession) -> None:
    invite = make_invite()
    repo = InviteRepository(db_session)

    await repo.add(invite)
    found = await repo.get_redeemable(CODE_HASH, EMAIL)

    assert found is invite


@pytest.mark.parametrize(
    ("overrides", "code_hash", "email"),
    [
        pytest.param({}, hash_invite_code("other-code"), EMAIL, id="other-code"),
        pytest.param({}, CODE_HASH, "someone-else@example.com", id="other-email"),
        pytest.param({"used_at": datetime.now(UTC)}, CODE_HASH, EMAIL, id="used"),
        pytest.param(
            {"expires_at": datetime.now(UTC) - timedelta(days=1)}, CODE_HASH, EMAIL, id="expired"
        ),
    ],
)
async def test_get_redeemable_skips_invites_that_cant_be_redeemed(
    db_session: AsyncSession, overrides: dict[str, object], code_hash: str, email: str
) -> None:
    repo = InviteRepository(db_session)

    await repo.add(make_invite(**overrides))
    found = await repo.get_redeemable(code_hash, email)

    assert found is None


async def test_mark_used_succeeds_only_once(db_session: AsyncSession) -> None:
    user = await create_user(db_session, EMAIL)
    invite = make_invite()
    repo = InviteRepository(db_session)

    await repo.add(invite)
    first = await repo.mark_used(invite.id, user.id)
    second = await repo.mark_used(invite.id, user.id)
    # The UPDATE bypasses the ORM, so the loaded `invite` still has the old values.
    await db_session.refresh(invite)

    assert first is True
    assert second is False
    assert invite.used_by == user.id
    assert invite.used_at is not None


async def test_delete_removes_the_invite(db_session: AsyncSession) -> None:
    invite = make_invite()
    repo = InviteRepository(db_session)

    await repo.add(invite)
    await repo.delete(invite)
    await db_session.flush()
    found = await repo.get(invite.id)

    assert found is None


async def test_list_page_returns_newest_first_with_total(db_session: AsyncSession) -> None:
    # Explicit timestamps: inside one transaction `now()` is the same for every row.
    # Distinct codes: `code_hash` is unique.
    old = make_invite(
        code_hash=hash_invite_code("old"), created_at=datetime(2026, 1, 1, tzinfo=UTC)
    )
    new = make_invite(
        code_hash=hash_invite_code("new"), created_at=datetime(2026, 1, 2, tzinfo=UTC)
    )
    repo = InviteRepository(db_session)

    await repo.add(old)
    await repo.add(new)
    page, total = await repo.list_page(PaginationParams(limit=1, offset=0))

    assert page == [new]
    assert total == 2
