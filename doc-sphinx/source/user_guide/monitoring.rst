.. _section_monitoring:

=====================================
Monitoring Runs and the Run Database
=====================================

Every run is recorded as it happens. ``othctl status`` lists runs, ``othctl info`` shows one run in detail,
and ``othctl update`` closes the gap when a scheduler job dies without telling the harness.
They read the database, not the tests directory.

.. _status_command:

Listing Runs: ``othctl status``
===============================

.. code-block:: bash

    # Runs of the last day, newest first
    othctl status

    # Unfinished or failed runs of the last week
    othctl status --start 7d --not-ok

    # One test, refreshed every 10 seconds
    othctl status --application hello_mpi --test c_n001 --watch 10

.. list-table::
   :widths: 30 70
   :header-rows: 1

   * - Option
     - Description
   * - ``--start DURATION``
     - How far back the window starts (default: ``1d``). A number and a unit: ``s``, ``m``, ``h``, ``d``, or ``w``.
   * - ``--end DURATION``
     - How far back the window ends (default: ``0s``, now).
   * - ``--application``, ``--test``
     - Show only this application or test.
   * - ``--not-complete``
     - Show only unfinished runs.
   * - ``--not-ok``
     - Show only unfinished or failed runs.
   * - ``-n, --limit N``
     - Show at most this many runs (default: 50).
   * - ``-w, --watch [SECONDS]``
     - Refresh the table until interrupted (every 5 seconds if no number is given).

The **STATUS** column is one of the following. The first group is unfinished, and the second is how a run ended:

.. list-table::
   :widths: 25 75
   :header-rows: 1

   * - Status
     - Meaning
   * - ``CREATED``
     - The run exists and no stage has started.
   * - ``BUILDING``, ``BUILT``
     - The build is running, or finished successfully.
   * - ``SUBMITTING``, ``SUBMITTED``
     - The job is being submitted, or is in the scheduler's queue.
   * - ``EXECUTING``, ``EXECUTED``
     - The executable is running, or has finished successfully.
   * - ``CHECKING``
     - The check script is running.
   * - ``SUCCESSFUL``
     - Every stage succeeded.
   * - ``BUILD_FAILED``, ``SUBMIT_FAILED``, ``EXECUTE_FAILED``, ``CHECK_FAILED``
     - The first stage that failed.

**RUN TIME** is the time from the start of the executable to the end of the check.
**JOB** is the scheduler's job ID, and ``-`` when there is none, as for a run that executes locally.
On a terminal the status is colored: green for success, red for failure, and yellow for unfinished runs.

Inspecting a Run: ``othctl info``
=================================

.. code-block:: bash

    othctl info 0193c2f4-89d0-70aa-a6e1-2b4c9d3f8e02
    othctl info --all <run-id>     # also the events and metrics
    othctl info --json <run-id>    # the full report as JSON, for scripts

``info`` prints the run's ID, application, test, and status.
You can get more detail info with ``--all``.
``--json`` prints the run, its status, events, metrics, and completion in one object.

.. _update_command:

Catching Dead Jobs: ``othctl update``
=====================================

A job that is killed, for example by hitting its wall time, never reports its own failure.
``othctl update`` asks the scheduler about every unfinished run in the window that has a scheduler job,
and records a failure for each job the scheduler reports as failed. It takes the same
``--start``, ``--end``, ``--application``, and ``--test`` options as ``status``.
Run it from cron to keep ``status`` honest.

Where the Records Go
====================

The OTH writes four streams of records, all keyed by run ID: ``runs`` (one record per run), ``events``
(the start and end of each stage), ``metrics`` (from *metrics.txt*), and ``completions`` (the final state).
The full specification is in :ref:`section_databases`.
The OTH is configured with local backends:

.. list-table::
   :widths: 22 22 56
   :header-rows: 1

   * - Backend
     - Enabled by
     - Notes
   * - Text files
     - *OTHCTL_DB_TF_ENABLE* (default ``1``)
     - A directory of JSON files, at *OTHCTL_DB_TF_PATH* (default *<tests directory>/tf.db*).
       Finished runs are moved into an SQLite archive, *__archive__.sqlite*, in the same directory.
   * - SQLite
     - *OTHCTL_DB_SQLITE_ENABLE* (default ``0``)
     - A single database file, at *OTHCTL_DB_SQLITE_PATH* (default *<tests directory>/sqlite.db*).

At least one local backend must be enabled. A record is written to every enabled backend,
and a backend that fails does not stop the others or the test run; the failure is logged.
The archive of the text-file backend is controlled by *OTHCTL_DB_TF_SQLITE_ARCHIVE_ENABLE* (default ``1``)
and *OTHCTL_DB_TF_SQLITE_ARCHIVE_WHEN* (``manual``, ``complete``, or ``read``; default ``read``).

.. note::

    Writing to MySQL/MariaDB, Kafka, and InfluxDB is planned but not yet available in version 4.

Besides the databases, every run keeps a JSON file for each of its events in the *events* directory of its run archive
(see :ref:`finding_output`), so the run archive is a complete record of the run even without a database.
