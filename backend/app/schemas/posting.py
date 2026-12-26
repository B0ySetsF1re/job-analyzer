"""Request and response bodies of the `/postings` endpoints."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models import PostingStatus


class PostingCreate(BaseModel):
    """Body of `POST /postings`. An empty `source` or `text` → automatic 422."""

    source: str = Field(min_length=1, description="Where it came from: `linkedin`, a URL, ...")
    text: str = Field(min_length=1, description="The posting as pasted.")


class PostingRead(BaseModel):
    """A posting as returned by the API: the submitted text and the processing result.

    `extraction` stays a plain dict until the extraction agent step gives it a typed
    `PostingExtraction` schema. `user_id` is left out: it's always the caller.
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source: str
    raw_text: str
    status: PostingStatus
    extraction: dict[str, Any] | None
    error: str | None
    created_at: datetime
    updated_at: datetime
