from __future__ import annotations

import dataclasses
import json
import os
import shutil
import sys
from pathlib import Path

import common

KERNEL_REL = Path(".claude") / "rules" / "CONSTITUTION.md"


@dataclasses.dataclass(frozen=True)
class HarnessProject:
    root: Path
    place: Path
    facts: common.Facts
    system: str | None
    common_dir: Path | None


def read_payload():
    payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("the hook input is not a JSON object")
    return payload


def start_folder(payload):
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd:
        return cwd
    return os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()


def located(start):
    if shutil.which("git") is None:
        return None
    result = common.run_git(Path(start).resolve(), "rev-parse", "--path-format=absolute",
                            "--show-toplevel", "--git-common-dir")
    lines = result.stdout.strip().split("\n")
    if result.returncode or len(lines) != 2 or not all(lines):
        return None
    place, common_dir = Path(lines[0]), Path(lines[1])
    if common_dir.name != ".git" or not common_dir.is_dir():
        return None
    return common_dir.parent, place, common_dir


def toplevel(start):
    if shutil.which("git") is None:
        return None
    result = common.run_git(start, "rev-parse", "--show-toplevel")
    found = result.stdout.strip()
    return Path(found) if result.returncode == 0 and found else None


def section_headers(text):
    return {line[3:].strip() for line in text.split("\n") if line.startswith("## ")}


def harness_project(start):
    git_owned = common.inside_git(Path(start).resolve())
    found = located(start) if git_owned else None
    if found is not None:
        root, place, common_dir = found
    else:
        try:
            root, common_dir = common.find_root(start)
        except common.Refusal:
            return None
        place = (toplevel(start) if git_owned else None) or root
    claude_md = place / "CLAUDE.md" if (place / "CLAUDE.md").is_file() else root / "CLAUDE.md"
    try:
        text = common.read_text(claude_md) if claude_md.is_file() else ""
    except common.Refusal:
        text = None
    marked = text is not None and bool(section_headers(text) & set(common.SECTIONS))
    if not marked and not (place / KERNEL_REL).is_file():
        return None
    facts = common.read_facts(claude_md) if marked else common.Facts(claude_md, {})
    return HarnessProject(root, place, facts, facts.values.get(common.SYSTEM) or None, common_dir)


def decision(kind, reason):
    return json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                              "permissionDecision": kind,
                                              "permissionDecisionReason": reason}})


def deny(reason):
    return decision("deny", reason)


def ask(reason):
    return decision("ask", reason)


def unchecked(role, error):
    return json.dumps({"systemMessage": f"{role}: internal error ({type(error).__name__}: "
                                        f"{error}); the call was not checked"})


def run_hook(role, decide, guard):
    try:
        text = decide(read_payload())
    except Exception as error:
        text = unchecked(role, error) if guard else None
    if text:
        try:
            sys.stdout.write(text + "\n")
            sys.stdout.flush()
        except Exception:
            pass
    return 0
