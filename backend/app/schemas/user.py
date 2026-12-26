"""Request bodies of the `/admin/users` endpoints. Responses use `UserRead` (`schemas/auth.py`)."""

from pydantic import BaseModel

from app.models.user import UserRole


class UserUpdate(BaseModel):
    """Body of `PATCH /admin/users/{id}`: only the fields that are sent change.

    `None` (or a missing field) means "leave as is" (≈ a NestJS `PartialType(...)` DTO).
    An empty body is valid and changes nothing.
    """

    role: UserRole | None = None
    is_active: bool | None = None
