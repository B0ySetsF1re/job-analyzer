"""User accounts: the first admin (CLI) and admin management (`/admin/users`)."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import Conflict, NotFound
from app.models import User, UserRole
from app.repositories import UserRepositoryProtocol
from app.schemas import PaginationParams, UserUpdate
from app.security import hash_password


class UserService:
    """Rules for user accounts. Commits its own unit of work."""

    def __init__(self, session: AsyncSession, users: UserRepositoryProtocol) -> None:
        self.session = session  # only for commit(); queries go through `users`
        self.users = users

    async def create_or_promote_admin(self, email: str, password: str) -> bool:
        """Make `email` an active admin with `password`; return True if the user was created.

        An existing user is promoted: role `admin`, reactivated, and the password is
        replaced by the new one, so this also recovers a locked-out admin. `email` and
        `password` must already be validated.
        """
        user = await self.users.get_by_email(email)

        # Called from the CLI only: no event loop shared with requests, so no thread pool.
        password_hash = hash_password(password)

        if user is None:
            await self.users.add(
                User(email=email, password_hash=password_hash, role=UserRole.ADMIN)
            )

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
        return await self.users.list_page(pagination)

    async def update(self, user_id: uuid.UUID, data: UserUpdate, admin: User) -> User:
        """Change a user's role and/or active flag; fields left as `None` stay as they are.

        Raises:
            NotFound: no user with this id.
            Conflict: `admin` tries to demote or deactivate themselves.
        """
        user = await self.users.get(user_id)

        if user is None:
            raise NotFound("User not found")

        demotes = data.role is not None and data.role != UserRole.ADMIN
        # `is False`, not `not ...`: `None` means "leave as is", not "deactivate".
        deactivates = data.is_active is False

        # Self-check only, no row lock: two admins demoting each other at the same moment
        # can both succeed. Known limitation; `make create-admin` recovers (docs/auth.md).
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

        Their postings go with them via `ON DELETE CASCADE`; their profile will too, once
        `profiles` gets `user_id` (the `/profile` step).

        Raises:
            NotFound: no user with this id.
            Conflict: `admin` tries to delete themselves.
        """
        if user_id == admin.id:
            raise Conflict("Admins can't delete themselves")

        user = await self.users.get(user_id)

        if user is None:
            raise NotFound("User not found")

        # The SET NULL on invites and the CASCADE on postings are done by Postgres via the
        # foreign keys: `User` has no ORM relationships, so SQLAlchemy only issues the DELETE.
        await self.users.delete(user)
        await self.session.commit()
