from typing import Any, Optional

from .logging import UNSET, Logger
from .printing import Printer, to_print_level


class OutputHub(Logger, Printer):
    """Logging and printing behind one object."""

    def configure(
        self,
        *,
        log_file: Any = UNSET,
        console_log_level: Optional[str] = None,
        file_log_level: Optional[str] = None,
        output_level: Optional[str] = None,
    ) -> None:
        """Change the given settings; the others keep their current value.

        Pass ``log_file=None`` to stop logging to a file. Nothing changes if
        an argument is invalid."""
        if output_level is not None:
            to_print_level(output_level)  # validate before changing anything
        self._configure_logging(
            log_file=log_file,
            console_log_level=console_log_level,
            file_log_level=file_log_level,
        )
        self._configure_printing(output_level)

    def configure_from_config(self, cfg: Any) -> None:
        """Apply the runtime config (see ``oth.config``).

        Call it once, right after loading the config, then override settings
        with ``configure``. ``log_level`` is the default for both console and file log levels."""
        self.configure(
            log_file=cfg.log_file if cfg.log_file else UNSET,
            console_log_level=cfg.console_log_level or cfg.log_level,
            file_log_level=cfg.file_log_level or cfg.log_level,
            output_level=cfg.output_level,
        )


# The process-wide hub. It works with defaults until an entry point calls
# ``oh.configure_from_config`` once the config is loaded.
oh: OutputHub = OutputHub()
