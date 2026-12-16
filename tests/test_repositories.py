import subprocess as sp
from pathlib import Path

import pytest

from oth.libraries.repositories import create_repository
from oth.libraries.repositories.base import BaseRepository
from oth.libraries.repositories.git import (
    GitRepository,
    IncorrectGitRepositoryOriginError,
    InvalidGitTransferProtocolError,
)


@pytest.fixture
def origin(tmp_path: Path) -> Path:
    """A local git repository with two branches, usable as a clone URL."""
    path = tmp_path / "origin" / "app.git"
    path.mkdir(parents=True)

    def git(*args: str) -> None:
        sp.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
            cwd=path,
            check=True,
            stdout=sp.DEVNULL,
            stderr=sp.DEVNULL,
        )

    git("init", "-b", "main")
    (path / "README.md").write_text("main\n")
    git("add", ".")
    git("commit", "-m", "init")
    git("checkout", "-b", "feature")
    (path / "FEATURE").write_text("feature\n")
    git("add", ".")
    git("commit", "-m", "feature")
    git("checkout", "main")
    return path


# ---------------------------------------------------------------------------
# BaseRepository
# ---------------------------------------------------------------------------


class DummyRepository(BaseRepository):
    def _build_repository_url(self) -> str:
        return "built-url"

    def clone(self, destination: Path) -> None:
        pass


def test_the_url_is_built_unless_given():
    assert DummyRepository("pytest").url == "built-url"
    assert DummyRepository("pytest", url="url").url == "url"


# ---------------------------------------------------------------------------
# GitRepository: what the config decides
# ---------------------------------------------------------------------------


def test_url_comes_from_config(make_config):
    base = {
        "OTHCTL_GIT_MACHINE_NAME": "machine",
        "OTHCTL_GIT_APP_PARENT_DIR": "somewhere/tests",
        "OTHCTL_GIT_SSH_SERVER_URL": "git@github.com",
        "OTHCTL_GIT_HTTPS_SERVER_URL": "https://github.com",
    }

    make_config({**base, "OTHCTL_GIT_DATA_TRANSFER_PROTOCOL": "ssh"})
    assert (
        GitRepository("pytest").url
        == "git@github.com:somewhere/tests/machine/pytest.git"
    )

    make_config({**base, "OTHCTL_GIT_DATA_TRANSFER_PROTOCOL": "https"})
    assert (
        GitRepository("pytest").url
        == "https://github.com/somewhere/tests/machine/pytest.git"
    )

    make_config({**base, "OTHCTL_GIT_DATA_TRANSFER_PROTOCOL": "proto"})
    with pytest.raises(InvalidGitTransferProtocolError):
        GitRepository("pytest")


def test_url_needs_the_application_parent_directory():
    with pytest.raises(ValueError, match="OTHCTL_GIT_APP_PARENT_DIR"):
        GitRepository("pytest")


def test_branch_comes_from_config_unless_given(make_config, origin):
    assert GitRepository("app", url=str(origin)).branch is None

    make_config({"OTHCTL_GIT_REPS_BRANCH": "feature"})
    assert GitRepository("app", url=str(origin)).branch == "feature"
    assert GitRepository("app", url=str(origin), branch="main").branch == "main"


# ---------------------------------------------------------------------------
# GitRepository: cloning
# ---------------------------------------------------------------------------


def current_branch(path: Path) -> str:
    return sp.check_output(
        ["git", "-C", str(path), "rev-parse", "--abbrev-ref", "HEAD"],
        universal_newlines=True,
    ).strip()


def test_clone_checks_out_the_default_branch(origin, tmp_path):
    GitRepository("app", url=str(origin)).clone(tmp_path)

    assert current_branch(tmp_path / "app") == "main"
    assert not (tmp_path / "app" / "FEATURE").exists()


def test_clone_checks_out_the_requested_branch(origin, tmp_path):
    GitRepository("app", url=str(origin), branch="feature").clone(tmp_path)

    assert current_branch(tmp_path / "app") == "feature"
    assert (tmp_path / "app" / "FEATURE").exists()


def test_cloning_again_skips_the_clone(origin, tmp_path, caplog):
    repo = GitRepository("app", url=str(origin))
    repo.clone(tmp_path)
    (tmp_path / "app" / "local_file").touch()

    repo.clone(tmp_path)

    assert "already cloned" in caplog.text
    assert (tmp_path / "app" / "local_file").exists()


def test_clone_refuses_an_existing_clone_of_another_origin(origin, tmp_path):
    GitRepository("app", url=str(origin)).clone(tmp_path)

    other = GitRepository("app", url="https://example.invalid/app.git")
    with pytest.raises(IncorrectGitRepositoryOriginError):
        other.clone(tmp_path)


# ---------------------------------------------------------------------------
# create_repository
# ---------------------------------------------------------------------------


def test_create_repository_makes_the_requested_type():
    repo = create_repository("git", "pytest", url="url", branch="branch")
    assert isinstance(repo, GitRepository)
    assert repo.application == "pytest"
    assert repo.url == "url"
    assert repo.branch == "branch"


def test_create_repository_rejects_an_unsupported_type():
    with pytest.raises(TypeError, match="not supported"):
        create_repository("error", "pytest")
