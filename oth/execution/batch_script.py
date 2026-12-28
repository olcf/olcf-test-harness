"""Writes the batch script of a test from a template."""

import re
from pathlib import Path
from typing import Optional

from oth.execution.run_context import RunContext
from oth.libraries.output_hub import oh
from oth.schedulers import BaseScheduler


class TemplateRenderError(Exception):
    """A jinja2 template could not be rendered."""


def _render_jinja2(text: str, replacements) -> str:
    # Only the yaml tests, which use .j2 templates, need jinja2
    try:
        from jinja2 import Template, TemplateError
    except ImportError as e:
        raise TemplateRenderError(f"jinja2 is not installed: {e}") from e
    try:
        return Template(text).render(**replacements)
    except TemplateError as e:
        raise TemplateRenderError(str(e)) from e


def template_name(context: RunContext, scheduler: Optional[BaseScheduler]) -> str:
    """The file name of the template: the scheduler's, or the local one for no scheduler."""
    if scheduler is not None:
        return scheduler.batch_script_template_file
    return "local.template." + ("j2" if context.use_jinja2 else "x")


def write_batch_script(
    context: RunContext, scheduler: Optional[BaseScheduler] = None
) -> bool:
    """Writes the batch script to the run archive. Returns True on success.

    ``scheduler`` is None for a test that runs locally. The template is in the
    Scripts directory of the test.
    """
    config = context.test_config
    if str(config.use_batch_template) == "0":
        oh.log_info(
            "use_batch_template = 0 is set in test configuration file, skipping batch script generation."
        )
        return True

    template = Path(context.apptest.get_path_to_scripts()) / template_name(
        context, scheduler
    )
    script = Path(context.apptest.get_path_to_runarchive()) / config.batch_file
    oh.log_info(f"Making batch script {script} from template {template}.")

    suffix = template.suffix
    if suffix not in (".x", ".j2"):
        oh.log_critical(f"Batch template file has unknown extension: {template}.")
        return False

    try:
        text = template.read_text(encoding="utf-8")
        replacements = config.replacements
        if suffix == ".j2":
            rendered = _render_jinja2(text, replacements)
        else:
            rendered = _substitute(text, replacements)
        script.write_text(rendered, encoding="utf-8")
    except FileNotFoundError as e:
        oh.log_critical(f"Template file not found: {e.filename}")
        return False
    except PermissionError as e:
        oh.log_critical(f"Permission denied accessing '{e.filename}'")
        return False
    except TemplateRenderError as e:
        oh.log_critical(f"Jinja2 template/rendering failed: {e}")
        return False
    except OSError as e:
        oh.log_critical(f"I/O error while reading/writing files: {e}")
        return False
    oh.log_info("Completed substitutions.")
    return True


def _substitute(text: str, replacements) -> str:
    """Replace each key of the legacy template, a regular expression, line by line."""
    lines = []
    for line in text.splitlines(True):
        for key, value in replacements.items():
            line = re.sub(key, value, line)
        lines.append(line)
    return "".join(lines)
