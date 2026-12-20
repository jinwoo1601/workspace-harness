"""The one place a work's record is read and changed: its id, its STATUS ## Current line, the
acts that move it from state to state, and the conditions read from its own trail rows."""

from __future__ import annotations

import argparse
import dataclasses
import datetime
import re
import sys
import time
from pathlib import Path

import common
import write
from common import Refusal

ROLE = "lifecycle"
SLOTS = (common.SYSTEM, common.MEMORY)
GIT_SLOTS = (common.MAIN,)
EPOCH_MS = int(datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc).timestamp() * 1000)
DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"
G0_ID = re.compile(r"\bid (w[0-9a-z]{6,12})\b")
CUT = re.compile(r"-(w[0-9a-z]{6,12})(?:-(\d+))?")
STOP = "stop"
NO_WORDS = "the start call, given no words"
CARRY_STAGES = ("design", "requirements")
TERMINAL = ("landed", "dropped")

# Each act names the states it moves a record from, None for a work with no record yet.
ACTS = {"start": (None,),
        "place": ("queued",),
        "launch": (None, "queued", "open", "building"),
        "land": ("open", "building"),
        "pr": ("open", "building"),
        "drop": common.LIVE,
        "carry": ("open",),
        "next": ("landed",),
        "session": common.LIVE,
        "options": common.LIVE,
        "close": common.STATES}


def base36(number):
    text = ""
    while True:
        number, digit = divmod(number, 36)
        text = DIGITS[digit] + text
        if not number:
            return text


def held_ids(project, trail_text):
    found = {work.id for work in records(project)}
    found |= set(G0_ID.findall(trail_text or ""))
    items = project.memory / "items"
    for path in sorted(items.glob("*.md")) if items.is_dir() else ():
        status = common.front_matter(common.read_text(path)).get("status", "")
        found.add(status.partition(" ")[2])
    return found


def mint(project, trail_text=None, also=()):
    # Minted under the landing lock, so no two mints of a project share a millisecond.
    taken = held_ids(project, trail_text) | set(also)
    stamp = int(time.time() * 1000) - EPOCH_MS
    while f"w{base36(stamp)}" in taken:
        stamp += 1
    return f"w{base36(stamp)}"


def records(project):
    works = common.current_works(project.status_text(), str(project.root / project.status_rel))
    return [work for work in works if work.started]


def by_id(project, ident):
    return next((work for work in records(project) if work.id == ident), None)


def live(project, name):
    return next((work for work in records(project) if work.name == name and work.live), None)


def named(project, name):
    return [work for work in records(project) if work.name == name]


def by_branch(project, branch):
    found = [work for work in records(project) if work.live and work.branch == branch]
    source = project.root / project.status_rel
    if not found:
        raise Refusal(f"no open work record in {source} names the branch {branch}")
    if len(found) > 1:
        raise Refusal(f"{len(found)} open work records in {source} name the branch {branch}")
    return found[0]


def require(project, name):
    found = live(project, name)
    if found is None:
        raise Refusal(f"no open work record in {project.root / project.status_rel} for {name}")
    return found


def place_name(name, ident, cut=1):
    return f"{name}-{ident}" + (f"-{cut}" if cut > 1 else "")


def name_of_place(folder):
    match = next((match for match in CUT.finditer(folder) if match.end() == len(folder)), None)
    return folder[:match.start()] if match else folder


def next_place(work):
    # Each landing is cut from a place of its own, so a landed branch is never cut again.
    if work.tree is None:
        return place_name(work.name, work.id)
    match = CUT.fullmatch(Path(work.tree).name[len(work.name):])
    return place_name(work.name, work.id, int(match[2] or 1) + 1 if match else 2)


def rows(path, ident, text=None):
    found = common.trail_rows(path, text)
    own = [index for index, row in enumerate(found)
           if row.phase == "G0" and ident in G0_ID.findall(row.decision)]
    if own:
        # The opening's rows just before it that name no work, such as a backlog row's copied G1
        # or G0 rows written before the call, are the work's own; an earlier work's end is not.
        first = own[0]
        while first and found[first - 1].phase in ("G0", "G1") \
                and not G0_ID.search(found[first - 1].decision):
            first -= 1
        return found[first:]
    # A trail from before ids: the work's rows begin at its last G0 row.
    last = [index for index, row in enumerate(found) if row.phase == "G0"]
    return found[last[-1]:] if last else found


def g0_decision(ident, stage, kind, items=()):
    named_items = f": items {', '.join(f'`{slug}`' for slug in items)}" if items else ""
    return f"id {ident}, stage {stage}, kind {kind}{named_items}"


def decision(row):
    return row.decision.strip().strip("`").strip()


def answered(after):
    return any(row.phase == "ruling" or row.phase == "build" and row.result == "launched"
               for row in after)


def blocked_row(own):
    reports = [index for index, row in enumerate(own) if row.phase == "report"]
    if not reports or not decision(own[reports[-1]]).startswith("BLOCKED - "):
        return None
    return None if answered(own[reports[-1] + 1:]) else own[reports[-1]]


def held_criteria(doc):
    if not doc.is_file():
        return []
    header, criteria = common.read_table(common.read_text(doc), doc.as_posix(),
                                         lambda cells: "Held" in cells)
    if header is None:
        return []
    column = "#" if "#" in header else header[0]
    return [criterion[column] for _, criterion in criteria
            if criterion["Held"].strip(" \t`.").lower() not in ("", "no", "-")]


def conditions_of(own, doc=None):
    found = []
    block = blocked_row(own)
    if block is not None:
        found.append("blocked")
        reason = decision(block)
        if doc is not None and any(re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", reason)
                                   for name in held_criteria(doc)):
            found.append("held")
    last = next((row for row in reversed(own) if row.phase != "report"), None)
    if last is not None and last.phase == STOP:
        found.append("stopped")
    return tuple(found)


def place_of(project, work):
    if not project.vc:
        return project.root
    return Path(work.tree) if work.tree else None


def trail_of(project, work):
    place = place_of(project, work)
    found = place / work.trail if place is not None and work.trail else None
    return found if found is not None and found.is_file() else project.root / work.trail


def own_rows(project, work):
    path = trail_of(project, work)
    return rows(path, work.id) if path.is_file() else []


def finished(work, own, rule, merged=False):
    # The one test of whether a work has ended: its record, else its own last report row.
    if work.state in TERMINAL:
        return work.state
    if merged:
        return "landed"
    reports = [row for row in own if row.phase == "report"]
    line = decision(reports[-1]) if reports else ""
    if line.startswith("FINISHED - ") and (rule != "local" or "; dropped; note " in line):
        return "reported"
    return None


def conditions(project, work):
    path = trail_of(project, work)
    if not path.is_file():
        return ()
    return conditions_of(rows(path, work.id), path.parent / "requirements.md")


def move(work, act, **changes):
    if (work.state if work.started else None) not in ACTS[act]:
        raise Refusal(f"{work.name} ({work.id or 'no record'}) is {work.state or 'unrecorded'}: "
                      f"the act {act} moves a work from {', '.join(map(str, ACTS[act]))}")
    return dataclasses.replace(work, **changes)


def edit(work):
    common.parse_work(work.line())
    return write.Edit("record", (work.id, work.line()))


def removal(work):
    return write.Edit("record", (work.id, None))


def put(project, works, message, edits=(), day=None):
    # The one write of record lines: through the memory write call, under the caller's lock.
    changes = [edit(work) for work in works]
    return write.apply(project, [*edits, *changes], message, day)


def carry(project, name, stage, said):
    work = require(project, name)
    if work.stage != "explore":
        raise Refusal(f"{name} is at {work.stage}: only an explore is carried on")
    work = move(work, "carry", stage=stage)
    place = place_of(project, work)
    trail = place / work.trail
    common.append_row(trail, "stage", f"carried {name} on into {stage} under {work.id}, in its "
                      f"tree and session", said, "the human's words", "carried")
    if project.vc:
        project.vc.commit(project, place, f"{name}: carried on into {stage}", [work.trail])
    with common.landing_lock(project, ROLE, f"carry {name}"):
        put(project, [work], f"memory: carry {name} on into {stage}")
    common.say(ROLE, f"{name} carried on into {stage} under {work.id}, its tree and session kept")


def main():
    arguments = argparse.ArgumentParser(prog="lifecycle.py", description="On the human's word, "
                                        "carry an open explore on into design or requirements "
                                        "under its id, keeping its tree and session, with no "
                                        "landing between; its trail records the move.")
    arguments.add_argument("--project", default=".", help="a folder of the project (default: here)")
    arguments.add_argument("--carry", required=True, metavar="NAME", help="the explore's name")
    arguments.add_argument("--stage", required=True, choices=CARRY_STAGES)
    arguments.add_argument("--said", required=True, help="the human's words, verbatim")
    args = arguments.parse_args()
    if not args.said.strip():
        raise Refusal("--said needs the human's words")
    project = common.open_project(args.project, SLOTS, GIT_SLOTS)
    carry(project, args.carry, args.stage, args.said.strip())


if __name__ == "__main__":
    sys.exit(common.guarded(ROLE, main))
