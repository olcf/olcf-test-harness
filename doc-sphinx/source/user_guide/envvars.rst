=====================
Environment Variables
=====================

The OLCF Test Harness (OTH) is configured with a machine configuration file and environment variables.
A setting in the *machine.ini* file becomes the environment variable with the same name in upper case and the prefix ``OTHCTL_``
(*path_to_sspace* is *OTHCTL_PATH_TO_SSPACE*); a variable that is set in the environment wins over the file.
Every variable below can be given either way, except the ones that locate the file itself.

.. note::

    The *machine.ini* file can also hold user-defined settings (such as ``mpi_version``, which sets ``OTHCTL_MPI_VERSION``).
    Only the variables read by the core harness code are covered here.

.. _env_vars_config:

.. note::

    When a job runs, the OTH saves the settings of the harness that submitted it to *.oth.ini* in the run archive,
    and the OTH commands in the job load it. Other ``OTHCTL_`` variables exported by the job take precedence over the file.
    A job script you re-run by hand outside the harness does not have these variables in its environment.

Core Settings
=============

.. list-table::
   :widths: 34 66
   :header-rows: 1

   * - Variable
     - Description
   * - ``OTHCTL_MACHINE``
     - Name of the machine, from letters, digits, and underscores (default: ``master``).
       Selects *<machine>.ini* and is recorded as the ``machine`` of every run.
   * - ``OTHCTL_CONFIG_FILE``
     - Path to a machine configuration file. A bare file name is searched for in the current directory, then in *$OLCF_HARNESS_DIR/configs*.
   * - ``OTHCTL_USE_CONFIG_FILE``
     - Set to ``0`` to skip loading the configuration file.
   * - ``OTHCTL_MACHINE_TYPE``
     - Machine type (default: ``linux_x86_64``).
   * - ``OTHCTL_SCHEDULER_TYPE``
     - ``slurm``, ``pbs``, ``lsf``, ``k8s``, or ``openshift``. Required by ``othctl run``.
   * - ``OTHCTL_PATH_TO_TESTS``
     - The directory that holds the application repositories. Required by ``run``, ``checkout``, and ``create``.
   * - ``OTHCTL_PATH_TO_SSPACE``
     - The scratch directory for the build and work directories of runs.
   * - ``OTHCTL_PATH_TO_RUN_ARCHIVE``
     - The directory for run archives (default: ``OTHCTL_PATH_TO_TESTS``).
   * - ``OTHCTL_SYSTEM_LOG_TAG``
     - A label for the purpose of a launch.
   * - ``OTHCTL_REUSE_BUILD_FROM``
     - Path to an earlier build that the launched tests reuse. Usually set for you by ``--reuse-first-build`` or ``--reuse-build-from-id``.
   * - ``OTHCTL_NODE_LOCATION_FILE``
     - Path to a JSON file with the physical location of nodes (default: ``NONE``).

Queueing
--------

.. list-table::
   :widths: 34 66
   :header-rows: 1

   * - Variable
     - Description
   * - ``OTHCTL_BATCH_QUEUE``
     - The queue or partition to submit to. A test's ``batch_queue`` replaces it, and ``OTHCTL_SUBMIT_QUEUE`` replaces both.
       Slurm: ``-p``. PBS and LSF: ``-q``.
   * - ``OTHCTL_PROJECT_ID``
     - The project to submit under. A test's ``project_id`` replaces it, and ``OTHCTL_SUBMIT_ACCT`` replaces both.
       Slurm and PBS: ``-A``. LSF: ``-P``.
   * - ``OTHCTL_SUBMIT_QUEUE``, ``OTHCTL_SUBMIT_ACCT``
     - The highest-priority queue and project, which override the test's own settings.
   * - ``OTHCTL_SUBMIT_ARGS``
     - Extra flags for the submit command, for example ``-M clustername`` for Slurm.
   * - ``OTHCTL_LSF_SUBMIT_AS_STDIN``
     - ``1`` runs ``bsub < script.lsf`` and ``0`` (default) runs ``bsub script.lsf``.

Build
-----

.. list-table::
   :widths: 34 66
   :header-rows: 1

   * - Variable
     - Description
   * - ``OTHCTL_BUILD_TIMEOUT``
     - How long a build may run before ``othctl update`` records it as ``BUILD FAILED`` with the reason ``TIMEOUT``.
       A number followed by ``s``, ``m`` or ``h`` (default: ``12h``).

Git Repositories
----------------

.. list-table::
   :widths: 34 66
   :header-rows: 1

   * - Variable
     - Description
   * - ``OTHCTL_TYPE_OF_REPOSITORY``
     - Type of repository to clone from. Only ``git`` is supported (default).
   * - ``OTHCTL_GIT_REPS_BRANCH``
     - Branch to clone. The default is the repository's default branch.
   * - ``OTHCTL_GIT_DATA_TRANSFER_PROTOCOL``
     - ``ssh`` (default) or ``https``.
   * - ``OTHCTL_GIT_MACHINE_NAME``
     - The machine's name in the Git hierarchy (default: ``master``). A test system can share the tests of its production machine.
   * - ``OTHCTL_GIT_APP_PARENT_DIR``
     - Path from the root of the server to the machine's collection of applications.
   * - ``OTHCTL_GIT_SSH_SERVER_URL``, ``OTHCTL_GIT_HTTPS_SERVER_URL``
     - The URL of the Git server for each protocol.

Logging and Output
------------------

.. list-table::
   :widths: 34 66
   :header-rows: 1

   * - Variable
     - Description
   * - ``OTHCTL_LOG_LEVEL``
     - ``DEBUG``, ``INFO``, ``WARNING`` (default), ``ERROR``, or ``CRITICAL``. ``othctl -l`` overrides it.
   * - ``OTHCTL_CONSOLE_LOG_LEVEL``, ``OTHCTL_FILE_LOG_LEVEL``
     - Separate levels for the console and the log file. Each falls back to ``OTHCTL_LOG_LEVEL``.
   * - ``OTHCTL_LOG_FILE``
     - The log file of the harness (default: *main.log* in the current directory).
   * - ``OTHCTL_OUTPUT_LEVEL``
     - How much the harness prints: empty (default), ``V``, ``VV``, or ``VVV``.

.. _env_vars_db:

Database Settings
=================

.. list-table::
   :widths: 44 56
   :header-rows: 1

   * - Variable
     - Description
   * - ``OTHCTL_DB_TF_ENABLE``
     - ``1`` (default) enables the text-file database.
   * - ``OTHCTL_DB_TF_PATH``
     - Directory of the text-file database (default: *$OTHCTL_PATH_TO_TESTS/tf.db*).
   * - ``OTHCTL_DB_TF_SQLITE_ARCHIVE_ENABLE``
     - ``1`` (default) moves finished runs into an SQLite archive.
   * - ``OTHCTL_DB_TF_SQLITE_ARCHIVE_WHEN``
     - ``manual``, ``complete`` (default), or ``read``: when finished runs are archived.
   * - ``OTHCTL_DB_SQLITE_ENABLE``
     - ``1`` enables the SQLite database (default: ``0``).
   * - ``OTHCTL_DB_SQLITE_PATH``
     - The SQLite file (default: *$OTHCTL_PATH_TO_TESTS/sqlite.db*).

At least one of the text-file and SQLite databases must be enabled, and every enabled one needs a path,
set or defaulted from the tests directory.
See :ref:`section_monitoring` for what these databases hold.

.. _env_vars_ext:

Remote Database Settings
========================

The following variables are read by the configuration for remote databases. Writing to Kafka and InfluxDB is not
available in version 4 yet, so setting them has no effect today. The naming convention is ``OTHCTL_<backend>_<option>``.

.. code-block:: text

    # InfluxDB
    OTHCTL_INFLUXDB_URI, OTHCTL_INFLUXDB_TOKEN, OTHCTL_INFLUXDB_BUCKET, OTHCTL_INFLUXDB_ORG,
    OTHCTL_INFLUXDB_PRECISION (default ns), OTHCTL_INFLUXDB_DRY_RUN, OTHCTL_INFLUXDB_DISABLE

    # Kafka
    OTHCTL_KAFKA_URI, OTHCTL_KAFKA_USERNAME, OTHCTL_KAFKA_PASSWORD,
    OTHCTL_KAFKA_EVENTS_TOPIC, OTHCTL_KAFKA_METRICS_TOPIC, OTHCTL_KAFKA_NODE_HEALTH_TOPIC,
    OTHCTL_KAFKA_DB_URI, OTHCTL_KAFKA_DB_TYPE,
    OTHCTL_KAFKA_SSL_CA_LOCATION, OTHCTL_KAFKA_SSL_CERTIFICATE_LOCATION,
    OTHCTL_KAFKA_DRY_RUN, OTHCTL_KAFKA_DISABLE
