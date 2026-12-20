"""The one-time record migration for a 2.x project with works in flight: each started line, each
queued work and each landed work not yet handled gets a record with an id of its own, and the
items, the machine queue and the build count are rekeyed by id. No trail is rewritten."""

from __future__ import annotations

import argparse
import dataclasses
import datetime
import json
import re
import sys
import time
from pathlib import Path, PurePosixPath

import common
import lifecycle
import report
import write
from common import Refusal

ROLE = "migrate-records"
HANDLED_STORE = "reports"
SLOTS = (common.SYSTEM, common.MEMORY, common.LANDING_RULE, common.DESIGN_DOCS,
         common.REQUIREMENTS)
GIT_SLOTS = (common.MAIN,)
OLD_FIELDS = ("entry", "kind", "branch", "tree", "trail", "session")
KIND = re.compile(r"\bkind (development|not)\b")
ID_TOKEN = re.compile(r"\b(w[0-9a-z]{6,12})\b")


@dataclasses.dataclass
class Plan:
    status: str
    items: list = dataclasses.field(default_factory=list)
    said: list = dataclasses.field(default_factory=list)
    queue: list | None = None
    builds: dict | None = None
    old_queue: bool = False


class Mint:
    def __init__(self, taken):
        self.taken = set(taken)
        self.stamp = int(time.time() * 1000) - lifecycle.EPOCH_MS

    def __call__(self):
        while f"w{lifecycle.base36(self.stamp)}" in self.taken:
            self.stamp += 1
        found = f"w{lifecycle.base36(self.stamp)}"
        self.taken.add(found)
        return found


def old_work(line):
    # The 2.x started line, read here alone: entry, kind, branch, tree, trail, session, options.
    match = common.ENTRY_KEY.match(line)
    rest = line[match.end():].strip() if match else ""
    if not common.OLD_START.match(rest):
        return None
    segments = rest.split(" · ")
    pairs = [segment.partition(" ") for segment in segments]
    values = {field: value for field, _, value in pairs}
    if any(not values.get(field) for field in OLD_FIELDS):
        raise Refusal(f"{line}: a 2.x started line holds {', '.join(OLD_FIELDS)}")
    return {"name": common.line_key(line), "entry": values["entry"], "kind": values["kind"],
            "branch": None if values["branch"] == "none" else values["branch"],
            "tree": None if values["tree"] == "none" else values["tree"],
            "trail": values["trail"], "session": values["session"],
            "model": values.get(common.MODEL_FIELD),
            "chrome": values.get(common.CHROME_FIELD) == common.CHROME_ON}


def place_of(project, old):
    if not project.vc:
        return project.root
    return Path(old["tree"]) if old["tree"] else None


def last_report(path):
    try:
        rows = common.trail_rows(path) if path is not None and path.is_file() else []
    except Refusal:
        return None
    reports = [row for row in rows if row.phase == "report"]
    return report.parse(report.decision_line(reports[-1])) if reports else None


def inferred(project, old):
    # The old readers' stage and state, decided once: a contract beside the trail is a build.
    place = place_of(project, old)
    folder = PurePosixPath(old["trail"]).parent
    built = place is not None and (place / folder / "contract.md").is_file()
    stage = "build" if old["entry"] in ("requirements", "build") and built else old["entry"]
    line = last_report(place / old["trail"] if place is not None else None)
    pr = line.fields["url"] if line is not None and line.rule == "forge" else None
    return stage, "building" if stage == "build" else "open", pr


def taken_ids(project, text):
    found = set(ID_TOKEN.findall(text))
    items = project.memory / "items"
    for path in sorted(items.glob("*.md")) if items.is_dir() else ():
        found.add(common.front_matter(common.read_text(path)).get("status", "").partition(" ")[2])
    return found


def rekeyed_items(project, names):
    edits = []
    items = project.memory / "items"
    for path in sorted(items.glob("*.md")) if items.is_dir() else ():
        status = common.front_matter(common.read_text(path)).get("status", "")
        taker = status[len("taken "):] if status.startswith("taken ") else None
        if taker in names:
            edits += [write.Edit("open-item", (path.stem,)),
                      write.Edit("take-item", (path.stem, names[taker]))]
    return edits


def git_change(project, name):
    prefix = common.LANDED_SUBJECT.format(name=name, change="")
    subject = re.compile(re.escape(prefix) + f"({project.vc.CHANGE})")
    subjects = common.git(project.root, "log", "--format=%s", "--fixed-strings",
                          f"--grep={prefix}", f"refs/heads/{project.main}")
    return next((match[1] for match in map(subject.fullmatch, subjects.splitlines()) if match),
                None)


def plastic_change(project, rel):
    side = project.vc
    rows = side.changesets(project.root, project.main)
    parents = {number: parent for number, parent, _ in rows}
    found = side.head_row(rows, project.main)
    number = found[0] if found else None
    wanted = side.path_key(rel)
    while number is not None and parents.get(number, "-1") != "-1":
        parent = parents[number]
        changed = side.plastic.changed_paths(project.root, parent, number)
        if wanted in {side.path_key(path) for path in changed}:
            return f"cs:{number}"
        number = parent if parent in parents else None
    return None


def landed_change(project, name, rel):
    return git_change(project, name) if project.git else plastic_change(project, rel)


def handled(project):
    # The 2.x close's store of the report lines it handled, keyed by the line; read only here.
    try:
        found = json.loads(project.state_store(HANDLED_STORE).read_bytes().decode("utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def base_of(project, slot):
    return project.facts.need(slot).split("<", 1)[0].strip("/")


def unhandled_landings(project, names):
    # A landing before ids whose report the main session never handled gets a landed record,
    # so the close runs on it once.
    if not project.vc:
        return []
    view = report.main_view(project)
    done = handled(project)
    found, seen = [], set()
    for slot, stage in ((common.REQUIREMENTS, "build"), (common.DESIGN_DOCS, "design")):
        if not project.facts.values.get(slot):
            continue
        for rel, text in view.trails(base_of(project, slot)):
            if rel in seen:
                continue
            seen.add(rel)
            try:
                rows = common.trail_rows(view.where(rel), text)
            except Refusal:
                continue
            last = rows[-1] if rows else None
            local = report.LOCAL_ROW.fullmatch(report.decision_line(last)) \
                if last is not None and last.phase == "report" else None
            if local is None or report.decision_line(last) in done or local["name"] in names:
                continue
            kind = next((match[1] for match in (KIND.search(row.decision) for row in rows
                                                if row.phase == "G0") if match), "development")
            found.append((local["name"], stage, kind, rel))
    return found


def plan(project, mint):
    source = str(project.root / project.status_rel)
    text = project.status_text()
    lines = text.split("\n")
    start, end = common.current_span(lines, source)
    names, works, said = {}, [], []
    for index in range(start, end):
        old = old_work(lines[index]) if lines[index].startswith("- ") else None
        if old is None:
            continue
        stage, state, pr = inferred(project, old)
        work = common.Work(old["name"], id=mint(), stage=stage, state=state, kind=old["kind"],
                           branch=old["branch"], tree=old["tree"], trail=old["trail"],
                           session=old["session"], pr=pr, model=old["model"],
                           chrome=old["chrome"])
        lines[index] = work.line()
        names[work.name] = work.id
        works.append(work)
        said.append(f"{work.name}: record {work.id} ({stage}, {state}"
                    f"{', pr ' + pr if pr else ''})")
    current = {work.name: work for work in common.current_works("\n".join(lines), source)
               if work.started}
    queue, raw_queue, old_queue = queue_plan(project, current, names, works, mint, said)
    for name, stage, kind, rel in unhandled_landings(project, set(current) | set(names)):
        change = landed_change(project, name, rel)
        if change is None:
            said.append(f"{name}: its landing is not found on {project.main}, so no record")
            continue
        work = common.Work(name, id=mint(), stage=stage, state="landed", kind=kind, trail=rel,
                           at=project.vc.short(change))
        names[name] = work.id
        works.append(work)
        said.append(f"{name}: landed record {work.id} at {work.at}, for its close")
    status = "\n".join(lines)
    for work in works:
        if work.line() not in status:
            status = common.change_current(status, None, work.line(), datetime.date.today(),
                                           source, work.id)
    builds = builds_plan(project, {**names, **{work.name: work.id for work in current.values()
                                               if work.live}})
    return Plan(status, rekeyed_items(project, names), said, queue if raw_queue else None,
                builds, old_queue)


def queue_plan(project, current, names, works, mint, said):
    raw = common.read_json(common.queue_store(), [])
    old = common.read_json(project.old_queue_store, []) if project.old_queue_store.exists() else []
    entries, changed = [], False
    for found in raw + [dict(entry, project=project.root.as_posix(), hash=project.root_hash)
                        for entry in old if isinstance(entry, dict)]:
        if not isinstance(found, dict):
            continue
        if found.get("hash") != project.root_hash or found.get("id"):
            entries.append(found)
            continue
        changed = True
        name = found.get("name")
        live = current.get(name) if current.get(name) and current[name].live else None
        ident = live.id if live is not None else names.get(name)
        if ident is None:
            ident = mint()
            work = common.Work(name, id=ident, stage=found.get("entry") or "requirements",
                               state="queued", kind=found.get("kind") or "development",
                               trail=found.get("trail"), model=found.get("model"),
                               chrome=found.get("chrome") == common.CHROME_ON)
            works.append(work)
            said.append(f"{name}: queued record {ident}")
        names.setdefault(name, ident)
        entries.append(dict(found, id=ident))
    return entries, changed or bool(old), bool(old)


def builds_plan(project, ids):
    raw = common.read_json(common.builds_store(), {})
    fresh, changed = {}, False
    for key, record in raw.items():
        if not isinstance(record, dict) or record.get("project") != project.root.as_posix() \
                or record.get("id"):
            fresh[key] = record
            continue
        changed = True
        ident = ids.get(record.get("name"))
        if ident is not None:
            fresh[common.build_key(project, ident)] = dict(record, id=ident)
    return fresh if changed else None


def run(project):
    held = common.lock_state(project.lander_lock)
    if held is not None:
        raise Refusal(f"a landing is under way ({held}): run the migration once it ends")
    with common.landing_lock(project, ROLE, "migrate the work records"), \
            common.build_lock(ROLE, "migrate the work records"):
        source = str(project.root / project.status_rel)
        mint = Mint(taken_ids(project, project.status_text()))
        found = plan(project, mint)
        edits = [write.Edit("status", (), found.status, source)] + found.items
        _, changed = write.apply(project, edits, "memory: migrate the work records to ids")
        if found.queue is not None:
            common.write_json(common.queue_store(), found.queue)
        if found.old_queue:
            project.old_queue_store.unlink(missing_ok=True)
        if found.builds is not None:
            common.write_json(common.builds_store(), found.builds)
    for text in found.said:
        common.say(ROLE, text)
    if not changed and found.queue is None and found.builds is None:
        common.say(ROLE, "no change: every work already has its record")
    else:
        common.say(ROLE, f"migrated: {len(found.said)} works, {len(found.items) // 2} items "
                         f"rekeyed by id")


def main():
    arguments = argparse.ArgumentParser(prog="migrate_records.py", description="Once per 2.x "
                                        "project with works in flight: give each STATUS started "
                                        "line, queued work and landed work not yet handled a "
                                        "record with a new id, rekey items, the machine queue "
                                        "and the build count by id, and rewrite no trail. A "
                                        "second run changes nothing.")
    arguments.add_argument("--project", default=".", help="a folder of the project (default: here)")
    args = arguments.parse_args()
    run(common.open_project(args.project, SLOTS, GIT_SLOTS))


if __name__ == "__main__":
    sys.exit(common.guarded(ROLE, main))
