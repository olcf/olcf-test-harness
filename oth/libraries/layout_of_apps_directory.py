#!/usr/bin/env python3

"""Encapsulates the app/test directory layout.

The layout of a checked out test is::

    <apps_root>/<app>/Source
    <apps_root>/<app>/<test>/Source
    <apps_root>/<app>/<test>/Scripts/{rgt_test_input.ini,rgt_test_input.yaml,.kill_test}

The run archive of a run, with its logs, lives under the run archive root, which is
the apps root unless OTHCTL_PATH_TO_RUN_ARCHIVE says otherwise::

    <run_archive_root>/<app>/<test>/Run_Archive/<id>/LogFiles/application_logfile.txt

The build and work directories of a run live in the workspace (OTHCTL_PATH_TO_SSPACE)::

    <workspace>/<app>/<test>/<id>/{build_directory,work_directory}
"""

from pathlib import Path
from typing import Optional

from oth.config import get_config
from oth.libraries.oth_utilities import try_symlink, unique_harness_id
from oth.output_hub import oh


class AppTestLayout:
    """The directory structure of one checked out application test."""

    # File names
    test_input_ini_filename = "rgt_test_input.ini"
    test_input_yaml_filename = "rgt_test_input.yaml"
    test_kill_filename = ".kill_test"
    app_logger_filename = "application_logfile.txt"

    # Directory names
    app_source_dirname = "Source"
    test_source_dirname = "Source"
    test_scripts_dirname = "Scripts"
    test_run_archive_dirname = "Run_Archive"
    test_logfile_dirname = "LogFiles"
    test_build_dirname = "build_directory"
    test_run_dirname = "work_directory"

    def __init__(
        self,
        name_of_application,
        name_of_subtest,
        harness_id=None,
        reuse_build_from: Optional[str] = None,
    ):
        """The roots come from the config: OTHCTL_PATH_TO_TESTS and OTHCTL_PATH_TO_RUN_ARCHIVE.

        ``reuse_build_from`` is the build directory of an earlier run that this
        run uses instead of building again.
        """
        self.reuse_build_from = reuse_build_from
        self._appname = name_of_application
        self._testname = name_of_subtest
        self._testid = harness_id or unique_harness_id()
        self._workspace: Optional[Path] = None

        app = Path(str(get_config().path_to_tests), name_of_application)
        test = app / name_of_subtest
        scripts = test / self.test_scripts_dirname
        self._paths = {
            "app": app,
            "app_source": app / self.app_source_dirname,
            "test": test,
            "test_source": test / self.test_source_dirname,
            "scripts": scripts,
            "test_input_ini": scripts / self.test_input_ini_filename,
            "test_input_yaml": scripts / self.test_input_yaml_filename,
            "kill_file": scripts / self.test_kill_filename,
            "runarchive": Path(
                str(get_config().path_to_run_archive),
                name_of_application,
                name_of_subtest,
                self.test_run_archive_dirname,
                self._testid,
            ),
        }

    def check_paths(self):
        """Returns False (and logs why) if a required directory or input file is missing."""
        where = f"App={self._appname}, Test={self._testname}"
        required = [
            ("app", "the Application root directory"),
            ("app_source", "the Source directory"),
            ("test", "the test directory"),
            ("scripts", "the Scripts directory"),
        ]
        for key, description in required:
            if not self._paths[key].exists():
                oh.log_error(f"Could not find {description} for {where}.")
                return False
        if not (
            self._paths["test_input_ini"].exists()
            or self._paths["test_input_yaml"].exists()
        ):
            oh.log_error(f"Could not find the test input file for {where}.")
            return False
        return True

    # The getters return strings: callers build commands and template values from them.

    def get_name_of_application(self):
        return self._appname

    def get_name_of_subtest(self):
        return self._testname

    def get_harness_id(self):
        return self._testid

    @property
    def path_of_test_input_file_ini(self) -> str:
        return str(self._paths["test_input_ini"])

    @property
    def path_of_test_input_file_yaml(self) -> str:
        return str(self._paths["test_input_yaml"])

    def get_path_to_application(self) -> str:
        return str(self._paths["app"])

    def get_path_to_source(self) -> str:
        """The application source directory."""
        return str(self._paths["app_source"])

    def get_path_to_test_source(self) -> str:
        return str(self._paths["test_source"])

    def get_path_to_test(self) -> str:
        return str(self._paths["test"])

    def get_path_to_scripts(self) -> str:
        return str(self._paths["scripts"])

    def get_path_to_runarchive(self) -> str:
        return str(self._paths["runarchive"])

    @property
    def path_to_logfile(self) -> str:
        """The logfile of this run, in its run archive."""
        return str(
            self._paths["runarchive"]
            / self.test_logfile_dirname
            / self.app_logger_filename
        )

    def get_path_to_kill_file(self) -> str:
        return str(self._paths["kill_file"])

    def get_path_to_workspace(self) -> Optional[str]:
        return None if self._workspace is None else str(self._workspace)

    def get_path_to_workspace_build(self) -> Optional[str]:
        if self._workspace is None:
            return None
        # Redirect to the build of another test when reusing a build
        if self.reuse_build_from:
            return str(self.reuse_build_from)
        return str(self._workspace / self.test_build_dirname)

    def get_path_to_workspace_run(self) -> Optional[str]:
        if self._workspace is None:
            return None
        return str(self._workspace / self.test_run_dirname)

    def create_test_runarchive(self) -> str:
        """Creates the run archive directory for this run and points 'latest' at it."""
        rpath = self._paths["runarchive"]
        rpath.mkdir(parents=True, exist_ok=True)

        latest = self._paths["runarchive"].parent / "latest"
        try:
            # The link may be broken, unlink still works
            if latest.is_symlink():
                latest.unlink()
        except FileNotFoundError:
            oh.log_warning("Could not remove 'latest' link in the run archive.")
        try_symlink(rpath, latest)
        return str(rpath)

    def create_workspace_links(self) -> None:
        """Links the workspace and the run archive directory to each other."""
        ra_dir = self._paths["runarchive"]
        ws_dir = self._workspace
        if ws_dir is None:
            raise ValueError("The workspace has not been created.")
        build_dir = self.get_path_to_workspace_build()
        run_dir = self.get_path_to_workspace_run()

        try_symlink(ra_dir, ws_dir / self.test_run_archive_dirname)

        # When reusing a build, link the workspace to it. If the workspace already has a
        # build directory it is the current test's own, so leave it alone.
        reuse = self.reuse_build_from
        ws_build = ws_dir / self.test_build_dirname
        if reuse and not ws_build.exists():
            try_symlink(reuse, ws_build)
        try_symlink(build_dir, ra_dir / self.test_build_dirname)
        try_symlink(run_dir, ra_dir / self.test_run_dirname)

    def create_test_workspace(self) -> str:
        """Creates the workspace for this run in OTHCTL_PATH_TO_SSPACE.

        The build directory is made later by copying the source."""
        sspace = get_config().path_to_sspace
        if sspace is None:
            raise ValueError("OTHCTL_PATH_TO_SSPACE must be set in the environment!")
        wspace_dir = Path(sspace, self._appname, self._testname, self._testid)
        wspace_dir.mkdir(parents=True, exist_ok=True)
        (wspace_dir / self.test_run_dirname).mkdir(exist_ok=True)

        self._workspace = wspace_dir
        self.create_workspace_links()
        return str(wspace_dir)
