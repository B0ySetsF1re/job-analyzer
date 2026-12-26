"""User accounts: the first admin (CLI) and admin management (`/admin/users`)."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import Conflict, NotFound
from app.models.user import User, UserRole
from app.schemas import PaginationParams, UserUpdate
from app.security import hash_password


class UserService:
    """User queries and changes."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_or_promote_admin(self, email: str, password: str) -> bool:
        """Make `email` an active admin with `password`; return True if the user was created.

        An existing user is promoted: role `admin`, reactivated, and the password is
        replaced by the new one, so this also recovers a locked-out admin. `email` and
        `password` must already be validated.
        """
        user = await self.session.scalar(select(User).where(User.email == email))

        # Called from the CLI only: no event loop shared with requests, so no thread pool.
        password_hash = hash_password(password)

        if user is None:
            self.session.add(User(email=email, password_hash=password_hash, role=UserRole.ADMIN))
            created = True
        else:
            user.role = UserRole.ADMIN
            user.is_active = True
            user.password_hash = password_hash
            created = False

        await self.session.commit()
        return created

    async def list(self, pagination: PaginationParams) -> tuple[list[User], int]:
        """One page of users, newest first, and the total count across all pages."""
        total = await self.session.scalar(select(func.count()).select_from(User))
        users = await self.session.scalars(
            select(User)
            .order_by(User.created_at.desc(), User.id.desc())
            .limit(pagination.limit)
            .offset(pagination.offset)
        )

        return list(users), total or 0

    async def update(self, user_id: uuid.UUID, data: UserUpdate, admin: User) -> User:
        """Change a user's role and/or active flag; fields left as `None` stay as they are.

        Raises:
            NotFound: no user with this id.
            Conflict: `admin` tries to demote or deactivate themselves.
        """
        user = await self.session.get(User, user_id)

        if user is None:
            raise NotFound("User not found")

        demotes = data.role is not None and data.role != UserRole.ADMIN
        # `is False`, not `not ...`: `None` means "leave as is", not "deactivate".
        deactivates = data.is_active is False

        if user.id == admin.id and (demotes or deactivates):
            raise Conflict("Admins can't demote or deactivate themselves")

        if data.role is not None:
            user.role = data.role

        if data.is_active is not None:
            user.is_active = data.is_active

        await self.session.commit()

        return user

    async def delete(self, user_id: uuid.UUID, admin: User) -> None:
        """Delete a user. Invites they created or used stay, with `created_by` / `used_by` NULL.

        Their postings and profile will go with them via `ON DELETE CASCADE`, once those
        tables get `user_id` (the `/postings` and `/profile` steps).

        Raises:
            NotFound: no user with this id.
            Conflict: `admin` tries to delete themselves.
        """
        if user_id == admin.id:
            raise Conflict("Admins can't delete themselves")

        user = await self.session.get(User, user_id)

        if user is None:
            raise NotFound("User not found")

        # The SET NULL on invites is done by Postgres via the foreign keys: `User` has no
        # ORM relationships, so SQLAlchemy only issues the DELETE.
        await self.session.delete(user)
        await self.session.commit()
