"""Queries, one repository per table, re-exported: `from app.repositories import ...`.

Modules inside this package import each other by module path, never through this file.
"""

from app.repositories.invite_repository import InviteRepository, InviteRepositoryProtocol
from app.repositories.user_repository import UserRepository, UserRepositoryProtocol

__all__ = [
    "InviteRepository",
    "InviteRepositoryProtocol",
    "UserRepository",
    "UserRepositoryProtocol",
]
