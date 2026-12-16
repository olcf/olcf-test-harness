=========================
OLCF Test Harness (OTH)
=========================

.. raw:: html

   <div class="oth-hero">
     <p>A light-weight framework for running tests of applications,
     tools, and system software on HPC machines.</p>
   </div>

.. grid:: 1 1 2 2
   :gutter: 3

   .. grid-item-card:: Quick-Start
      :link: section_launching_oth
      :link-type: ref

      Install the OTH, write an input file, launch a test, and read the results.

   .. grid-item-card:: Monitoring Runs
      :link: section_monitoring
      :link-type: ref

      Follow runs with ``othctl status`` and ``othctl info``, and understand
      where run records are stored.

   .. grid-item-card:: Adding a New Test
      :link: section_new_test
      :link-type: ref

      Lay out an application repository, write the test input, job script
      template, and check script.

   .. grid-item-card:: Adding a New Machine
      :link: section_new_machine
      :link-type: ref

      Describe a system with a machine configuration file or environment
      variables.

.. toctree::
   :maxdepth: 2
   :caption: User Guide

   user_guide/overview
   user_guide/launching
   user_guide/monitoring
   user_guide/databases
   user_guide/envvars
   user_guide/adding_new_test
   user_guide/adding_new_machine
   user_guide/extensions
   user_guide/utilities
   user_guide/contributing
