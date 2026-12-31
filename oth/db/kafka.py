from typing import Optional

from .schema import DatabaseBackend, Event, Metrics, Run


class KafkaDatabase(DatabaseBackend):
    """Stub of a backend that publishes records to Kafka.

    Not implemented, and not created by ``DBHub`` yet. It will be configured by
    the ``kafka_*`` settings of the config (``OTHCTL_KAFKA_*``), publish runs,
    events and metrics to their topics, and cannot be read back, so ``IS_READABLE``
    stays False.
    """

    IS_READABLE: bool = False

    def log_run(self, run: Run) -> None:
        raise NotImplementedError("KafkaDatabase.log_run")

    def log_event(
        self,
        event: Event,
        application: Optional[str] = None,
        test: Optional[str] = None,
    ) -> None:
        raise NotImplementedError("KafkaDatabase.log_event")

    def log_metrics(
        self,
        metrics: Metrics,
        application: Optional[str] = None,
        test: Optional[str] = None,
    ) -> None:
        raise NotImplementedError("KafkaDatabase.log_metrics")
