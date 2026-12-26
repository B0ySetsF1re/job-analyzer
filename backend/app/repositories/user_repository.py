"""Data access for the `users` table."""

import uuid
from typing import Protocol

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from app.schemas import PaginationParams


class UserRepositoryProtocol(Protocol):
    """What services may do with users (≈ a TS `interface`, matched by shape)."""

    async def get(self, user_id: uuid.UUID) -> User | None:
        """The user with this id, or `None`."""
        ...

    async def get_by_email(self, email: str) -> User | None:
        """The user with this email, or `None`."""
        ...

    async def email_exists(self, email: str) -> bool:
        """Whether an account with this email exists."""
        ...

    async def list_page(self, pagination: PaginationParams) -> tuple[list[User], int]:
        """One page of users, newest first, and the total count across all pages."""
        ...

    async def add(self, user: User) -> None:
        """Stage a new user and flush, so DB-generated values (`id`) are set."""
        ...

    async def delete(self, user: User) -> None:
        """Stage the user's deletion."""
        ...


class UserRepository:
    """`UserRepositoryProtocol` on the request's `AsyncSession`. Never commits."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, user_id: uuid.UUID) -> User | None:
        return await self.session.get(User, user_id)

    async def get_by_email(self, email: str) -> User | None:
        return await self.session.scalar(select(User).where(User.email == email))

    async def email_exists(self, email: str) -> bool:
        user_id = await self.session.scalar(select(User.id).where(User.email == email))

        return user_id is not None

    async def list_page(self, pagination: PaginationParams) -> tuple[list[User], int]:
        total = await self.session.scalar(select(func.count()).select_from(User))
        users = await self.session.scalars(
            select(User)
            .order_by(User.created_at.desc(), User.id.desc())
            .limit(pagination.limit)
            .offset(pagination.offset)
        )

        return list(users), total or 0

    async def add(self, user: User) -> None:
        self.session.add(user)

        await self.session.flush()

    async def delete(self, user: User) -> None:
        await self.session.delete(user)
