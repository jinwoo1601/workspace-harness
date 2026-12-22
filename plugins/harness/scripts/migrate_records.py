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
MESSAGE = "memory: migrate the work records to ids"
MARK = "the work records"
MARKED = re.compile(rf"^# \d{{4}}-\d{{2}}-\d{{2}} - {ROLE} - {MARK}$", re.MULTILINE)
RECORD_DIFF = "[*][*]: id w[0-9a-z]"


@dataclasses.dataclass
class Plan:
    status: str
    items: list = dataclasses.field(default_factory=list)
    said: list = dataclasses.field(default_factory=list)
    named: list = dataclasses.field(default_factory=list)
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


def main_changesets(project):
    # The main branch's changesets, newest first, each with the paths it changed.
    side = project.vc
    rows = side.changesets(project.root, project.main)
    parents = {number: parent for number, parent, _ in rows}
    found = side.head_row(rows, project.main)
    number = found[0] if found else None
    while number is not None and parents.get(number, "-1") != "-1":
        parent = parents[number]
        changed = side.plastic.changed_paths(project.root, parent, number)
        yield f"cs:{number}", {side.path_key(path) for path in changed}
        number = parent if parent in parents else None


def plastic_change(project, rel):
    wanted = project.vc.path_key(rel)
    return next((change for change, changed in main_changesets(project) if wanted in changed),
                None)


def landed_change(project, name, rel):
    return git_change(project, name) if project.git else plastic_change(project, rel)


def holds_records(text):
    for line in text.split("\n"):
        match = common.ENTRY_KEY.match(line)
        if match and common.RECORD_START.match(line[match.end():].strip()):
            return True
    return False


def records_since(project, change):
    # Whether STATUS on the main branch held a record with an id at any change after this one.
    status = project.status_rel.as_posix()
    if project.git:
        return bool(common.git(project.root, "log", "-1", "--format=%H", f"-G{RECORD_DIFF}",
                               f"{change}..refs/heads/{project.main}", "--", status))
    wanted = project.vc.path_key(status)
    for found, changed in main_changesets(project):
        if found == change:
            return False
        if wanted in changed:
            data = project.vc.plastic.bytes_at(project.root / status, found[3:], project.root)
            if data is not None and holds_records(data.decode("utf-8", "replace")):
                return True
    return False


def traced(texts, name, note):
    # The 2.x close left a trace in memory only where it filed a follow-up or closed an item.
    heading = re.compile(rf"^# \d{{4}}-\d{{2}}-\d{{2}} - report - {re.escape(name)} items$",
                         re.MULTILINE)
    return any(f"From {note} of {name}." in text or heading.search(text) for text in texts)


def moment(text):
    try:
        # The 2.x store writes a trailing Z, which fromisoformat reads only from Python 3.11.
        found = datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError):
        return None
    return found if found.tzinfo else None


def landed_at(project, change):
    if project.git:
        return moment(common.git(project.root, "log", "-1", "--format=%cI", change))
    rows = project.vc.changesets(project.root, project.main)
    return moment(next((date for number, _, date in rows if f"cs:{number}" == change), None))


def untold(project, change, done):
    # Why nothing can tell that no close handled this landing, or None where it can be told.
    if records_since(project, change):
        return "STATUS has held records since"
    newest = max(filter(None, map(moment, done.values())), default=None)
    if newest is None:
        return "this machine holds no 2.x store of the landings its main session handled"
    landed = landed_at(project, change)
    if landed is None or landed <= newest:
        return "it is older than the newest landing this machine's 2.x store holds as handled"
    return None


def migrated_before(project):
    # This call's dated-note entry, or on git its commit on the main branch: 0.6.0 wrote no entry.
    notes = sorted(project.memory.glob("*.md")) if project.memory.is_dir() else []
    if any(MARKED.search(common.read_text(path)) for path in notes):
        return True
    return bool(project.git and common.git(project.root, "log", "-1", "--format=%H",
                                           "--fixed-strings", f"--grep={MESSAGE}",
                                           f"refs/heads/{project.main}"))


def handled(project):
    # The 2.x close's store of the report lines it handled, keyed by the line; read only here.
    try:
        found = json.loads(project.state_store(HANDLED_STORE).read_bytes().decode("utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def base_of(project, slot):
    return project.facts.need(slot).split("<", 1)[0].strip("/")


def unhandled_landings(project, names, done):
    # A landing before ids whose report the main session never handled gets a landed record,
    # so the close runs on it once.
    if not project.vc:
        return []
    view = report.main_view(project)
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
            if any(row.phase == "G0" and lifecycle.G0_ID.search(row.decision) for row in rows):
                # A work started under ids had its record from its start: no landing before ids.
                continue
            last = rows[-1] if rows else None
            local = report.LOCAL_ROW.fullmatch(report.decision_line(last)) \
                if last is not None and last.phase == "report" else None
            if local is None or report.decision_line(last) in done or local["name"] in names:
                continue
            kind = next((match[1] for match in (KIND.search(row.decision) for row in rows
                                                if row.phase == "G0") if match), "development")
            found.append((local["name"], stage, kind, rel, local["note"]))
    return found


def plan(project, mint):
    source = str(project.root / project.status_rel)
    text = project.status_text()
    lines = text.split("\n")
    start, end = common.current_span(lines, source)
    names, works, said, named = {}, [], [], []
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
    done = handled(project)
    landings = unhandled_landings(project, set(current) | set(names), done)
    # After a migration, each landing from before ids had its record then or was a work in flight.
    landings = [] if landings and migrated_before(project) else landings
    texts = [common.read_text(path) for path in sorted(project.memory.rglob("*.md"))] \
        if landings else []
    for name, stage, kind, rel, note in landings:
        change = landed_change(project, name, rel)
        if change is None:
            said.append(f"{name}: its landing is not found on {project.main}, so no record")
            continue
        if traced(texts, name, note):
            continue
        why = untold(project, change, done)
        if why is not None:
            named.append(f"{name}: landed at {project.vc.short(change)} before ids, but {why}, "
                         f"so whether a close handled it cannot be told: no record; if none did, "
                         f"handle its landing note by hand")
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
    return Plan(status, rekeyed_items(project, names), said, named,
                queue if raw_queue else None, builds, old_queue)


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


def mark(found):
    # The mark a later run reads: every landing before ids had its record from this run.
    today = datetime.date.today().isoformat()
    summary = [f"- {text}." for text in found.said]
    issues = [f"- {text}." for text in found.named] or ["None."]
    sections = [f"# {today} - {ROLE} - {MARK}", "## Summary", "\n".join(summary), "## Changes",
                "None.", "## Decisions", "None.", "## Open issues", "\n".join(issues)]
    return "\n\n".join(sections) + "\n"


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
        if found.status != project.status_text():
            edits.append(write.Edit("note", (), mark(found), "the migration's note entry"))
        _, changed = write.apply(project, edits, MESSAGE)
        if found.queue is not None:
            common.write_json(common.queue_store(), found.queue)
        if found.old_queue:
            project.old_queue_store.unlink(missing_ok=True)
        if found.builds is not None:
            common.write_json(common.builds_store(), found.builds)
    for text in found.said + found.named:
        common.say(ROLE, text)
    if not changed and found.queue is None and found.builds is None:
        common.say(ROLE, f"no change: no record for the {len(found.named)} landing"
                         f"{'s' if len(found.named) > 1 else ''} named above" if found.named
                   else "no change: every work already has its record")
    else:
        common.say(ROLE, f"migrated: {len(found.said)} works, {len(found.items) // 2} items "
                         f"rekeyed by id")


def main():
    arguments = argparse.ArgumentParser(prog="migrate_records.py", description="Once per 2.x "
                                        "project with works in flight: give each STATUS started "
                                        "line, queued work and landed work not yet handled a "
                                        "record with a new id, rekey items, the machine queue "
                                        "and the build count by id, and rewrite no trail. A "
                                        "later run changes nothing. A landing before ids gets "
                                        "a record only where the migration has not run and "
                                        "this machine's 2.x store tells that no close handled "
                                        "it; one where nothing can tell is named.")
    arguments.add_argument("--project", default=".", help="a folder of the project (default: here)")
    args = arguments.parse_args()
    run(common.open_project(args.project, SLOTS, GIT_SLOTS))


if __name__ == "__main__":
    sys.exit(common.guarded(ROLE, main))
