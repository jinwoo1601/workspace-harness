#!/usr/bin/env python3
# =============================================================================
# Purpose:  Hub helpers for memory writes, the STATUS move, the memory commit, the session list, the predecessor read, the hub lock, the one-command hub write, its clearing verb, the scratch clear, the handoffs sweep, the version check and the level check
# Layer:    Scripts
# Owns:     Refusal (exception class), Held (exception class), Stray (exception class), Correctable (exception class), RemovalHalted (exception class), Migration (class), GitBackend (class), PlasticBackend (class), HubLock (class), EditAction (argparse action class)
# Depends:  (none)
# =============================================================================

import argparse
import datetime
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path, PurePosixPath


UPDATED_LINE = re.compile(r"updated: \d{4}-\d{2}-\d{2}")

DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

DRIVE_FORM = re.compile(r"^/([A-Za-z])(?=/|$)")

SPAN = re.compile(r"`([^`]*)`")

LIST_PREFIX = "- List command:"

SYSTEM_PREFIX = "- System:"

RELEASE_FILES_PREFIX = "- Release files:"

BRANCH_LINE = re.compile(r"Branch ([^@]+)@(.+@.+)")

STATUS_HEADER = re.compile(r"STATUS (\d+)(?: |$)")

MOVE_TEXT = re.compile(r"\d+(?:\.\d+)?% (.+?) ([A-Za-z]:[\\/].*)")

ADDED_ITEM = re.compile(r"Item (.+) was correctly added")

PREVIEW_NONE = "STATUS ALREADY_CONNECTED No merges detected"

NO_HANDOFFS = "read: Can't resolve the selector for the item /memory/handoffs"

PREVIEW_LINES = (("M", re.compile(r"FILE_SRC (/.*[^/]) \d+ \d+ \d+")),
                 ("M", re.compile(r"FILE_CONFLICT (/.*[^/]) \d+ \d+ \d+ \d+")),
                 ("A", re.compile(r"APPLY ADD (/.*[^/])")))

UNBOUND_VALUES = ("todo", "none")

LIST_TIMEOUT = 30

TRANSCRIPTS = "~/.claude/projects"

SESSION_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")

WAIT_POLL = 2

CHILD_WAIT = 300

PREDECESSOR_TOKEN = "<predecessor>"

BRIEF_TOKEN = "<brief>"

BRIEF_ESCAPE = "<<brief>>"

LOCK_NAME = "harness-hub-lock.json"

LOCK_WAIT = 60

LOCK_POLL = 0.2

LAYOUT = ("## Current", "## Deferred", "## Backlog candidates", "## Notes for future features")

AUTO_CLOSED = "Auto-closed"

ENTRY = re.compile(r"^- \*\*(?P<id>[^*]+)\*\* · (?P<verdict>[A-Z-]+) · ")

OPEN_ENTRY = re.compile(r"^- \*\*(?P<id>[^*]+)\*\* · (?P<verdict>OPEN|OPEN-DRIFTED) · "
                        r"(?P<route>(light-lane|design-branch|feature|standing-ruling|optimization-run)\b[^·]*)"
                        r" · v\d{4}-\d{2}-\d{2} — \S.*$")

OPEN_VERDICTS = ("OPEN", "OPEN-DRIFTED")

ID_KEY = re.compile(r"[A-Z]\d+")

ID_ENTRY = re.compile(r"- \*\*(`?)(?P<letter>[A-Z])(?P<number>\d+)\1(?:\*\*|\s)")

EDITS = {"entry": ("SECTION", "KEY", "FILE"), "remove-entry": ("SECTION", "KEY"),
         "section": ("SECTION", "FILE"), "note": ("FILE",), "brief": ("FILE",),
         "append": ("PATH", "FILE"), "record": ("FILE",)}

APPEND_PATHS = ("memory/backlog-candidates.md", "memory/notes-for-future-features.md",
                "memory/automode-refusals.md")

RECORD_NAME = re.compile(r"[^/\\]+\.md")

BRIEF_NAME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}-[^\W_]+(?:-[^\W_]+)*\.md")

RESERVED_RECORDS = ("status.md",) + tuple(Path(path).name for path in APPEND_PATHS)

MARK_SUFFIX = ".hub-write"

MARK_LANDED = "landed"

ARGV_ROOM = 16384

SWEEP_ASK_RULE = re.compile(r"Bash\(py (?:.+/)?hub\.py sweep-handoffs:\*\)")


class Refusal(Exception):
    pass


class Held(Refusal):
    pass


class Stray(Refusal):
    def __init__(self, message, stray):
        super().__init__(message)
        self.stray = stray


class Correctable(Refusal):
    def __init__(self, message, part=None):
        super().__init__(message)
        self.part = part


class RemovalHalted(Exception):
    def __init__(self, message, undone=True):
        super().__init__(message)
        self.undone = undone


class EditAction(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        edits = list(getattr(namespace, self.dest) or [])
        edits.append((option_string[2:], values))
        setattr(namespace, self.dest, edits)


class Migration:
    def __init__(self, status, note_block, backlog, notes, kept, moved):
        self.status = status
        self.note_block = note_block
        self.backlog = backlog
        self.notes = notes
        self.kept = kept
        self.moved = moved


def read_lf(path):
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


def write_lf(path, text):
    path.write_bytes(text.encode("utf-8"))


def raw_bytes(path):
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def read_input(source):
    try:
        return read_lf(Path(source))
    except (OSError, UnicodeDecodeError) as error:
        raise Refusal(f"cannot read {source}: {error}") from None


def set_updated(lines, today):
    first = next((index for index, line in enumerate(lines) if line.startswith("## ")),
                 len(lines))
    for index in range(first):
        if UPDATED_LINE.fullmatch(lines[index]):
            lines[index] = f"updated: {today.isoformat()}"


def replace_section(text, section, body, today):
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    heading = f"## {section}"
    if heading not in lines:
        raise Correctable(f"no section '{heading}' in memory/STATUS.md")
    start = lines.index(heading)
    end = next((index for index in range(start + 1, len(lines))
                if lines[index].startswith("## ")), len(lines))
    content = body.split("\n")
    while content and not content[-1].strip():
        content.pop()
    replaced = [heading, ""] + content + ([""] if end < len(lines) else [])
    lines = lines[:start] + replaced + lines[end:]
    set_updated(lines, today)
    return "\n".join(lines) + "\n"


def entry_pattern(key):
    escaped = re.escape(key)
    return re.compile(rf"- \*\*(?:{escaped}(?:\*\*|\s)|`{escaped}`(?:\*\*|\s|:))")


def entry_line(text, key, source):
    content = text.split("\n")
    while content and not content[-1].strip():
        content.pop()
    if len(content) != 1:
        raise Refusal(f"{source} holds {len(content)} lines, not one entry line")
    if not entry_pattern(key).match(content[0]):
        raise Refusal(f"the line of {source} is not an entry for {key}")
    return content[0]


def entry_end(lines, index, end):
    index += 1
    while index < end and lines[index][:1] in (" ", "\t") and lines[index].strip():
        index += 1
    return index


def add_position(lines, start, end, key):
    if ID_KEY.fullmatch(key):
        order = (key[0], int(key[1:]))
        found = [(index, ID_ENTRY.match(lines[index])) for index in range(start, end)]
        entries = [(index, (entry["letter"], int(entry["number"])))
                   for index, entry in found if entry is not None]
        if entries:
            return next((index for index, other in entries if other > order),
                        entry_end(lines, entries[-1][0], end))
    bullets = [index for index in range(start, end) if lines[index].startswith("- ")]
    return entry_end(lines, bullets[-1], end) if bullets else None


def change_entry(text, section, key, line, today):
    lines = text.split("\n")
    heading = f"## {section}"
    if heading not in lines:
        if section != AUTO_CLOSED:
            raise Correctable(f"no section '{heading}' in memory/STATUS.md")
        if line is None:
            return text
        while lines and not lines[-1].strip():
            lines.pop()
        lines += ([""] if lines else []) + [heading, "", line]
        if text.endswith("\n"):
            lines.append("")
        set_updated(lines, today)
        return "\n".join(lines)
    start = lines.index(heading) + 1
    end = next((index for index in range(start, len(lines))
                if lines[index].startswith("## ")), len(lines))
    pattern = entry_pattern(key)
    matches = [index for index in range(start, end) if pattern.match(lines[index])]
    if len(matches) > 1:
        raise Refusal(f"{len(matches)} entries for {key} in section '{heading}' of "
                      f"memory/STATUS.md")
    if line is None:
        if not matches:
            if section == AUTO_CLOSED:
                return text
            raise Correctable(f"no entry for {key} in section '{heading}' of memory/STATUS.md")
        del lines[matches[0]]
    elif matches:
        lines[matches[0]] = line
    else:
        position = add_position(lines, start, end, key)
        if position is None:
            last = max(index for index in range(start - 1, end) if lines[index].strip())
            if section == AUTO_CLOSED:
                closing = [""] if end < len(lines) or text.endswith("\n") else []
                del lines[last + 1:end]
            else:
                closing = [""] if last + 1 == end and end < len(lines) else []
            lines[last + 1:last + 1] = ["", line] + closing
        else:
            lines.insert(position, line)
    set_updated(lines, today)
    return "\n".join(lines)


def append_note(existing, content):
    content = content.rstrip("\n")
    if not existing:
        return content + "\n"
    return existing.rstrip("\n") + "\n\n" + content + "\n"


def section_body(lines, heading):
    start = lines.index(heading) + 1
    end = next((index for index in range(start, len(lines))
                if lines[index].startswith("## ")), len(lines))
    body = lines[start:end]
    while body and not body[0].strip():
        body.pop(0)
    while body and not body[-1].strip():
        body.pop()
    return body


def cited_briefs(root, paths):
    try:
        text = read_lf(root / "memory" / "STATUS.md")
    except (OSError, UnicodeDecodeError) as error:
        raise Refusal(f"read: cannot read memory/STATUS.md, so citations cannot be judged: "
                      f"{error}") from None
    try:
        body = section_body(text.split("\n"), "## Current")
    except ValueError:
        raise Refusal("read: memory/STATUS.md has no ## Current, so citations cannot be "
                      "judged") from None
    current = "\n".join(body).replace("\\", "/").casefold()
    return {path for path in paths
            if re.search(re.escape(path.replace("\\", "/").casefold()) + r"(?![\w-]|\.\w)",
                         current)}


def check_layout(lines):
    if [line for line in lines if line.startswith("## ")] != list(LAYOUT):
        raise Refusal("memory/STATUS.md is not in the four-section layout (already moved?)")


def open_ids(lines):
    entries = [ENTRY.match(line) for line in section_body(lines, "## Deferred")]
    return [entry["id"] for entry in entries
            if entry is not None and entry["verdict"] in OPEN_VERDICTS]


def check_deferred(text, opened):
    lines = text.rstrip("\n").split("\n")
    for index, line in enumerate(lines):
        if len(line) > 200:
            raise Refusal(f"line {index + 1} of the Deferred file is {len(line)} characters, "
                          f"over 200")
    blank = next((index for index, line in enumerate(lines) if not line.strip()), None)
    if blank is None:
        raise Refusal("the Deferred file has no blank line after its preamble")
    if blank > 3:
        raise Refusal(f"the Deferred file's preamble is {blank} lines, over 3")
    for index, line in enumerate(lines[:blank]):
        if ENTRY.match(line):
            raise Refusal(f"line {index + 1} of the Deferred file is an entry in the preamble")
    for index in range(blank + 1, len(lines)):
        if not lines[index].strip():
            raise Refusal(f"line {index + 1} of the Deferred file is a second blank line")
    ids = []
    for index in range(blank + 1, len(lines)):
        entry = ENTRY.match(lines[index])
        if entry is None:
            raise Refusal(f"line {index + 1} of the Deferred file is not an entry")
        if entry["verdict"] == "CLOSED":
            raise Refusal(f"line {index + 1} of the Deferred file is CLOSED entry {entry['id']}")
        if not OPEN_ENTRY.match(lines[index]):
            raise Refusal(f"line {index + 1} of the Deferred file: entry {entry['id']} is not "
                          f"in the open-entry form: OPEN or OPEN-DRIFTED, a known route, "
                          f"vYYYY-MM-DD, a title")
        ids.append(entry["id"])
    duplicated = list(dict.fromkeys(entry_id for entry_id in ids if ids.count(entry_id) > 1))
    if duplicated:
        raise Refusal(f"duplicate IDs in the Deferred file: {', '.join(duplicated)}")
    repeated = list(dict.fromkeys(entry_id for entry_id in opened if opened.count(entry_id) > 1))
    if repeated:
        raise Refusal(f"memory/STATUS.md lists open ID(s) more than once: {', '.join(repeated)}")
    if set(ids) != set(opened):
        missing = [entry_id for entry_id in opened if entry_id not in ids]
        extra = [entry_id for entry_id in ids if entry_id not in opened]
        raise Refusal(f"the Deferred file's IDs differ from the open entries of "
                      f"memory/STATUS.md: missing {', '.join(missing) or 'none'}; "
                      f"extra {', '.join(extra) or 'none'}")
    return ids


def plan_migration(status_text, deferred_text, day, today):
    lines = status_text.split("\n")
    if lines[-1] == "":
        lines.pop()
    check_layout(lines)
    kept = len(check_deferred(deferred_text, open_ids(lines)))
    deferred = section_body(lines, "## Deferred")
    entries = [ENTRY.match(line) for line in deferred]
    moved = sum(1 for entry in entries if entry is not None and entry["verdict"] == "CLOSED")
    head = lines[:lines.index("## Deferred")]
    set_updated(head, today)
    status = "\n".join(head) + "\n## Deferred\n\n" + deferred_text.rstrip("\n") + "\n"
    note_block = (f"# {day.isoformat()} — STATUS move: the Deferred register as it stood\n\n"
                  + "\n".join(deferred) + "\n")
    backlog = ("# Backlog candidates\n\n"
               + "\n".join(section_body(lines, "## Backlog candidates")) + "\n")
    notes = ("# Notes for future features\n\n"
             + "\n".join(section_body(lines, "## Notes for future features")) + "\n")
    return Migration(status, note_block, backlog, notes, kept, moved)


def normalise_path(path):
    path = DRIVE_FORM.sub(r"\1:", path)
    return path.replace("/", "\\").rstrip("\\").casefold()


def is_at_tree(cwd, tree):
    cwd, tree = normalise_path(cwd), normalise_path(tree)
    return cwd == tree or cwd.startswith(tree + "\\")


def started_after(later, earlier):
    numbers = all(isinstance(value, (int, float)) and not isinstance(value, bool)
                  for value in (later, earlier))
    return numbers and later > earlier


def transcript_start(session_id):
    if not isinstance(session_id, str) or SESSION_ID.fullmatch(session_id) is None:
        return None
    epoch = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)
    try:
        matches = list(Path(os.path.expanduser(TRANSCRIPTS)).glob(f"*/{session_id}.jsonl"))
        if len(matches) != 1:
            return None
        with open(matches[0], "rb") as handle:
            for line in handle:
                try:
                    record = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if not (isinstance(record, dict) and isinstance(record.get("timestamp"), str)):
                    continue
                try:
                    moment = datetime.datetime.fromisoformat(record["timestamp"])
                except ValueError:
                    continue
                if moment.utcoffset() is not None:
                    return (moment - epoch) // datetime.timedelta(milliseconds=1)
    except OSError:
        return None
    return None


def first_start(entry):
    started = entry.get("startedAt")
    if not isinstance(started, (int, float)) or isinstance(started, bool):
        return started
    found = transcript_start(entry.get("sessionId"))
    if found is None:
        return started
    return found if found < started else started


def list_command_in(text):
    lines = text.split("\n")
    if "## session-launch" not in lines:
        return None
    for line in lines[lines.index("## session-launch") + 1:]:
        if line.startswith("## "):
            return None
        if line.startswith(LIST_PREFIX):
            value = line[len(LIST_PREFIX):].strip()
            span = SPAN.search(value)
            if (value.casefold().startswith(UNBOUND_VALUES) or span is None
                    or span.group(1).strip().casefold() in UNBOUND_VALUES):
                return None
            return span.group(1)
    return None


def session_line(entry):
    fields = [str(entry.get(key) or "-") for key in ("id", "name", "kind")]
    return "  ".join(fields + [entry["cwd"], session_key(entry)])


def session_key(entry):
    return str(entry.get("sessionId") or "-")


def at_tree(sessions, tree):
    return [entry for entry in sessions
            if isinstance(entry, dict) and isinstance(entry.get("cwd"), str)
            and is_at_tree(entry["cwd"], tree)]


def fill_predecessor(text, source, ident):
    count = text.count(PREDECESSOR_TOKEN)
    if count != 1:
        raise Refusal(f"{source} holds {count} {PREDECESSOR_TOKEN} tokens, not one")
    fill = "" if ident == "none" else f' followed by "; predecessor {ident}"'
    return text.replace(PREDECESSOR_TOKEN, fill)


def fill_brief(text, brief):
    return BRIEF_TOKEN.join(piece if brief is None else piece.replace(BRIEF_TOKEN, brief)
                            for piece in text.split(BRIEF_ESCAPE))


def check_brief_tokens(texts, briefs):
    if briefs > 1:
        for source, text in texts:
            if any(BRIEF_TOKEN in piece for piece in text.split(BRIEF_ESCAPE)):
                raise Refusal(f"{source} holds a {BRIEF_TOKEN} token, and the write places "
                              f"{briefs} briefs, not one")


def check_record_name(name):
    if not RECORD_NAME.fullmatch(name):
        raise Refusal(f"{name} is not a .md file name without a path separator")
    folded = name.casefold()
    if folded in RESERVED_RECORDS or DATE.fullmatch(folded[:-len(".md")]):
        names = [Path(path).name for path in APPEND_PATHS]
        raise Refusal(f"memory/{name} is reserved: STATUS.md, a dated note YYYY-MM-DD.md, "
                      f"{', '.join(names[:-1])} or {names[-1]}")


def check_brief_name(name):
    if not BRIEF_NAME.fullmatch(name):
        raise Refusal(f"{name} is not a dated brief name YYYY-MM-DD-<slug>.md")


def status_set(root, section, source):
    path = root / "memory" / "STATUS.md"
    if not path.is_file():
        raise Refusal(f"no memory/STATUS.md under {root}")
    body = read_input(source)
    write_lf(path, replace_section(read_lf(path), section, body, datetime.date.today()))
    return 0


def status_line(root, section, key, source):
    path = root / "memory" / "STATUS.md"
    if not path.is_file():
        raise Refusal(f"no memory/STATUS.md under {root}")
    data = path.read_bytes()
    digest = hashlib.sha256(data).digest()
    try:
        text = data.decode("utf-8").replace("\r\n", "\n")
    except UnicodeDecodeError as error:
        raise Refusal(f"cannot read memory/STATUS.md: {error}") from None
    line = None if source is None else entry_line(read_input(source), key, source)
    changed = change_entry(text, section, key, line, datetime.date.today())
    if not path.is_file() or hashlib.sha256(path.read_bytes()).digest() != digest:
        raise Refusal("memory/STATUS.md changed since it was read; nothing written")
    write_lf(path, changed)
    return 0


def parse_day(date):
    if date is None:
        return datetime.date.today()
    try:
        if not DATE.fullmatch(date):
            raise ValueError
        return datetime.date.fromisoformat(date)
    except ValueError:
        raise Refusal(f"invalid --date {date}; expected YYYY-MM-DD") from None


def note_append(root, source, date):
    day = parse_day(date)
    memory = root / "memory"
    if not memory.is_dir():
        raise Refusal(f"no memory/ directory under {root}")
    content = read_input(source)
    path = memory / f"{day.isoformat()}.md"
    existing = read_lf(path) if path.is_file() else ""
    write_lf(path, append_note(existing, content))
    return 0


def status_migrate(root, source, date):
    day = parse_day(date)
    today = datetime.date.today()
    path = root / "memory" / "STATUS.md"
    if not path.is_file():
        raise Refusal(f"no memory/STATUS.md under {root}")
    data = path.read_bytes()
    digest = hashlib.sha256(data).digest()
    try:
        text = data.decode("utf-8").replace("\r\n", "\n")
    except UnicodeDecodeError as error:
        raise Refusal(f"cannot read memory/STATUS.md: {error}") from None
    targets = [root / "memory" / "backlog-candidates.md",
               root / "memory" / "notes-for-future-features.md"]
    for target in targets:
        if target.exists():
            raise Refusal(f"memory/{target.name} already exists")
    deferred_text = read_input(source)
    migration = plan_migration(text, deferred_text, day, today)
    if not path.is_file() or hashlib.sha256(path.read_bytes()).digest() != digest:
        raise Refusal("memory/STATUS.md changed since it was read; nothing written")
    for target in targets:
        if target.exists():
            raise Refusal(f"memory/{target.name} already exists")
    note = root / "memory" / f"{day.isoformat()}.md"
    if note.is_file():
        try:
            read_lf(note)
        except (OSError, UnicodeDecodeError) as error:
            raise Refusal(f"cannot read memory/{day.isoformat()}.md: {error}") from None
    write_lf(targets[0], migration.backlog)
    write_lf(targets[1], migration.notes)
    write_lf(note, append_note(read_lf(note) if note.is_file() else "", migration.note_block))
    write_lf(path, migration.status)
    print(f"kept {migration.kept} open entries; moved {migration.moved} CLOSED entries and "
          f"the register's full text to memory/{day.isoformat()}.md")
    print("wrote memory/backlog-candidates.md and memory/notes-for-future-features.md")
    print(f"memory/STATUS.md: {len(data)} -> {len(migration.status.encode('utf-8'))} bytes")
    return 0


def git(root, *args):
    result = subprocess.run(["git", *args], cwd=root, stdin=subprocess.DEVNULL,
                            capture_output=True)
    return (result.returncode, result.stdout.decode("utf-8", "replace"),
            result.stderr.decode("utf-8", "replace"))


def first_line(*outputs):
    for output in outputs:
        for line in output.splitlines():
            if line.strip():
                return line.strip()
    return "no output"


def memory_paths(root, paths):
    memory = (root / "memory").resolve()
    relative = []
    for path in paths:
        resolved = (root / path).resolve()
        if memory not in resolved.parents:
            raise Refusal(f"{path} is not a path below memory/")
        relative.append("memory/" + resolved.relative_to(memory).as_posix())
    return relative


def commit(root, message, paths):
    paths = memory_paths(root, paths)
    code, out, err = git(root, "add", "--", *paths)
    if code:
        raise Refusal(f"git add failed: {first_line(err, out)}")
    code, out, err = git(root, "commit", "-F", str(Path(message).resolve()), "--", *paths)
    if code:
        raise Refusal(f"nothing committed under memory/: {first_line(err, out)}")
    code, out, err = git(root, "log", "-1", "--format=%h %s")
    if code:
        raise Refusal(f"git log failed: {first_line(err, out)}")
    print(out.strip())
    return 0


def list_sessions(root):
    command = None
    for path in sorted((root / ".claude" / "bindings").glob("*.md")):
        text = read_lf(path)
        if "## session-launch" in text.split("\n"):
            command = list_command_in(text)
            break
    if command is None:
        return None
    try:
        result = subprocess.run(command, shell=True, capture_output=True, timeout=LIST_TIMEOUT)
    except subprocess.TimeoutExpired as expired:
        raise Refusal(f"List command timed out after {LIST_TIMEOUT}s: {command}: "
                      + first_line((expired.stderr or b"").decode("utf-8", "replace"),
                                   (expired.stdout or b"").decode("utf-8", "replace"))) from None
    if result.returncode:
        raise Refusal(f"List command exited {result.returncode}: {command}: "
                      + first_line(result.stderr.decode("utf-8", "replace"),
                                   result.stdout.decode("utf-8", "replace")))
    try:
        sessions = json.loads(result.stdout.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        sessions = None
    if not isinstance(sessions, list):
        raise Refusal(f"List command output is not a JSON array: {command}")
    return sessions


def child_processes(pid):
    try:
        result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                                 f"Get-CimInstance Win32_Process -Filter 'ParentProcessId={pid}' "
                                 "| Select-Object ProcessId,Name | ConvertTo-Json -Compress"],
                                capture_output=True, timeout=LIST_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise Refusal(f"children read of pid {pid} timed out after {LIST_TIMEOUT}s") from None
    except OSError as error:
        raise Refusal(f"children read of pid {pid} could not run powershell.exe: "
                      f"{error}") from None
    if result.returncode:
        raise Refusal(f"children read of pid {pid} exited {result.returncode}: "
                      + first_line(result.stderr.decode("utf-8", "replace"),
                                   result.stdout.decode("utf-8", "replace")))
    text = result.stdout.decode("utf-8", "replace").strip()
    try:
        children = json.loads(text) if text else []
    except json.JSONDecodeError:
        children = None
    if isinstance(children, dict):
        children = [children]
    if not (isinstance(children, list)
            and all(isinstance(child, dict) and isinstance(child.get("ProcessId"), int)
                    and not isinstance(child["ProcessId"], bool)
                    and isinstance(child.get("Name"), str) for child in children)):
        raise Refusal(f"children read of pid {pid} output is not process objects")
    return [(child["ProcessId"], child["Name"]) for child in children]


def sessions_at(root, tree, vacant=False):
    sessions = list_sessions(root)
    if sessions is None:
        print("no List command bound", file=sys.stderr)
        return 2
    matched = at_tree(sessions, tree)
    for entry in matched:
        print(session_line(entry))
    return 3 if vacant and matched else 0


def sessions_new(root, tree, wait, since):
    saved = {line.rsplit("  ", 1)[-1].strip() for line in read_input(since).split("\n")
             if line.strip()}
    deadline = time.monotonic() + wait
    while True:
        sessions = list_sessions(root)
        if sessions is None:
            print("no List command bound", file=sys.stderr)
            return 2
        new = [entry for entry in at_tree(sessions, tree) if session_key(entry) not in saved]
        if new:
            for entry in new:
                print(session_line(entry))
            return 0
        left = deadline - time.monotonic()
        if left <= 0:
            raise Refusal(f"no new session at {tree} within {wait:g}s")
        time.sleep(min(WAIT_POLL, left))


def predecessor_case(sessions, tree, session_id):
    entry = next((entry for entry in sessions
                  if isinstance(entry, dict) and entry.get("sessionId") == session_id), None)
    if entry is None:
        return "gone", None
    cwd = entry.get("cwd")
    if not (isinstance(cwd, str) and is_at_tree(cwd, tree)):
        return f"elsewhere {cwd if isinstance(cwd, str) else '-'}", None
    start = first_start(entry)
    if not any(other is not entry and isinstance(other, dict)
               and isinstance(other.get("cwd"), str) and is_at_tree(other["cwd"], tree)
               and started_after(first_start(other), start)
               for other in sessions):
        return "alone", None
    if entry.get("id") in (None, ""):
        return "no-id", None
    return f"stop {entry['id']}", entry


def predecessor(root, tree, session_id, wait):
    deadline = time.monotonic() + wait
    while True:
        sessions = list_sessions(root)
        if sessions is None:
            print("no List command bound", file=sys.stderr)
            return 2
        line, entry = predecessor_case(sessions, tree, session_id)
        if entry is None:
            print(line)
            return 0
        pid = entry.get("pid")
        if not isinstance(pid, int) or isinstance(pid, bool):
            print(line)
            return 0
        children = child_processes(pid)
        if not children:
            print(line)
            return 0
        left = deadline - time.monotonic()
        if left <= 0:
            print("children " + ", ".join(f"{p} {n}" for p, n in children))
            return 0
        time.sleep(min(WAIT_POLL, left))


def session_id():
    return os.environ.get("CLAUDE_CODE_SESSION_ID") or "none"


class GitBackend:
    release_past_dirty = False
    leave_out_unchanged = False

    def __init__(self, root):
        self.root = root

    def main_name(self, value):
        return "master" if value is None else value

    def lock_dir(self):
        path = Path(self._run("read", "rev-parse", "--git-common-dir")
                    .decode("utf-8", "replace").strip())
        return path if path.is_absolute() else self.root / path

    def _run(self, step, *args):
        try:
            result = subprocess.run(["git", "-C", str(self.root), *args],
                                    stdin=subprocess.DEVNULL, capture_output=True)
        except FileNotFoundError:
            raise Refusal(f"{step}: git not found") from None
        if result.returncode:
            raise Refusal(f"{step}: " + first_line(result.stderr.decode("utf-8", "replace"),
                                                   result.stdout.decode("utf-8", "replace")))
        return result.stdout

    def branch(self):
        return self._run("read", "branch", "--show-current").decode("utf-8", "replace").strip()

    def dirty(self):
        output = self._run("read", "status", "--porcelain=v1", "-z", "--untracked-files=all")
        fields = iter(output.decode("utf-8", "replace").split("\0"))
        paths = []
        for entry in fields:
            if entry:
                paths.append(entry[3:])
                if {"R", "C"} & set(entry[:2]):
                    paths.append(next(fields))
        return paths

    def head(self):
        return self._run("read", "rev-parse", "HEAD").decode("utf-8", "replace").strip()

    def check_in(self, paths, message):
        indexed = self._run("check-in", "ls-files", "-z", "--",
                            *paths).decode("utf-8", "replace").split("\0")
        added = [path for path in paths
                 if path in indexed or os.path.lexists(self.root / path)]
        if added:
            self._run("check-in", "add", "--", *added)
        self._run("check-in", "commit", "-F", os.path.abspath(message), "--", *paths)

    def unstage(self, paths):
        if not paths:
            return
        batch, count = [], 0
        for path in self._spelled(paths):
            if batch and count + len(path) + 3 > ARGV_ROOM:
                self._run("check-in", "reset", "-q", "--", *batch)
                batch, count = [], 0
            batch.append(path)
            count += len(path) + 3
        self._run("check-in", "reset", "-q", "--", *batch)

    def blob(self, commit, path):
        return self._run("pin", "show", f"{commit}:{path}")

    def gitlinks(self, commit):
        output = self._run("pin", "ls-tree", "-r", "-z", "--full-tree", commit)
        fields = [field for field in output.decode("utf-8", "replace").split("\0") if field]
        entries = [field.split("\t", 1) for field in fields]
        return {path for metadata, path in entries if metadata.startswith("160000 ")}

    def parent(self, commit):
        return self._run("pin", "rev-parse", f"{commit}^").decode("utf-8", "replace").strip()

    def changed(self, commit):
        output = self._run("pin", "diff-tree", "-r", "--no-commit-id", "--name-only", "-z", commit)
        return [path for path in output.decode("utf-8", "replace").split("\0") if path]

    def tip(self, name):
        return self._run(f"tip {name}", "rev-parse", "--verify",
                         f"refs/heads/{name}^{{commit}}").decode("utf-8", "replace").strip()

    def _merge_base(self, main, branch):
        return self._run("merge-base", "merge-base", f"refs/heads/{main}",
                         f"refs/heads/{branch}").decode("utf-8", "replace").strip()

    def _name_status(self, base, ref):
        output = self._run("changed", "diff", "--name-status", "--no-renames", "-z", base, ref)
        fields = [field for field in output.decode("utf-8", "replace").split("\0") if field]
        changes = []
        for index in range(0, len(fields), 2):
            if fields[index] not in ("A", "M", "T", "D") or index + 1 == len(fields):
                raise Refusal(f"changed: unrecognised status {fields[index]}")
            changes.append((fields[index], fields[index + 1]))
        return changes

    def changed_from_main(self, main, branch):
        return self._name_status(self._merge_base(main, branch), f"refs/heads/{branch}")

    def moved_on_main(self, main, branch):
        tip = self.tip(main)
        base = self._merge_base(main, branch)
        return base, tip, self._name_status(base, tip)

    def summary(self, commit):
        return self._run("pin", "log", "-1", "--format=%h %s",
                         commit).decode("utf-8", "replace").strip()

    def _tree_names(self, step, rev):
        output = self._run(step, "ls-tree", "-r", "-z", "--name-only", rev)
        return {os.path.normcase(name): name
                for name in output.decode("utf-8", "replace").split("\0") if name}

    def held_in(self, commit, paths):
        names = self._tree_names("read", commit)
        return {path for path in paths if os.path.normcase(path) in names}

    def _spelled(self, paths):
        names = self._tree_names("check-in", "HEAD")
        return [names.get(os.path.normcase(path), path) for path in paths]

    def remove_in(self, paths, message):
        spelled = self._spelled(paths)
        descriptor, file = tempfile.mkstemp(prefix="hub-sweep-", suffix=".txt")
        try:
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(b"\0".join(os.fsencode(path) for path in spelled))
            self._run("check-in", "--literal-pathspecs", "rm", "-q",
                      f"--pathspec-from-file={file}", "--pathspec-file-nul")
            left = [path for path in spelled if os.path.lexists(self.root / path)]
            if left:
                raise Refusal(f"check-in: git rm left {' '.join(left)}")
            self._run("check-in", "--literal-pathspecs", "commit", "-F", os.path.abspath(message),
                      f"--pathspec-from-file={file}", "--pathspec-file-nul")
        finally:
            Path(file).unlink(missing_ok=True)

    def deleted(self, commit):
        output = self._run("pin", "diff-tree", "-r", "--no-commit-id", "--name-only",
                           "--diff-filter=D", "-z", commit)
        return [path for path in output.decode("utf-8", "replace").split("\0") if path]

    def way_back(self, base):
        return "git show <sweep>^:memory/handoffs/<name>\n<sweep> is this commit."


def run_argv(argv, cwd=None):
    return subprocess.run(argv, cwd=cwd or tempfile.gettempdir(), stdin=subprocess.DEVNULL,
                          capture_output=True)


def cm_lines(data):
    lines = [line[:-1] if line.endswith("\r") else line
             for line in data.decode("utf-8", "surrogateescape").split("\n")]
    return [line for line in lines if line.strip()]


class PlasticBackend:
    release_past_dirty = True
    leave_out_unchanged = True

    def __init__(self, root):
        self.root = root
        self.spec = None

    def main_name(self, value):
        name = "main" if value is None else value
        return name[1:] if name.startswith("/") else name

    def lock_dir(self):
        path = self.root / ".plastic"
        if not path.is_dir():
            raise Refusal(f"read: {os.path.abspath(self.root)} is not a Plastic workspace "
                          f"(no .plastic)")
        return path

    def _client(self):
        return [shutil.which("cm")]

    def _cm(self, step, *args, cwd=None):
        client = self._client()
        if client[0] is None:
            raise Refusal(f"{step}: cm not found")
        try:
            result = run_argv([*client, *args], cwd=cwd)
        except FileNotFoundError:
            raise Refusal(f"{step}: cm not found") from None
        if result.returncode:
            raise Refusal(f"{step}: " + first_line(result.stderr.decode("utf-8", "replace"),
                                                   result.stdout.decode("utf-8", "replace")))
        return result.stdout

    def branch(self):
        root = os.path.abspath(self.root)
        if not root.isascii():
            raise Refusal(f"read: {root}: non-ASCII hub root")
        lines = cm_lines(self._cm("read", "wi", root))
        match = BRANCH_LINE.fullmatch(lines[0]) if lines else None
        if match is None or len(lines) > 1:
            line = "no output" if not lines else lines[0] if match is None else lines[1]
            raise Refusal(f"read: cm wi: unrecognised line: {line}")
        self.spec = match.group(2)
        name = match.group(1)
        return name[1:] if name.startswith("/") else name

    def head(self):
        lines = cm_lines(self._cm("read", "status", os.path.abspath(self.root), "--header",
                                  "--machinereadable"))
        for line in lines:
            header = STATUS_HEADER.match(line)
            if header is not None:
                return header.group(1)
        raise Refusal(f"read: cm status: no STATUS header: {lines[0] if lines else 'no output'}")

    def dirty(self):
        root = os.path.abspath(self.root)
        if not root.isascii():
            raise Refusal(f"read: {root}: non-ASCII hub root")
        script = os.path.join(root, ".claude", "references", "vc-plastic", "clean-read.py")
        if not os.path.isfile(script):
            raise Refusal(f"read: no Clean read at {script}")
        result = run_argv([sys.executable, "-B", script, root])
        if result.returncode:
            raise Refusal("read: " + first_line(result.stdout.decode("utf-8", "replace"),
                                                result.stderr.decode("utf-8", "replace")))
        prefix = os.path.normcase(root) + os.sep
        paths = [line[len(prefix):].replace("\\", "/")
                 if os.path.normcase(line).startswith(prefix) else line
                 for line in cm_lines(result.stdout)]
        return [path for path in paths
                if not any(other.startswith(path + "/") for other in paths)]

    def _path(self, path):
        return os.path.join(os.path.abspath(self.root), *path.split("/"))

    def _status(self):
        lines = cm_lines(self._cm("check-in", "status", os.path.abspath(self.root),
                                  "--machinereadable"))
        index = next((index for index, line in enumerate(lines)
                      if STATUS_HEADER.match(line)), None)
        if index is None:
            raise Refusal(f"check-in: cm status: no STATUS header: "
                          f"{lines[0] if lines else 'no output'}")
        kinds = {}
        for line in lines[:index] + lines[index + 1:]:
            kind, _, rest = line.partition(" ")
            fields = rest.rsplit(" ", 2)
            if len(fields) != 3 or fields[1] not in ("True", "False") or fields[2] != "NO_MERGES":
                raise Refusal(f"check-in: cm status: unrecognised line: {line}")
            move = MOVE_TEXT.fullmatch(fields[0])
            if move:
                source, destination = move.groups()
                kinds[os.path.normcase(source)] = (kind, None)
                kinds[os.path.normcase(destination)] = (kind, source)
            else:
                kinds[os.path.normcase(fields[0])] = (kind, None)
        return STATUS_HEADER.match(lines[index]).group(1), kinds

    def check_in(self, paths, message):
        for path in paths:
            if not path.isascii():
                raise Refusal(f"check-in: {path}: non-ASCII name")
        n, kinds = self._status()
        memory = os.path.normcase(os.path.join(os.path.abspath(self.root), "memory")) + os.sep
        private = []
        everything = False
        for path in paths:
            kind = kinds.get(os.path.normcase(self._path(path)))
            if kind is None:
                raise Refusal(f"check-in: {path}: unlisted")
            if kind[0] == "PR":
                private.append(path)
            elif kind[0] == "LD":
                everything = True
            elif not (kind[0] in ("CH", "CO", "AD", "DE")
                      or kind[0] in ("MV", "CH+MV") and kind[1] is not None
                      and os.path.normcase(kind[1]).startswith(memory)):
                raise Refusal(f"check-in: {path}: {kind[0]}")
        files, directories = [], []
        checking_in = False
        try:
            for path in private:
                for line in cm_lines(self._cm("check-in", "add", self._path(path))):
                    item = ADDED_ITEM.fullmatch(line)
                    if item is None:
                        continue
                    if os.path.normcase(item.group(1)) == os.path.normcase(self._path(path)):
                        files.append(self._path(path))
                    else:
                        directories.append(item.group(1))
            checking_in = True
            self._cm("check-in", "ci", *(self._path(path) for path in paths),
                     *(["--all"] if everything else []),
                     f"-commentsfile={os.path.abspath(message)}")
        except Exception as error:
            if checking_in:
                try:
                    moved = self.head() != n
                except Exception:
                    moved = True
                if moved:
                    raise
            failed = []
            for item in files + sorted(directories, key=lambda item: len(Path(item).parts),
                                       reverse=True):
                try:
                    self._cm("check-in", "undo", item)
                except Exception as failure:
                    failed.append(f"{item} ({failure})")
            if failed:
                raise Refusal(f"{error}; not undone: {', '.join(failed)}") from error
            raise

    def unstage(self, paths):
        n, kinds = self._status()
        undone = []
        for path in paths:
            kind = kinds.get(os.path.normcase(self._path(path)))
            if (kind is not None and kind[0] in ("CO", "CH")
                    and raw_bytes(self.root / path) == self.blob(n, path)):
                self._cm("check-in", "undo", self._path(path))
                undone.append(path)
        if undone:
            n, kinds = self._status()
            for path in undone:
                kind = kinds.get(os.path.normcase(self._path(path)))
                if (kind is not None and kind[0] in ("CO", "CH")
                        and raw_bytes(self.root / path) == self.blob(n, path)):
                    raise Refusal(f"check-in: {path}: still {kind[0]} after cm undo")

    def _spec(self):
        if self.spec is None:
            self.branch()
        return self.spec

    def blob(self, commit, path):
        directory = tempfile.mkdtemp()
        try:
            target = os.path.join(directory, "blob")
            self._cm("pin", "cat", f"{self._path(path)}#cs:{commit}", f"--file={target}")
            try:
                return Path(target).read_bytes()
            except OSError:
                raise Refusal(f"pin: cm cat wrote no file for {path}") from None
        finally:
            shutil.rmtree(directory, ignore_errors=True)

    def parent(self, commit):
        lines = cm_lines(self._cm("pin", "find", "changeset", f"where changesetid={commit}",
                                  "--format={changesetid}|{parent}|{branch}", "--nototal",
                                  "on", "repository", f"'{self._spec()}'"))
        match = re.fullmatch(rf"{re.escape(commit)}\|(-?\d+)\|.*", lines[0]) if lines else None
        if match is None or len(lines) > 1:
            line = "no output" if not lines else lines[0] if match is None else lines[1]
            raise Refusal(f"pin: cm find: unrecognised line: {line}")
        return match.group(1)

    def _log_items(self, commit):
        lines = cm_lines(self._cm("pin", "log", f"cs:{commit}@rep:{self._spec()}",
                                  "--csformat={changesetid}|{newline}{items}",
                                  "--itemformat={path}|{shortstatus}|{fullstatus}{newline}"))
        if not lines or lines[0] != f"{commit}|":
            raise Refusal(f"pin: cm log: unrecognised line: {lines[0] if lines else 'no output'}")
        for line in lines[1:]:
            fields = line.rsplit("|", 2)
            if len(fields) != 3 or not fields[0].startswith("/"):
                raise Refusal(f"pin: cm log: unrecognised line: {line}")
            yield fields[0], fields[1]

    def changed(self, commit):
        paths = []
        for item, status in self._log_items(commit):
            path = item[1:]
            if item == "/memory/handoffs" and status == "D":
                paths += self._handoffs_at("pin", self.parent(commit))
            elif path and not (self.root / path).is_dir():
                paths.append(path)
        return paths

    def tip(self, name):
        lines = cm_lines(self._cm(f"tip {name}", "find", "changeset", f"where branch='{name}'",
                                  "--format={changesetid}|{parent}|{branch}", "--nototal",
                                  "on", "repository", f"'{self._spec()}'"))
        kept = []
        for line in lines:
            match = re.fullmatch(r"(\d+)\|(-?\d+)\|(.+)", line)
            if match is None:
                raise Refusal(f"tip {name}: cm find: unrecognised line: {line}")
            number, parent, full = match.groups()
            if (full[1:] if full.startswith("/") else full) == name:
                kept.append((number, parent))
        parents = {parent for _, parent in kept}
        tips = [number for number, _ in kept if number not in parents]
        if len(tips) != 1:
            raise Refusal(f"tip {name}: cm find: {len(tips)} tips on {name}")
        return tips[0]

    def changed_from_main(self, main, branch):
        current = self.branch()
        if current != main:
            raise Refusal(f"read: on branch {current}, not {main}")
        lines = cm_lines(self._cm("changed", "merge", f"br:/{branch}", "--machinereadable",
                                  cwd=os.path.abspath(self.root)))
        if lines == [PREVIEW_NONE]:
            return []
        if not lines:
            raise Refusal("changed: cm merge: unrecognised line: no output")
        changes = []
        for line in lines:
            for status, pattern in PREVIEW_LINES:
                match = pattern.fullmatch(line)
                if match is not None:
                    break
            else:
                raise Refusal(f"changed: cm merge: unrecognised line: {line}")
            path = match.group(1)[1:]
            parts = path.split("/")
            if parts[0] == "packs" and len(parts) > 2 and not parts[1].isascii():
                raise Refusal(f"changed: cm merge: non-ASCII name: {path}")
            changes.append((status, path))
        return changes

    def moved_on_main(self, main, branch):
        raise Refusal("read: no read of the target's changes on Plastic SCM")

    def summary(self, commit):
        lines = cm_lines(self._cm("pin", "find", "changeset", f"where changesetid={commit}",
                                  "--format={changesetid}|{comment}", "--nototal",
                                  "--encoding=utf-8", "on", "repository", f"'{self._spec()}'"))
        if not lines or not lines[0].startswith(f"{commit}|"):
            raise Refusal(f"pin: cm find: unrecognised line: "
                          f"{lines[0] if lines else 'no output'}")
        return f"cs:{commit} {lines[0][len(commit) + 1:]}"

    def _handoffs_at(self, step, commit):
        lines = cm_lines(self._cm(step, "ls", "/memory/handoffs",
                                  f"--tree=cs:{commit}@rep:{self._spec()}", "-R",
                                  "--format={path}|{type}"))
        names = []
        for line in lines:
            path, separator, kind = line.rpartition("|")
            if not separator or not path.startswith("/"):
                raise Refusal(f"{step}: cm ls: unrecognised line: {line}")
            if kind != "dir":
                names.append(path[1:])
        return names

    def held_in(self, commit, paths):
        if not paths:
            return set()
        try:
            names = self._handoffs_at("read", commit)
        except Refusal as error:
            if str(error) != NO_HANDOFFS:
                raise
            names = []
        held = {os.path.normcase(name) for name in names}
        return {path for path in paths
                if not path.isascii() or os.path.normcase(path) in held}

    def remove_in(self, paths, message):
        for path in paths:
            if not path.isascii():
                raise RemovalHalted(f"check-in: {path}: non-ASCII name")
        comments = os.path.abspath(message)
        if not os.path.isfile(comments):
            raise RemovalHalted(f"check-in: no comments file at {comments}")
        try:
            n = self.head()
        except Exception as error:
            raise RemovalHalted(str(error)) from error
        folder = self._path("memory/handoffs")
        try:
            for path in paths:
                (self.root / path).unlink()
            left = [path for path in paths if os.path.lexists(self.root / path)]
            if left:
                raise Refusal(f"check-in: unlink left {' '.join(left)}")
            if not listed_briefs(self.root):
                for directory, _names, _files in os.walk(folder, topdown=False):
                    os.rmdir(directory)
            self._cm("check-in", "ci", folder, "--all", f"-commentsfile={comments}")
        except Exception as error:
            cause = str(error) if isinstance(error, Refusal) else f"check-in: {error}"
            try:
                moved = self.head() != n
            except Exception as failure:
                raise RemovalHalted(f"{cause}; head unread: {failure}", None) from error
            if moved:
                raise
            try:
                self._cm("check-in", "undo", folder,
                         *(["-R"] if os.path.lexists(folder) else []))
                _n, kinds = self._status()
            except Exception as failure:
                raise RemovalHalted(f"{cause}; not undone: {failure}", False) from error
            mark = os.path.normcase(folder)
            if any(key == mark or key.startswith(mark + os.sep) for key in kinds):
                raise RemovalHalted(f"{cause}; not undone: {folder} still pending",
                                    False) from error
            raise RemovalHalted(cause) from error

    def deleted(self, commit):
        paths = []
        for item, status in self._log_items(commit):
            if status != "D":
                continue
            if item == "/memory/handoffs":
                paths += self._handoffs_at("pin", self.parent(commit))
            else:
                paths.append(item[1:])
        return paths

    def way_back(self, base):
        return (f'cm cat "serverpath:/memory/handoffs/<name>#cs:{base}@rep:{self._spec()}" '
                f"--file=<target>\n"
                f"<name> is written with /; <target> is the file to write it to.")


def vc_system_in(text):
    section = False
    for line in text.split("\n"):
        if line.startswith("## "):
            section = line.rstrip() == "## vc"
        elif section and line.startswith(SYSTEM_PREFIX):
            return line[len(SYSTEM_PREFIX):].strip()
    return None


def binding_texts(root):
    for path in sorted((root / ".claude" / "bindings").glob("*.md")):
        if not path.is_file():
            continue
        try:
            text = read_lf(path)
        except (OSError, UnicodeDecodeError) as error:
            raise Refusal(f"read: cannot read {path}: {error}") from None
        yield text


def backend_for(root):
    for text in binding_texts(root):
        value = vc_system_in(text)
        if value is None:
            continue
        if re.match(r"Plastic SCM", value, re.IGNORECASE):
            return PlasticBackend(root)
        if re.match(r"git\b", value, re.IGNORECASE):
            return GitBackend(root)
        raise Refusal(f"read: the vc binding's System names neither git nor Plastic SCM: "
                      f"{value}")
    return GitBackend(root)


def check_top_level(backend):
    if not isinstance(backend, GitBackend):
        return
    root = os.path.abspath(backend.root)
    try:
        top = backend._run("read", "rev-parse",
                           "--show-toplevel").decode("utf-8", "replace").strip()
    except Refusal as refusal:
        if str(refusal) == "read: git not found":
            raise
        top = ""
    if not top or normalise_path(os.path.realpath(top)) != normalise_path(os.path.realpath(root)):
        raise Refusal(f"read: {root} is not under version control")


def version_triple(text):
    if isinstance(text, str) and re.fullmatch(r"\d+\.\d+\.\d+", text):
        return tuple(int(part) for part in text.split("."))
    return None


def pack_version(data):
    try:
        lines = data.decode("utf-8").replace("\r\n", "\n").split("\n")
    except UnicodeDecodeError:
        return None, "not UTF-8"
    if lines[0] != "---" or "---" not in lines[1:]:
        return None, "no frontmatter"
    for line in lines[1:lines.index("---", 1)]:
        if line.startswith("version:"):
            value = line[len("version:"):].strip()
            triple = version_triple(value)
            return (triple, value) if triple else (None, f"malformed version: {value}")
    return None, "no version line"


def release_class_in(text):
    section = False
    for line in text.split("\n"):
        if line.startswith("## "):
            section = line.rstrip() == "## trees"
        elif section and line.startswith(RELEASE_FILES_PREFIX):
            value = line[len(RELEASE_FILES_PREFIX):].strip()
            span = SPAN.search(value)
            if value.casefold().startswith(UNBOUND_VALUES) or span is None:
                return False
            named = span.group(1).strip().casefold()
            return bool(named) and named not in UNBOUND_VALUES
    return False


def has_release_class(root):
    for text in binding_texts(root):
        if release_class_in(text):
            return True
    return False


def changed_packs(root, changes):
    statuses = {path: status for status, path in changes}
    packs = {}
    for path in statuses:
        parts = path.split("/")
        if parts[0] == "core" and len(parts) > 1:
            packs["core"] = "core/PACK.md"
        elif parts[0] == "packs" and len(parts) > 2:
            packs[parts[1]] = f"packs/{parts[1]}/PACK.md"
    return [(name, path, statuses.get(path)) for name, path in sorted(packs.items())
            if path in statuses or (root / path).is_file()]


def version_check(root, branch, main):
    if not has_release_class(root):
        print("version-check: PASS — nothing to check: no release class")
        return 0
    if not ((root / "core").is_dir() or (root / "packs").is_dir()):
        print("version-check: PASS — nothing to check: no pack sources")
        return 0
    backend = backend_for(root)
    main = backend.main_name(main)
    branch = backend.main_name(branch)
    if branch == main:
        raise Refusal(f"read: --branch {branch} is the main branch")
    branch_tip = backend.tip(branch)
    main_tip = backend.tip(main)
    passes, failures = [], []
    for name, path, status in changed_packs(root, backend.changed_from_main(main, branch)):
        if status == "D":
            passes.append(f"{name}: removed, not checked")
            continue
        ours, our_text = pack_version(backend.blob(branch_tip, path))
        theirs, their_text = (None, "none") if status == "A" else pack_version(
            backend.blob(main_tip, path))
        if ours is None:
            failures.append(f"FAIL {name}: unreadable on branch: {our_text}")
        elif status == "A":
            passes.append(f"{name}: branch {our_text}, main {their_text}")
        elif theirs is None:
            failures.append(f"FAIL {name}: unreadable on main: {their_text}")
        elif ours > theirs:
            passes.append(f"{name}: branch {our_text}, main {their_text}")
        else:
            case = "tie" if ours == theirs else "lower"
            failures.append(f"FAIL {name}: branch {our_text}, main {their_text}: {case}")
    if failures:
        print("\n".join(failures + ["version-check: FAIL"]))
        return 1
    print("version-check: PASS — " + ("; ".join(passes) or "nothing to check: no pack changed"))
    return 0


def outside_memory(changes):
    return [(status, path) for status, path in changes if not path.startswith("memory/")]


def level_lines(moved, changes, texts):
    changed = {path for _, path in changes}
    stems = {}
    for path in changed | {path for _, path in moved}:
        stem = PurePosixPath(path).stem
        stems[stem] = stems.get(stem, 0) + 1
    touches, calls, others = [], [], []
    for status, path in sorted(moved, key=lambda change: change[1]):
        if path in changed:
            touches.append(f"touches {status} {path}")
            continue
        pure = PurePosixPath(path)
        terms = [path, pure.name] + ([pure.stem] if stems[pure.stem] == 1 else [])
        named = re.compile(r"(?<![\w-])(?:" + "|".join(re.escape(term) for term in terms)
                           + r")(?![\w-])")
        files = sorted(file for file, text in texts.items() if named.search(text))
        if files:
            calls.append(f"calls {status} {path} <- {', '.join(files)}")
        else:
            others.append(f"other {status} {path}")
    return touches, calls, others


def level_check(root, branch, main):
    backend = backend_for(root)
    main = backend.main_name(main)
    branch = backend.main_name(branch)
    if branch == main:
        raise Refusal(f"read: --branch {branch} is the target")
    base, tip, moved = backend.moved_on_main(main, branch)
    moved = outside_memory(moved)
    if not moved:
        print(f"level-check: PASS — level with {main}, memory/ set aside")
        return 0
    changes = outside_memory(backend.changed_from_main(main, branch))
    branch_tip = backend.tip(branch)
    links = backend.gitlinks(branch_tip)
    texts = {path: backend.blob(branch_tip, path).decode("utf-8", "replace")
             for status, path in changes if status != "D" and path not in links}
    touches, calls, others = level_lines(moved, changes, texts)
    print("\n".join(touches + calls + others + [
        f"level-check: FAIL — behind {main}: paths {len(moved)}; touches {len(touches)}; "
        f"calls {len(calls)}; base {base}; tip {tip}"]))
    return 1


class HubLock:
    def __init__(self, backend):
        self.path = backend.lock_dir() / LOCK_NAME

    def read(self):
        try:
            data = self.path.read_bytes()
        except FileNotFoundError:
            return None
        except PermissionError:
            return "being written"
        try:
            record = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return "being written"
        return record if isinstance(record, dict) else "being written"

    def take(self, purpose, wait):
        record = {"session": session_id(), "pid": os.getpid(),
                  "time": datetime.datetime.now(datetime.timezone.utc)
                  .strftime("%Y-%m-%dT%H:%M:%SZ"),
                  "purpose": purpose, "state": "active", "reason": None, "commit": None,
                  "paths": []}
        data = (json.dumps(record) + "\n").encode("utf-8")
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0)
        deadline = time.monotonic() + wait
        while True:
            try:
                descriptor = os.open(self.path, flags)
                break
            except (FileExistsError, PermissionError):
                remaining = deadline - time.monotonic()
                if remaining > 0:
                    time.sleep(min(LOCK_POLL, remaining))
                    continue
                holder = self.read()
                if holder is None:
                    raise Refusal(f"lock: cannot create {self.path}") from None
                if holder == "being written":
                    raise Refusal("lock: held, record being written") from None
                refusal = (f"lock: held by session {holder.get('session')} since "
                           f"{holder.get('time')}")
                if holder.get("state") == "held":
                    refusal += (f", state held, reason {holder.get('reason')}, commit "
                                f"{holder.get('commit')}")
                raise Refusal(refusal) from None
            except OSError as error:
                raise Refusal(f"lock: {error}") from None
        try:
            written = 0
            while written < len(data):
                written += os.write(descriptor, data[written:])
        except OSError as error:
            os.close(descriptor)
            os.unlink(self.path)
            raise Refusal(f"lock: {error}") from None
        os.close(descriptor)
        self.taken = record
        return record

    def not_taken(self, step):
        holder = self.read()
        if holder is None:
            who = "the lock is free"
        elif holder == "being written":
            who = "record being written"
        else:
            who = f"held by session {holder.get('session')} since {holder.get('time')}"
        return Refusal(f"{step}: the lock is not this command's take; {who}")

    def release_own(self):
        if self.read() != self.taken:
            raise self.not_taken("release")
        self._unlink()

    def hold(self, reason, commit, paths):
        if self.read() != self.taken:
            raise self.not_taken("hold")
        record = dict(self.taken, state="held", reason=reason, commit=commit,
                      paths=list(paths))
        data = (json.dumps(record) + "\n").encode("utf-8")
        flags = os.O_WRONLY | os.O_TRUNC | getattr(os, "O_BINARY", 0)
        try:
            descriptor = os.open(self.path, flags)
        except OSError as error:
            raise Refusal(f"hold: {error}") from None
        try:
            written = 0
            while written < len(data):
                written += os.write(descriptor, data[written:])
        except OSError as error:
            raise Refusal(f"hold: {error}") from None
        finally:
            os.close(descriptor)

    def release(self, session):
        holder = self.read()
        if holder is None:
            raise Refusal("release: the lock is free")
        if holder == "being written":
            raise Refusal("release: held, record being written; the override is clear --release")
        if holder.get("state") == "held":
            raise Refusal(f"release: held, reason {holder.get('reason')}, commit "
                          f"{holder.get('commit')}; the override is clear --release")
        if holder.get("session") != session or "none" in (holder.get("session"), session):
            raise Refusal(f"release: held by session {holder.get('session')} since "
                          f"{holder.get('time')}, not this session ({session}); the override "
                          f"is clear --release")
        self._unlink()

    def clear(self):
        return self._unlink()

    def _unlink(self):
        deadline = time.monotonic() + 1
        while True:
            try:
                os.unlink(self.path)
                return True
            except FileNotFoundError:
                return False
            except PermissionError as error:
                if time.monotonic() >= deadline:
                    raise Refusal(f"release: cannot remove {self.path}: {error}") from None
                time.sleep(LOCK_POLL)


def lock_take(root):
    record = HubLock(backend_for(root)).take("merge", LOCK_WAIT)
    print(json.dumps(record))
    return 0


def lock_release(root):
    HubLock(backend_for(root)).release(session_id())
    print("released")
    return 0


def plan_edits(root, resolved, day, today, next_free=False):
    current = None
    try:
        memory = root / "memory"
        if not memory.is_dir():
            raise Refusal(f"no memory/ directory under {root}")
        placed = {}
        drafted = [Path(values[0]).name for kind, values, _ in resolved if kind == "brief"]
        if next_free:
            for name in drafted:
                if name in placed:
                    continue
                stem, suffix = os.path.splitext(name)
                candidate, number = name, 1
                while ((memory / "handoffs" / candidate).exists()
                       or candidate in placed.values()
                       or candidate != name and candidate in drafted):
                    number += 1
                    candidate = f"{stem}-{number}{suffix}"
                placed[name] = candidate
        cited = (f"memory/handoffs/{placed.get(drafted[0], drafted[0])}"
                 if len(drafted) == 1 else None)
        status = "memory/STATUS.md"
        note = f"memory/{day.isoformat()}.md"
        kinds = [kind for kind, _, _ in resolved]
        reads = []
        if {"entry", "remove-entry", "section"} & set(kinds):
            if not (root / status).is_file():
                raise Refusal(f"no memory/STATUS.md under {root}")
            reads.append(status)
        if "note" in kinds:
            reads.append(note)
        for kind, values, _ in resolved:
            if kind == "append" and values[0] not in reads:
                reads.append(values[0])
        before = {}
        for path in reads:
            try:
                before[path] = read_lf(root / path) if (root / path).is_file() else ""
            except (OSError, UnicodeDecodeError) as error:
                raise Refusal(f"cannot read {path}: {error}") from None
        after = dict(before)
        for kind, values, text in resolved:
            current = edit_words(kind, values)
            if kind in ("entry", "remove-entry"):
                line = None if text is None else fill_brief(text, cited)
                after[status] = change_entry(after[status], values[0], values[1], line, today)
            elif kind == "section":
                after[status] = replace_section(after[status], values[0], text, today)
            elif kind == "note":
                after[note] = append_note(after[note], fill_brief(text, cited))
            elif kind == "append":
                after[values[0]] = append_note(after[values[0]], text)
            elif kind == "record":
                name = Path(values[0]).name
                record = f"memory/{name}"
                if any(path.casefold() == record.casefold() for path in after):
                    raise Correctable(f"two --record files named {name}")
                if (root / record).exists():
                    raise Refusal(f"{record} already exists")
                after[record] = text
            else:
                name = Path(values[0]).name
                brief = f"memory/handoffs/{placed.get(name, name)}"
                if brief in after:
                    raise Correctable(f"two --brief files named {name}")
                if (root / brief).exists():
                    raise Refusal(f"{brief} already exists")
                after[brief] = text
        changed = {path: text for path, text in after.items() if before.get(path) != text}
        if not changed:
            raise Refusal("nothing changes")
        return changed, placed, cited
    except Correctable as refusal:
        raise Correctable(f"edit: {refusal}", quoted(current) if current else None) from None
    except Refusal as refusal:
        raise Refusal(f"edit: {refusal}") from None


def edit_words(kind, values):
    words = [f"--{kind}"]
    words += [os.path.abspath(value) if metavar == "FILE" else value
              for metavar, value in zip(EDITS[kind], values)]
    return words


def quoted(words):
    return " ".join(shlex.quote(word) for word in words)


def rerun_line(args):
    words = ["py", os.path.abspath(__file__), args.command]
    if args.command == "lock":
        words.append(args.action)
    words += ["--root", os.path.abspath(args.root)]
    if args.command == "write":
        day = getattr(args, "day", None)
        if day is None and args.date is None:
            day = parse_day(None)
        words += ["--message", os.path.abspath(args.message),
                  "--date", day.isoformat() if day else args.date]
        if args.main is not None:
            words += ["--main", args.main]
        if args.predecessor:
            words.append("--predecessor")
        if args.next_free:
            words.append("--next-free")
        for kind, values in args.edits:
            words += edit_words(kind, values)
    if args.command == "sweep-handoffs":
        if args.main is not None:
            words += ["--main", args.main]
        for name in args.only:
            words += ["--only", name]
    return "re-run: " + quoted(words)


def clear_command(root):
    return quoted(["py", os.path.abspath(__file__), "clear", "--root",
                   os.path.abspath(root)])


def held(lock, root, cause, reason, commit, paths):
    message = (f"{cause}; held, reason {reason}, commit {commit or 'none'}, "
               f"paths {' '.join(paths)}")
    try:
        lock.hold(reason, commit, paths)
    except Exception as failure:
        message += f"; record not rewritten: {failure}"
    return Held(f"{message}\nclear: {clear_command(root)}")


def restore(backend, lock, paths, snapshot, made_dir, cause):
    root = backend.root
    failed = {}
    for path in paths:
        try:
            if snapshot[path] is None:
                (root / path).unlink(missing_ok=True)
            else:
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_bytes(snapshot[path])
        except Exception as error:
            failed[path] = str(error)
    if made_dir:
        try:
            (root / "memory" / "handoffs").rmdir()
        except OSError:
            pass
    try:
        backend.unstage(paths)
    except Exception as error:
        for path in paths:
            failed.setdefault(path, str(error))
    for path in paths:
        if path in failed:
            continue
        try:
            if raw_bytes(root / path) != snapshot[path]:
                failed[path] = "bytes differ"
        except Exception as error:
            failed[path] = str(error)
    if failed:
        listed = [path for path in paths if path in failed]
        raise held(lock, root, f"{cause}; restore failed: "
                   + ", ".join(f"{path} ({failed[path]})" for path in listed),
                   "restore-failed", None, listed)
    try:
        lock.release_own()
    except Exception as error:
        raise held(lock, root, f"{cause}; restored; {error}", "unexpected", None,
                   paths) from error
    raise Refusal(f"{cause}; restored, the lock released")


def land(backend, lock, base, paths, expected, message, snapshot, made_dir=False):
    root = backend.root
    try:
        backend.check_in(paths, message)
    except Exception as error:
        cause = str(error) if isinstance(error, Refusal) else f"check-in: {error}"
        try:
            current = backend.head()
        except Exception as failure:
            raise held(lock, root, cause, "unexpected", None, paths) from failure
        if current == base:
            restore(backend, lock, paths, snapshot, made_dir, cause)
    new = None
    try:
        new = backend.head()
        if backend.parent(new) != base:
            raise held(lock, root, f"pin: the parent of {new} is not {base}",
                       "pin-mismatch", new, paths)
        changed = set(backend.changed(new))
        if changed != set(paths):
            raise held(lock, root, f"pin: {new} changes {' '.join(sorted(changed))}, "
                       f"not {' '.join(paths)}", "pin-mismatch", new,
                       sorted(changed ^ set(paths)))
        differing = []
        for path in paths:
            try:
                data = backend.blob(new, path)
            except Refusal:
                data = None
            if data != expected[path]:
                differing.append(path)
        if differing:
            raise held(lock, root, f"pin: {' '.join(differing)} at {new} differs from the "
                       f"bytes written", "pin-mismatch", new, differing)
        summary = backend.summary(new)
        lock.release_own()
    except Held:
        raise
    except Exception as error:
        raise held(lock, root, str(error), "unexpected", new, paths) from error
    return summary


def removal_halted(backend, lock, paths, snapshot, error):
    root = backend.root
    cause = str(error)
    if error.undone is None:
        raise held(lock, root, cause, "unexpected", None, paths) from error
    back = error.undone
    if back:
        try:
            back = all(raw_bytes(root / path) == snapshot[path] for path in paths)
        except OSError:
            back = False
    if back:
        restore(backend, lock, [], {}, False, cause)
    for path in paths:
        try:
            if snapshot[path] is not None:
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_bytes(snapshot[path])
        except OSError:
            pass
    raise held(lock, root, f"{cause}; restore failed", "restore-failed", None, paths) from error


def land_removal(backend, lock, base, paths, message, snapshot):
    root = backend.root
    try:
        backend.remove_in(paths, message)
    except RemovalHalted as error:
        removal_halted(backend, lock, paths, snapshot, error)
    except Exception as error:
        cause = str(error) if isinstance(error, Refusal) else f"check-in: {error}"
        try:
            current = backend.head()
        except Exception as failure:
            raise held(lock, root, cause, "unexpected", None, paths) from failure
        if current == base:
            restore(backend, lock, paths, snapshot, False, cause)
    new = None
    try:
        new = backend.head()
        if backend.parent(new) != base:
            raise held(lock, root, f"pin: the parent of {new} is not {base}",
                       "pin-mismatch", new, paths)
        removed = {os.path.normcase(path): path for path in paths}
        gone = backend.deleted(new)
        listed = backend.changed(new)
        changed = {os.path.normcase(path): path for path in listed}
        difference = sorted({**removed, **changed}[key] for key in removed.keys() ^ changed.keys())
        if difference:
            raise held(lock, root, f"pin: {new} changes {' '.join(difference)}, "
                       f"not the paths removed", "pin-mismatch", new, difference)
        deleted = {os.path.normcase(path): path for path in gone}
        difference = sorted({**removed, **deleted}[key] for key in removed.keys() ^ deleted.keys())
        if difference:
            raise held(lock, root, f"pin: {new} does not delete just the paths removed: "
                       f"{' '.join(difference)}", "pin-mismatch", new, difference)
        summary = backend.summary(new)
        if not summary.partition(" ")[2].strip():
            raise held(lock, root, f"pin: {new} has an empty comment, so no way back",
                       "pin-mismatch", new, paths)
        lock.release_own()
    except Held:
        raise
    except Exception as error:
        raise held(lock, root, str(error), "unexpected", new, paths) from error
    return summary


def refuse_dirty(backend, root):
    dirty = backend.dirty()
    if dirty:
        message = f"read: not clean: {' '.join(dirty)}"
        stray = [path for path in dirty if path.startswith("memory/")]
        if stray:
            raise Stray(message, f"stray: {' '.join(stray)} changed outside hub.py "
                        f"write; clear: {clear_command(root)}, then its "
                        f"--check-in on the human's word")
        raise Refusal(message)


def hub_write(args):
    backend = backend_for(args.root)
    args.main = backend.main_name(args.main)
    ident = session_id()
    try:
        part = ["--date", args.date]
        args.day = parse_day(args.date)
        part = ["--message", os.path.abspath(args.message)]
        message_text = read_input(args.message)
        if not message_text.strip():
            raise Refusal(f"{args.message} is blank")
        resolved = []
        for kind, values in args.edits:
            part = edit_words(kind, values)
            if kind == "append" and values[0] not in APPEND_PATHS:
                raise Refusal(f"--append {values[0]}: not {', '.join(APPEND_PATHS[:-1])} "
                              f"or {APPEND_PATHS[-1]}")
            if kind == "record":
                try:
                    check_record_name(Path(values[0]).name)
                except Refusal as refusal:
                    raise Refusal(f"--record {values[0]}: {refusal}") from None
            if kind == "brief":
                try:
                    check_brief_name(Path(values[0]).name)
                except Refusal as refusal:
                    raise Refusal(f"--brief {values[0]}: {refusal}") from None
            if kind == "entry":
                text = entry_line(read_input(values[2]), values[1], values[2])
            elif kind == "remove-entry":
                text = None
            else:
                text = read_input(values[-1])
                if kind == "brief" and args.predecessor:
                    text = fill_predecessor(text, values[0], ident)
            resolved.append((kind, values, text))
        count = sum(kind == "brief" for kind, _, _ in resolved)
        part = ["--message", os.path.abspath(args.message)]
        check_brief_tokens([(args.message, message_text)], count)
        for kind, values, text in resolved:
            if kind in ("note", "entry"):
                part = edit_words(kind, values)
                check_brief_tokens([(values[-1], text)], count)
    except Refusal as refusal:
        raise Correctable(f"input: {refusal}", quoted(part)) from None
    lock = HubLock(backend)
    lock.take("write", LOCK_WAIT)
    try:
        branch = backend.branch()
        if branch != args.main:
            raise Refusal(f"read: on branch {branch or 'detached HEAD'}, not {args.main}")
        refuse_dirty(backend, args.root)
        base = backend.head()
        edits, placed, cited = plan_edits(args.root, resolved, args.day,
                                          datetime.date.today(), args.next_free)
        paths = sorted(edits)
        try:
            snapshot = {path: raw_bytes(args.root / path) for path in paths}
        except OSError as error:
            raise Refusal(f"edit: {error}") from None
        briefs = any(path.startswith("memory/handoffs/") for path in paths)
        made_dir = briefs and not (args.root / "memory" / "handoffs").exists()
        message = args.message
        filled = fill_brief(message_text, cited)
        if filled != message_text:
            descriptor, message = tempfile.mkstemp(prefix="hub-write-", suffix=".txt")
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(filled.encode("utf-8"))
    except Exception as error:
        try:
            lock.release_own()
        except Refusal as failure:
            raise Refusal(f"{error}; {failure}") from error
        raise
    try:
        try:
            if briefs:
                (args.root / "memory" / "handoffs").mkdir(exist_ok=True)
            for path in paths:
                write_lf(args.root / path, edits[path])
        except Exception as error:
            cause = f"edit: {error}"
            restore(backend, lock, paths, snapshot, made_dir, cause)
        print(land(backend, lock, base, paths,
                   {path: edits[path].encode("utf-8") for path in paths}, message,
                   snapshot, made_dir))
    finally:
        if message != args.message:
            Path(message).unlink(missing_ok=True)
    for name in placed.values():
        print(f"brief: memory/handoffs/{name}")
    if args.predecessor and ident == "none":
        print("predecessor: none")
    return 0


def mark_target(message):
    try:
        resolved = Path(message).resolve()
        parent = resolved.parent
        if not parent.is_dir():
            return None
        if parent.name.casefold() == ".scratch":
            print(f"mark: {message} lies directly in .scratch/; no mark written",
                  file=sys.stderr)
            return None
        if any(part.casefold() == ".scratch" for part in parent.parts):
            return parent / f"{resolved.name}{MARK_SUFFIX}"
        return None
    except Exception as error:
        print(f"mark: {error}", file=sys.stderr)
        return None


def write_mark(target, text):
    if target is None:
        return
    try:
        write_lf(target, text)
    except Exception as error:
        print(f"mark: {target}: {error}", file=sys.stderr)


def failed_mark(args, state):
    if getattr(args, "day", None) is None and args.date is None:
        args.day = parse_day(None)
    try:
        return f"{state}\n{rerun_line(args)}\n"
    except Exception as error:
        print(f"mark: re-run line: {error}", file=sys.stderr)
        return f"{state}\n"


def marked_write(args):
    target = mark_target(args.message)
    write_mark(target, "running\n")
    try:
        code = hub_write(args)
    except Held:
        write_mark(target, failed_mark(args, "held"))
        raise
    except Refusal:
        write_mark(target, failed_mark(args, "refused"))
        raise
    write_mark(target, f"{MARK_LANDED}\n")
    return code


def hub_clear(args):
    backend = backend_for(args.root)
    args.main = backend.main_name(args.main)
    lock = HubLock(backend)
    holder = lock.read()
    if holder is None:
        print("lock: free")
    elif holder == "being written":
        print("lock: record being written")
    else:
        fields = []
        for key in ("session", "pid", "time", "purpose", "state", "reason", "commit",
                    "paths"):
            value = holder.get(key)
            if isinstance(value, list):
                value = " ".join(str(item) for item in value)
            fields.append(f"{key} {'none' if value in (None, '') else value}")
        print("lock: " + ", ".join(fields))
    try:
        dirty = backend.dirty()
    except Refusal as refusal:
        if not (args.release and backend.release_past_dirty):
            raise
        print(f"dirty: unknown ({refusal})")
    else:
        for path in dirty:
            place = "in" if path.startswith("memory/") else "outside"
            print(f"dirty {place} memory/: {path}")
        if not dirty:
            print("dirty: none")
    if args.release:
        print("released" if lock.clear() else "release: the lock was free")
    if not args.check_in:
        return 0
    branch = backend.branch()
    if branch != args.main:
        raise Refusal(f"read: on branch {branch or 'detached HEAD'}, not {args.main}")
    lock.take("clear", LOCK_WAIT)
    message = None
    try:
        try:
            paths = sorted(path for path in backend.dirty() if path.startswith("memory/"))
            if paths:
                base = backend.head()
                try:
                    snapshot = {path: raw_bytes(args.root / path) for path in paths}
                except OSError as error:
                    raise Refusal(f"check-in: {error}") from None
                if backend.leave_out_unchanged:
                    unchanged = []
                    for path in paths:
                        try:
                            if (snapshot[path] is not None
                                    and backend.blob(base, path) == snapshot[path]):
                                unchanged.append(path)
                        except Refusal:
                            pass
                    if unchanged:
                        backend.unstage(unchanged)
                        paths = [path for path in paths if path not in unchanged]
            if paths:
                lines = [path if snapshot[path] is not None else f"{path} (deleted)"
                         for path in paths]
                descriptor, message = tempfile.mkstemp(prefix="hub-clear-", suffix=".txt")
                with os.fdopen(descriptor, "wb") as handle:
                    handle.write(("hub.py clear: check in memory/ paths\n\n"
                                  + "\n".join(lines) + "\n").encode("utf-8",
                                                                    "backslashreplace"))
        except Exception as error:
            try:
                lock.release_own()
            except Refusal as failure:
                raise Refusal(f"{error}; {failure}") from error
            raise
        if not paths:
            lock.release_own()
            print("nothing to check in")
            return 0
        print(land(backend, lock, base, paths, snapshot, message, snapshot))
        return 0
    finally:
        if message is not None:
            Path(message).unlink(missing_ok=True)


def mark_landed(path):
    try:
        return read_lf(path).split("\n", 1)[0] == MARK_LANDED
    except (OSError, UnicodeDecodeError):
        return False


def mark_pending(directory):
    stack = [directory]
    while stack:
        with os.scandir(stack.pop()) as listing:
            for entry in listing:
                if entry.is_symlink() or entry.is_junction():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    stack.append(entry.path)
                elif entry.name.endswith(MARK_SUFFIX) and not mark_landed(Path(entry.path)):
                    return True
    return False


def clear_entry(entry):
    failed = []

    def collect(_func, path, error):
        if isinstance(error, FileNotFoundError):
            return
        try:
            info = os.lstat(path)
            if (stat.S_ISREG(info.st_mode)
                    and getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_READONLY):
                os.chmod(path, stat.S_IWRITE)
                os.unlink(path)
                return
        except OSError as failure:
            error = failure
        if any(Path(held).is_relative_to(path) for held, _ in failed):
            return
        failed.append((path, error))

    if not (entry.is_symlink() or entry.is_junction()) and entry.is_dir(follow_symlinks=False):
        try:
            if mark_pending(entry.path):
                print(f"kept: {entry.path}")
                return True
        except OSError as error:
            print(f"not removed: {entry.path}: cannot list {error.filename}: {error.strerror}",
                  file=sys.stderr)
            return False
        shutil.rmtree(entry.path, onexc=collect)
    else:
        try:
            os.unlink(entry.path)
        except OSError as error:
            collect(os.unlink, entry.path, error)
    for path, error in failed:
        print(f"not removed: {path}: {error.strerror or error}", file=sys.stderr)
    return not failed


def plain_name(name):
    return bool(name) and name not in (".", "..") and not set(name) & set("/\\:")


def scratch_clear(root, keep):
    for name in keep:
        if not plain_name(name):
            raise Refusal(f"--keep {name!r}: not a plain name")
    if not os.path.isdir(root):
        raise Refusal(f"--root {root} is not a directory")
    scratch = root / ".scratch"
    if os.path.islink(scratch) or os.path.isjunction(scratch):
        raise Refusal(f"{scratch} is a link or junction")
    if not os.path.lexists(scratch):
        return 0
    if not os.path.isdir(scratch):
        raise Refusal(f"{scratch} is not a directory")
    try:
        with os.scandir(scratch) as listing:
            entries = sorted(listing, key=lambda entry: entry.name.casefold())
    except OSError as error:
        raise Refusal(f"cannot list {scratch}: {error.strerror}") from None
    kept = {name.casefold(): name for name in keep}
    for entry in entries:
        name = kept.get(entry.name.casefold())
        if name is not None and (entry.is_symlink() or entry.is_junction()
                                 or entry.is_dir(follow_symlinks=False)):
            raise Refusal(f"--keep {name!r}: {entry.path} is not a file")
    code = 0
    for entry in entries:
        if entry.name.casefold() not in kept and not clear_entry(entry):
            code = 1
    return code


def check_ask_rule(root):
    try:
        document = json.loads(read_lf(root / ".claude" / "settings.json"))
    except (OSError, ValueError) as error:
        raise Refusal(f"read: cannot read .claude/settings.json: {error}; "
                      f"upgrade this project first") from None
    permissions = document.get("permissions") if isinstance(document, dict) else None
    ask = permissions.get("ask") if isinstance(permissions, dict) else None
    if not isinstance(ask, list) or not any(isinstance(rule, str)
                                            and SWEEP_ASK_RULE.fullmatch(rule) for rule in ask):
        raise Refusal("read: .claude/settings.json has no permissions.ask rule naming hub.py "
                      "sweep-handoffs; upgrade this project first")


def listed_briefs(root):
    folder = root / "memory" / "handoffs"
    if os.path.islink(folder) or os.path.isjunction(folder):
        raise Refusal("read: memory/handoffs is a link or junction")
    if not os.path.lexists(folder):
        return []
    paths = []
    stack = [folder]
    try:
        while stack:
            with os.scandir(stack.pop()) as listing:
                for entry in listing:
                    if (not (entry.is_symlink() or entry.is_junction())
                            and entry.is_dir(follow_symlinks=False)):
                        stack.append(entry.path)
                    else:
                        paths.append(Path(entry.path).relative_to(root).as_posix())
    except OSError as error:
        raise Refusal(f"read: cannot list memory/handoffs: {error.strerror}") from None
    return sorted(paths, key=str.casefold)


def sweep_handoffs(args):
    backend = backend_for(args.root)
    args.main = backend.main_name(args.main)
    for name in args.only:
        if not plain_name(name):
            raise Correctable(f"input: --only {name!r}: not a plain name",
                              quoted(["--only", name]))
    check_top_level(backend)
    lock = HubLock(backend)
    check_ask_rule(args.root)
    branch = backend.branch()
    if branch != args.main:
        raise Refusal(f"read: on branch {branch or 'detached HEAD'}, not {args.main}")
    paths = listed_briefs(args.root)
    absent = []
    if args.only:
        listed = {os.path.normcase(path) for path in paths}
        wanted = {os.path.normcase(f"memory/handoffs/{name}") for name in args.only}
        paths = [path for path in paths if os.path.normcase(path) in wanted]
        absent = [name for name in dict.fromkeys(args.only)
                  if os.path.normcase(f"memory/handoffs/{name}") not in listed]
    held = backend.held_in(backend.head(), paths)
    lock.take("sweep-handoffs", LOCK_WAIT)
    message = None
    try:
        try:
            branch = backend.branch()
            if branch != args.main:
                raise Refusal(f"read: on branch {branch or 'detached HEAD'}, not {args.main}")
            cited = cited_briefs(args.root, paths)
            kept = [path for path in paths if path in cited]
            removable = [path for path in paths if path not in cited]
            if removable:
                unheld = [path for path in removable if path not in held]
                if unheld:
                    raise Refusal(f"read: no commit holds {' '.join(unheld)}, so the sweep could "
                                  f"not bring them back: clear --check-in, or delete by hand")
                for path in removable:
                    if os.path.islink(args.root / path) or os.path.isjunction(args.root / path):
                        raise Refusal(f"read: {path} is a link or junction, which a failed sweep "
                                      f"could not restore: delete it by hand, then clear "
                                      f"--check-in")
                refuse_dirty(backend, args.root)
                base = backend.head()
                try:
                    snapshot = {path: raw_bytes(args.root / path) for path in removable}
                except OSError as error:
                    raise Refusal(f"read: {error}") from None
                descriptor, message = tempfile.mkstemp(prefix="hub-sweep-", suffix=".txt")
                with os.fdopen(descriptor, "wb") as handle:
                    handle.write((f"hub.py sweep-handoffs: {len(removable)} removed from "
                                  f"memory/handoffs/\n\n"
                                  f"To read a removed file back, <name> being its path under "
                                  f"memory/handoffs/:\n"
                                  f"{backend.way_back(base)}\n").encode("utf-8",
                                                                        "backslashreplace"))
        except Exception as error:
            try:
                lock.release_own()
            except Refusal as failure:
                raise Refusal(f"{error}; {failure}") from error
            raise
        if removable:
            print(land_removal(backend, lock, base, removable, message, snapshot))
        else:
            lock.release_own()
            print("nothing to do")
        for path in kept:
            print(f"kept: {path}")
        for name in absent:
            print(f"not listed: memory/handoffs/{name}")
        return 0
    finally:
        if message is not None:
            Path(message).unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="hub.py",
        description="The hub's fragile manual steps as fifteen commands: status set, status line, "
                    "status migrate, note append, commit, sessions-at, predecessor, "
                    "version-check, level-check, lock take, lock release, write, clear, "
                    "scratch-clear and sweep-handoffs. "
                    "Write the hub's memory files as LF bytes, commit named paths under "
                    "memory/ alone, list the running sessions at a tree, print a "
                    "handed-off session's case, take or release the hub's lock around a "
                    "merge, make one hub write under the lock as one pinned commit, and "
                    "show, release or check in a held or dirty hub with clear, empty a "
                    "root's .scratch/ with scratch-clear, and delete old briefs under "
                    "memory/handoffs/ with sweep-handoffs. "
                    "This is the base script that runs version-control and bound commands "
                    "(git, cm, the hub's bound Clean read and the bound List command); "
                    "harness.py runs one command, doctor's read-only git check-ignore. Each "
                    "invocation is one command, so a permission allow rule can match it. "
                    "A refusal prints one line on stderr, exits 1 and leaves the hub's memory/ "
                    "unwritten; "
                    "write, sweep-handoffs and lock take add a re-run line, write and "
                    "sweep-handoffs print, before the re-run line, a correct: line naming the "
                    "argument to correct where their own input or edit is refused, and write, "
                    "sweep-handoffs and clear exit 3 when they hold the lock on their own "
                    "failure, printing a clear: line.")
    rooted = argparse.ArgumentParser(add_help=False)
    rooted.add_argument("--root", type=Path, default=Path.cwd(),
                        help="the checkout whose memory/ is read and written, or whose "
                             ".scratch/ scratch-clear empties "
                             "(default: the current working directory)")
    commands = parser.add_subparsers(dest="command", required=True)
    status = commands.add_parser(
        "status", help="edit memory/STATUS.md",
        description="status set, status line and status migrate edit memory/STATUS.md.")
    status_actions = status.add_subparsers(dest="action", required=True)
    setter = status_actions.add_parser(
        "set", parents=[rooted], help="replace one ## section's body and date the file",
        description="status set SECTION --from FILE replaces one ##  section's body of "
                    "memory/STATUS.md and dates its updated: line. It writes UTF-8 bytes with "
                    "LF line endings, whatever the input's endings.")
    setter.add_argument("section", help="the section heading's text after '## '")
    setter.add_argument("--from", dest="source", required=True, metavar="FILE",
                        help="the file holding the new body")
    liner = status_actions.add_parser(
        "line", parents=[rooted],
        help="add, replace or remove one entry of a ## section and date the file",
        description="status line SECTION KEY --from FILE adds or replaces the one entry of that "
                    "section whose line starts - **KEY, and status line SECTION KEY --remove "
                    "removes it, reading and writing the file in one invocation and leaving "
                    "every other line as it is. In status line and write's --entry and "
                    "--remove-entry, section Auto-closed alone is created by an add at the "
                    "file's end, and a removal finding no entry or no section changes nothing; "
                    "every other section refuses both. It writes UTF-8 bytes with LF line "
                    "endings, whatever the input's endings.")
    liner.add_argument("section", help="the section heading's text after '## '; "
                                       "`Auto-closed` is created by an add, and a removal "
                                       "it lacks changes nothing")
    liner.add_argument("key", help="the entry's key: its line starts '- **KEY', "
                                   "or KEY in backticks")
    change = liner.add_mutually_exclusive_group(required=True)
    change.add_argument("--from", dest="source", metavar="FILE",
                        help="the file holding the entry's one line")
    change.add_argument("--remove", action="store_true", help="remove the entry")
    migrator = status_actions.add_parser(
        "migrate", parents=[rooted],
        help="move a four-section memory/STATUS.md to Current and the open Deferred entries, "
             "once",
        description="status migrate --deferred FILE [--date YYYY-MM-DD] moves a four-section "
                    "memory/STATUS.md once: the old ## Deferred body to the dated note, the two "
                    "registers to memory/backlog-candidates.md and "
                    "memory/notes-for-future-features.md, and FILE, one line per open entry, "
                    "into ## Deferred after ## Current.")
    migrator.add_argument("--deferred", required=True, metavar="FILE",
                          help="the file holding the new ## Deferred body: the preamble, "
                               "one blank line, one line per open entry")
    migrator.add_argument("--date", default=None, metavar="YYYY-MM-DD",
                          help="the date of the dated note and of its block heading "
                               "(default: today)")
    note = commands.add_parser(
        "note", help="edit the dated session note",
        description="note append appends to the dated session note memory/<date>.md.")
    note_actions = note.add_subparsers(dest="action", required=True)
    appender = note_actions.add_parser(
        "append", parents=[rooted], help="append to memory/<date>.md",
        description="note append --from FILE [--date YYYY-MM-DD] appends to the dated session "
                    "note memory/<date>.md. It writes UTF-8 bytes with LF line endings, "
                    "whatever the input's endings.")
    appender.add_argument("--from", dest="source", required=True, metavar="FILE",
                          help="the file holding the text to append")
    appender.add_argument("--date", default=None, metavar="YYYY-MM-DD",
                          help="the note's date (default: today)")
    committer = commands.add_parser(
        "commit", parents=[rooted], help="commit the named paths under memory/ and only those",
        description="commit --message FILE PATH [PATH ...] commits the named paths under "
                    "memory/ and nothing else.")
    committer.add_argument("--message", required=True, metavar="FILE",
                           help="the commit message file, passed to git as is")
    committer.add_argument("paths", nargs="+", metavar="PATH",
                           help="a path below memory/ to commit, relative to --root or absolute")
    lister = commands.add_parser(
        "sessions-at", parents=[rooted],
        help="list the running sessions whose working directory is at or under TREE",
        description="sessions-at TREE lists the running Claude sessions whose working directory "
                    "is TREE or lies under it, through the project's bound List command, one "
                    "line each, its last field the session's full id; --vacant exits 3 when "
                    "any is listed, and --wait SECONDS --since FILE re-reads the list until a "
                    "session at TREE appears whose id ends no line of FILE, an earlier run's "
                    "output redirected there, exiting 1 when the window passes.")
    lister.add_argument("tree", help="the working tree to match")
    lister.add_argument("--vacant", action="store_true",
                        help="exit 3 when any session is at TREE, after printing them")
    lister.add_argument("--wait", type=float, default=None, metavar="SECONDS",
                        help="re-read the list until a session at TREE whose id ends no line "
                             "of the --since file appears, print it and exit 0; exit 1 when "
                             "SECONDS pass; only with --since, never with --vacant")
    lister.add_argument("--since", default=None, metavar="FILE",
                        help="the output an earlier sessions-at printed, redirected to FILE, "
                             "whose ids, each line's last field, --wait does not count as "
                             "new; only with --wait")
    reader = commands.add_parser(
        "predecessor", parents=[rooted],
        help="print the case of the handed-off session SESSION_ID at TREE: gone, elsewhere, "
             "alone, no-id, stop or children",
        description="predecessor TREE SESSION_ID prints the case of the session SESSION_ID at "
                    "TREE from the same list: gone, elsewhere <cwd>, alone, no-id, stop <id> or "
                    "children <pid> <name>, ..., the last where a child is still live when "
                    "--wait passes.")
    reader.add_argument("tree", help="the working tree the session was handed off in")
    reader.add_argument("session_id", help="the predecessor's full session id")
    reader.add_argument("--wait", type=float, default=CHILD_WAIT, metavar="SECONDS",
                        help="while a child process of the stop case's session is live, "
                             f"re-read the list and the children every {WAIT_POLL}s for at "
                             f"most SECONDS (default: {CHILD_WAIT}); 0 reads once")
    locker = commands.add_parser(
        "lock", help="take or release the hub's lock around a merge",
        description="lock take takes the hub's lock file in the repository's common git "
                    "directory, or a Plastic SCM workspace's .plastic/, for a merge, and lock "
                    "release frees it for the session holding it.")
    lock_actions = locker.add_subparsers(dest="action", required=True)
    lock_actions.add_parser(
        "take", parents=[rooted],
        help="take the lock, waiting briefly while another holds it; print the record",
        description="lock take takes the hub's lock file in the repository's common git "
                    "directory, or a Plastic SCM workspace's .plastic/, for a merge.")
    lock_actions.add_parser(
        "release", parents=[rooted], help="release the lock this session holds",
        description="lock release frees the hub's lock for the session holding it.")
    writer = commands.add_parser(
        "write", parents=[rooted],
        help="under the lock, on the main branch and clean, write the edits and commit "
             "exactly them as one pinned commit",
        description="Under the lock, on the main branch and clean, write the edits and "
                    "commit exactly them as one pinned commit. On a refusal it prints the "
                    "reason, a correct: line naming the argument to correct where its own "
                    "input or edit is refused, and a re-run: line, and exits 1; holding the "
                    "lock on its own failure, it prints a clear: line and exits 3. "
                    "write --message FILE [--date YYYY-MM-DD] [--main BRANCH] [--predecessor] "
                    "[--next-free] with one or more of --entry SECTION KEY FILE, --remove-entry "
                    "SECTION KEY, --section SECTION FILE, --note FILE, --brief FILE, --append "
                    "PATH FILE, PATH memory/backlog-candidates.md, "
                    "memory/notes-for-future-features.md or memory/automode-refusals.md, and "
                    "--record FILE, which places FILE as the new memory/<its name>, applied in "
                    "order, is one hub write: it takes the lock, reads that the hub is on the "
                    "main branch and clean, writes the edits, checks in exactly the edited "
                    "paths as one commit, pins it and frees the lock, printing the commit's "
                    "short hash and subject, or on Plastic SCM cs:<n> and the comment's first "
                    "line. A failure after its first write and before a commit restores each "
                    "edited path's bytes, or its absence, unstages the paths, releases the lock "
                    "and refuses; on Plastic SCM, a failed check-in first cm undoes each item "
                    "it added, and the unstage is a cm undo of each path left checked out or "
                    "changed with its base bytes. A restore that fails holds the lock, reason "
                    "restore-failed, and a commit that fails the pin holds it, reason "
                    "pin-mismatch. --predecessor fills each brief's one <predecessor> token "
                    "with this session's id, or removes it where none is set; --next-free "
                    "places a brief whose name is taken as the first free -2, -3, … name, "
                    "chosen under the lock. Each <brief> token in the --note, --entry and "
                    "--message texts is filled with the one brief's placed path, "
                    "memory/handoffs/<name>, and each <<brief>> escape is written as a literal "
                    "<brief>; a literal brief name is left as written. --record refuses, "
                    "before the lock, a name not ending .md, holding a path separator or "
                    "reserved (STATUS.md, a dated YYYY-MM-DD.md, the --append targets), and "
                    "under it an existing target or a name given twice. --brief refuses, "
                    "before the lock, a name not of the form YYYY-MM-DD-<slug>.md, its "
                    "--next-free suffix keeping that form. Beside a --message file under "
                    ".scratch/, at any depth, it writes <message file>.hub-write: running, "
                    "then landed, refused or held, the last two with the re-run: line second; "
                    "directly in .scratch/ it says so on a mark: line and writes none.")
    writer.add_argument("--message", required=True, metavar="FILE",
                        help="the commit message file, passed to git as is, save each "
                             "<brief> token filled as --brief says and each <<brief>> "
                             "written as a literal <brief>")
    writer.add_argument("--date", default=None, metavar="YYYY-MM-DD",
                        help="the date of the note --note appends to (default: today)")
    writer.add_argument("--main", default=None, metavar="BRANCH",
                        help="the branch the hub must be on "
                             "(default: master on git, main on Plastic SCM)")
    writer.add_argument("--predecessor", action="store_true",
                        help="in each --brief text, replace the one <predecessor> token with "
                             "' followed by \"; predecessor <id>\"', <id> "
                             "CLAUDE_CODE_SESSION_ID, or remove it and print "
                             "'predecessor: none' where that is unset or empty; a brief "
                             "holding the token other than once is refused")
    writer.add_argument("--next-free", action="store_true",
                        help="place a --brief whose name is taken under memory/handoffs/ as "
                             "<stem>-2.md, -3, ..., the first free name, chosen under the "
                             "lock; print 'brief: memory/handoffs/<name>' for each brief, "
                             "the path a <brief> token is filled with, with or without "
                             "this flag; a <<brief>> is written as a literal <brief>")
    for kind, text in (
            ("entry", "add or replace the entry for KEY in a ## section of "
                      "memory/STATUS.md with FILE's one line; in Auto-closed, a missing "
                      "heading is first appended at the file's end"),
            ("remove-entry", "remove the entry for KEY from a ## section of memory/STATUS.md; "
                             "in Auto-closed, an absent entry or section changes nothing"),
            ("section", "replace a ## section's body of memory/STATUS.md with FILE's content"),
            ("note", "append FILE's content to memory/<date>.md"),
            ("brief", "place FILE under memory/handoffs/ by its name, which must be dated, "
                      "YYYY-MM-DD-<slug>.md, refused before the lock otherwise; where it is "
                      "the one brief, each <brief> token in the --note, --entry and --message "
                      "texts is filled with its placed path, memory/handoffs/<name>, a text "
                      "with no token placed as is; with two or more, a text holding the token is "
                      "refused; in any write, each <<brief>> is written as a literal "
                      "<brief> and is no token"),
            ("append", "append FILE's content to PATH, memory/backlog-candidates.md, "
                       "memory/notes-for-future-features.md or memory/automode-refusals.md, "
                       "created where absent"),
            ("record", "place FILE at memory/<its name>, a new top-level .md record; refused "
                       "where that file exists or the name is STATUS.md, a dated note "
                       "YYYY-MM-DD.md, backlog-candidates.md, "
                       "notes-for-future-features.md or automode-refusals.md")):
        writer.add_argument(f"--{kind}", dest="edits", action=EditAction,
                            nargs=len(EDITS[kind]), metavar=EDITS[kind],
                            help=text + "; repeatable, applied in command-line order")
    clearer = commands.add_parser(
        "clear", parents=[rooted],
        help="show the lock and the dirty paths; release the lock or check in the dirty "
             "memory/ paths only on their flags",
        description="clear [--release] [--check-in] [--main BRANCH] prints the lock's record, "
                    "or lock: free, and each dirty path, under memory/ or outside it; on "
                    "Plastic SCM, a dirty read that refuses under --release prints dirty: "
                    "unknown (<refusal>) and the run goes on; --release removes the lock file "
                    "whatever its record, and --check-in takes the lock and checks in the "
                    "dirty memory/ paths as one pinned commit naming them, never staging a "
                    "path outside memory/.")
    clearer.add_argument("--release", action="store_true",
                         help="remove the lock file, whatever its record")
    clearer.add_argument("--check-in", action="store_true",
                         help="under the lock, commit the dirty paths under memory/ as one "
                              "pinned commit naming them; after --release when both are given")
    clearer.add_argument("--main", default=None, metavar="BRANCH",
                         help="the branch the hub must be on for --check-in "
                              "(default: master on git, main on Plastic SCM)")
    scratcher = commands.add_parser(
        "scratch-clear", parents=[rooted],
        help="remove each entry under the root's .scratch/ but a --keep file and a directory "
             "holding a mark not landed",
        description="scratch-clear [--keep NAME]... removes each entry directly under "
                    "<root>/.scratch/, in order of its casefolded name, leaving .scratch/ "
                    "itself; it takes no lock and reads no memory/. An entry --keep names stays, "
                    "with no line. A link or junction is unlinked, dangling too, never walked. "
                    "A directory holding, at any depth and never through a link or junction, a "
                    "<message file>.hub-write whose first line is not landed stays whole, an "
                    "unreadable one counting as not landed, and kept: <path> goes to stdout, "
                    "once for that directory; a directory with no mark, or only landed marks, "
                    "is removed. A directory it cannot list stays whole, with not removed: "
                    "<path>: cannot list <directory>: <reason> on stderr. A read-only file is "
                    "made writable and removed. A path that cannot be removed gets one not "
                    "removed: <path>: <reason> line on stderr, none for the parents it holds, "
                    "and the next entry follows. It exits 1 on any not removed: line, else 0, "
                    "and a missing .scratch/ is no error and prints nothing. Before any "
                    "removal it refuses, on one line on stderr and exit 1, a --keep empty, "
                    "holding /, \\ or :, or . or .., a --root that is no directory, a .scratch "
                    "that is a link, a junction, dangling too, or a file, a .scratch it cannot "
                    "list, and a --keep naming a directory, link or junction.")
    scratcher.add_argument("--keep", action="append", default=[], metavar="NAME",
                           help="a file directly under .scratch/ to leave, by its whole name, "
                                "casefolded; repeatable; matching nothing has no effect")
    sweeper = commands.add_parser(
        "sweep-handoffs", parents=[rooted],
        help="delete, as one pinned commit, the files under memory/handoffs/ that "
             "memory/STATUS.md's ## Current does not cite",
        description="py scripts/hub.py sweep-handoffs --root <hub> [--main BRANCH] "
                    "[--only NAME]... A project's human runs it at its permission prompt, after "
                    "that project's upgrade; with no ask rule it refuses and says to upgrade "
                    "first. One commit deletes every file under memory/handoffs/ that "
                    "memory/STATUS.md's ## Current does not cite, or with --only those plain "
                    "names directly under the folder, less any cited; the commit's message "
                    "gives the read that brings a file back. A file no commit holds, or a root "
                    "with no version control, stops the run with nothing removed. It prints "
                    "the commit's short hash and subject, or on Plastic SCM cs:<n> and the "
                    "comment's first line, or nothing to do, then kept: <path> "
                    "per cited file and not listed: <path> per --only name matching nothing, "
                    "on stdout, and exits 0. A refusal exits 1 with a re-run: line, and a "
                    "correct: line for a bad --only; holding the lock on its own failure, it "
                    "exits 3 with a clear: line.")
    sweeper.add_argument("--main", default=None, metavar="BRANCH",
                         help="the branch the hub must be on "
                              "(default: master on git, main on Plastic SCM)")
    sweeper.add_argument("--only", action="append", default=[], metavar="NAME",
                         help="a plain name directly under memory/handoffs/ to delete, leaving "
                              "every other file; repeatable")
    checker = commands.add_parser(
        "version-check", parents=[rooted],
        help="fail unless each pack the branch changed since its merge base with the main "
             "branch has a version above the main branch's",
        description="version-check --branch BRANCH [--main BRANCH] compares the version of each "
                    "pack BRANCH changed since its merge base with the main branch, committed "
                    "tips against each other, part by part as numbers; it takes no lock and "
                    "writes nothing. A release-files slot naming no class, or no core/ or packs/ "
                    "at --root, passes before any version-control read. A pass prints one "
                    "version-check: PASS line and exits 0; a failure prints one FAIL line per "
                    "failing pack, then version-check: FAIL, and exits 1; a failed read prints "
                    "one refusal line on stderr, nothing on stdout, and exits 1.")
    checker.add_argument("--branch", required=True, metavar="BRANCH",
                         help="the branch to check, never the main branch")
    checker.add_argument("--main", default=None, metavar="BRANCH",
                         help="the branch to compare against "
                              "(default: master on git, main on Plastic SCM)")
    leveller = commands.add_parser(
        "level-check", parents=[rooted],
        help="fail unless the branch has every change the target has made since their merge "
             "base, memory/ set aside",
        description="level-check --branch BRANCH [--main BRANCH] lists what the target changed "
                    "since its merge base with BRANCH, committed refs only, memory/ set aside "
                    "on both sides; it takes no lock and writes nothing. Level prints one "
                    "level-check: PASS line and exits 0. Behind prints one line per path, "
                    "touches <status> <path> where BRANCH changed it too, calls <status> <path> "
                    "<- <file>, <file> where a file BRANCH changed names it, by its path, its "
                    "file name, or its stem where no other listed path shares it, other "
                    "<status> <path> otherwise, in that order and sorted by path within each, "
                    "then level-check: FAIL — behind <target>: paths <n>; touches <t>; calls "
                    "<c>; base <base>; tip <tip>, and exits 1. A failed read prints one refusal "
                    "line on stderr, nothing on stdout, and exits 1; a Plastic SCM binding "
                    "always refuses.")
    leveller.add_argument("--branch", required=True, metavar="BRANCH",
                          help="the branch to check, never the target")
    leveller.add_argument("--main", default=None, metavar="BRANCH",
                          help="the target to compare against, any local branch: a re-lock "
                               "passes the feature branch "
                               "(default: master on git, main on Plastic SCM)")
    args = parser.parse_args(argv)
    if args.command == "write" and not args.edits:
        writer.error("at least one edit is required: --entry, --remove-entry, --section, "
                     "--note, --brief, --append or --record")
    if args.command == "sessions-at":
        if (args.wait is None) != (args.since is None):
            lister.error("--wait and --since are given together or not at all")
        if args.wait is not None and args.vacant:
            lister.error("--wait takes no --vacant")
    if args.command == "predecessor" and not 0 <= args.wait < float("inf"):
        reader.error("--wait takes a finite SECONDS, 0 or more")

    try:
        if args.command == "status":
            if args.action == "migrate":
                return status_migrate(args.root, args.deferred, args.date)
            if args.action == "line":
                return status_line(args.root, args.section, args.key, args.source)
            return status_set(args.root, args.section, args.source)
        if args.command == "note":
            return note_append(args.root, args.source, args.date)
        if args.command == "commit":
            return commit(args.root, args.message, args.paths)
        if args.command == "predecessor":
            return predecessor(args.root, args.tree, args.session_id, args.wait)
        if args.command == "lock":
            if args.action == "take":
                return lock_take(args.root)
            return lock_release(args.root)
        if args.command == "write":
            return marked_write(args)
        if args.command == "clear":
            return hub_clear(args)
        if args.command == "scratch-clear":
            return scratch_clear(args.root, args.keep)
        if args.command == "version-check":
            return version_check(args.root, args.branch, args.main)
        if args.command == "level-check":
            return level_check(args.root, args.branch, args.main)
        if args.command == "sweep-handoffs":
            return sweep_handoffs(args)
        if args.wait is not None:
            return sessions_new(args.root, args.tree, args.wait, args.since)
        return sessions_at(args.root, args.tree, args.vacant)
    except Held as held:
        print(f"hub.py {args.command}: {held}", file=sys.stderr)
        if args.command in ("write", "sweep-handoffs"):
            print(rerun_line(args), file=sys.stderr)
        return 3
    except Refusal as refusal:
        if args.command == "lock":
            print(f"hub.py lock {args.action}: {refusal}", file=sys.stderr)
        else:
            print(f"hub.py {args.command}: {refusal}", file=sys.stderr)
        if (args.command in ("write", "sweep-handoffs") and isinstance(refusal, Correctable)
                and refusal.part):
            print(f"correct: {refusal.part}", file=sys.stderr)
        if (args.command in ("write", "sweep-handoffs")
                or (args.command == "lock" and args.action == "take")):
            print(rerun_line(args), file=sys.stderr)
        if isinstance(refusal, Stray):
            print(refusal.stray, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.exit(main())
