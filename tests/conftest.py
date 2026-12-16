from pathlib import Path
from typing import Callable, Dict, Iterator, Optional

import pytest

import oth.db
from oth.config import OthctlRuntimeConfig, set_config
from oth.libraries.output_hub import oh

BASE_SETTINGS: Dict[str, str] = {
    "OTHCTL_MACHINE": "minimal_machine",
    "OTHCTL_SCHEDULER_TYPE": "slurm",
    # keeps tests from reading a machine config file such as master.ini
    "OTHCTL_USE_CONFIG_FILE": "0",
}


@pytest.fixture
def make_config(tmp_path: Path) -> Iterator[Callable[..., OthctlRuntimeConfig]]:
    """Build a config from an explicit dict (never from os.environ) and
    install it as the process-wide config for the duration of the test."""

    def _make(settings: Optional[Dict[str, str]] = None) -> OthctlRuntimeConfig:
        defaults = {
            **BASE_SETTINGS,
            # everything a test writes goes under its own temporary directory
            "OTHCTL_PATH_TO_TESTS": str(tmp_path / "oth-tests"),
            # the text file database is the default local database
            "OTHCTL_DB_TF_PATH": str(tmp_path / "tf"),
        }
        cfg = OthctlRuntimeConfig(environ={**defaults, **(settings or {})})
        set_config(cfg)
        return cfg

    yield _make
    set_config(None)


@pytest.fixture(autouse=True)
def default_config(make_config) -> None:
    """Every test starts with a minimal, environment-independent config."""
    make_config()


@pytest.fixture(autouse=True)
def restore_output_hub() -> Iterator[None]:
    """Every test gets the global output hub back as it found it.

    Restoring calls ``oh.configure``, which makes a console handler on the current
    ``sys.stderr``. Inside a ``capsys`` test that is a capture that pytest closes
    afterwards. Autouse fixtures are torn down last, when ``sys.stderr`` is
    pytest's open stream again, so keep this fixture autouse."""
    saved = {
        "log_file": oh.log_file,
        "console_log_level": oh.console_log_level,
        "file_log_level": oh.file_log_level,
        "output_level": oh.output_level,
    }
    yield
    oh.configure(**saved)


@pytest.fixture(autouse=True)
def reset_db_hub(monkeypatch) -> None:
    """Every test builds the shared database hub from its own config."""
    monkeypatch.setattr(oth.db, "_hub", None)
