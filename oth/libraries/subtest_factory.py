#! /usr/bin/env python3
"""Contains the subtest factory class SubtestFactory

This module contains the factory class SubtestFactory which
creates an instance of subtest.

"""

# Python imports

# Harness imports
from oth.libraries.apptest import Subtest


class SubtestFactory:
    """This class resposibility is creating an instance subtest."""

    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    #                                                                 @
    # Special methods                                                 @
    #                                                                 @
    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    def __init__(self):
        return

    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    #                                                                 @
    # End of special methods                                          @
    #                                                                 @
    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@

    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    #                                                                 @
    # Public methods.                                                 @
    #                                                                 @
    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    @staticmethod
    def make_subtest(name_of_application=None, name_of_subtest=None, tag=None):
        """Returns an instance of a subtest object.

        Notes
        -----
        All parameters are mandatory.

        Parameters
        ----------
        name_of_application : str
            The name of the application.

        name_of_subtest : str
            The name of test within the application.

        tag : str
            A string that serves as unique identifier for a subtest test iteration.

        """

        a_subtest = Subtest(
            name_of_application=name_of_application,
            name_of_subtest=name_of_subtest,
            tag=tag,
        )
        return a_subtest

    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    #                                                                 @
    # End of public methods.                                          @
    #                                                                 @
    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
