"""API tests for `/admin/users`: list, update (role, active flag), delete, self-protection."""

import uuid
from datetime import UTC, datetime, timedelta

import httpx2
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models.invite import Invite
from app.models.user import User, UserRole
from tests.helpers import auth_headers, create_invite, create_user

pytestmark = pytest.mark.anyio

NOW = datetime.now(UTC)


async def create_admin(session: AsyncSession, **overrides: object) -> User:
    """Store an admin to act as; tests that need its id use this instead of `admin_headers`."""
    return await create_user(session, "admin@example.com", role=UserRole.ADMIN, **overrides)


# --- GET /admin/users -----------------------------------------------------------------------


async def test_list_users_forbids_non_admin(
    api_client: httpx2.AsyncClient, db_session: AsyncSession, settings: Settings
) -> None:
    user = await create_user(db_session, "user@example.com")

    response = await api_client.get("/admin/users", headers=auth_headers(user, settings))

    assert response.status_code == 403


async def test_list_users_returns_newest_first(
    api_client: httpx2.AsyncClient, db_session: AsyncSession, settings: Settings
) -> None:
    """`created_at` is set explicitly: within one test transaction `now()` is constant."""
    admin = await create_admin(db_session, created_at=NOW - timedelta(hours=3))
    await create_user(db_session, "older@example.com", created_at=NOW - timedelta(hours=2))
    await create_user(db_session, "newer@example.com", created_at=NOW - timedelta(hours=1))

    response = await api_client.get("/admin/users", headers=auth_headers(admin, settings))

    body = response.json()

    assert response.status_code == 200
    assert body["total"] == 3
    assert [u["email"] for u in body["items"]] == [
        "newer@example.com",
        "older@example.com",
        "admin@example.com",
    ]
    assert "password_hash" not in body["items"][0]


async def test_list_users_paginates_with_limit_and_offset(
    api_client: httpx2.AsyncClient, db_session: AsyncSession, settings: Settings
) -> None:
    admin = await create_admin(db_session, created_at=NOW - timedelta(hours=10))

    for n in range(4):  # user-0 is the oldest, user-3 the newest
        await create_user(
            db_session, f"user-{n}@example.com", created_at=NOW - timedelta(hours=5 - n)
        )

    response = await api_client.get(
        "/admin/users?limit=2&offset=1", headers=auth_headers(admin, settings)
    )

    body = response.json()

    assert response.status_code == 200
    assert body["total"] == 5
    assert (body["limit"], body["offset"]) == (2, 1)
    assert [u["email"] for u in body["items"]] == ["user-2@example.com", "user-1@example.com"]


# --- PATCH /admin/users/{id} ----------------------------------------------------------------


async def test_update_user_changes_role(
    api_client: httpx2.AsyncClient, db_session: AsyncSession, settings: Settings
) -> None:
    admin = await create_admin(db_session)
    user = await create_user(db_session, "user@example.com")

    response = await api_client.patch(
        f"/admin/users/{user.id}", json={"role": "admin"}, headers=auth_headers(admin, settings)
    )

    body = response.json()

    assert response.status_code == 200
    assert body["role"] == "admin"
    assert body["is_active"] is True  # not sent → unchanged


async def test_update_user_deactivates_and_their_token_stops_working(
    api_client: httpx2.AsyncClient, db_session: AsyncSession, settings: Settings
) -> None:
    admin = await create_admin(db_session)
    user = await create_user(db_session, "user@example.com")

    response = await api_client.patch(
        f"/admin/users/{user.id}", json={"is_active": False}, headers=auth_headers(admin, settings)
    )
    me = await api_client.get("/auth/me", headers=auth_headers(user, settings))

    body = response.json()

    assert response.status_code == 200
    assert body["is_active"] is False
    assert body["role"] == "user"  # not sent → unchanged
    assert me.status_code == 401


async def test_update_user_with_empty_body_changes_nothing(
    api_client: httpx2.AsyncClient, db_session: AsyncSession, settings: Settings
) -> None:
    admin = await create_admin(db_session)
    user = await create_user(db_session, "user@example.com")

    response = await api_client.patch(
        f"/admin/users/{user.id}", json={}, headers=auth_headers(admin, settings)
    )

    body = response.json()

    assert response.status_code == 200
    assert (body["role"], body["is_active"]) == ("user", True)


async def test_update_user_rejects_unknown_role(
    api_client: httpx2.AsyncClient, db_session: AsyncSession, settings: Settings
) -> None:
    admin = await create_admin(db_session)
    user = await create_user(db_session, "user@example.com")

    response = await api_client.patch(
        f"/admin/users/{user.id}", json={"role": "root"}, headers=auth_headers(admin, settings)
    )

    assert response.status_code == 422


async def test_update_user_returns_404_for_unknown_id(
    api_client: httpx2.AsyncClient, db_session: AsyncSession, settings: Settings
) -> None:
    admin = await create_admin(db_session)

    response = await api_client.patch(
        f"/admin/users/{uuid.uuid4()}",
        json={"role": "admin"},
        headers=auth_headers(admin, settings),
    )

    assert response.status_code == 404


@pytest.mark.parametrize("change", [{"role": "user"}, {"is_active": False}])
async def test_update_user_forbids_demoting_or_deactivating_yourself(
    api_client: httpx2.AsyncClient,
    db_session: AsyncSession,
    settings: Settings,
    change: dict[str, object],
) -> None:
    admin = await create_admin(db_session)

    response = await api_client.patch(
        f"/admin/users/{admin.id}", json=change, headers=auth_headers(admin, settings)
    )
    await db_session.refresh(admin)

    assert response.status_code == 409
    assert (admin.role, admin.is_active) == (UserRole.ADMIN, True)


async def test_update_user_allows_harmless_change_to_yourself(
    api_client: httpx2.AsyncClient, db_session: AsyncSession, settings: Settings
) -> None:
    """Only demoting and deactivating are blocked; re-sending the current values is fine."""
    admin = await create_admin(db_session)

    response = await api_client.patch(
        f"/admin/users/{admin.id}",
        json={"role": "admin", "is_active": True},
        headers=auth_headers(admin, settings),
    )

    assert response.status_code == 200


# --- DELETE /admin/users/{id} ---------------------------------------------------------------


async def test_delete_user_removes_them_and_keeps_their_invites(
    api_client: httpx2.AsyncClient, db_session: AsyncSession, settings: Settings
) -> None:
    admin = await create_admin(db_session)
    user = await create_user(db_session, "user@example.com")
    await create_invite(db_session, "friend@example.com", created_by=user.id)

    response = await api_client.delete(
        f"/admin/users/{user.id}", headers=auth_headers(admin, settings)
    )
    deleted = await db_session.get(User, user.id)
    # Column select, not the `Invite` object: reads the current value, which Postgres
    # changed behind the session's back (SET NULL).
    created_by = await db_session.scalar(select(Invite.created_by))

    assert response.status_code == 204
    assert deleted is None
    assert created_by is None


async def test_delete_user_returns_404_for_unknown_id(
    api_client: httpx2.AsyncClient, db_session: AsyncSession, settings: Settings
) -> None:
    admin = await create_admin(db_session)

    response = await api_client.delete(
        f"/admin/users/{uuid.uuid4()}", headers=auth_headers(admin, settings)
    )

    assert response.status_code == 404


async def test_delete_user_forbids_deleting_yourself(
    api_client: httpx2.AsyncClient, db_session: AsyncSession, settings: Settings
) -> None:
    admin = await create_admin(db_session)

    response = await api_client.delete(
        f"/admin/users/{admin.id}", headers=auth_headers(admin, settings)
    )
    # A query, not `db_session.get`: `get` would return the cached object without checking
    # the database.
    admin_id = await db_session.scalar(select(User.id).where(User.id == admin.id))

    assert response.status_code == 409
    assert admin_id == admin.id
