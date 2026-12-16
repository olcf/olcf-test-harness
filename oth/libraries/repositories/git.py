import subprocess as sp
from enum import IntEnum
from pathlib import Path
from typing import List, Optional
from urllib.parse import urlparse

from oth.config import get_config
from oth.libraries.output_hub import oh

from .base import BaseRepository


class IncorrectGitRepositoryOriginError(Exception):
    pass


class InvalidGitTransferProtocolError(Exception):
    def __init__(self, protocol: str):
        super().__init__(f"{protocol} is not a valid Git transfer protocol")


class GitCloneStatus(IntEnum):
    NOT_CLONED = 0
    CLONED_WITH_CORRECT_ORIGIN = 1
    CLONED_WITH_INCORRECT_ORIGIN = 2


class GitRepository(BaseRepository):
    executable: str = "git"

    def __init__(
        self, application: str, url: Optional[str] = None, branch: Optional[str] = None
    ):
        super().__init__(application, url, branch or get_config().git_reps_branch)

    def _check_for_existing_clone(self, path: Path) -> GitCloneStatus:
        repo_status: GitCloneStatus = GitCloneStatus.NOT_CLONED

        status_result: sp.CompletedProcess = sp.run(
            [self.executable, "-C", str(path), "status"],
            stdout=sp.DEVNULL,
            stderr=sp.DEVNULL,
            check=False,
        )
        if status_result.returncode == 0:
            repo_origin: str = (
                sp.check_output(
                    [
                        self.executable,
                        "-C",
                        str(path),
                        "config",
                        "--get",
                        "remote.origin.url",
                    ]
                )
                .decode("utf-8")
                .strip()
            )
            if repo_origin == self.url:
                repo_status = GitCloneStatus.CLONED_WITH_CORRECT_ORIGIN
            else:
                repo_status = GitCloneStatus.CLONED_WITH_INCORRECT_ORIGIN

        return repo_status

    def _build_repository_url(self) -> str:
        app_parent_dir = get_config().git_app_parent_dir
        if not app_parent_dir:
            raise ValueError("variable OTHCTL_GIT_APP_PARENT_DIR is not set")
        parent_dir: str = f"{app_parent_dir}/{get_config().git_machine_name}"

        data_transfer_protocol: str = str(get_config().git_data_transfer_protocol)

        app_url: str = ""
        if data_transfer_protocol == "ssh":
            app_url = (
                f"{get_config().git_ssh_server_url}:{parent_dir}/{self.application}.git"
            )
        elif data_transfer_protocol == "https":
            app_url = f"{get_config().git_https_server_url}/{parent_dir}/{self.application}.git"
        else:
            raise InvalidGitTransferProtocolError(data_transfer_protocol)

        return app_url

    def clone(self, destination_directory: Path) -> None:
        clone_cmd: List[str] = [self.executable, "clone"]

        if self.branch:
            clone_cmd.extend(["--branch", self.branch])

        clone_cmd.append("--recurse-submodules")
        clone_cmd.append(self.url)

        clone_path: Path = destination_directory.joinpath(
            Path(urlparse(self.url).path).stem
        )
        clone_cmd.append(str(clone_path.absolute()))

        repo_status: GitCloneStatus = self._check_for_existing_clone(clone_path)

        if repo_status == GitCloneStatus.NOT_CLONED:
            clone_path.mkdir(parents=True)
            sp.run(clone_cmd, check=True)
        elif repo_status == GitCloneStatus.CLONED_WITH_CORRECT_ORIGIN:
            oh.log_info(
                f"The directory {clone_path} exists and is already cloned. Therefore we will will skip cloning repository {self.url}."
            )
        elif repo_status == GitCloneStatus.CLONED_WITH_INCORRECT_ORIGIN:
            raise IncorrectGitRepositoryOriginError(
                f"The directory {clone_path} is an existing git repository whose origin is not {self.url}."
            )
