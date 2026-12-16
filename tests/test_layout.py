from pathlib import Path

from oth.libraries.layout_of_apps_directory import AppTestLayout

RUN_ID = "0197c0a2-7d3e-7000-8000-0123456789ab"


def make_layout(tmp_path: Path, make_config, archive_root=None) -> AppTestLayout:
    settings = {
        "OTHCTL_PATH_TO_TESTS": str(tmp_path / "tests"),
        "OTHCTL_PATH_TO_SSPACE": str(tmp_path / "sspace"),
    }
    if archive_root:
        settings["OTHCTL_PATH_TO_RUN_ARCHIVE"] = str(archive_root)
    make_config(settings)
    scripts = tmp_path / "tests" / "app" / "test" / "Scripts"
    scripts.mkdir(parents=True)
    (tmp_path / "tests" / "app" / "Source").mkdir()
    (scripts / "rgt_test_input.ini").touch()
    return AppTestLayout("app", "test", RUN_ID)


# ---------------------------------------------------------------------------
# Run archive
# ---------------------------------------------------------------------------


def test_run_archive_is_under_the_tests_by_default(tmp_path, make_config) -> None:
    layout = make_layout(tmp_path, make_config)
    assert layout.check_paths()
    expected = tmp_path / "tests" / "app" / "test" / "Run_Archive" / RUN_ID
    assert layout.get_path_to_runarchive() == str(expected)


def test_run_archive_can_be_elsewhere(tmp_path, make_config) -> None:
    layout = make_layout(tmp_path, make_config, tmp_path / "archives")
    expected = tmp_path / "archives" / "app" / "test" / "Run_Archive" / RUN_ID
    assert layout.get_path_to_runarchive() == str(expected)
    # what defines the test stays with the tests
    assert layout.get_path_to_scripts() == str(
        tmp_path / "tests" / "app" / "test" / "Scripts"
    )
    assert layout.create_test_runarchive() == str(expected)
    assert (expected.parent / "latest").resolve() == expected.resolve()
    assert not (tmp_path / "tests" / "app" / "test" / "Run_Archive").exists()


def test_logfile_is_in_the_run_archive(tmp_path, make_config) -> None:
    layout = make_layout(tmp_path, make_config, tmp_path / "archives")
    assert layout.path_to_logfile == str(
        tmp_path
        / "archives"
        / "app"
        / "test"
        / "Run_Archive"
        / RUN_ID
        / "LogFiles"
        / "application_logfile.txt"
    )


# ---------------------------------------------------------------------------
# Workspace
# ---------------------------------------------------------------------------


def test_workspace_holds_build_and_work_directories(tmp_path, make_config) -> None:
    layout = make_layout(tmp_path, make_config, tmp_path / "archives")
    layout.create_test_runarchive()
    workspace = Path(layout.create_test_workspace())
    assert workspace == tmp_path / "sspace" / "app" / "test" / RUN_ID
    assert layout.get_path_to_workspace_build() == str(workspace / "build_directory")
    assert layout.get_path_to_workspace_run() == str(workspace / "work_directory")
    assert (workspace / "work_directory").is_dir()
    # the run archive and the workspace link to each other
    archive = Path(layout.get_path_to_runarchive())
    assert (workspace / "Run_Archive").resolve() == archive.resolve()
    assert (archive / "work_directory").resolve() == (workspace / "work_directory")
