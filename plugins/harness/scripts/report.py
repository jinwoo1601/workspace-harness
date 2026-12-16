from __future__ import annotations

import argparse
import dataclasses
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import PurePosixPath

import common
import launch
import state
import sweep
import vc
import vc_git
import write
from common import Refusal

ROLE = "report"
SLOTS = (common.SYSTEM, common.MEMORY, common.LANDING_RULE, common.DESIGN_DOCS,
         common.REQUIREMENTS)
GIT_SLOTS = (common.MAIN,)
FORGE_TIMEOUT = 60
STORE = "reports"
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
FOLLOW_UPS = "## follow-ups"
NO_FOLLOW_UP = "none"
COLUMNS = {"name": lambda cell: cell == "name", "kind": lambda cell: cell == "kind",
           "depends": lambda cell: cell.startswith("depends")}
NO_DEPENDS = ("none", "-", "")
UNDELIVERED = re.compile(r"not delivered|undelivered", re.IGNORECASE)
READY_AT_LANDING = "rows ready at landing: "
NO_ROWS = "none"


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


def row_form(line):
    return line.text if line.rule != "local" else local_key(line.fields["name"], line.fields["note"])


def handled(project):
    try:
        found = json.loads(project.state_store(STORE).read_bytes().decode("utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def save(path, found):
    part = path.with_name(path.name + ".part")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        part.write_bytes(json.dumps(found, indent=1, sort_keys=True).encode("utf-8"))
        os.replace(part, path)
    except OSError as error:
        raise Refusal(f"cannot write {path.as_posix()}: {error.strerror or error}") from None


def mark(project, line):
    path = project.state_store(STORE)
    with common.store_lock(path, ROLE, f"report {line.fields['name']} handled"):
        found = handled(project)
        found[row_form(line)] = datetime.datetime.now(datetime.timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
        save(path, found)


def forget(project, name, note, role):
    # The key holds no commit, so a new landing of the name with the same note makes it stale.
    path = project.state_store(STORE)
    with common.store_lock(path, role, f"{role} {name} clears its note's handled line"):
        found = handled(project)
        if found.pop(local_key(name, note), None) is not None:
            save(path, found)


def trail_of(base, folder):
    return f"{base}/{folder}/{TRAIL}" if base else f"{folder}/{TRAIL}"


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

    def folders(self, base):
        result = common.run_git(self.root, "ls-tree", "-d", "--name-only", f"{self.ref}:{base}")
        return [name for name in result.stdout.split("\n") if name] if result.returncode == 0 else []

    def trails(self, base):
        listed = common.run_git(self.root, "ls-tree", "-r", "-z", "--name-only", self.ref,
                                *(["--", base] if base else []))
        prefix = f"{base}/" if base else ""
        rels = [name for name in listed.stdout.split("\0") if name.startswith(prefix)
                and name[len(prefix):].count("/") == 1 and name.endswith(f"/{TRAIL}")] \
            if listed.returncode == 0 else []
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

    def folders(self, base):
        folder = self.root / base
        return sorted(path.name for path in folder.iterdir() if path.is_dir()) \
            if folder.is_dir() else []

    def trails(self, base):
        found = []
        for rel in (trail_of(base, folder) for folder in self.folders(base)):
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


def ends_in(view, rel, expected):
    row = last_row(view, rel)
    return row is not None and row.phase == "report" and decision_line(row) == expected


def works(project):
    return common.current_works(project.status_text(), str(project.root / project.status_rel))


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


def local_facts(project, line, trail):
    main = project.main
    view = main_view(project)
    commit, note = line.fields["commit"], line.fields["note"]
    expected = row_form(line)
    facts = ((f"commit {commit} is on {main}",
              lambda: project.vc is not None and project.vc.on_main(project, commit)),
             (f"the landing note {note} is on {main}", lambda: view.text(note) is not None),
             (f"the trail {trail} is on {main}", lambda: view.text(trail) is not None),
             (f"the trail {trail} on {main} ends in the report row '{expected}'",
              lambda: ends_in(view, trail, expected)),
             ("every row ready at its landing has had its start call",
              lambda: not owed(project, view, trail)))
    return facts, lambda: view


def none_facts(project, line, trail):
    view = FolderView(project.root)
    note = line.fields["note"]
    facts = ((f"the landing note {view.where(note)} exists", lambda: view.text(note) is not None),
             (f"the trail {view.where(trail)} exists", lambda: view.text(trail) is not None),
             (f"the trail {trail} ends in the report row '{line.text}'",
              lambda: ends_in(view, trail, line.text)))
    return facts, lambda: view


def forge_facts(project, line, trail):
    name, url = line.fields["name"], line.fields["url"]
    found = {}

    def listed():
        found["work"] = next((work for work in works(project) if work.name == name), None)
        return found["work"] is not None and found["work"].branch is not None

    def shown():
        found["pr"] = pull_request(url, "headRefOid,state")
        return found["pr"] is not None and isinstance(found["pr"].get("headRefOid"), str)

    def view():
        head = found["pr"]["headRefOid"]
        return GitView(project.root, head, head[:7])

    facts = ((f"{name} has a STATUS line with a branch", listed),
             (f"the forge CLI shows the pull request {url}", shown),
             (f"the head of {name}'s branch is the pull request's head",
              lambda: common.commit_of(project.root, f"refs/heads/{found['work'].branch}")
              == found["pr"]["headRefOid"]),
             (f"the trail at the pull request's head ends in the report row '{line.text}'",
              lambda: ends_in(view(), found["work"].trail, line.text)))
    return facts, view


def dropped_facts(project, line, trail):
    name, note = line.fields["name"], line.fields["note"]
    found = {}

    def listed():
        found["work"] = next((work for work in works(project) if work.name == name), None)
        return found["work"] is not None and launch.place_of(project, found["work"]) is not None

    def view():
        return FolderView(launch.place_of(project, found["work"]))

    facts = ((f"{name} has a STATUS line and a place", listed),
             (f"the trail {trail} in {name}'s place ends in the report row '{line.text}'",
              lambda: ends_in(view(), trail, line.text)),
             (f"the note {note} is in {name}'s place", lambda: view().text(note) is not None))
    return facts, view


FACTS = {"local": local_facts, "forge": forge_facts, "none": none_facts, "dropped": dropped_facts}


def confirm(project, line):
    trail = f"{PurePosixPath(line.fields['note']).parent}/{TRAIL}"
    facts, view = FACTS[line.rule](project, line, trail)
    if line.rule != "dropped":
        rule = project.facts.need(common.LANDING_RULE)
        facts = ((f"the landing rule is {line.rule}", lambda: rule == line.rule),) + facts
    return next((claim for claim, holds in facts if not holds()), None), view


def follow_ups(text):
    lines = (text or "").split("\n")
    heading = next((index for index, line in enumerate(lines)
                    if line.strip().lower() == FOLLOW_UPS), None)
    if heading is None:
        return []
    found = []
    for line in lines[heading + 1:]:
        if line.startswith("#"):
            break
        item = line[2:].strip() if line.startswith("- ") else ""
        if item and item.rstrip(".").lower() != NO_FOLLOW_UP:
            found.append(item)
    return found


def item_text(slug, name, note, text, today):
    title = text[:write.ITEM_TITLE_MAX].strip()
    return (f"---\nslug: {slug}\nkind: deferral\nroute: untriaged\nstatus: open\n"
            f"checked: {today}\nraised: {today}; {name} landing note\ntitle: {title}\n---\n\n"
            f"{text}\n\nFrom {note} of {name}.\n")


def item_edits(project, name, note, texts):
    today = datetime.date.today().isoformat()
    edits = []
    for number, text in enumerate(texts, 1):
        slug = f"{name}-follow-up-{number}"
        if (project.memory / "items" / f"{slug}.md").exists():
            continue
        edits.append(write.Edit("item-new", (), item_text(slug, name, note, text, today),
                                f"follow-up {number} of {note}"))
    return edits


@dataclasses.dataclass(frozen=True)
class Row:
    name: str
    kind: str
    depends: tuple


def bare(cell):
    return cell.strip().strip("`").strip()


def is_backlog(cells):
    lowered = [cell.lower() for cell in cells]
    return all(any(test(cell) for cell in lowered) for test in COLUMNS.values())


def backlog(text, source):
    lines = text.split("\n")
    start = next((index for index, line in enumerate(lines) if line.strip() == "## Backlog"), None)
    if start is None:
        return []
    end = next((index for index in range(start + 1, len(lines))
                if lines[index].startswith("## ")), len(lines))
    kept = "\n".join(line if start < index < end else "" for index, line in enumerate(lines))
    header, rows = common.read_table(kept, source, is_backlog)
    if header is None:
        return []
    column = {key: next(cell for cell in header if test(cell.lower()))
              for key, test in COLUMNS.items()}
    return [Row(bare(cells[column["name"]]), bare(cells[column["kind"]]),
                tuple(name for name in map(bare, cells[column["depends"]].split(","))
                      if name.lower() not in NO_DEPENDS))
            for _, cells in rows]


def base_of(project, slot):
    return project.facts.need(slot).split("<", 1)[0].strip("/")


def requirements_trail(project, name):
    slot = project.facts.need(common.REQUIREMENTS)
    folder = slot.replace("<work>", name) if "<work>" in slot else f"{slot.rstrip('/')}/{name}"
    return f"{folder.rstrip('/')}/{TRAIL}"


def landed_test(project, view):
    landed = {}

    def is_landed(row_name):
        if row_name not in landed:
            row = last_row(view, requirements_trail(project, row_name))
            landed[row_name] = row is not None and row.phase == "report" \
                and decision_line(row).startswith("FINISHED - ")
        return landed[row_name]
    return is_landed


def readiness(project, view, landing=None):
    # A design being landed still has its STATUS line, which is not its one piece started.
    on_status = {work.name for work in works(project)} - {landing}
    is_landed = landed_test(project, view)
    return lambda row: row.name not in on_status and not is_landed(row.name) \
        and all(is_landed(depend) for depend in row.depends)


def landing_evidence(project, work, tree):
    rel = PurePosixPath(work.trail).parent / "design.md"
    path = tree / rel
    rows = backlog(common.read_text(path), path.as_posix()) if path.is_file() else []
    ready = readiness(project, main_view(project), work.name)
    names = [row.name for row in rows or [Row(work.name, work.kind, ())] if ready(row)]
    return READY_AT_LANDING + (", ".join(names) or NO_ROWS)


def owed(project, view, rel):
    row = last_row(view, rel)
    if row is None or row.phase != "report" or not row.evidence.startswith(READY_AT_LANDING):
        return []
    names = [name.strip() for name in row.evidence[len(READY_AT_LANDING):].split(",")]
    names = [name for name in names if name and name != NO_ROWS]
    if not names:
        return []
    on_status = {work.name for work in works(project) if work.started}
    is_landed = landed_test(project, view)
    # A piece whose trail is the design's own is not landed by the design's row.
    return [name for name in names if name not in on_status
            and common.queued_entry(project, name) is None
            and (requirements_trail(project, name) == rel or not is_landed(name))]


def held_designs(project):
    if not project.facts.values.get(common.DESIGN_DOCS):
        return {}
    view = main_view(project)
    done = handled(project)
    found = {}
    for rel, text in view.trails(base_of(project, common.DESIGN_DOCS)):
        try:
            rows = common.trail_rows(view.where(rel), text)
        except Refusal:
            continue
        decision = decision_line(rows[-1]) if rows else ""
        local = LOCAL_ROW.fullmatch(decision)
        if local is None or decision in done:
            continue
        rows_owed = owed(project, view, rel)
        if rows_owed:
            found[local["name"]] = rows_owed
    return found


def freed(project, name):
    view = main_view(project)
    base = base_of(project, common.DESIGN_DOCS)
    ready = readiness(project, view)
    found = {}
    for topic in view.folders(base):
        rel = f"{base}/{topic}/design.md" if base else f"{topic}/design.md"
        text = view.text(rel)
        rows = backlog(text, view.where(rel)) if text is not None else []
        if name not in {row.name for row in rows}:
            continue
        for row in rows:
            if row.name not in found and ready(row):
                found[row.name] = (row, rel)
    return list(found.values())


def design_rows(project, work):
    view = main_view(project)
    rel = (PurePosixPath(work.trail).parent / "design.md").as_posix()
    text = view.text(rel)
    if text is None:
        return []
    ready = readiness(project, view)
    rows = backlog(text, view.where(rel)) or [Row(work.name, work.kind, ())]
    return [(row, rel) for row in rows if ready(row)]


def open_line(row, rel):
    return f"open {row.name} at requirements (kind {row.kind}) from {rel}"


def taken_items(project, name):
    return sorted(path.stem for path in (project.memory / "items").glob("*.md")
                  if common.front_matter(common.read_text(path)).get("status") == f"taken {name}")


def named(text, slug):
    return re.search(rf"(?<![a-z0-9/.-]){re.escape(slug)}(?![a-z0-9/-])", text) is not None


def undelivered_texts(follow_up_texts, row):
    clauses = row.why.split(";") if row is not None else []
    return follow_up_texts + [clause for clause in clauses if UNDELIVERED.search(clause)]


def later_trail(project, name):
    # A design with no backlog opens its one piece under its own name, started or queued.
    work = next((work for work in works(project) if work.name == name and work.started), None)
    if work is not None:
        place = launch.place_of(project, work)
        return place / work.trail if place is not None and work.trail else None
    entry = common.queued_entry(project, name)
    return project.root / entry.trail if entry is not None else None


def later_items(project, name):
    path = later_trail(project, name)
    if path is None or not path.is_file():
        return set()
    rows = [row for row in common.trail_rows(path) if row.phase == "G0"]
    return {slug for slug in taken_items(project, name)
            if any(named(row.decision, slug) for row in rows)}


def sorted_items(project, name, said):
    status = project.status_text()
    source = str(project.root / project.status_rel)
    close, reopen, left = [], [], []
    own = later_items(project, name)
    for slug in taken_items(project, name):
        if slug in own:
            continue
        if any(named(text, slug) for text in said):
            reopen.append(slug)
        elif write.status_naming(status, slug, source) is not None:
            left.append(slug)
        else:
            close.append(slug)
    return close, reopen, left


def items_note(name, how, close, reopen):
    today = datetime.date.today().isoformat()
    reopened = [f"- Reopened item `{slug}`: the landing note's follow-ups or the trail's report "
                f"row name it as not delivered." for slug in reopen]
    sections = [f"# {today} - report - {name} items", "## Summary",
                f"- `{name}` {how}: {len(close)} of its taken items closed as done, "
                f"{len(reopen)} reopened.", "## Changes",
                f"- Closed the items `{name}` took, as it landed." if close else "None.",
                "## Decisions", "\n".join(reopened) or "None.", "## Open issues", "None."]
    return "\n\n".join(sections) + "\n"


def file_follow_ups(project, line, view):
    name, note = line.fields["name"], line.fields["note"]
    shown = view()
    texts = follow_ups(shown.text(note))
    row = last_row(shown, f"{PurePosixPath(note).parent}/{TRAIL}")
    said = undelivered_texts(texts, row)
    with common.landing_lock(project, ROLE, f"report {name}"):
        edits = item_edits(project, name, note, texts)
        filed = len(edits)
        close, reopen, left = sorted_items(project, name, said) if line.rule == "local" \
            else ([], [], [])
        if close or reopen:
            edits.append(write.Edit("note", (), items_note(name, line.fields["how"], close, reopen),
                                    f"the report's note entry for {name}"))
            edits += [write.Edit("close-item", (slug, "done")) for slug in close]
            edits += [write.Edit("open-item", (slug,)) for slug in reopen]
        if edits:
            write.apply(project, edits, f"memory: {name} follow-ups"
                                        f"{' and items' if close or reopen else ''}")
    return filed, close, reopen, left


def items_said(close, reopen, left):
    parts = [f"{label} {', '.join(slugs)}" for label, slugs in
             (("closed", close), ("reopened as not delivered", reopen),
              ("left taken as STATUS names them", left)) if slugs]
    return "; ".join(parts) or None


def named_line(project, name):
    status, source = project.status_text(), str(project.root / project.status_rel)
    later = any(work.name == name and work.started for work in common.current_works(status, source))
    keys = [key for key in write.status_keys(status, name, source) if not (later and key == name)]
    return f"{name} still named by STATUS entries {', '.join(keys)}" if keys else None


def dropped_note(work, note, reopen):
    today = datetime.date.today().isoformat()
    kept = f"its branch `{work.branch}` is kept with the trail" if work.branch \
        else "the trail and the note stay in the project folder"
    summary = [f"- `{work.name}` dropped on the human's word: nothing landed, and {kept}.",
               f"- Note: `{note}`.", f"- Trail: `{work.trail}`."]
    changes = "\n".join(f"- Reopened item `{slug}`." for slug in reopen) or "None."
    sections = [f"# {today} - report - {work.name} dropped", "## Summary", "\n".join(summary),
                "## Changes", changes, "## Decisions", "None.", "## Open issues", "None."]
    return "\n\n".join(sections) + "\n"


def retired(project, work):
    if not project.vc:
        stopped = bool(work.session) and common.stop_session(work.session, project.root)
        return f"no tree; session {work.session} {'stopped' if stopped else 'not stopped'}"
    try:
        sweep.retire(project, work.name)
    except Refusal as refusal:
        return f"tree not removed: {refusal}"
    return f"tree removed, branch {work.branch} kept"


def drop(project, line):
    name, note = line.fields["name"], line.fields["note"]
    work = next(work for work in works(project) if work.name == name)
    with common.landing_lock(project, ROLE, f"report {name} dropped"):
        reopen = taken_items(project, name)
        write.apply(project, [write.Edit("note", (), dropped_note(work, note, reopen),
                                         f"the drop's note entry for {name}"),
                              write.Edit("remove-entry", (name,)),
                              *(write.Edit("open-item", (slug,)) for slug in reopen)],
                    f"memory: {name} dropped")
    mark(project, line)
    items = f"items {', '.join(reopen)} open again" if reopen else "no items taken"
    common.say(ROLE, f"{name} dropped; STATUS line removed; {items}; {retired(project, work)}")
    return 0


def handle(project, line):
    name = line.fields["name"]
    if line.rule == "blocked":
        mark(project, line)
        common.say(ROLE, f"{name} blocked: {line.fields['reason']}; write-up {line.fields['path']}")
        return 0
    failed, view = confirm(project, line)
    if failed is not None:
        common.say(ROLE, f"{name} FINISHED not confirmed: {failed}")
        return 1
    if line.rule == "dropped":
        return drop(project, line)
    filed, close, reopen, left = file_follow_ups(project, line, view)
    said = items_said(close, reopen, left)
    if said is not None:
        common.say(ROLE, f"{name} items: {said}")
    still = named_line(project, name) if line.rule == "local" else None
    if still is not None:
        common.say(ROLE, still)
    rows = freed(project, name)
    for row, rel in rows:
        common.say(ROLE, open_line(row, rel))
    mark(project, line)
    names = ", ".join(row.name for row, _ in rows) or "nothing"
    common.say(ROLE, f"{name} {line.fields['how']}; freed {names}; follow-ups {filed} filed")
    return 0


def handle_once(project, line):
    path = project.state_store(STORE)
    with common.hold([path.with_name(path.name + ".handling.lock")], ROLE, "the report lock",
                     f"report {line.fields['name']}"):
        if line.rule != "blocked" and row_form(line) in handled(project):
            return None
        return handle(project, line)


def main():
    arguments = argparse.ArgumentParser(prog="report.py", description="Check a build's, an "
                                        "explore's or a design's FINISHED line by its facts, a "
                                        "design's once each row ready at its landing has had its "
                                        "start call, file its follow-ups, "
                                        "close as done the items a landed work took, and name what "
                                        "it frees; close a dropped work, whatever its entry, its "
                                        "items open again and its branch kept; or relay a "
                                        "BLOCKED line.")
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
    code = handle_once(project, line)
    if code is None:
        common.say(ROLE, f"{line.fields['name']} already handled")
        return 0
    if line.rule != "blocked" and code == 0:
        after_landing(project)
    return code


def after_landing(project):
    sweep.quietly(project)
    state.start_queued(project)


if __name__ == "__main__":
    sys.exit(common.guarded(ROLE, main))
