# Python system imports

from oth.config import get_config
from oth.libraries.output_hub import oh

# Local package imports
from .linux_x86_64 import Linux_x86_64


class MachineFactory:
    def __init__(self):
        return

    @staticmethod
    def create_machine(app_subtest, separate_build_stdio=False):

        oth_machine_name = get_config().machine_name
        oth_machine_type = get_config().machine_type
        oth_scheduler = get_config().scheduler_type

        message = f"Creating machine {oth_machine_name}: Type = {oth_machine_type} ; Scheduler = {oth_scheduler}"
        oh.log_info(message)

        tmp_machine = None
        if oth_machine_type == "linux_x86_64":
            tmp_machine = Linux_x86_64(
                name=oth_machine_name,
                scheduler=oth_scheduler,
                separate_build_stdio=separate_build_stdio,
                apptest=app_subtest,
            )
        else:
            raise ValueError(f"Invalid machine type: {oth_machine_type}")

        return tmp_machine
