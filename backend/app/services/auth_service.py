"""Registration with an invite code and login."""

from fastapi.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.errors import EmailTaken, InvalidCredentials, InvalidInvite
from app.models import User
from app.repositories import InviteRepositoryProtocol, UserRepositoryProtocol
from app.schemas import LoginRequest, RegisterRequest
from app.security import (
    create_access_token,
    dummy_password_hash,
    hash_invite_code,
    hash_password,
    verify_password,
)


class AuthService:
    """Account creation and token issuing. Commits its own unit of work."""

    def __init__(
        self,
        session: AsyncSession,
        users: UserRepositoryProtocol,
        invites: InviteRepositoryProtocol,
        settings: Settings,
    ) -> None:
        self.session = session  # only for commit(); queries go through the repositories
        self.users = users
        self.invites = invites
        self.settings = settings

    async def register(self, data: RegisterRequest) -> User:
        """Create a `user`-role account and redeem its single-use invite atomically.

        Raises:
            InvalidInvite: unknown, used, expired or bound to another email.
            EmailTaken: an account with this email exists.
        """
        invite = await self.invites.get_redeemable(hash_invite_code(data.invite_code), data.email)

        if invite is None:
            raise InvalidInvite

        is_taken = await self.users.email_exists(data.email)

        if is_taken:
            raise EmailTaken

        password_hash = await run_in_threadpool(hash_password, data.password)
        user = User(email=data.email, password_hash=password_hash)

        await self.users.add(user)

        # Two concurrent registrations can both pass the checks above; only one marks the
        # invite used. The loser raises, and its staged user is rolled back with the session.
        is_redeemed = await self.invites.mark_used(invite.id, user.id)

        if not is_redeemed:
            raise InvalidInvite

        await self.session.commit()

        return user

    async def login(self, data: LoginRequest) -> str:
        """Return a JWT access token for valid credentials of an active user.

        Raises:
            InvalidCredentials: unknown email, wrong password or inactive account.
        """
        user = await self.users.get_by_email(data.email)

        if user is None:
            # Same argon2 work as a real check, so unknown emails aren't faster.
            await run_in_threadpool(verify_password, data.password, dummy_password_hash())
            raise InvalidCredentials

        is_password_valid = await run_in_threadpool(
            verify_password, data.password, user.password_hash
        )
        if not is_password_valid or not user.is_active:
            raise InvalidCredentials

        return create_access_token(user.id, self.settings)
