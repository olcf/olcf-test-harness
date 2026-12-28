"""The apptest module encapsulates the application-test directory structure layout."""

from pathlib import Path

from oth.libraries.layout_of_apps_directory import AppTestLayout
from oth.libraries.output_hub import oh


class AppTest(AppTestLayout):
    """A single app+test to run."""

    def __init__(
        self,
        name_of_application=None,
        name_of_subtest=None,
        tag=None,
        reuse_build_from=None,
    ):
        super().__init__(
            name_of_application,
            name_of_subtest,
            harness_id=tag,
            reuse_build_from=reuse_build_from,
        )

    def start(
        self,
        separate_build_stdio=False,
        reuse_first_build=False,
        reuse_build_from_id=None,
        max_resubmit=0,
    ):
        """Builds and submits this test. Returns 1 when that fails, else 0."""
        app = self.get_name_of_application()
        test = self.get_name_of_subtest()
        oh.log_info(f"In {app} {test} starting the test")

        if not self.check_paths():
            oh.log_error("Could not find all required paths.")
            oh.log_error(
                f"Could not find all required paths on the file system "
                f"for application {app}, test {test}."
            )
            return 1

        oh.log_info("Start of starting test.")

        # If the kill file exists then remove it.
        kill_file = Path(self.get_path_to_kill_file())
        if kill_file.exists() or kill_file.is_symlink():
            kill_file.unlink()

        reuse_build_from = None
        if reuse_build_from_id:
            # Check that the earlier run exists in the run archive.
            earlier_run = (
                Path(self.get_path_to_runarchive()).parent / reuse_build_from_id
            )
            if not earlier_run.exists():
                oh.log_critical(
                    f"Could not find test_id {reuse_build_from_id} in {earlier_run}."
                )
                return 1
            # Check that its build directory still exists.
            earlier_build = (earlier_run / self.test_build_dirname).resolve()
            if not earlier_build.exists():
                oh.log_critical(
                    f"Could not find build_directory from test_id "
                    f"{reuse_build_from_id} in {earlier_build}."
                )
                return 1
            reuse_build_from = str(earlier_build)
            oh.log_info(
                f"Re-using build from test_id {reuse_build_from_id}, "
                f"found in {earlier_build}."
            )

        # Imported here because the test driver itself creates subtests.
        from oth.libraries.test_driver import run_test

        # This will automatically build & submit.
        exit_status = run_test(
            app,
            test,
            separate_build_stdio=separate_build_stdio,
            max_resubmit=max_resubmit,
            reuse_build_from=reuse_build_from,
            reuse_first_build=reuse_first_build,
        )
        if exit_status > 0:
            oh.log_critical(
                f"Starting the test has failed with exit value {exit_status}."
            )
            return 1

        oh.log_info("The test has been started sucessfully.")
        oh.log_info("End of starting test")
        return 0
