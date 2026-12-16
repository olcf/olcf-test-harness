import inspect
import io
import logging
import re
import threading

import pytest

from oth.libraries.output_hub import oh
from oth.libraries.output_hub.logging import Formatter
from oth.libraries.output_hub.terminal import is_terminal

# ----------------------------------------------------------------------------
# Printing
# ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "output_level, printed",
    [
        ("", "always\n"),
        ("V", "always\nv\n"),
        ("VV", "always\nv\nvv\n"),
        ("VVV", "always\nv\nvv\nvvv\n"),
        ("vv", "always\nv\nvv\n"),  # case does not matter
    ],
)
def test_print_levels(capsys, output_level, printed):
    oh.configure(output_level=output_level)
    oh.print("always")  # plain print does not depend on the level
    oh.print_v("v")
    oh.print_vv("vv")
    oh.print_vvv("vvv")
    assert capsys.readouterr().out == printed


# ----------------------------------------------------------------------------
# Terminal detection
# ----------------------------------------------------------------------------


class Terminal(io.StringIO):
    def isatty(self):
        return True


def test_is_terminal():
    assert is_terminal(Terminal())
    assert not is_terminal(io.StringIO())
    assert not is_terminal(object())  # no isatty

    closed = io.StringIO()
    closed.close()
    assert not is_terminal(closed)


# ----------------------------------------------------------------------------
# Configuration
# ----------------------------------------------------------------------------


def test_configure_changes_only_what_is_given(make_config, tmp_path):
    make_config({"OTHCTL_LOG_LEVEL": "INFO"})  # a loaded config does not interfere
    oh.configure(
        log_file=str(tmp_path / "a.log"),
        console_log_level="ERROR",
        file_log_level="DEBUG",
        output_level="V",
    )

    oh.configure(output_level="VV")
    assert oh.output_level == "VV"
    assert oh.console_log_level == "ERROR"
    assert oh.file_log_level == "DEBUG"
    assert oh.log_file == str(tmp_path / "a.log")

    oh.configure(console_log_level="warning")  # case does not matter
    assert oh.console_log_level == "WARNING"
    assert oh.output_level == "VV"


def test_configure_log_file_none_stops_logging_to_a_file(tmp_path):
    log_file = tmp_path / "main.log"
    oh.configure(log_file=str(log_file), file_log_level="DEBUG")
    oh.log_error("written")
    oh.configure(log_file=None)
    oh.log_error("not written")

    assert oh.log_file is None
    logged = log_file.read_text()
    assert "written" in logged
    assert "not written" not in logged


def hub_settings() -> dict:
    return {
        "log_file": oh.log_file,
        "console_log_level": oh.console_log_level,
        "file_log_level": oh.file_log_level,
        "output_level": oh.output_level,
    }


@pytest.mark.parametrize(
    "valid, invalid",
    [
        (valid, invalid)
        for valid in ("log_file", "console_log_level", "file_log_level", "output_level")
        for invalid in ("console_log_level", "file_log_level", "output_level")
        if valid != invalid
    ],
)
def test_configure_rejects_invalid_values_without_changing_anything(
    tmp_path, valid, invalid
):
    oh.configure(
        log_file=str(tmp_path / "first.log"),
        console_log_level="ERROR",
        file_log_level="INFO",
        output_level="V",
    )
    before = hub_settings()
    other_values = {
        "log_file": str(tmp_path / "second.log"),
        "console_log_level": "DEBUG",
        "file_log_level": "DEBUG",
        "output_level": "VV",
    }

    with pytest.raises(ValueError):
        oh.configure(**{valid: other_values[valid], invalid: "LOUD"})

    assert hub_settings() == before
    assert not (tmp_path / "second.log").exists()


def test_configure_from_config(make_config, tmp_path):
    cfg = make_config(
        {
            "OTHCTL_LOG_LEVEL": "info",
            "OTHCTL_FILE_LOG_LEVEL": "ERROR",
            "OTHCTL_OUTPUT_LEVEL": "vv",
            "OTHCTL_LOG_FILE": str(tmp_path / "main.log"),
        }
    )
    oh.configure_from_config(cfg)

    assert oh.console_log_level == "INFO"  # falls back to the config's log_level
    assert oh.file_log_level == "ERROR"
    assert oh.output_level == "VV"
    assert oh.log_file == str(tmp_path / "main.log")


def test_a_config_without_a_log_file_keeps_the_one_set_earlier(make_config, tmp_path):
    oh.configure(log_file=str(tmp_path / "set_earlier.log"))
    oh.configure_from_config(make_config())
    assert oh.log_file == str(tmp_path / "set_earlier.log")


def test_relative_log_file_stays_put_after_chdir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    oh.configure(log_file="main.log", file_log_level="INFO")

    (tmp_path / "sub").mkdir()
    monkeypatch.chdir(tmp_path / "sub")
    oh.configure(console_log_level="ERROR")  # recreates the handlers
    oh.log_error("stays in the first file")

    assert "stays in the first file" in (tmp_path / "main.log").read_text()
    assert not (tmp_path / "sub" / "main.log").exists()


# ----------------------------------------------------------------------------
# Logging
# ----------------------------------------------------------------------------


def test_the_hub_itself_logs_everything(caplog):
    oh.configure(console_log_level="CRITICAL")
    oh.log_debug("d")
    oh.log_info("i")
    oh.log_warning("w")
    oh.log_error("e")
    oh.log_critical("c")

    records = [(r.levelname, r.getMessage()) for r in caplog.records if r.name == "oth"]
    assert records == [
        ("DEBUG", "d"),
        ("INFO", "i"),
        ("WARNING", "w"),
        ("ERROR", "e"),
        ("CRITICAL", "c"),
    ]


def test_console_level_filters(capsys):
    oh.configure(console_log_level="ERROR")
    oh.log_warning("quiet")
    oh.log_error("loud")

    err = capsys.readouterr().err
    assert "loud" in err
    assert "quiet" not in err


def test_file_level_filters(tmp_path):
    log_file = tmp_path / "main.log"
    oh.configure(log_file=str(log_file), file_log_level="ERROR")
    oh.log_warning("quiet")
    oh.log_error("loud")

    logged = log_file.read_text()
    assert "loud" in logged
    assert "quiet" not in logged


def test_log_format(tmp_path):
    log_file = tmp_path / "run.log"
    with oh.log_to(str(log_file)):
        line = inspect.currentframe().f_lineno + 1
        oh.log_info("where am I")

    assert re.fullmatch(
        r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3} \| INFO     \| "
        rf"([\w.]+\.)?test_output_hub:test_log_format:{line} >>>\n  where am I\n",
        log_file.read_text(),
    )


def test_log_location_is_the_caller_of_the_hub(tmp_path):
    def helper():
        oh.log_info("from a helper")

    log_file = tmp_path / "run.log"
    with oh.log_to(str(log_file)):
        helper()

    assert ":helper:" in log_file.read_text()


def test_colored_format():
    record = logging.LogRecord("oth", logging.ERROR, "x.py", 7, "bad", (), None, "f")
    record.module_name = "oth.x"
    colored = Formatter(colorize=True).format(record)
    plain = Formatter().format(record)

    assert "\033[31m\033[1mERROR   \033[0m" in colored  # level in red, bold
    assert "\033[36moth.x\033[0m:\033[36mf\033[0m:\033[36m7\033[0m" in colored
    assert re.sub(r"\033\[[0-9;]*m", "", colored) == plain


def test_exc_info_appends_the_traceback_to_the_entry(tmp_path):
    log_file = tmp_path / "run.log"
    with oh.log_to(str(log_file)):
        try:
            raise ZeroDivisionError("boom")
        except ZeroDivisionError:
            oh.log_error("it failed", exc_info=True)

    logged = log_file.read_text()
    assert "\n  it failed\nTraceback (most recent call last):" in logged
    assert logged.endswith("ZeroDivisionError: boom\n")


def test_log_files_are_utf8(tmp_path):
    log_file = tmp_path / "run.log"
    with oh.log_to(str(log_file)):
        oh.log_info("über µs")
    assert "über µs" in log_file.read_text(encoding="utf-8")


# ----------------------------------------------------------------------------
# log_to
# ----------------------------------------------------------------------------


def test_log_to_writes_a_file_for_this_thread_only(tmp_path):
    log_file = tmp_path / "sub" / "run.log"  # the directory is created

    oh.log_error("before")
    with oh.log_to(str(log_file), "INFO"):
        oh.log_error("inside")
        oh.log_debug("too detailed for the file")

        thread = threading.Thread(target=lambda: oh.log_error("other thread"))
        thread.start()
        thread.join()
    oh.log_error("after")

    logged = log_file.read_text()
    assert "inside" in logged
    assert "before" not in logged
    assert "after" not in logged
    assert "other thread" not in logged
    assert "too detailed" not in logged


def test_log_to_stops_when_the_block_raises(tmp_path):
    log_file = tmp_path / "run.log"
    with pytest.raises(RuntimeError), oh.log_to(str(log_file)):
        raise RuntimeError("fails")
    oh.log_error("after")

    assert "after" not in log_file.read_text()


def test_log_to_blocks_nest(tmp_path):
    outer, inner = tmp_path / "outer.log", tmp_path / "inner.log"
    with oh.log_to(str(outer)):
        oh.log_error("only outer")
        with oh.log_to(str(inner)):
            oh.log_error("both")
        oh.log_error("outer again")

    logged_outer, logged_inner = outer.read_text(), inner.read_text()
    assert all(m in logged_outer for m in ("only outer", "both", "outer again"))
    assert "both" in logged_inner
    assert "only outer" not in logged_inner
    assert "outer again" not in logged_inner


def test_log_to_in_concurrent_threads_keeps_files_separate(tmp_path):
    barrier = threading.Barrier(2)

    def work(name):
        with oh.log_to(str(tmp_path / f"{name}.log")):
            barrier.wait()  # both files are attached before either thread logs
            for i in range(20):
                oh.log_error(f"{name} {i}")
            barrier.wait()  # and both threads are done before either file closes

    threads = [threading.Thread(target=work, args=(n,)) for n in ("a", "b")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    for name, other in (("a", "b"), ("b", "a")):
        # each entry is a header line followed by the message line
        lines = (tmp_path / f"{name}.log").read_text().splitlines()[1::2]
        assert len(lines) == 20
        assert all(line.startswith(f"  {name} ") for line in lines)
        assert not any(line.startswith(f"  {other} ") for line in lines)
