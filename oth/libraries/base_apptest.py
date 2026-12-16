#! /usr/bin/env python3

import abc


class BaseApptest:
    """
    An abstract base class that implements the apptest interface.

    When a concrete class is instatiated, the working directory must be
    in the same directory as the "rgt.input" file location.
    """

    __metaclass__ = abc.ABCMeta

    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    #                                                                 @
    # Special methods                                                 @
    #                                                                 @
    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@

    def __init__(self, name_of_application, name_of_subtest, local_path_to_tests, tag):

        self.__appName = name_of_application
        self.__testName = name_of_subtest
        self.__threadTag = (
            "<" + str(name_of_application) + "::" + str(name_of_subtest) + ">"
        )
        self.__localPathToTests = local_path_to_tests

    def __str__(self):
        tmp_string = "--\n"
        tmp_string += f"Application name: {self.__appName!s}\n"
        tmp_string += f"Subtest name: {self.__testName!s}\n"
        tmp_string += f"Local path to tests: {self.__localPathToTests!s}\n"
        tmp_string += "--\n"
        return tmp_string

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
    def get_name_of_application(self):
        return self.__appName

    def get_name_of_subtest(self):
        return self.__testName

    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    #                                                                 @
    # End of public methods.                                          @
    #                                                                 @
    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@

    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    #                                                                 @
    # Private methods.                                                @
    #                                                                 @
    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@

    @abc.abstractmethod
    def _start_test(self):
        return

    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
    #                                                                 @
    # End of private methods.                                         @
    #                                                                 @
    # @@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@


class BaseApptestError(Exception):
    """The base error class for this module."""

    @property
    @abc.abstractmethod
    def message(self):
        return
