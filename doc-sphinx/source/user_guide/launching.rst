.. _section_launching_oth:

=================
Quick-Start Guide
=================

This section is a quick-start guide for installing the OTH and launching an existing test.
For creating a new test, see :ref:`section_new_test`.
For adding support for a new machine, see :ref:`section_new_machine`.
To follow runs once they are launched, see :ref:`section_monitoring`.

.. _oth_setup:

Installation
------------

The OTH needs Python 3.6 or newer. Its core has no Python dependencies.
Test input files in YAML format (and Jinja2 job templates) need ``PyYAML`` and ``Jinja2``;
install them with the ``ext`` extra.

.. tab-set::

    .. tab-item:: Centralized install

        On OLCF machines, the latest release is installed in */sw/acceptance/olcf-test-harness*:

        .. code-block:: bash

            export OLCF_HARNESS_DIR=/sw/acceptance/olcf-test-harness
            export PATH=${OLCF_HARNESS_DIR}/bin:${PATH}
            # Or, use the module
            #module use $OLCF_HARNESS_DIR/modulefiles
            #module load olcf_harness

    .. tab-item:: Your own copy

        .. code-block:: bash

            git clone https://github.com/olcf/olcf-test-harness.git
            cd olcf-test-harness
            export PATH=${PWD}/bin:${PATH}
            # Or, use the module
            #module use modulefiles
            #module load olcf_harness

            # Optional: YAML test inputs and Jinja2 templates
            python3 -m pip install --user ".[ext]"

Then name the machine you are testing:

.. code-block:: bash

    # Machine name examples: frontier, odo, riker
    # Check ${OLCF_HARNESS_DIR}/configs/*.ini to see all available machines
    export OTHCTL_MACHINE=<machine_name>

.. note::
    The OTH reads the config file from *$OTHCTL_CONFIG_FILE*.
    If that is not set it looks for *$OTHCTL_MACHINE.ini* in the current directory, then from the *configs* directory in the OTH source.
    Use ``-c/--config-file`` to name another file.
    An *example_machine.ini* file is provided in the *configs* directory,
    and OLCF machine examples are provided in *configs/olcf_examples*.
    For creating a new machine, see :ref:`section_new_machine`.

.. _launching_oth:

Launching the OTH
-----------------

Basic Usage
^^^^^^^^^^^

The OTH works with four directory trees:

1. **Launch directory**: where you run ``othctl run`` from. It holds the input files that define which tests to run, and the *main.log* of the harness.
2. **Tests directory** (``OTHCTL_PATH_TO_TESTS``): where the application repositories are cloned or developed locally.
3. **Scratch directory** (``OTHCTL_PATH_TO_SSPACE``): where the OTH creates the build and work directories of each run.
4. **Run archive directory** (``OTHCTL_PATH_TO_RUN_ARCHIVE``): where the files of each run are kept. It defaults to the tests directory.

Set the tests, scratch and run archive directories. Defaults for all settings can live in the machine configuration file.

.. code-block:: bash

    export OTHCTL_PATH_TO_TESTS=/some/path/to/my/applications
    export OTHCTL_PATH_TO_SSPACE=/some/path/to/my/Scratch
    export OTHCTL_PATH_TO_RUN_ARCHIVE=/some/path/to/my/runs

Create a launch directory and an input file of tests (e.g., *oth.input*).
Each test is one line, ``Test = <app-name> <test-name>``, and ``$OTHCTL_PATH_TO_TESTS/<app>/<test>`` must exist.
In the example below, the application **hello_mpi** has two tests, **c_n001** and **c_n002**.

.. code-block:: text

    # oth.input
    Test = hello_mpi c_n001
    Test = hello_mpi c_n002

A number after the test name launches that many copies of the test:
``Test = hello_mpi c_n001 4``.

The ``Include`` keyword reads in another input file and adds its tests to the current list:

.. code-block:: text

    Include 1-node-tests.inp
    Include 2-node-tests.inp

.. note::

    The tests directory can no longer be set in the input file. Version 4 reads it only from ``OTHCTL_PATH_TO_TESTS``
    (or *path_to_tests* in the machine configuration file).

Now you can launch the tests. The input file defaults to *oth.input* in the current directory.

.. code-block:: bash

    # Optional: clone the applications from their Git repositories first
    othctl checkout -i oth.input

    # Build and submit every test in the input file
    othctl run -i oth.input

    # Build and submit a single test, without an input file
    othctl run hello_mpi c_n001

``othctl run`` returns when every test has been built and submitted. The jobs run on the scheduler,
and each job can check its own results when it ends. Follow them with ``othctl status``:

.. code-block:: bash

    othctl status --watch

.. code-block:: text

    RUN ID                                APPLICATION  TEST    STATUS      RUN TIME  SCHEDULER  JOB
    0193c2f4-8a1e-7c3b-9d25-5f1e0a6b7c11  hello_mpi    c_n002  SUBMITTED   -         slurm      1234567
    0193c2f4-89d0-70aa-a6e1-2b4c9d3f8e02  hello_mpi    c_n001  SUCCESSFUL  42s       slurm      1234566

``checkout`` clones each application to *<tests directory>/<app-name>*. If the repository already exists, nothing happens.
Updating a repository with ``git pull`` or ``git fetch`` is done outside of the OTH.
The Git settings live in the machine configuration file (see :ref:`section_new_machine`).

.. note::

    The *latest* link in a test's *Run_Archive* directory may not update cleanly if several runs of the same test start at once.
    The OTH logs a warning and continues.

Resubmitting Tests
^^^^^^^^^^^^^^^^^^

A test can submit another run of itself from its job script. ``--max-resubmit N`` sets how many
more times a test may resubmit, with ``0`` (the default) for none and ``-1`` for no limit:

.. code-block:: bash

    othctl run -i oth.input --max-resubmit 10
    # Reuse the first build for every resubmission
    othctl run -i oth.input --max-resubmit -1 --reuse-first-build

The job script decides whether to resubmit, by running the ``{{resubmit_run}}`` command (see :ref:`job-script-template`).
Each resubmitted run is a new run, with a new run ID, and the same settings as the run that submitted it.

.. _command_line_options:

Command-line Reference
^^^^^^^^^^^^^^^^^^^^^^

Options that go before the subcommand:

.. code-block:: text

    othctl [-h] [--version] [-l {DEBUG,INFO,WARNING,ERROR,CRITICAL}] [-c CONFIG_FILE] <subcommand> ...

``-l/--log-level`` sets the level of the console and the log file (default: ``WARNING``), and
``-c/--config-file`` names the machine configuration file.

``othctl run`` builds, submits, and checks the tests in an input file:

.. code-block:: text

    othctl run [-i INPUT_FILE] [--shuffle] [--max-resubmit N]
               [-sb] [--reuse-first-build] [--reuse-build-from-id ID]
               [--application-filter APPLICATION_FILTER] [--test-filter TEST_FILTER]
               [application] [test]

.. list-table::
   :widths: 32 68
   :header-rows: 1

   * - Option
     - Description
   * - ``application``, ``test``
     - Run this one test, without an input file. Give both or neither, and do not combine them with ``-i``, ``--application-filter`` or ``--test-filter``.
   * - ``-i, --input-file``
     - The input file (default: *oth.input*).
   * - ``--shuffle``
     - Shuffle the order in which tests are launched.
   * - ``--max-resubmit N``
     - How many times a test may resubmit itself: ``0`` for none (default), ``-1`` for no limit.
   * - ``-sb, --separate-build-stdio``
     - Write build output to *output_build.stdout.txt* and *output_build.stderr.txt*, not one file.
   * - ``--reuse-first-build``
     - For tests that resubmit, reuse the build of the first run in the chain.
   * - ``--reuse-build-from-id ID``
     - Reuse the build of the run with this ID.
   * - ``--application-filter``, ``--test-filter``
     - Comma-separated strings or regular expressions that select applications or tests from the input file.

``othctl checkout [-i INPUT_FILE] [--application-filter APPLICATION_FILTER]`` clones the application repositories.

``othctl avail`` lists the tests found in the tests directory.

``othctl create <application> <test> [--scheduler slurm]`` creates an example test in the tests directory.

``othctl status``, ``info``, and ``update`` are described in :ref:`section_monitoring`.

.. _runtime_configurable_parameters:

Configuration Precedence
^^^^^^^^^^^^^^^^^^^^^^^^

The OTH takes its settings from the machine configuration file, from environment variables, and from the test itself.
Nearly every setting in the *machine.ini* file has an environment variable with the same name in upper case and the prefix ``OTHCTL_``.
For example, *git_reps_branch* is *OTHCTL_GIT_REPS_BRANCH*.
From lowest to highest priority:

1. *$OTHCTL_MACHINE.ini*
2. Environment variables (e.g., *OTHCTL_GIT_REPS_BRANCH*)
3. ``-l/--log-level`` on the command line, for the log level

Each subcommand checks the settings it needs when it starts and names every missing one in a single error:

.. list-table::
   :widths: 30 70
   :header-rows: 1

   * - Subcommand
     - Required settings
   * - ``run``
     - *OTHCTL_PATH_TO_TESTS*, *OTHCTL_SCHEDULER_TYPE*, and a usable database
   * - ``checkout``, ``create``
     - *OTHCTL_PATH_TO_TESTS*
   * - ``status``, ``info``, ``update``
     - A usable database

Test settings apply on top of these for the test's own build, job script, and check.
The batch queue and project ID used for submission have their own precedence, from lowest to highest:

1. **batch_queue** and **project_id** from *$OTHCTL_MACHINE.ini* (or *OTHCTL_BATCH_QUEUE* and *OTHCTL_PROJECT_ID*)
2. **batch_queue** and **project_id** from the test's *rgt_test_input.{ini,yaml}*
3. A big hammer that overrides all test settings: *OTHCTL_SUBMIT_QUEUE* and *OTHCTL_SUBMIT_ACCT*

See :ref:`env_vars_config` for every variable.

.. _finding_output:

Finding Test Output
-------------------

Each run has four directories:

- **$BUILD_DIR**: the build directory, *$OTHCTL_PATH_TO_SSPACE/<app>/<test>/<run-id>/build_directory*
- **$WORK_DIR**: the work directory, *$OTHCTL_PATH_TO_SSPACE/<app>/<test>/<run-id>/work_directory*
- **$RESULTS_DIR**: the run archive, where the job is launched from and its output is stored, *$OTHCTL_PATH_TO_RUN_ARCHIVE/<app>/<test>/Run_Archive/<run-id>*
- **$SCRIPTS_DIR**: the test's *Scripts* directory, *$OTHCTL_PATH_TO_TESTS/<app>/<test>/Scripts*

**$RESULTS_DIR** is the best starting point. It holds symbolic links to the build and work directories,
and *<app>/<test>/Run_Archive/latest* links to the most recent run. A run's ID is its directory name,
so you can pass it straight to ``othctl info``.

.. code-block:: text

    Run_Archive/<run-id>/
    ├── .oth.ini                 settings the job loads (private; see below)
    ├── events/                  one JSON file per event, e.g. BUILD_STARTED.json
    ├── LogFiles/
    │   └── application_logfile.txt
    ├── build_directory -> ...   link to $BUILD_DIR
    ├── work_directory  -> ...   link to $WORK_DIR
    ├── submit.out, submit.err
    ├── output_check.txt
    ├── output_report.txt        if the test has a report command
    └── metrics.txt              if the check or report command wrote one

.. warning::

    *.oth.ini* holds every ``OTHCTL_`` setting in effect when the run was launched, passwords and tokens included.
    The OTH creates it readable by its owner only. Keep it that way if you copy run archives.

Build, Submit, and Check Output
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Each run has four stages (build, submit, execute, and check), as shown in :ref:`section_overview`.
Build, submit, and check have fixed output locations:

- build output: **${BUILD_DIR}/output_build.txt** (or *output_build.stdout.txt* and *output_build.stderr.txt* with ``-sb``)
- submit output: **${RESULTS_DIR}/submit.{out,err}**
- check output: **${RESULTS_DIR}/output_check.txt**

Application Output
^^^^^^^^^^^^^^^^^^

Output from the executable can be in one of two places.

- Output that is not captured goes to the scheduler's stdout/stderr, usually in **${RESULTS_DIR}**
- Files the application creates are in **${WORK_DIR}**, and the job script may copy them to **${RESULTS_DIR}**

Harness Log Files
^^^^^^^^^^^^^^^^^

The OTH logs with the Python ``logging`` module. The level defaults to ``WARNING``; raise it with
``othctl -l INFO ...`` or ``-l DEBUG`` (see also *OTHCTL_CONSOLE_LOG_LEVEL* and *OTHCTL_FILE_LOG_LEVEL*).

.. list-table:: Harness-generated log files
   :widths: 30 25 45
   :header-rows: 1

   * - Directory
     - Log file
     - Description
   * - **<launch directory>**
     - *main.log*
     - Harness-level messages for one ``othctl`` command. Set another file with *OTHCTL_LOG_FILE*.
   * - **${RESULTS_DIR}/LogFiles**
     - *application_logfile.txt*
     - Messages about building, submitting, running, and checking this run.
