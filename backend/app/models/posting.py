"""`postings` table: one submitted job posting and its extraction result."""

import uuid
from enum import StrEnum
from typing import Any

from sqlalchemy import ForeignKey, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.types import str_enum


class PostingStatus(StrEnum):
    """`StrEnum` members are real strings: `PostingStatus.PENDING == "pending"` is True,
    and they serialize to JSON as plain strings (a TS string enum)."""

    PENDING = "pending"
    PROCESSED = "processed"
    FAILED = "failed"


class Posting(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One submitted job posting.

    Owned by `user_id`: deleting the user deletes their postings (`ON DELETE CASCADE`, done
    by Postgres). `status` tracks processing (`pending` → `processed` / `failed`). Once
    processed, `extraction` holds the LLM's structured result; if processing failed, `error`
    says why.
    """

    __tablename__ = "postings"

    # `index=True`: every query filters by owner (`ix_postings_user_id`).
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )

    source: Mapped[str] = mapped_column(Text)

    raw_text: Mapped[str] = mapped_column(Text)

    status: Mapped[PostingStatus] = mapped_column(
        str_enum(PostingStatus, name="posting_status"),
        server_default=PostingStatus.PENDING.value,
    )

    extraction: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    error: Mapped[str | None] = mapped_column(Text)
