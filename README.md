<p align="center">
  <img src="doc-sphinx/source/_static/images/oth_logo.svg" alt="OLCF Test Harness (OTH)" width="360">
</p>

# OLCF Test Harness (OTH)

A light-weight framework for running tests of applications, tools, and system software on HPC machines.

> [!WARNING]
> Version 4 of the OTH is underway, and the `devel` branch will not provide a stable interface.
> Please use the `release` branch for a stable copy of the OTH.
> Version 4 refactors and removes some features and harness constructs that may break legacy tests.

> [!NOTE]
> Version 3.2 of the OLCF Test Harness is expected to be the final version that is fully-backwards-compatible with version 2.x.

The full documentation is at https://olcf.github.io/olcf-test-harness.
To build it locally:

```bash
python3 -m pip install ".[docs]"
cd doc-sphinx
make html
cd build/html && python3 -m http.server 8080
# Then, navigate to localhost:8080 in a browser
```

The database design is described in the "Database Design" page of the documentation.
Sample tests can be found at https://github.com/olcf/olcf-test-harness-examples.

## Quick-Start

### Obtaining the OTH

```bash
git clone git@github.com:olcf/olcf-test-harness.git
cd olcf-test-harness

# add harness to PATH
export PATH=${PWD}/bin:$PATH
# OR load via the Lmod module
#module use modulefiles
#module load olcf_harness

export OTHCTL_MACHINE=<machine>
```

The OTH needs Python 3.6 or newer. YAML test inputs and Jinja2 job templates need `PyYAML` and `Jinja2`: `python3 -m pip install ".[ext]"`.

### Configuring the machine

If you are using an OLCF machine, there are machine configuration files in `configs/olcf_examples`.
Copy the one you need into the `configs` directory as `${OTHCTL_MACHINE}.ini`.
For a machine that is not provided, see "Adding a New Machine" in the [documentation](https://olcf.github.io/olcf-test-harness).
Every setting in the config file can also be given as an `OTHCTL_` environment variable.

### Specifying tests to run

Clone the OTH examples, then point the OTH at them and at a scratch directory:

```bash
mkdir -p /home/auser/oth/applications
git clone https://github.com/olcf/olcf-test-harness-examples.git /home/auser/oth/applications/olcf-test-harness-examples

# The directory that holds the application repositories. The examples are nested by machine.
export OTHCTL_PATH_TO_TESTS=/home/auser/oth/applications/olcf-test-harness-examples/frontier
export OTHCTL_PATH_TO_SSPACE=/home/auser/oth/scratch
export OTHCTL_PATH_TO_RUN_ARCHIVE=/home/auser/oth/runs
# Set this to an account that you have permission to submit to:
export OTHCTL_PROJECT_ID="YOURACCOUNT123"
```

Then list the tests in an input file, `oth.input`:

```
# Test = <application> <test>
# This test is in the olcf-test-harness-examples repo for Frontier:
Test = lammps test_1node_4mil_reax
```

### Launching a test

```bash
othctl run -i oth.input
```

`othctl run` builds each test and submits its job to the scheduler, then returns.
Follow the runs with:

```bash
othctl status --watch
othctl info <run-id>
```

### Checking test results

Each run has its own directory, `<OTHCTL_PATH_TO_RUN_ARCHIVE>/<app>/<test>/Run_Archive/<run-id>`, and `Run_Archive/latest` links to the most recent one.
It is the directory the job launches from. Your job's output files are copied back to it, together with `output_check.txt`,
which holds the output of your check script, and a JSON file for every event of the run in `events/`.

## About & License

The OLCF Test Harness is developed at the Oak Ridge Leadership Computing Facility.

<a href="https://www.olcf.ornl.gov/"><img src="doc-sphinx/source/_static/images/olcf_logo.png" alt="Oak Ridge Leadership Computing Facility" height="40"></a>


See [LICENSE](LICENSE) and [NOTICE](NOTICE) for details.

https://doi.org/10.11578/dc.20250328.1

ORNL-CODE-153320
