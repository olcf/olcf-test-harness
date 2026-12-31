from typing import Optional

from .schema import DatabaseBackend, Event, Metrics, Run


class MySQLDatabase(DatabaseBackend):
    """Stub of a backend that stores records in a MySQL or MariaDB server.

    MariaDB speaks the MySQL protocol, so one backend serves both.

    Not implemented, and not created by ``DBHub`` yet. It will need its own
    settings in the config (server, credentials and database name), and will
    store runs, events and metrics in tables. Its records can be read back, so
    ``IS_READABLE`` is True and the read methods will be implemented along with
    the writes. Until then they return nothing, as the base class does.
    """

    IS_READABLE: bool = True

    def log_run(self, run: Run) -> None:
        raise NotImplementedError("MySQLDatabase.log_run")

    def log_event(
        self,
        event: Event,
        application: Optional[str] = None,
        test: Optional[str] = None,
    ) -> None:
        raise NotImplementedError("MySQLDatabase.log_event")

    def log_metrics(
        self,
        metrics: Metrics,
        application: Optional[str] = None,
        test: Optional[str] = None,
    ) -> None:
        raise NotImplementedError("MySQLDatabase.log_metrics")
