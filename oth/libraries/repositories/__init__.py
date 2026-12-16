from typing import Optional

from oth.config import get_config

from .base import BaseRepository
from .git import GitRepository


def create_repository(
    _type: str,
    application: str,
    url: Optional[str] = None,
    branch: Optional[str] = None,
) -> BaseRepository:

    repo: Optional[BaseRepository] = None
    if _type == "git":
        repo = GitRepository(application, url, branch)
    else:
        raise TypeError(
            f"The repository type {_type} is not supported. This error is generally due to the environmental variable 'OTHCTL_TYPE_OF_REPOSITORY' not being set correctly"
        )

    return repo


def get_type_of_repository() -> Optional[str]:
    return get_config().type_of_repository


__all__ = ["create_repository", "get_type_of_repository"]
