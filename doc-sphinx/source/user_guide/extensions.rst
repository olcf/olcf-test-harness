==========
Extensions
==========

Optional extensions add to what the OTH records about a run. They are enabled by files that a test
leaves in the run archive of a run.

.. _influxdb_event_logging:

Remote Database Logging
=======================

Version 3 could log events to InfluxDB and Kafka. In version 4 every run is recorded in the local databases
described in :ref:`section_monitoring`, through one interface that the remote backends will implement.
The InfluxDB, Kafka, and MySQL/MariaDB backends are designed (see :ref:`section_databases`)
but do not write records yet, and the ``OTHCTL_INFLUXDB_*`` and ``OTHCTL_KAFKA_*`` variables in
:ref:`env_vars_ext` have no effect today.

The utilities that update remote databases are documented in :doc:`utilities`.

Logging Application Metrics
===========================

A test can record metrics, such as a figure of merit, with its run. To use this extension, have the check
script (**check_cmd**) or the report script (**report_cmd**) write a file named *metrics.txt* in the run archive,
the directory it is launched from (*$RESULTS_DIR*). After the check finishes, the OTH reads the file and writes one
``metrics`` record for the run to the database. ``othctl info --all`` and ``othctl info --json`` show it.

Each line of *metrics.txt* is a comment or a ``name = value`` pair:

.. code-block:: text

    # Comment lines begin with hashtags
    figure_of_merit=1234.5
    iterations = 20
    # Spaces in a metric name become underscores
    time to solution = 12.5
    status_text = converged

Numbers are stored as numbers, and anything else as text. A line with no name, no value, or more than one ``=``
is skipped and logged. A run has at most one metrics record, so write all of the metrics before the check ends.

.. note::

    The node health (*nodecheck.txt*) and check alias (*check_alias.txt*) extensions of version 3
    have not been ported to version 4.
