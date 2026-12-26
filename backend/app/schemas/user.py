"""Users as returned by the API (`/auth`, `/admin/users`) and the admin update body."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.user import UserRole


class UserUpdate(BaseModel):
    """Body of `PATCH /admin/users/{id}`: only the fields that are sent change.

    `None` (or a missing field) means "leave as is" (≈ a NestJS `PartialType(...)` DTO).
    An empty body is valid and changes nothing.
    """

    role: UserRole | None = None
    is_active: bool | None = None


class UserRead(BaseModel):
    """A user as returned by the API. Never includes `password_hash`."""

    # Lets `UserRead.model_validate(user)` read attributes off the SQLAlchemy object
    # (≈ class-transformer `plainToInstance(UserRead, entity)`).
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    role: UserRole
    is_active: bool
    created_at: datetime
