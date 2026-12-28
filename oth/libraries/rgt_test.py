"""
This module implements the application-test input file, rgt_test_input.{ini,yaml}.
"""

import configparser
import os
from pathlib import Path
from typing import Any, Dict, Optional, Union

try:
    import yaml

    YAML_AVAILABLE = True
except ModuleNotFoundError:
    YAML_AVAILABLE = False

from oth.libraries import rgt_utilities
from oth.libraries.output_hub import oh
from oth.libraries.rgt_utilities import oth_variable_name_modification

OBTAIN_FROM_ENVIRONMENT = "<obtain_from_environment>"
"""Value of an entry that is to be taken from the shell environment."""

# The built-in keys of the Replacements section.
BUILTIN_KEYS: Dict[str, Dict[str, Any]] = {
    "batch_filename": {"required": True, "type": str},
    "batch_queue": {"required": False, "type": str},
    "build_cmd": {"required": True, "type": str},
    "check_cmd": {"required": True, "type": str},
    "job_name": {"required": True, "type": str},
    "nodes": {"required": True, "type": int, "valid": lambda x: int(x) >= 1},
    "project_id": {"required": False, "type": str},
    "report_cmd": {"required": False, "type": str},
    "use_batch_template": {
        "required": False,
        "type": int,
        "valid": lambda x: int(x) in (0, 1),
    },
    "run_local": {"required": False, "type": int, "valid": lambda x: int(x) in (0, 1)},
}


class TestDefinitionFile:
    """The settings of a test, read from its input file.

    Attributes:
        input_file: Path of the input file (.ini or .yaml).
        builtin_params: Entries of the Replacements section that the harness knows.
        user_params: The other entries of the Replacements section.
        environment: Entries of the EnvVars section (ini only).
        harness_params: Values the harness adds, such as the directories of the run.
    """

    def __init__(self, input_file: Union[str, Path]):
        self.input_file = Path(input_file)
        self.builtin_params: Dict[str, Any] = {}
        self.user_params: Dict[str, Any] = {}
        self.environment: Dict[str, str] = {}
        self.harness_params: Dict[str, str] = {}

    # Frequently used parameters

    @property
    def batch_file(self) -> str:
        return self.builtin_params["batch_filename"]

    @property
    def batch_queue(self) -> Optional[str]:
        return self.builtin_params.get("batch_queue")

    @property
    def build_command(self) -> str:
        return self.builtin_params["build_cmd"]

    @property
    def check_command(self) -> str:
        return self.builtin_params["check_cmd"]

    @property
    def report_command(self) -> Optional[str]:
        return self.builtin_params.get("report_cmd")

    @property
    def project_id(self) -> Optional[str]:
        return self.builtin_params.get("project_id")

    @property
    def use_batch_template(self) -> Optional[Any]:
        return self.builtin_params.get("use_batch_template")

    @property
    def run_local(self) -> Optional[Any]:
        return self.builtin_params.get("run_local")

    @property
    def replacements(self) -> Dict[str, Any]:
        """All parameters, by the names the batch template uses.

        An ini template writes a parameter as __name__; a yaml one as name.
        """
        is_yaml = self.input_file.suffix == ".yaml"
        replacements = {}
        for params in (self.builtin_params, self.user_params, self.harness_params):
            for key, value in params.items():
                replacements[key if is_yaml else f"__{key}__"] = value
        return replacements

    # Reading

    def read_input_file(self) -> None:
        """Reads and validates the input file."""
        if not self.input_file.is_file():
            raise FileNotFoundError(f"Test input file not found: {self.input_file}")
        if self.input_file.suffix == ".ini":
            self._read_ini()
        elif self.input_file.suffix == ".yaml":
            if not YAML_AVAILABLE:
                raise ImportError(
                    "'import yaml' failed, YAML test input file cannot be loaded. "
                    "Please install pyyaml in the current Python environment."
                )
            self._read_yaml()
        else:
            raise ValueError(
                f"File type of input file {self.input_file} not supported (expected yaml or ini)."
            )
        self._resolve_environment_references()
        self._validate()

    def log_parameters(self) -> None:
        for title, params in (
            ("Builtin", self.builtin_params),
            ("User", self.user_params),
        ):
            oh.log_info(f"OTHCTL Test Parameters - {title}")
            oh.log_info("=" * (len(title) + 26))
            for key, value in params.items():
                oh.log_info(f"{key}={value}")

    def _read_ini(self) -> None:
        config = configparser.ConfigParser()
        config.read(str(self.input_file))
        if "Replacements" not in config:
            raise ValueError("Missing [Replacements] section in test input")
        self._add_replacements(config["Replacements"].items())
        self._export_queue_and_project()
        if "EnvVars" in config:
            self.environment.update(config["EnvVars"])

    def _read_yaml(self) -> None:
        with self.input_file.open() as file:
            raw = yaml.safe_load(file)
        if "replacements" not in raw:
            raise ValueError("Missing Replacements section in YAML test input")
        variables = raw.get("variables")
        if "variables" in raw and not isinstance(variables, dict):
            raise ValueError(
                "Variables are provided in the YAML test input, but is not a dictionary"
            )

        replacements = raw["replacements"]
        if variables is not None:
            # Format only the strings
            replacements = {
                key: value.format(**variables) if isinstance(value, str) else value
                for key, value in replacements.items()
            }
        self._add_replacements(replacements.items())
        self._export_queue_and_project()
        # EnvVars is not supported in YAML format

    def _add_replacements(self, items) -> None:
        for key, value in items:
            if key in BUILTIN_KEYS:
                self.builtin_params[key] = value
            else:
                self.user_params[key] = value

    def _export_queue_and_project(self) -> None:
        """Puts batch_queue and project_id, when set, in the harness environment."""
        exported = {}
        if self.batch_queue:
            exported["batch_queue"] = self.batch_queue
        if self.project_id:
            exported["project_id"] = self.project_id
        rgt_utilities.set_harness_environment(exported, override=True)

    def _resolve_environment_references(self) -> None:
        """Replaces each <obtain_from_environment> with the shell's value."""
        for name, params in (
            ("builtin_params", self.builtin_params),
            ("user_params", self.user_params),
            ("environment", self.environment),
        ):
            for key, value in params.items():
                if value != OBTAIN_FROM_ENVIRONMENT:
                    continue
                shell_value = os.getenv(oth_variable_name_modification(key))
                if not shell_value:
                    raise ValueError(
                        f"Unable to find environment variable to fulfill {name}[{key}]={value}."
                    )
                params[key] = shell_value

    def _validate(self) -> None:
        """Checks the builtin parameters and converts each to its declared type.

        Raises ValueError listing every problem found.
        """
        errors = []
        for key, rules in BUILTIN_KEYS.items():
            if key not in self.builtin_params:
                if rules["required"]:
                    errors.append(f"Required parameter {key} is not set")
                continue

            value = self.builtin_params[key]
            if value is None:
                errors.append(f"Parameter {key} has no value")
                continue
            try:
                # The same rule for every file format: the declared type must
                # accept the value, as int accepts 4 and "4"
                converted = rules["type"](value)
            except (TypeError, ValueError):
                errors.append(
                    "Parameter {} must be of type {}: {!r}".format(
                        key, rules["type"].__name__, value
                    )
                )
                continue
            if not isinstance(value, rules["type"]):
                self.builtin_params[key] = converted
            # The check runs only on a value of the right type
            if "valid" in rules and not rules["valid"](value):
                errors.append(f"Parameter {key} has an invalid value: {value!r}")

        if errors:
            raise ValueError(
                "Test parameter validation failed:\n\t" + "\n\t".join(errors)
            )
