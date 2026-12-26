"""Invites, managed by admins."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import Conflict, EmailTaken, NotFound
from app.models import Invite, User
from app.repositories import InviteRepositoryProtocol, UserRepositoryProtocol
from app.schemas import InviteCreate, PaginationParams
from app.security import generate_invite_code, hash_invite_code


class InviteService:
    """Rules for invites. Commits its own unit of work."""

    def __init__(
        self,
        session: AsyncSession,
        invites: InviteRepositoryProtocol,
        users: UserRepositoryProtocol,
    ) -> None:
        self.session = session  # only for commit(); queries go through the repositories
        self.invites = invites
        self.users = users

    async def list(self, pagination: PaginationParams) -> tuple[list[Invite], int]:
        """One page of invites, newest first, and the total count across all pages."""
        return await self.invites.list_page(pagination)

    async def create(self, data: InviteCreate, admin: User) -> tuple[Invite, str]:
        """Issue an invite for `data.email`, created by `admin`.

        Older pending invites for the same email are kept; each code works until it's
        used or expires.

        Returns:
            The stored invite and its plain code. Only the hash is stored, so this is the
            one chance to show the code.

        Raises:
            EmailTaken: an account with this email already exists.
        """
        is_taken = await self.users.email_exists(data.email)

        if is_taken:
            raise EmailTaken

        code = generate_invite_code()
        code_hash = hash_invite_code(code)

        expires_at = datetime.now(UTC) + timedelta(days=data.expires_in_days)
        invite = Invite(
            code_hash=code_hash, email=data.email, created_by=admin.id, expires_at=expires_at
        )

        await self.invites.add(invite)
        await self.session.commit()

        return invite, code

    async def revoke(self, invite_id: uuid.UUID) -> None:
        """Delete an unused invite, so its code stops working. Expired ones can be revoked.

        Raises:
            NotFound: no invite with this id.
            Conflict: the invite was already used (keep it as a record of who joined).
        """
        invite = await self.invites.get(invite_id)

        if invite is None:
            raise NotFound("Invite not found")
        if invite.used_at is not None:
            raise Conflict("Invite already used")

        await self.invites.delete(invite)
        await self.session.commit()
