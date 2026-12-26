"""Request and response bodies of the `/auth` endpoints (≈ NestJS DTOs).

The user in responses is `UserRead` (`schemas/user.py`).
"""

from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, EmailStr, Field

# Validated email, lowercased, so `Alice@X.com` and `alice@x.com` are the same account.
# `AfterValidator` runs after `EmailStr` has checked the format (≈ a class-transformer
# `@Transform` after `@IsEmail`).
type Email = Annotated[EmailStr, AfterValidator(str.lower)]

# Password policy for new passwords (register, `create-admin`), defined once.
type Password = Annotated[str, Field(min_length=8, max_length=128)]


class RegisterRequest(BaseModel):
    """Body of `POST /auth/register`."""

    email: Email
    password: Password
    invite_code: str = Field(min_length=1)


class LoginRequest(BaseModel):
    """Body of `POST /auth/login`.

    No length rules on `password`: a login form shouldn't reveal the password policy, a
    wrong password just fails with 401.
    """

    email: Email
    password: str


class TokenResponse(BaseModel):
    """Response of `POST /auth/login`. `token_type` follows the OAuth2 convention."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
