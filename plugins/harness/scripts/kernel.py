from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import common
import project
from common import Refusal

ROLE = "kernel"


def state(root):
    copy = Path(root) / project.KERNEL_REL
    if not copy.is_file():
        return "absent"
    return "current" if copy.read_bytes() == project.KERNEL_PAGE.read_bytes() else "differs"


def write_copy(root):
    if state(root) == "current":
        return "current"
    copy = Path(root) / project.KERNEL_REL
    copy.parent.mkdir(parents=True, exist_ok=True)
    copy.write_bytes(project.KERNEL_PAGE.read_bytes())
    return "wrote"


def project_root(start):
    start = Path(start).resolve()
    for folder in (start, *start.parents):
        if (folder / "CLAUDE.md").is_file():
            return folder
    raise Refusal(f"no CLAUDE.md in {start} or above it")


def require_sections(root):
    missing = project.missing_sections(root / "CLAUDE.md")
    if missing:
        raise Refusal(f"{root / 'CLAUDE.md'} lacks the sections {', '.join(missing)}; nothing "
                      f"was written")


def main():
    arguments = argparse.ArgumentParser(prog="kernel.py", description="Refresh the project's "
                                        "kernel copy from the plugin's page and remove from "
                                        "its settings the permission rules the harness retired "
                                        "from its templates, add on Windows the py twin of each "
                                        "python3 plugin-call rule, or check the copy.")
    arguments.add_argument("--check", action="store_true",
                           help="write nothing; exit 1 when the copy is absent or differs")
    arguments.add_argument("--project", help="the project folder (default: here)")
    args = arguments.parse_args()
    if args.project and not (Path(args.project) / "CLAUDE.md").is_file():
        raise Refusal(f"no CLAUDE.md in {Path(args.project).resolve()}; nothing was written")
    root = project_root(args.project or os.getcwd())
    require_sections(root)
    copy = (root / project.KERNEL_REL).as_posix()
    if args.check:
        found = state(root)
        if found != "current":
            shown = "is absent" if found == "absent" else "differs from the plugin's page"
            raise Refusal(f"{copy} {shown}: run the kernel refresh call, kernel.py")
        common.say(ROLE, f"current: {copy}")
        return 0
    settings_path = root / project.SETTINGS_REL
    settings, retired = project.retire(project.load_json(settings_path)) \
        if settings_path.is_file() else ({}, [])
    settings, twins = project.twin_calls(settings)
    outcome = write_copy(root)
    if retired or twins:
        common.write_text(settings_path, project.dump_json(settings))
    for name, rule in retired:
        common.say(ROLE, f"retired from {settings_path.as_posix()} permissions.{name}: {rule}")
    for rule in twins:
        common.say(ROLE, f"added to {settings_path.as_posix()} permissions.allow: {rule}")
    common.say(ROLE, f"{'wrote' if outcome == 'wrote' else 'current, nothing written'}: {copy}")
    return 0


if __name__ == "__main__":
    sys.exit(common.guarded(ROLE, main))
