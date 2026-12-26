"""Tests for `PostingService` business rules, with in-memory fakes (no DB, no HTTP)."""

import uuid

import pytest

from app.errors import NotFound
from app.models import Posting, PostingStatus, User
from app.schemas import PaginationParams, PostingCreate
from app.services import PostingService
from tests.fakes import FakePostingRepository, FakeSession

pytestmark = pytest.mark.anyio


def make_user() -> User:
    """An unsaved user with an id, enough to own postings in the fakes."""
    return User(id=uuid.uuid4(), email=f"{uuid.uuid4().hex[:8]}@example.com", password_hash="x")


def make_posting(owner: User, **overrides: object) -> Posting:
    fields: dict[str, object] = {"user_id": owner.id, "source": "linkedin", "raw_text": "..."}

    return Posting(**(fields | overrides))


async def test_create_stores_pending_posting_owned_by_user() -> None:
    user = make_user()
    session = FakeSession()
    postings = FakePostingRepository()
    service = PostingService(session, postings=postings)

    posting = await service.create(PostingCreate(source="linkedin", text="Python dev"), user)

    assert postings.postings == {posting.id: posting}
    assert posting.user_id == user.id
    assert (posting.source, posting.raw_text) == ("linkedin", "Python dev")
    assert posting.status == PostingStatus.PENDING
    assert session.commits == 1


async def test_get_returns_own_posting() -> None:
    user = make_user()
    posting = make_posting(user)
    service = PostingService(FakeSession(), postings=FakePostingRepository(posting))

    found = await service.get(posting.id, user)

    assert found is posting


@pytest.mark.parametrize("whose", ["unknown", "other-user"])
async def test_get_raises_not_found_for_unknown_or_foreign_posting(whose: str) -> None:
    user, other = make_user(), make_user()
    foreign = make_posting(other)
    service = PostingService(FakeSession(), postings=FakePostingRepository(foreign))
    posting_id = uuid.uuid4() if whose == "unknown" else foreign.id

    with pytest.raises(NotFound, match="Posting not found"):
        await service.get(posting_id, user)


async def test_list_returns_only_own_postings() -> None:
    user, other = make_user(), make_user()
    own = make_posting(user)
    postings = FakePostingRepository(own, make_posting(other))
    service = PostingService(FakeSession(), postings=postings)

    rows, total = await service.list(user, PaginationParams())

    assert rows == [own]
    assert total == 1


async def test_delete_removes_own_posting() -> None:
    user = make_user()
    posting = make_posting(user)
    session = FakeSession()
    postings = FakePostingRepository(posting)
    service = PostingService(session, postings=postings)

    await service.delete(posting.id, user)

    assert postings.postings == {}
    assert session.commits == 1


async def test_delete_raises_not_found_for_foreign_posting_and_keeps_it() -> None:
    user, other = make_user(), make_user()
    foreign = make_posting(other)
    session = FakeSession()
    postings = FakePostingRepository(foreign)
    service = PostingService(session, postings=postings)

    with pytest.raises(NotFound):
        await service.delete(foreign.id, user)

    assert foreign.id in postings.postings
    assert session.commits == 0
