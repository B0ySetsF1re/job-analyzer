"""`/postings` endpoints: submit, list, get and delete the caller's own postings.

Every route takes `user: CurrentUser`, and the service scopes every query to that user:
another user's posting answers 404, the same as an unknown id.
"""

import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, PaginationDep, PostingServiceDep
from app.schemas import Page, PostingCreate, PostingRead

router = APIRouter(
    prefix="/postings",
    tags=["postings"],
    responses={401: {"description": "Not authenticated"}},
)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_posting(
    body: PostingCreate, postings: PostingServiceDep, user: CurrentUser
) -> PostingRead:
    """Submit a posting's text. It's stored as `pending`; extraction comes in a later step."""
    posting = await postings.create(body, user)

    return PostingRead.model_validate(posting)


@router.get("")
async def list_postings(
    postings: PostingServiceDep, user: CurrentUser, pagination: PaginationDep
) -> Page[PostingRead]:
    """The caller's postings, newest first."""
    rows, total = await postings.list(user, pagination)

    return Page[PostingRead](
        items=[PostingRead.model_validate(posting) for posting in rows],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )


@router.get("/{posting_id}", responses={404: {"description": "Posting not found"}})
async def get_posting(
    posting_id: uuid.UUID, postings: PostingServiceDep, user: CurrentUser
) -> PostingRead:
    """One of the caller's postings: raw text, processing status and extracted data."""
    posting = await postings.get(posting_id, user)

    return PostingRead.model_validate(posting)


@router.delete(
    "/{posting_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={404: {"description": "Posting not found"}},
)
async def delete_posting(
    posting_id: uuid.UUID, postings: PostingServiceDep, user: CurrentUser
) -> None:
    """Delete one of the caller's postings."""
    await postings.delete(posting_id, user)
