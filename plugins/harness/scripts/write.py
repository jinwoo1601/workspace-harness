from __future__ import annotations

import argparse
import dataclasses
import datetime
import re
import sys
from pathlib import Path

import common
from common import Refusal

ROLE = "write"
SLOTS = (common.SYSTEM, common.MEMORY)
GIT_SLOTS = (common.MAIN,)

ITEM_KINDS = ("deferral", "candidate", "feature", "upstream")
ITEM_ROUTES = ("light-lane", "feature", "design-branch", "standing-ruling", "optimization-run",
               "untriaged")
ITEM_ALLOWED = {"kind": ITEM_KINDS, "route": ITEM_ROUTES}
ITEM_STATUS = re.compile(r"open|taken \S+")
ITEM_KEYS = ("slug", "kind", "route", "status", "checked", "raised", "title", "id", "refs")
ITEM_REQUIRED = ITEM_KEYS[:7]
ITEM_LINE = re.compile(r"([a-z]+): (.+)")
ITEM_SLUG_MAX = 64
ITEM_TITLE_MAX = 120
ID_KEY = re.compile(r"[A-Z]\d+")
WORK_NAME = re.compile(r"(?![/.])(?!.*\.\.)[A-Za-z0-9._/-]+")
OUTCOME = re.compile(r"done|declined|withdrawn|relayed"
                     rf"|(?:superseded by|folded into) ({common.SLUG.pattern})")
NOTE_TITLE = re.compile(r"# \d{4}-\d{2}-\d{2} - \S.* - \S.*")
NOTE_HEADINGS = ("## Summary", "## Changes", "## Decisions", "## Open issues")


@dataclasses.dataclass(frozen=True)
class Edit:
    kind: str
    values: tuple
    text: str | None = None
    source: str | None = None


class Draft:
    def __init__(self, project, day, today):
        self.project = project
        self.day = day
        self.today = today
        self.before = {}
        self.after = {}
        self.entry = None
        self.closed = []

    def read(self, rel):
        if rel not in self.after:
            path = self.project.root / rel
            text = common.read_text(path) if path.is_file() else None
            self.before[rel] = self.after[rel] = text
        return self.after[rel]

    def put(self, rel, text):
        self.read(rel)
        self.after[rel] = text

    def changed(self):
        return [rel for rel in self.after if self.after[rel] != self.before[rel]]

    def shown(self, rel):
        return str(self.project.root / rel)

    @property
    def note_rel(self):
        return self.project.note_rel(self.day)

    def item_rel(self, slug):
        return self.project.memory_rel / "items" / f"{slug}.md"

    def status(self):
        rel = self.project.status_rel
        text = self.read(rel)
        if text is None:
            raise Refusal(f"no STATUS at {self.shown(rel)}")
        common.current_works(text, self.shown(rel))
        return rel, text


def valid_slug(value):
    return common.SLUG.fullmatch(value) is not None and len(value) <= ITEM_SLUG_MAX


ITEM_VALID = {"slug": valid_slug,
              "kind": lambda value: value in ITEM_KINDS,
              "route": lambda value: value in ITEM_ROUTES,
              "status": lambda value: ITEM_STATUS.fullmatch(value) is not None,
              "checked": common.valid_date,
              "raised": lambda value: common.valid_date(value[:10]),
              "title": lambda value: len(value) <= ITEM_TITLE_MAX,
              "id": lambda value: ID_KEY.fullmatch(value) is not None,
              "refs": lambda value: True}


def parse_item(text, source, stem=None):
    lines = text.split("\n")
    if lines[0] != "---":
        raise Refusal(f"{source}:1: no opening ---")
    if "---" not in lines[1:]:
        raise Refusal(f"{source}:{len(lines)}: no closing ---")
    close = lines.index("---", 1)
    fields = {}
    for number in range(2, close + 1):
        match = ITEM_LINE.fullmatch(lines[number - 1])
        if match is None:
            raise Refusal(f"{source}:{number}: not key: value")
        key, value = match.groups()
        if key not in ITEM_KEYS:
            raise Refusal(f"{source}:{number}: unknown key {key}")
        if key in fields:
            raise Refusal(f"{source}:{number}: duplicate key {key}")
        if not ITEM_VALID[key](value):
            allowed = ITEM_ALLOWED.get(key)
            raise Refusal(f"{source}:{number}: bad {key}: {value}"
                          + (f"; allowed: {', '.join(allowed)}" if allowed else ""))
        fields[key] = value
    missing = [key for key in ITEM_REQUIRED if key not in fields]
    if missing:
        raise Refusal(f"{source}:{close + 1}: missing {missing[0]}")
    if stem is not None and stem != fields["slug"]:
        raise Refusal(f"{source}:2: slug {fields['slug']} is not the file name {stem}")
    return fields


def names(text, slug):
    return re.search(rf"(?<![a-z0-9-]){re.escape(slug)}(?![a-z0-9-])", text) is not None


def status_keys(text, name, source):
    lines = text.split("\n")
    start, end = common.current_span(lines, source)
    keys, key = [], None
    for line in lines[start:end]:
        if common.ENTRY_KEY.match(line):
            key = None if common.is_record(line) else common.line_key(line)
        if key is not None and key not in keys and names(common.without_landed(line), name):
            keys.append(key)
    return keys


def status_naming(text, slug, source):
    return next(iter(status_keys(text, slug, source)), None)


def set_status(text, value):
    lines = text.split("\n")
    end = lines.index("---", 1)
    for index in range(1, end):
        if lines[index].startswith("status: "):
            lines[index] = f"status: {value}"
            break
    return "\n".join(lines)


def close_target(outcome):
    match = OUTCOME.fullmatch(outcome)
    if match is None or match.group(1) is not None and not valid_slug(match.group(1)):
        raise Refusal(f"outcome {outcome}: not done, declined, superseded by <slug>, folded into "
                      f"<slug>, withdrawn or relayed")
    return match.group(1)


def close_into(text, entry, slug, outcome, item):
    lines = text[entry:].split("\n")
    start = lines.index("## Changes")
    end = next((index for index in range(start + 1, len(lines))
                if lines[index].startswith("## ")), len(lines))
    last = next(index for index in range(end - 1, start - 1, -1) if lines[index].strip())
    block = [f"- Closed item `{slug}`: {outcome}.", ""]
    block += [f"      {line}" if line else "" for line in item.rstrip("\n").split("\n")]
    if last == start:
        block.insert(0, "")
    if last + 1 == end < len(lines):
        block.append("")
    lines[last + 1:last + 1] = block
    return text[:entry] + "\n".join(lines)


def append_note(existing, content):
    content = content.rstrip("\n")
    if not existing:
        return content + "\n"
    return existing.rstrip("\n") + "\n\n" + content + "\n"


def check_note(text, source):
    lines = text.rstrip("\n").split("\n")
    if not NOTE_TITLE.fullmatch(lines[0]):
        raise Refusal(f"{source}:1: not a '# <YYYY-MM-DD> - <session> - <title>' heading")
    position = 0
    for heading in NOTE_HEADINGS:
        found = next((index for index in range(position + 1, len(lines))
                      if lines[index] == heading), None)
        if found is None:
            raise Refusal(f"{source}:{position + 1}: no '{heading}' after this line")
        position = found


def check_key(key):
    if not key.strip() or any(mark in key for mark in ("`", "\n", "*")):
        raise Refusal(f"key {key!r}: not a STATUS key")
    if ":" in key or "\\" in key:
        raise Refusal(f"key {key!r}: a filesystem path, not a STATUS key; from Git Bash, a key "
                      f"that starts with / is rewritten unless MSYS_NO_PATHCONV=1 is set")


def entry_edit(draft, edit):
    key, text = edit.values
    check_key(key)
    if "\n" in text or not text.strip():
        raise Refusal(f"--entry {key}: the text is not one line")
    if common.is_record(f"- **`{key}`**: {text.strip()}"):
        raise Refusal(f"--entry {key}: the text is a work record's, and only the lifecycle "
                      f"module writes a record")
    rel, status = draft.status()
    line = f"- **`{key}`**: {text.strip()}"
    draft.put(rel, common.change_current(status, key, line, draft.today, draft.shown(rel)))


def remove_entry_edit(draft, edit):
    key, = edit.values
    check_key(key)
    rel, status = draft.status()
    draft.put(rel, common.change_current(status, key, None, draft.today, draft.shown(rel)))


def record_edit(draft, edit):
    ident, line = edit.values
    rel, status = draft.status()
    draft.put(rel, common.change_current(status, None, line, draft.today, draft.shown(rel), ident))


def landed_edit(draft, edit):
    head, work, url = edit.values
    rel, status = draft.status()
    key = draft.project.main
    lines = status.split("\n")
    start, end = common.current_span(lines, draft.shown(rel))
    rest = next((common.free_text(line) for line in lines[start:end]
                 if common.line_key(line) == key), "")
    line = f"- **`{key}`**: {common.landed_form(head, work, url)}" + (f"; {rest}" if rest else "")
    draft.put(rel, common.change_current(status, key, line, draft.today, draft.shown(rel)))


def note_edit(draft, edit):
    check_note(edit.text, edit.source)
    after = append_note(draft.read(draft.note_rel), edit.text)
    draft.entry = len(after) - len(edit.text.rstrip("\n")) - 1
    draft.put(draft.note_rel, after)


def item_new(draft, edit):
    fields = parse_item(edit.text, edit.source)
    if fields["status"] != "open":
        raise Refusal(f"{edit.source}: status {fields['status']}: a new item is open")
    rel = draft.item_rel(fields["slug"])
    if draft.read(rel) is not None:
        raise Refusal(f"{draft.shown(rel)} already exists")
    draft.put(rel, edit.text)


def item_replace(draft, edit):
    fields = parse_item(edit.text, edit.source)
    rel = draft.item_rel(fields["slug"])
    if draft.read(rel) is None:
        raise Refusal(f"{draft.shown(rel)} does not exist")
    draft.put(rel, edit.text)


def stored_item(draft, slug):
    if not valid_slug(slug):
        raise Refusal(f"{slug}: not a slug")
    rel = draft.item_rel(slug)
    text = draft.read(rel)
    if text is None:
        raise Refusal(f"{draft.shown(rel)} does not exist")
    return rel, text, parse_item(text, draft.shown(rel), slug)


def take_item(draft, edit):
    slug, work = edit.values
    if WORK_NAME.fullmatch(work) is None:
        raise Refusal(f"--take-item {slug} {work}: not a work or branch name")
    rel, text, fields = stored_item(draft, slug)
    if fields["status"] == f"taken {work}":
        return
    if fields["status"] != "open":
        raise Refusal(f"--take-item {slug}: {draft.shown(rel)} is {fields['status']}")
    draft.put(rel, set_status(text, f"taken {work}"))


def open_item(draft, edit):
    slug, = edit.values
    rel, text, fields = stored_item(draft, slug)
    if fields["status"] != "open":
        draft.put(rel, set_status(text, "open"))


def close_taken(draft, edit):
    # The close of a work closes the items it took, whatever STATUS free text says of them.
    slug, outcome = edit.values
    rel, text, _ = stored_item(draft, slug)
    if draft.entry is None:
        raise Refusal(f"close of {slug}: no note before it")
    draft.put(draft.note_rel, close_into(draft.read(draft.note_rel), draft.entry, slug, outcome,
                                         text))
    draft.put(rel, None)


def close_item(draft, edit):
    slug, outcome = edit.values
    rel, text, _ = stored_item(draft, slug)
    target = close_target(outcome)
    if target is not None:
        stored_item(draft, target)
    if draft.entry is None:
        raise Refusal(f"--close-item {slug}: no --note before it")
    draft.put(draft.note_rel, close_into(draft.read(draft.note_rel), draft.entry, slug, outcome,
                                         text))
    draft.put(rel, None)
    draft.closed.append(slug)


EDITS = {"entry": (("KEY", "TEXT"), entry_edit),
         "remove-entry": (("KEY",), remove_entry_edit),
         "note": (("FILE",), note_edit),
         "item-new": (("FILE",), item_new),
         "item-replace": (("FILE",), item_replace),
         "take-item": (("SLUG", "WORK"), take_item),
         "open-item": (("SLUG",), open_item),
         "close-item": (("SLUG", "OUTCOME"), close_item)}


def status_edit(draft, edit):
    common.current_works(edit.text, edit.source)
    draft.read(draft.project.status_rel)
    draft.put(draft.project.status_rel, edit.text)


HANDLERS = {**{kind: handler for kind, (_, handler) in EDITS.items()}, "status": status_edit,
            "landed": landed_edit, "record": record_edit, "close-taken": close_taken}


def plan(project, edits, day, today):
    draft = Draft(project, day, today)
    for edit in edits:
        HANDLERS[edit.kind](draft, edit)
    status = draft.read(project.status_rel) if draft.closed else None
    for slug in draft.closed if status is not None else ():
        key = status_naming(status, slug, draft.shown(project.status_rel))
        if key is not None:
            raise Refusal(f"--close-item {slug}: the STATUS entry with key `{key}` still names "
                          f"it; rewrite that entry by its key (--entry, --remove-entry) in the "
                          f"same call")
    return draft


def restore(project, draft, rels, side=None):
    for rel in rels:
        path = project.root / rel
        if draft.before[rel] is None:
            path.unlink(missing_ok=True)
        else:
            common.write_text(path, draft.before[rel])
    if side is not None:
        side.unstage(project, project.root, rels)


def apply(project, edits, message, day=None, commit=True):
    today = datetime.date.today()
    draft = plan(project, edits, day or today, today)
    changed = draft.changed()
    side = project.vc if commit else None
    if side is not None:
        side.gate(project, changed)
    if not changed:
        return None, changed
    try:
        for rel in changed:
            if draft.after[rel] is None:
                (project.root / rel).unlink()
            else:
                common.write_text(project.root / rel, draft.after[rel])
        change = side.record(project, changed, message) if side is not None else None
    except common.Recorded:
        raise
    except BaseException:
        restore(project, draft, changed, side)
        raise
    return change, changed


def summary(edits):
    words = []
    for edit in edits:
        meta = EDITS[edit.kind][0]
        words.append(edit.kind if meta[0] == "FILE" else f"{edit.kind} {edit.values[0]}")
    return ", ".join(words)


class EditAction(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        namespace.edits = list(namespace.edits or []) + [(self.const, tuple(values))]


def day_value(text):
    if not common.valid_date(text):
        raise argparse.ArgumentTypeError(f"{text}: not a YYYY-MM-DD date")
    return datetime.date.fromisoformat(text)


def parser():
    found = argparse.ArgumentParser(prog="write.py", description="Edit a project's memory in "
                                    "today's forms, the edits applied in command-line order.")
    found.add_argument("--project", default=".", help="a folder of the project (default: here)")
    found.add_argument("--message", help="the commit message")
    found.add_argument("--date", type=day_value, help="the dated note's date (default: today)")
    for kind, (meta, _) in EDITS.items():
        found.add_argument(f"--{kind}", nargs=len(meta), metavar=meta, action=EditAction,
                           const=kind, dest="edits")
    return found


def resolve(kind, values):
    if EDITS[kind][0][0] != "FILE":
        return Edit(kind, values)
    path = Path(values[0])
    return Edit(kind, values, common.read_text(path), str(path.resolve()))


def main():
    arguments = parser()
    args = arguments.parse_args()
    if not args.edits:
        arguments.error("no edit given")
    edits = [resolve(kind, values) for kind, values in args.edits]
    project = common.open_project(args.project, SLOTS, GIT_SLOTS)
    brief = summary(edits)
    with common.landing_lock(project, ROLE, f"write {brief}"):
        sha, changed = apply(project, edits, args.message or f"memory: {brief}", args.date)
    count = len(edits)
    if not changed:
        common.say(ROLE, f"no change: memory already holds the {count} edits")
    elif sha is None:
        common.say(ROLE, f"wrote {count} edits into {project.memory}; System none, no commit")
    else:
        common.say(ROLE, f"committed {sha} on {project.main}: {count} edits")


if __name__ == "__main__":
    sys.exit(common.guarded(ROLE, main))
