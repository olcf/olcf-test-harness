from .schema import DatabaseBackend, Event, Metrics, Run


class InfluxDBDatabase(DatabaseBackend):
    """Stub of a backend that writes records to InfluxDB.

    Not implemented, and not created by ``DBHub`` yet. It will be configured by
    the ``influxdb_*`` settings of the config (``OTHCTL_INFLUXDB_*``), write runs,
    events and metrics as points, and cannot be read back, so ``IS_READABLE`` stays
    False.
    """

    IS_READABLE: bool = False

    def log_run(self, run: Run) -> None:
        raise NotImplementedError("InfluxDBDatabase.log_run")

    def log_event(self, event: Event) -> None:
        raise NotImplementedError("InfluxDBDatabase.log_event")

    def log_metrics(self, metrics: Metrics) -> None:
        raise NotImplementedError("InfluxDBDatabase.log_metrics")
