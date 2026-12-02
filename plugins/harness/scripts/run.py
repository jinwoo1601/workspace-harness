import argparse
import subprocess
import sys

import common
from common import Refusal

ROLE = "run"


def main():
    arguments = argparse.ArgumentParser(prog="run.py", description="Run a heavy command under "
                                        "one of the machine's heavy slots; a lone argument "
                                        "holding a space runs through the shell.")
    arguments.add_argument("command", nargs=argparse.REMAINDER,
                           help="the command and its arguments, after -- where it starts with -")
    args = arguments.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        arguments.error("no command given")
    shell = len(command) == 1 and " " in command[0]
    with common.heavy_slot(ROLE, f"run {subprocess.list2cmdline(command)}") as env:
        try:
            code = subprocess.run(command[0] if shell else command, shell=shell,
                                  env=env).returncode
        except OSError as error:
            raise Refusal(f"cannot run {command[0]}: {error.strerror or error}") from None
    common.say(ROLE, f"exit {code}")
    return code if code >= 0 else 128 - code


if __name__ == "__main__":
    sys.exit(common.guarded(ROLE, main))
