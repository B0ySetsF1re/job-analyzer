"""In-memory fakes for service tests: no database, no SQL.

Each fake repository has the same methods as its Protocol (`UserRepositoryProtocol`, ...),
so a service accepts it in place of the real one (≈ a hand-written Jest mock that
implements the TS interface). Rows live in a dict keyed by id.
"""

import uuid
from datetime import UTC, datetime

from app.models import Invite, Posting, PostingStatus, User
from app.schemas import PaginationParams


class FakeSession:
    """Stands in for `AsyncSession` in services, which only call `commit()` on it."""

    def __init__(self) -> None:
        self.commits = 0

    async def commit(self) -> None:
        """Count the commit; nothing is stored anywhere."""
        self.commits += 1


class FakeUserRepository:
    """`UserRepositoryProtocol` over a dict. Users without an `id` get one, like the DB."""

    def __init__(self, *users: User) -> None:
        self.users: dict[uuid.UUID, User] = {}

        for user in users:
            self._store(user)

    async def get(self, user_id: uuid.UUID) -> User | None:
        return self.users.get(user_id)

    async def get_by_email(self, email: str) -> User | None:
        return next((u for u in self.users.values() if u.email == email), None)

    async def email_exists(self, email: str) -> bool:
        return await self.get_by_email(email) is not None

    async def list_page(self, pagination: PaginationParams) -> tuple[list[User], int]:
        newest_first = list(reversed(self.users.values()))
        end = pagination.offset + pagination.limit

        return newest_first[pagination.offset : end], len(newest_first)

    async def add(self, user: User) -> None:
        self._store(user)

    async def delete(self, user: User) -> None:
        del self.users[user.id]

    def _store(self, user: User) -> None:
        if user.id is None:
            user.id = uuid.uuid4()

        self.users[user.id] = user


class FakeInviteRepository:
    """`InviteRepositoryProtocol` over a dict. Invites without an `id` get one."""

    def __init__(self, *invites: Invite) -> None:
        self.invites: dict[uuid.UUID, Invite] = {}

        for invite in invites:
            self._store(invite)

    async def get(self, invite_id: uuid.UUID) -> Invite | None:
        return self.invites.get(invite_id)

    async def get_redeemable(self, code_hash: str, email: str) -> Invite | None:
        now = datetime.now(UTC)

        return next(
            (
                i
                for i in self.invites.values()
                if i.code_hash == code_hash
                and i.email == email
                and i.used_at is None
                and i.expires_at > now
            ),
            None,
        )

    async def mark_used(self, invite_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        invite = self.invites.get(invite_id)

        if invite is None or invite.used_at is not None:
            return False

        invite.used_at = datetime.now(UTC)
        invite.used_by = user_id

        return True

    async def list_page(self, pagination: PaginationParams) -> tuple[list[Invite], int]:
        newest_first = list(reversed(self.invites.values()))
        end = pagination.offset + pagination.limit

        return newest_first[pagination.offset : end], len(newest_first)

    async def add(self, invite: Invite) -> None:
        self._store(invite)

    async def delete(self, invite: Invite) -> None:
        del self.invites[invite.id]

    def _store(self, invite: Invite) -> None:
        if invite.id is None:
            invite.id = uuid.uuid4()

        self.invites[invite.id] = invite


class FakePostingRepository:
    """`PostingRepositoryProtocol` over a dict, owner-scoped like the real queries.

    `add` fills in what Postgres would (`id`, `status`), so services see the same values.
    """

    def __init__(self, *postings: Posting) -> None:
        self.postings: dict[uuid.UUID, Posting] = {}

        for posting in postings:
            self._store(posting)

    async def get(self, posting_id: uuid.UUID, user_id: uuid.UUID) -> Posting | None:
        posting = self.postings.get(posting_id)

        if posting is None or posting.user_id != user_id:
            return None

        return posting

    async def list_page(
        self, user_id: uuid.UUID, pagination: PaginationParams
    ) -> tuple[list[Posting], int]:
        owned = [p for p in reversed(self.postings.values()) if p.user_id == user_id]
        end = pagination.offset + pagination.limit

        return owned[pagination.offset : end], len(owned)

    async def add(self, posting: Posting) -> None:
        self._store(posting)

    async def delete(self, posting: Posting) -> None:
        del self.postings[posting.id]

    def _store(self, posting: Posting) -> None:
        if posting.id is None:
            posting.id = uuid.uuid4()

        if posting.status is None:
            posting.status = PostingStatus.PENDING

        self.postings[posting.id] = posting
