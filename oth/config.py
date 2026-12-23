import configparser
import os
import re
from pathlib import Path
from typing import Dict, FrozenSet, Iterable, List, Mapping, Optional

ENV_PREFIX = "OTHCTL_"


class ConfigError(ValueError):
    """The configuration lacks settings that the entry point needs."""


# What each entry point needs beyond a usable database, as config attribute names.
# Every context needs the database, which is always validated.
DB_ONLY: FrozenSet[str] = frozenset()  # status, info, update, and the job commands
TESTS: FrozenSet[str] = frozenset({"path_to_tests"})  # checkout, create
RUN: FrozenSet[str] = frozenset({"path_to_tests", "scheduler_type"})  # run


class OthctlRuntimeConfig:
    """
    Gathers all runtime settings into a single object.

    Construction is pure: values come only from the ``environ`` mapping
    given (plus the machine config file and explicit ``overrides``), and
    nothing is read from or written to ``os.environ`` and no directories
    are created. Precedence, highest first: ``overrides``, ``environ``,
    config file, defaults.

    Production code builds the process-wide instance with ``init_config``
    (early in ``main``); tests build their own instance from a dict and
    install it with ``set_config``.
    """

    def __init__(
        self,
        environ: Optional[Mapping[str, str]] = None,
        config_file: Optional[str] = None,
        overrides: Optional[Mapping[str, Optional[str]]] = None,
    ):
        environ = dict(environ) if environ is not None else {}
        self.harness_dir = Path(__file__).resolve().parent.parent

        self.machine_name = get_from_environ(
            "OTHCTL_MACHINE",
            default="master",
            regex=r"^[a-zA-Z0-9_]+$",
            environ=environ,
        )
        self.use_config = get_from_environ(
            "OTHCTL_USE_CONFIG_FILE", regex=r"^[0-1]$", default="1", environ=environ
        )
        self.config = self._resolve_config_path(
            config_file or get_from_environ("OTHCTL_CONFIG_FILE", environ=environ)
        )

        # Values that came from the config file or overrides, i.e. not
        # already in the process environment.
        self._file_values: Dict[str, str] = {}
        if self.use_config == "1" and self.config is not None:
            self._file_values = self._read_config_file(self.config)

        merged: Dict[str, str] = dict(self._file_values)
        merged.update(environ)
        self._overrides: Dict[str, str] = {
            k: v for k, v in (overrides or {}).items() if v is not None
        }
        merged.update(self._overrides)
        self._values: Dict[str, str] = merged
        # Every setting that was read, with the default when none was given
        self._resolved: Dict[str, str] = {}

        self._load(merged)

    def _resolve_config_path(self, configfile: Optional[str]) -> Optional[str]:
        config = configfile if configfile else f"{self.machine_name}.ini"
        if Path(config).name == config:
            # Only base file name given, search CWD, then harness_dir/configs
            working_dir_config = Path(os.getcwd(), config)
            harness_dir_config = Path(self.harness_dir, "configs", config)
            if working_dir_config.is_file():
                return str(working_dir_config.resolve())
            if harness_dir_config.is_file():
                return str(harness_dir_config)
        return config

    @staticmethod
    def _read_config_file(path: str) -> Dict[str, str]:
        if not Path(path).is_file():
            raise NameError(
                f"config file not found: {path} "
                "(a bare file name is searched for in the current directory, "
                "then in the harness 'configs' directory)"
            )
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read(path)
        out: Dict[str, str] = {}
        for section in cfg.sections():
            for key, value in cfg[section].items():
                out[ENV_PREFIX + key.upper()] = value
        return out

    def _load(self, env: Mapping[str, str]) -> None:
        def get(name: str, **kw) -> Optional[str]:
            value = get_from_environ(name, environ=env, **kw)
            if value is not None:
                self._resolved[name] = value
            return value

        self.machine_type = get("OTHCTL_MACHINE_TYPE", default="linux_x86_64")
        self.scheduler_type = get("OTHCTL_SCHEDULER_TYPE")

        # Logging and output settings (used by oth.libraries.output_hub.oh)
        _levels = r"^(?i:DEBUG|INFO|WARNING|ERROR|CRITICAL)$"
        self.log_level = get("OTHCTL_LOG_LEVEL", default="WARNING", regex=_levels)
        # console/file levels fall back to log_level when unset
        self.console_log_level = get("OTHCTL_CONSOLE_LOG_LEVEL", regex=_levels)
        self.file_log_level = get("OTHCTL_FILE_LOG_LEVEL", regex=_levels)
        self.log_file = get("OTHCTL_LOG_FILE")
        self.output_level = get(
            "OTHCTL_OUTPUT_LEVEL", default="", regex=r"^(?i:|V|VV|VVV)$"
        )

        # Status command settings
        self.status_format = get("OTHCTL_STATUS_FORMAT")

        # Repository settings
        self.type_of_repository = get("OTHCTL_TYPE_OF_REPOSITORY", default="git")
        self.git_data_transfer_protocol = get(
            "OTHCTL_GIT_DATA_TRANSFER_PROTOCOL", default="ssh"
        )
        self.git_machine_name = get("OTHCTL_GIT_MACHINE_NAME", default="master")
        self.git_app_parent_dir = get("OTHCTL_GIT_APP_PARENT_DIR", default="")
        self.git_reps_branch = get("OTHCTL_GIT_REPS_BRANCH")
        self.git_ssh_server_url = get("OTHCTL_GIT_SSH_SERVER_URL")
        self.git_https_server_url = get("OTHCTL_GIT_HTTPS_SERVER_URL")

        # Build settings
        self.build_timeout = get(
            "OTHCTL_BUILD_TIMEOUT", default="12h", regex=r"^\d+(s|m|h)$"
        )

        # Queueing defaults
        self.batch_queue = get("OTHCTL_BATCH_QUEUE")
        self.project_id = get("OTHCTL_PROJECT_ID")
        self.acct_id = get("OTHCTL_ACCT_ID")
        self.path_to_sspace = get("OTHCTL_PATH_TO_SSPACE")
        self.path_to_tests = get("OTHCTL_PATH_TO_TESTS")
        # The run archives default to living with the tests
        self.path_to_run_archive = get(
            "OTHCTL_PATH_TO_RUN_ARCHIVE", default=self.path_to_tests
        )
        self.system_log_tag = get("OTHCTL_SYSTEM_LOG_TAG")
        self.lsf_submit_as_stdin = get(
            "OTHCTL_LSF_SUBMIT_AS_STDIN", default="0", regex=r"^[0-1]$"
        )

        # Overrides for batch queueing defaults
        self.submit_args = get("OTHCTL_SUBMIT_ARGS")
        self.submit_queue = get("OTHCTL_SUBMIT_QUEUE")
        self.submit_acct = get("OTHCTL_SUBMIT_ACCT")

        self.reuse_build_from = get("OTHCTL_REUSE_BUILD_FROM")
        self.node_metadata_file = get("OTHCTL_NODE_LOCATION_FILE", default="NONE")

        # Database settings
        self.db_tf_enable = get("OTHCTL_DB_TF_ENABLE", default="1", regex=r"^[0-1]$")
        # The paths default to the tests directory. Without it they stay unset, and
        # validate_database() reports that if the backend is enabled.
        self.db_tf_path = get(
            "OTHCTL_DB_TF_PATH", default=self._in_tests_directory("tf.db")
        )
        self.db_tf_sqlite_archive_enable = get(
            "OTHCTL_DB_TF_SQLITE_ARCHIVE_ENABLE", default="1", regex=r"^[0-1]$"
        )
        self.db_tf_sqlite_archive_when = get(
            "OTHCTL_DB_TF_SQLITE_ARCHIVE_WHEN",
            default="read",
            regex=r"^(manual|complete|read)$",
        )

        self.db_sqlite_enable = get(
            "OTHCTL_DB_SQLITE_ENABLE", default="0", regex=r"^[0-1]$"
        )
        self.db_sqlite_path = get(
            "OTHCTL_DB_SQLITE_PATH", default=self._in_tests_directory("sqlite.db")
        )

        # At least one local backend is required
        if self.db_tf_enable != "1" and self.db_sqlite_enable != "1":
            raise ValueError(
                "at least one local database must be enabled: set "
                "OTHCTL_DB_TF_ENABLE=1 or OTHCTL_DB_SQLITE_ENABLE=1"
            )

        # Kafka variables
        self.kafka_uri = get("OTHCTL_KAFKA_URI")
        self.kafka_username = get("OTHCTL_KAFKA_USERNAME")
        self.kafka_password = get("OTHCTL_KAFKA_PASSWORD")
        self.kafka_events_topic = get("OTHCTL_KAFKA_EVENTS_TOPIC")
        self.kafka_metrics_topic = get("OTHCTL_KAFKA_METRICS_TOPIC")
        self.kafka_node_health_topic = get("OTHCTL_KAFKA_NODE_HEALTH_TOPIC")
        self.kafka_db_uri = get("OTHCTL_KAFKA_DB_URI")
        self.kafka_db_type = get("OTHCTL_KAFKA_DB_TYPE")
        self.kafka_ssl_ca_location = get("OTHCTL_KAFKA_SSL_CA_LOCATION")
        self.kafka_ssl_certificate_location = get(
            "OTHCTL_KAFKA_SSL_CERTIFICATE_LOCATION"
        )
        self.kafka_dry_run = get("OTHCTL_KAFKA_DRY_RUN", default="0", regex=r"^[0-1]$")
        self.kafka_disable = get("OTHCTL_KAFKA_DISABLE", default="0", regex=r"^[0-1]$")

        # InfluxDB variables
        self.influxdb_uri = get("OTHCTL_INFLUXDB_URI")
        self.influxdb_token = get("OTHCTL_INFLUXDB_TOKEN")
        self.influxdb_bucket = get("OTHCTL_INFLUXDB_BUCKET")
        self.influxdb_org = get("OTHCTL_INFLUXDB_ORG")
        self.influxdb_precision = get("OTHCTL_INFLUXDB_PRECISION", default="ns")
        self.influxdb_dry_run = get(
            "OTHCTL_INFLUXDB_DRY_RUN", default="0", regex=r"^[0-1]$"
        )
        self.influxdb_disable = get(
            "OTHCTL_INFLUXDB_DISABLE", default="0", regex=r"^[0-1]$"
        )

    @property
    def settings(self) -> Dict[str, str]:
        """Every setting given by the environment, the config file or an override,
        and every setting that has a default, with the value in effect."""
        return {**self._values, **self._resolved}

    def _in_tests_directory(self, name: str) -> Optional[str]:
        return str(Path(self.path_to_tests, name)) if self.path_to_tests else None

    def require(self, names: Iterable[str]) -> None:
        """Raise one ConfigError naming every setting in ``names`` that is unset."""
        missing: List[str] = sorted(
            name for name in names if not getattr(self, name, None)
        )
        if missing:
            raise ConfigError(
                "missing settings: "
                + ", ".join(ENV_PREFIX + name.upper() for name in missing)
            )

    def validate_database(self) -> None:
        """Every enabled local backend needs a path, set or defaulted."""
        self.require(
            f"db_{backend}_path"
            for backend in ("sqlite", "tf")
            if getattr(self, f"db_{backend}_enable") == "1"
        )

    def set_config_override(self, name: str, value: Optional[str]) -> None:
        """Runtime update of a setting."""
        if value is None:
            self._overrides.pop(name, None)
            self._values.pop(name, None)
        else:
            self._overrides[name] = value
            self._values[name] = value
        setattr(self, name, value)


def get_from_environ(
    envvar_name: str,
    default: Optional[str] = None,
    regex: str = r"^.*$",
    required: bool = False,
    environ: Optional[Mapping[str, str]] = None,
) -> Optional[str]:
    """Look up ``envvar_name`` in ``environ`` (default: ``os.environ``)."""
    raw: Optional[str] = (environ if environ is not None else os.environ).get(
        envvar_name
    )

    if raw is None:
        if required:
            raise ValueError(f"Missing environment variable: {envvar_name}")
        return default

    if not re.fullmatch(regex, raw):
        raise ValueError(
            f"Environment variable {envvar_name!r} failed regular expression check {regex!r}"
        )

    return raw


# ---------------------------------------------------------------------------
# Process-wide configuration. Nothing is loaded at import time.
# ---------------------------------------------------------------------------

_config: Optional[OthctlRuntimeConfig] = None


def init_config(
    config_file: Optional[str] = None,
    overrides: Optional[Mapping[str, Optional[str]]] = None,
    environ: Optional[Mapping[str, str]] = None,
    required: FrozenSet[str] = DB_ONLY,
) -> OthctlRuntimeConfig:
    """Load the configuration from the process environment and config file,
    install it as the process-wide config.
    Call once, early in an entry point, after argument parsing.

    ``required`` names the settings the entry point needs, for example ``RUN``.
    The database is always validated. A ConfigError lists everything missing."""
    global _config
    _config = OthctlRuntimeConfig(
        environ=os.environ if environ is None else environ,
        config_file=config_file,
        overrides=overrides,
    )
    _config.validate_database()
    _config.require(required)
    return _config


def set_config(config: Optional[OthctlRuntimeConfig]) -> None:
    """Install a prebuilt config (used by tests); ``None`` clears it."""
    global _config
    _config = config


def get_config() -> OthctlRuntimeConfig:
    """Return the process-wide config. Raises if it was never initialized."""
    if _config is None:
        raise RuntimeError(
            "Configuration has not been loaded; call oth.config.init_config() first"
        )
    return _config
