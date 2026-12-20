from __future__ import annotations

import argparse
import dataclasses
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import common
import lifecycle
import state
import vc
import vc_git
from common import Refusal

ROLE = "report"
SLOTS = (common.SYSTEM, common.MEMORY, common.LANDING_RULE, common.DESIGN_DOCS,
         common.REQUIREMENTS)
GIT_SLOTS = (common.MAIN,)
FORGE_TIMEOUT = 60
TOLD = "revive-told"
TRAIL = common.TRAIL
NAME = common.SLUG.pattern
LANDED_BY_LAND = "landed by land"
LOCAL_ROW = re.compile(rf"FINISHED - (?P<name>{NAME}); {LANDED_BY_LAND}; note (?P<note>.+)")
LANDED = r"FINISHED - (?P<name>{name}); (?P<how>landed (?P<commit>{change})); note (?P<note>.+)"
GRAMMAR = {"forge": re.compile(rf"FINISHED - (?P<name>{NAME}); (?P<how>pr (?P<url>\S+)); "
                               rf"note (?P<note>.+)"),
           "none": re.compile(rf"FINISHED - (?P<name>{NAME}); (?P<how>done in place); "
                              rf"note (?P<note>.+)"),
           "dropped": re.compile(rf"FINISHED - (?P<name>{NAME}); (?P<how>dropped); "
                                 rf"note (?P<note>.+)"),
           "blocked": re.compile(rf"BLOCKED - (?P<name>{NAME}); (?P<reason>.+); "
                                 rf"write-up (?P<path>.+)")}


@dataclasses.dataclass(frozen=True)
class Line:
    text: str
    rule: str
    fields: dict


def known_changes():
    try:
        return f"{vc_git.CHANGE}|{vc.side('plastic').CHANGE}"
    except Refusal:
        return None


def parse(text, project=None, change=None):
    if change is None:
        change = project.vc.CHANGE if project is not None and project.vc else vc_git.CHANGE
    local = re.compile(LANDED.format(name=NAME, change=change))
    found = [(rule, pattern.fullmatch(text)) for rule, pattern in
             (("local", local), *GRAMMAR.items())]
    found = [(rule, match) for rule, match in found if match]
    return Line(text, found[0][0], found[0][1].groupdict()) if len(found) == 1 else None


def decision_line(row):
    return row.decision.strip().strip("`").strip()


def local_key(name, note):
    return f"FINISHED - {name}; {LANDED_BY_LAND}; note {note}"


def named_rels(root, base, wanted, absent=lambda path: False):
    # A slot such as "design-docs/<domain>/" nests each work's folder at any depth below its base.
    top = root / base if base else root
    found = []
    for folder, names, files in os.walk(top):
        here = Path(folder)
        names[:] = sorted(name for name in names if not absent(here / name))
        if wanted in files and here != top:
            found.append(here.relative_to(root).as_posix() + f"/{wanted}")
    return found


def blob_texts(output, count):
    texts, at = [], 0
    for _ in range(count):
        end = output.find(b"\n", at)
        if end < 0:
            return texts + [None] * (count - len(texts))
        header, at = output[at:end].split(b" "), end + 1
        if len(header) != 3 or not header[2].isdigit():
            texts.append(None)
            continue
        size = int(header[2])
        body = output[at:at + size].decode("utf-8", "replace").replace("\r\n", "\n")
        texts.append(body if header[1] == b"blob" else None)
        at += size + 1
    return texts


class GitView:
    def __init__(self, root, ref, label):
        self.root, self.ref, self.label = root, ref, label

    def text(self, rel):
        result = common.run_git(self.root, "cat-file", "blob", f"{self.ref}:{rel}")
        return result.stdout.replace("\r\n", "\n") if result.returncode == 0 else None

    def rels(self, base, name):
        listed = common.run_git(self.root, "ls-tree", "-r", "-z", "--name-only", self.ref,
                                *(["--", base] if base else []))
        prefix = f"{base}/" if base else ""
        return [rel for rel in listed.stdout.split("\0") if rel.startswith(prefix)
                and rel[len(prefix):].count("/") >= 1 and rel.endswith(f"/{name}")] \
            if listed.returncode == 0 else []

    def trails(self, base):
        rels = self.rels(base, TRAIL)
        if not rels:
            return []
        request = "".join(f"{self.ref}:{rel}\n" for rel in rels).encode("utf-8")
        try:
            result = subprocess.run(["git", "-C", str(self.root), "cat-file", "--batch"],
                                    input=request, capture_output=True)
        except FileNotFoundError:
            raise Refusal("git not found") from None
        return [(rel, text) for rel, text in zip(rels, blob_texts(result.stdout, len(rels)))
                if text is not None]

    def where(self, rel):
        return f"{self.label}:{rel}"


class FolderView:
    def __init__(self, root):
        self.root = root

    def text(self, rel):
        path = self.root / rel
        return common.read_text(path) if path.is_file() else None

    def rels(self, base, name):
        return named_rels(self.root, base, name)

    def trails(self, base):
        found = []
        for rel in self.rels(base, TRAIL):
            try:
                found.append((rel, (self.root / rel).read_bytes().decode("utf-8", "replace")
                              .replace("\r\n", "\n")))
            except OSError:
                continue
        return found

    def where(self, rel):
        return (self.root / rel).as_posix()


def main_view(project):
    if project.vc:
        return project.vc.view(project)
    return FolderView(project.root)


def last_row(view, rel):
    text = view.text(rel)
    rows = common.trail_rows(view.where(rel), text) if text is not None else []
    return rows[-1] if rows else None


def pull_request(url, fields):
    argv = common.tool_argv("HARNESS_FORGE", "gh")
    if argv is None:
        return None
    try:
        result = subprocess.run(argv + ["pr", "view", url, "--json", fields], capture_output=True,
                                text=True, encoding="utf-8", errors="replace",
                                stdin=subprocess.DEVNULL, timeout=FORGE_TIMEOUT)
        found = json.loads(result.stdout) if result.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    return found if isinstance(found, dict) else None


class Told:
    # A notice is said once until it changes, kept by the work's id and the notice's slot.
    def __init__(self, project, idents=None):
        self.path = project.state_store(TOLD)
        self.last = common.read_json(self.path, {})
        self.now = {}
        self.only = idents

    def tell(self, role, work, notice, slot="session"):
        key, text = notice
        self.now[f"{work.id} {slot}"] = key
        if self.last.get(f"{work.id} {slot}") != key:
            common.say(role, text)

    def keep(self):
        kept = {slot: key for slot, key in self.last.items()
                if self.only is not None and slot.split(" ", 1)[0] not in self.only}
        common.write_json(self.path, {**kept, **self.now})


def blocked_notice(work, row):
    decision = decision_line(row)
    line = GRAMMAR["blocked"].fullmatch(decision)
    text = f"{work.name} blocked: {line['reason']}; write-up {line['path']}" if line \
        else f"{work.name} blocked: {decision}"
    return decision, text


def handle(project, line):
    name = line.fields["name"]
    if line.rule == "blocked":
        common.say(ROLE, f"{name} blocked: {line.fields['reason']}; write-up {line.fields['path']}")
        told = Told(project, None)
        for work in (work for work in lifecycle.named(project, name) if work.live):
            told.now[f"{work.id} blocked"] = line.text
        told.last.update(told.now)
        common.write_json(told.path, told.last)
        return 0
    before = lifecycle.named(project, name)
    if not before:
        common.say(ROLE, f"{name} already closed: no record holds it")
        return 0
    import close  # close reads this module's grammar and views
    closed, refused = close.close_all(project, ROLE, {name})
    if closed:
        state.start_queued(project)
    elif not refused:
        for work in lifecycle.named(project, name):
            waits = f"; its pull request {work.pr} waits for the merge, which the tick sees" \
                if work.pr else ""
            common.say(ROLE, f"{name} not closed: its record {work.id} is {work.state}, neither "
                             f"landed nor dropped{waits}")
    return 1 if refused else 0


def main():
    arguments = argparse.ArgumentParser(prog="report.py", description="Take a FINISHED line as "
                                        "the prompt to close its work from the work's record: "
                                        "a landed or dropped record runs the one close path, a "
                                        "forge's merged pull request or a done-in-place report "
                                        "row first marks the record landed, and a live record "
                                        "closes nothing and says why; or relay a BLOCKED line.")
    arguments.add_argument("--line", required=True, help="the FINISHED or BLOCKED line")
    arguments.add_argument("--project", default=".", help="a folder of the project (default: here)")
    args = arguments.parse_args()
    change = known_changes()
    if change is not None and parse(args.line.strip(), change=change) is None:
        raise Refusal(f"not a FINISHED or BLOCKED line: {args.line}")
    project = common.open_project(args.project, SLOTS, GIT_SLOTS)
    line = parse(args.line.strip(), project)
    if line is None:
        raise Refusal(f"not a FINISHED or BLOCKED line: {args.line}")
    return handle(project, line)


if __name__ == "__main__":
    sys.exit(common.guarded(ROLE, main))
