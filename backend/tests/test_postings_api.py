"""API tests for `/postings`: auth, create, list, get and delete, all owner-scoped."""

import uuid

import httpx2
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models import Posting
from tests.helpers import auth_headers, create_posting, create_user

pytestmark = pytest.mark.anyio

BODY = {"source": "linkedin", "text": "Senior Python Engineer at Acme..."}


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/postings"),
        ("GET", "/postings"),
        ("GET", f"/postings/{uuid.uuid4()}"),
        ("DELETE", f"/postings/{uuid.uuid4()}"),
    ],
)
async def test_postings_require_token(
    api_client: httpx2.AsyncClient, method: str, path: str
) -> None:
    response = await api_client.request(method, path, json=BODY if method == "POST" else None)

    assert response.status_code == 401


# --- POST /postings -------------------------------------------------------------------------


async def test_create_posting_stores_pending_posting_for_caller(
    api_client: httpx2.AsyncClient, db_session: AsyncSession, settings: Settings
) -> None:
    user = await create_user(db_session, "user@example.com")

    response = await api_client.post("/postings", json=BODY, headers=auth_headers(user, settings))

    assert response.status_code == 201
    body = response.json()
    assert body["source"] == BODY["source"]
    assert body["raw_text"] == BODY["text"]
    assert body["status"] == "pending"
    assert body["extraction"] is None
    assert "user_id" not in body
    owner_id = await db_session.scalar(
        select(Posting.user_id).where(Posting.id == uuid.UUID(body["id"]))
    )
    assert owner_id == user.id


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"source": "linkedin", "text": ""}, id="empty-text"),
        pytest.param({"source": "", "text": "..."}, id="empty-source"),
        pytest.param({"source": "linkedin"}, id="missing-text"),
    ],
)
async def test_create_posting_rejects_invalid_body(
    api_client: httpx2.AsyncClient,
    db_session: AsyncSession,
    settings: Settings,
    body: dict[str, str],
) -> None:
    user = await create_user(db_session, "user@example.com")

    response = await api_client.post("/postings", json=body, headers=auth_headers(user, settings))

    assert response.status_code == 422


# --- GET /postings --------------------------------------------------------------------------


async def test_list_postings_returns_only_callers_postings(
    api_client: httpx2.AsyncClient, db_session: AsyncSession, settings: Settings
) -> None:
    user = await create_user(db_session, "user@example.com")
    other = await create_user(db_session, "other@example.com")
    own = await create_posting(db_session, user)
    await create_posting(db_session, other)

    response = await api_client.get("/postings", headers=auth_headers(user, settings))

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert (body["limit"], body["offset"]) == (20, 0)
    assert [p["id"] for p in body["items"]] == [str(own.id)]


# --- GET /postings/{id} ---------------------------------------------------------------------


async def test_get_posting_returns_own_posting(
    api_client: httpx2.AsyncClient, db_session: AsyncSession, settings: Settings
) -> None:
    user = await create_user(db_session, "user@example.com")
    posting = await create_posting(db_session, user)

    response = await api_client.get(f"/postings/{posting.id}", headers=auth_headers(user, settings))

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(posting.id)
    assert body["raw_text"] == posting.raw_text


async def test_get_posting_hides_other_users_posting(
    api_client: httpx2.AsyncClient, db_session: AsyncSession, settings: Settings
) -> None:
    user = await create_user(db_session, "user@example.com")
    other = await create_user(db_session, "other@example.com")
    foreign = await create_posting(db_session, other)

    response = await api_client.get(f"/postings/{foreign.id}", headers=auth_headers(user, settings))

    assert response.status_code == 404
    assert response.json() == {"detail": "Posting not found"}


# --- DELETE /postings/{id} ------------------------------------------------------------------


async def test_delete_posting_removes_own_posting(
    api_client: httpx2.AsyncClient, db_session: AsyncSession, settings: Settings
) -> None:
    user = await create_user(db_session, "user@example.com")
    posting = await create_posting(db_session, user)
    posting_id = posting.id
    headers = auth_headers(user, settings)

    response = await api_client.delete(f"/postings/{posting_id}", headers=headers)
    again = await api_client.get(f"/postings/{posting_id}", headers=headers)

    assert response.status_code == 204
    assert again.status_code == 404


async def test_delete_posting_keeps_other_users_posting(
    api_client: httpx2.AsyncClient, db_session: AsyncSession, settings: Settings
) -> None:
    user = await create_user(db_session, "user@example.com")
    other = await create_user(db_session, "other@example.com")
    foreign = await create_posting(db_session, other)

    response = await api_client.delete(
        f"/postings/{foreign.id}", headers=auth_headers(user, settings)
    )
    still_there = await db_session.scalar(select(Posting.id).where(Posting.id == foreign.id))

    assert response.status_code == 404
    assert still_there == foreign.id
