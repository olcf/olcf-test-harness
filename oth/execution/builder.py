"""Builds the executable of a test."""

import shutil
import subprocess
import sys
from pathlib import Path

from oth.execution.environment import job_environment
from oth.execution.run_context import RunContext
from oth.libraries.output_hub import oh


class Builder:
    """Copies the source of a test to its build directory and runs the build command."""

    def __init__(self, context: RunContext, separate_build_stdio: bool = False):
        self.context = context
        self.separate_build_stdio = separate_build_stdio

    def build(self) -> int:
        """Returns the exit status of the build, 0 on success."""
        apptest = self.context.apptest
        build_dir = Path(apptest.get_path_to_workspace_build())

        oh.log_info("Start of building executable.")
        oh.print(
            f"Path to Source: {apptest.get_path_to_source()}\n"
            f"Path to Build: {build_dir}\n"
            f"Path to run archive: {apptest.get_path_to_runarchive()}"
        )

        if apptest.reuse_build_from:
            oh.log_info(
                f"Skipping build, re-using the build from {apptest.reuse_build_from}"
            )
            return 0

        status = self._copy_source(build_dir)
        if status != 0:
            return status
        oh.log_info("Copied source to build directory.")

        status = self._run_build_command(build_dir)
        message = f"The build exit status is {status}."
        if status == 0:
            oh.log_info(message)
        else:
            oh.log_critical(message)
        oh.log_info("End of building executable.")
        return status

    def _copy_source(self, build_dir: Path) -> int:
        apptest = self.context.apptest
        source = Path(apptest.get_path_to_source())
        test_source = Path(apptest.get_path_to_test_source())

        shutil.copytree(str(source), str(build_dir), symlinks=True)
        # If a Source directory exists inside test, overlay that over source directory
        if not test_source.exists():
            return 0
        if sys.version_info >= (3, 8):
            shutil.copytree(
                str(test_source),
                str(build_dir),
                symlinks=False,
                dirs_exist_ok=True,
            )
            return 0
        # Python 3.6 and 3.7 cannot copy into an existing directory
        proc = subprocess.run(
            ["cp", "-rTL", str(test_source.resolve()), str(build_dir)]
        )
        if proc.returncode != 0:
            oh.log_critical(
                f"Encountered an error copying a test's Source directory from "
                f"{test_source} to {build_dir}"
            )
        return proc.returncode

    def _run_build_command(self, build_dir: Path) -> int:
        config = self.context.test_config
        command = config.build_command
        oh.log_info(f"The build command: {command}")
        env = job_environment(config)

        if self.separate_build_stdio:
            out_path = build_dir / "output_build.stdout.txt"
            err_path = build_dir / "output_build.stderr.txt"
            with out_path.open("w") as out, err_path.open("w") as err:
                return subprocess.call(
                    command,
                    shell=True,
                    stdout=out,
                    stderr=err,
                    cwd=str(build_dir),
                    env=env,
                )
        with (build_dir / "output_build.txt").open("w") as out:
            return subprocess.call(
                command,
                shell=True,
                stdout=out,
                stderr=subprocess.STDOUT,
                cwd=str(build_dir),
                env=env,
            )
