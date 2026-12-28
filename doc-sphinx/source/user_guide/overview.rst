.. _section_overview:

============================
Overview of the Test Harness
============================

Purpose
=======

The OLCF Test Harness (OTH) is a light-weight templating framework that helps
automate the testing of applications, tools, and other system software. Users
of the OTH have the flexibility to run individual standalone tests or to
simulate production workloads by running a large collection of tests continuously.
Each test provides scripts that support the core operations of building
executables, running jobs, and checking test results.

Execution Overview
==================

``othctl`` is the command line tool of the OTH. Its subcommands are:

.. list-table::
   :widths: 20 80
   :header-rows: 1

   * - Subcommand
     - Purpose
   * - ``othctl avail``
     - List the tests in the tests directory.
   * - ``othctl create``
     - Create an example application test to start from.
   * - ``othctl checkout``
     - Clone the Git repositories of the applications listed in an input file.
   * - ``othctl run``
     - Build and submit the tests listed in an input file, or a single test given on the command line.
   * - ``othctl status``
     - Show a table of recent runs and how far each has progressed.
   * - ``othctl info``
     - Show information recorded about a single run.
   * - ``othctl update``
     - Ask the schedulers about unfinished runs and record the jobs that failed.

Users provide an input file that lists the tests to run. ``othctl run`` makes one
pass over that list: every test is built and its job is submitted to the scheduler.
A test can resubmit itself from its job script, up to a limit set with
``--max-resubmit``, to simulate a continuous workload.

A brief logical flow of one test run follows:

.. image:: ../_static/images/OTH_flowchart.jpg
    :align: center
    :width: 60%
    :alt: OTH Flowchart

Key Concepts
============

Run
   One execution of one test. Every build, resubmission, or rerun is a new run.
   A run is identified by a **run ID**, a version 7 UUID, which sorts by creation
   time. The run ID is also the name of the run's directory in the run archive.

Events
   Each stage of a run (``BUILD``, ``SUBMIT``, ``EXECUTE``, and ``CHECK``) records when it
   ``STARTED`` and whether it finished ``SUCCESSFUL`` or ``FAILED``.

Completion
   The final state of a run: ``SUCCESSFUL``, or the first stage that failed
   (``BUILD_FAILED``, ``SUBMIT_FAILED``, ``EXECUTE_FAILED``, or ``CHECK_FAILED``).

Run archive
   The directory that holds the files of one run: its logs, job output, and a JSON
   file for every event. See :ref:`finding_output`.

Database
   Runs, events, metrics, and completions are written to local databases
   (a directory of text files, and optionally SQLite), which ``othctl status`` and
   ``othctl info`` read. See :ref:`section_monitoring`.

.. note::

   Earlier versions of the OTH kept a ``Status`` directory of status files for each
   test. Version 4 replaces it with the database, and ``othctl run`` no longer
   has ``--mode`` options or ``harness_task`` lines in the input file.
