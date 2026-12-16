from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional


class BaseRepository(ABC):
    executable: str = "echo"

    def __init__(
        self, application: str, url: Optional[str] = None, branch: Optional[str] = None
    ):
        self.application: str = application
        self.url: str = url if url else self._build_repository_url()
        self.branch: Optional[str] = branch if branch else None

    @abstractmethod
    def _build_repository_url(self) -> str:
        pass

    @abstractmethod
    def clone(self, destination: Path) -> None:
        pass
