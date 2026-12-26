"""Tests for `UserService` business rules, with in-memory fakes (no DB, no HTTP)."""

import pytest

from app.models import User, UserRole
from app.security import hash_password, verify_password
from app.services import UserService
from tests.fakes import FakeSession, FakeUserRepository

pytestmark = pytest.mark.anyio

NEW_PASSWORD = "new admin password"


async def test_create_or_promote_admin_creates_admin() -> None:
    session = FakeSession()
    users = FakeUserRepository()
    service = UserService(session, users=users)

    created = await service.create_or_promote_admin("admin@example.com", NEW_PASSWORD)
    user = await users.get_by_email("admin@example.com")

    assert created is True
    assert user is not None
    assert user.role == UserRole.ADMIN
    assert verify_password(NEW_PASSWORD, user.password_hash)
    assert session.commits == 1


async def test_create_or_promote_admin_promotes_existing_user() -> None:
    user = User(
        email="someone@example.com",
        password_hash=hash_password("old password"),
        role=UserRole.USER,
        is_active=False,
    )
    session = FakeSession()
    users = FakeUserRepository(user)
    service = UserService(session, users=users)

    created = await service.create_or_promote_admin("someone@example.com", NEW_PASSWORD)

    assert created is False
    assert len(users.users) == 1
    assert user.role == UserRole.ADMIN
    assert user.is_active is True
    assert verify_password(NEW_PASSWORD, user.password_hash)
    assert session.commits == 1
