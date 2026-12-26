"""Job postings, owned by the user who submitted them."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import NotFound
from app.models import Posting, User
from app.repositories import PostingRepositoryProtocol
from app.schemas import PaginationParams, PostingCreate


class PostingService:
    """Rules for postings: a user only ever sees their own. Commits its own unit of work."""

    def __init__(self, session: AsyncSession, postings: PostingRepositoryProtocol) -> None:
        self.session = session  # only for commit(); queries go through `postings`
        self.postings = postings

    async def create(self, data: PostingCreate, user: User) -> Posting:
        """Store a submitted posting for `user` with status `pending`.

        Extraction isn't run yet; the extraction agent step adds it.
        """
        posting = Posting(user_id=user.id, source=data.source, raw_text=data.text)

        await self.postings.add(posting)
        await self.session.commit()

        return posting

    async def get(self, posting_id: uuid.UUID, user: User) -> Posting:
        """The posting with this id, if `user` owns it.

        Raises:
            NotFound: no such posting, or it belongs to another user (same answer, so
                ids of other users' postings can't be probed).
        """
        posting = await self.postings.get(posting_id, user.id)

        if posting is None:
            raise NotFound("Posting not found")

        return posting

    async def list(self, user: User, pagination: PaginationParams) -> tuple[list[Posting], int]:
        """One page of `user`'s postings, newest first, and their total count."""
        return await self.postings.list_page(user.id, pagination)

    async def delete(self, posting_id: uuid.UUID, user: User) -> None:
        """Delete one of `user`'s postings.

        Raises:
            NotFound: no such posting, or it belongs to another user.
        """
        posting = await self.get(posting_id, user)

        await self.postings.delete(posting)
        await self.session.commit()
