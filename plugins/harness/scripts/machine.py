from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from pathlib import Path

import common
import project
from common import Refusal

ROLE = "machine"
MARKETPLACES = ["plugin", "marketplace", "list", "--json"]
PLUGINS = ["plugin", "list", "--json"]
MODEL_FILE = Path("rules") / "pstack-models.md"
UNFOUND_SOURCE = f"<the folder or repository holding the {project.MARKETPLACE} marketplace>"


@dataclasses.dataclass(frozen=True)
class Item:
    state: str
    name: str
    detail: str
    fix: str = ""

    def line(self):
        return f"{self.state} {self.name}: {self.detail}" + (f"; fix: {self.fix}" if self.fix
                                                             else "")


def listing(args, cwd):
    shown = f"claude {' '.join(args)}"
    result = common.run_claude(args, cwd=str(cwd))
    if result is None:
        raise Refusal("Claude Code's CLI is not found: install Claude Code, or set "
                      "HARNESS_CLAUDE to its command")
    if result.returncode:
        raise Refusal(f"{shown} failed: {common.last_line(result.stderr, result.stdout)}")
    try:
        value = json.loads(result.stdout)
    except ValueError:
        raise Refusal(f"{shown}: its output is not JSON") from None
    if not isinstance(value, list):
        raise Refusal(f"{shown}: its output is not a JSON list")
    return [entry for entry in value if isinstance(entry, dict)]


def harness_source():
    try:
        return project.marketplace_argument(project.find_marketplace().source)
    except Refusal:
        return UNFOUND_SOURCE


def new_project_folder():
    try:
        marketplace = project.find_marketplace()
    except Refusal:
        return []
    source = marketplace.source
    if not isinstance(source, dict) or source.get("source") != "directory":
        return []
    return [Item("ok", "new-project folder", f"{marketplace.root.as_posix()}/<Name>")]


def items(marketplaces, plugins):
    known = {entry.get("name") for entry in marketplaces}
    pstack_source = project.marketplace_argument(project.PSTACK_SOURCE)
    found = []
    name = f"{project.MARKETPLACE} marketplace"
    found.append(Item("ok", name, "known") if project.MARKETPLACE in known else
                 Item("missing", name, "not known to Claude Code",
                      f"claude plugin marketplace add {harness_source()}"))
    name = f"{project.PSTACK_MARKETPLACE} marketplace"
    found.append(Item("ok", name, "known") if project.PSTACK_MARKETPLACE in known else
                 Item("missing", name, "not known to Claude Code",
                      f"claude plugin marketplace add {pstack_source}"))
    versions = sorted({str(entry.get("version")) for entry in plugins
                       if entry.get("id") == project.PSTACK_ID})
    install = f"claude plugin install {project.PSTACK_ID}"
    if project.PSTACK_PIN in versions:
        found.append(Item("ok", "pstack", f"{project.PSTACK_ID} {project.PSTACK_PIN}, the pin"))
    elif versions:
        found.append(Item("mismatch", "pstack",
                          f"{project.PSTACK_ID} {', '.join(versions)} installed, the pin is "
                          f"{project.PSTACK_PIN}; moving the pin is the human's (design.md §6 "
                          f"item 5)",
                          f"claude plugin marketplace remove {project.PSTACK_MARKETPLACE}, then "
                          f"claude plugin marketplace add {pstack_source}, then {install}"))
    else:
        found.append(Item("missing", "pstack", f"{project.PSTACK_ID} not installed", install))
    model_file = project.config_dir() / MODEL_FILE
    found.append(Item("ok", "pstack model file", model_file.as_posix()) if model_file.is_file()
                 else Item("missing", "pstack model file", f"no {model_file.as_posix()}",
                           "the skill /pstack:setup-pstack"))
    return found + new_project_folder()


def main():
    arguments = argparse.ArgumentParser(prog="machine.py", description="Report the machine's "
                                        "harness setup and the command that fixes each gap; "
                                        "writes nothing.")
    arguments.add_argument("--project", default=".", help="the folder the CLI runs in "
                           "(default: here)")
    args = arguments.parse_args()
    cwd = Path(args.project).resolve()
    if not cwd.is_dir():
        raise Refusal(f"project {cwd}: not a folder")
    found = items(listing(MARKETPLACES, cwd), listing(PLUGINS, cwd))
    for item in found:
        common.say(ROLE, item.line())
    gaps = sum(item.state != "ok" for item in found)
    common.say(ROLE, f"{gaps} to fix" if gaps else "ready")
    return 1 if gaps else 0


if __name__ == "__main__":
    sys.exit(common.guarded(ROLE, main))
