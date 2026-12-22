from __future__ import annotations

import contextlib
import dataclasses
import datetime
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path, PurePosixPath

if os.name == "nt":
    import ctypes
    import msvcrt
    from ctypes import wintypes

    class ProcessEntry(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG),
                    ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260)]
else:
    import fcntl

HEAVY_SLOTS = 2
HEAVY_HELD = "HARNESS_HEAVY_HELD"
SELF_CAPPED = "self-capped:"
BUILD_CAP = "HARNESS_BUILD_CAP"
POLL_SECONDS = 0.5
LAUNCH_TIMEOUT = 120
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_TERMINATE = 0x1
TH32CS_SNAPPROCESS = 0x2
FILETIME_EPOCH_MS = 11644473600000
ERROR_INVALID_PARAMETER = 87
STILL_ACTIVE = 259
KERNEL32 = None
PYTHON = "py" if os.name == "nt" else "python3"
PYTHON_FIX = ("install Python 3 from python.org with its py launcher" if os.name == "nt"
              else "install Python 3 so python3 runs it")

SYSTEM = ("Version control", "System")
MAIN = ("Version control", "Main branch")
LANDING_RULE = ("Version control", "Landing rule")
FULL_CHECK = ("Verification", "Full check")
MEMORY = ("Sessions", "Memory")
TREES = ("Sessions", "Trees")
WHO_MERGES = ("Version control", "Who merges")
HOLD_LIST = ("Verification", "Hold-list")
NO_CHECK_PATHS = ("Verification", "No-check paths")
BUILD_SESSION = ("Sessions", "Build session")
DESIGN_DOCS = ("Docs", "Design docs")
REQUIREMENTS = ("Docs", "Requirements")
SECTIONS = ("Docs", "Version control", "Verification", "Sessions")
SYSTEMS = ("git", "plastic", "none")
NATIVE = "native"
EFFORTS = ("low", "medium", "high", "xhigh", "max")
SESSION_FORM = f"not <model> or <model> <effort>, the effort one of {', '.join(EFFORTS)}"

SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
FULL_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
SHORT_ID = 8
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
UPDATED_LINE = re.compile(r"updated: \d{4}-\d{2}-\d{2}")
SLOT_LINE = re.compile(r"- ([^:]+):(.*)")
PLACEHOLDER = re.compile(r"<[^<>]*>")
ENTRY_KEY = re.compile(r"- \*\*(?:`([^`]+)`|([^*`]+))\*\*:?")
CELL_SPLIT = re.compile(r"(?<!\\)\|")
SEPARATOR_CELL = re.compile(r":?-+:?")
TRAIL = "trail.md"
TRAIL_HEADER = ("ts", "phase", "decision", "why", "evidence", "result")
STAGES = ("explore", "design", "requirements", "build")
STATES = ("queued", "open", "building", "landed", "dropped")
LIVE = ("queued", "open", "building")
WORK_FIELDS = ("id", "stage", "state", "kind", "branch", "tree", "trail", "session")
NONE_FIELDS = ("branch", "tree", "session")
EXTRA_FIELDS = ("parent", "pr", "at", "after")
SAID_FIELD = "said"
WORK_ID = re.compile(r"w[0-9a-z]{6,12}")
RECORD_START = re.compile(r"id \S+ · stage ")
OLD_START = re.compile(r"entry (?:explore|design|requirements|build) · kind ")
MODEL_FIELD = "model"
CHROME_FIELD = "chrome"
CHROME_ON = "on"
LANDED_SUBJECT = "memory: {name} landed {change}"
LANDED_FORM = re.compile(r"head \S+ · last landed \S+(?: \(\S+\))?(?:; |$)")
PLUGIN_ROOT = Path(__file__).resolve().parents[1]
LOADED_AT = time.time()
START_SLACK = 2


class Refusal(Exception):
    pass


class Recorded(Refusal):
    pass


class Queued(Exception):
    pass


def script_call(path):
    return f'{PYTHON} "{Path(path).as_posix()}"'


def say(role, text):
    print(f"{role}: {text}", flush=True)


def guarded(role, main):
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError, ValueError):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        return main() or 0
    except Refusal as refusal:
        say(role, f"refused: {refusal}")
        return 1
    except Exception as error:
        changed = changed_since(PLUGIN_ROOT, LOADED_AT - START_SLACK)
        if changed is None:
            raise
        traceback.print_exc()
        say(role, f"refused: the plugin's file {changed.as_posix()} changed while this call ran, "
                  f"so it ran on a mix of old and new code ({type(error).__name__}: {error}); "
                  f"rerun it once the landing that changed it is done")
        return 1


def changed_since(folder, moment):
    for path in folder.rglob("*"):
        if "__pycache__" in path.parts or not path.is_file():
            continue
        try:
            if path.stat().st_mtime >= moment:
                return path
        except OSError:
            continue
    return None


def last_line(*texts):
    for text in texts:
        lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
        if lines:
            return lines[-1]
    return "no output"


def read_text(path):
    try:
        return Path(path).read_bytes().decode("utf-8").replace("\r\n", "\n")
    except UnicodeDecodeError as error:
        raise Refusal(f"{path}: not UTF-8 text: {error.reason}") from None
    except OSError as error:
        raise Refusal(f"cannot read {path}: {error.strerror or error}") from None


def write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def same_path(left, right):
    return os.path.normcase(os.path.realpath(left)) == os.path.normcase(os.path.realpath(right))


def valid_date(value):
    if not DATE.fullmatch(value):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def run_git(directory, *args):
    try:
        return subprocess.run(["git", "-c", "core.longpaths=true", "-C", str(directory), *args],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        raise Refusal("git not found") from None


def git(directory, *args):
    result = run_git(directory, *args)
    if result.returncode:
        raise Refusal(f"git {args[0]} failed in {directory}: "
                      f"{last_line(result.stderr, result.stdout)}")
    return result.stdout.rstrip("\n")


def current_branch(directory):
    result = run_git(directory, "symbolic-ref", "--quiet", "--short", "HEAD")
    return result.stdout.strip() if result.returncode == 0 else None


def commit_of(directory, ref):
    result = run_git(directory, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    return result.stdout.strip() if result.returncode == 0 else None


def is_ancestor(directory, ref, main):
    return run_git(directory, "merge-base", "--is-ancestor", ref, f"refs/heads/{main}").returncode == 0


@dataclasses.dataclass(frozen=True)
class Facts:
    path: Path
    values: dict

    def need(self, slot):
        value = self.values.get(slot, "")
        if not value:
            raise Refusal(f"missing slot: {slot[0]} / {slot[1]} in {self.path}")
        return value


def slot_value(raw):
    value = raw.strip()
    if len(value) >= 2 and value[0] == value[-1] == "`":
        value = value[1:-1].strip()
    return "" if PLACEHOLDER.fullmatch(value) else value


def session_words(value):
    words = value.split()
    if 1 <= len(words) <= 2 and (len(words) == 1 or words[1] in EFFORTS):
        return words
    return None


def native_trees(system, trees):
    return system != "git" or trees == NATIVE


def slot_faults(values):
    faults = []
    trees = values.get(TREES)
    if trees and not native_trees(values.get(SYSTEM), trees):
        faults.append((TREES, f"slot 'Sessions / Trees' is {trees!r}: a git project's trees are "
                              f"native, and start and launch refuse any other"))
    session = values.get(BUILD_SESSION)
    if session and session_words(session) is None:
        faults.append((BUILD_SESSION, f"slot 'Sessions / Build session' is {session!r}: "
                                      f"{SESSION_FORM}"))
    return faults


def read_facts(path):
    if not path.is_file():
        raise Refusal(f"no CLAUDE.md at {path}")
    values = {}
    section = None
    for line in read_text(path).split("\n"):
        if line.startswith("#"):
            section = line[3:].strip() if line.startswith("## ") else None
            continue
        match = SLOT_LINE.fullmatch(line.rstrip())
        if section in SECTIONS and match:
            values.setdefault((section, match[1].strip()), slot_value(match[2]))
    return Facts(path, values)


@dataclasses.dataclass(frozen=True)
class Project:
    root: Path
    facts: Facts
    system: str
    common_dir: Path | None
    vc: object = None

    @property
    def git(self):
        return self.system == "git"

    @property
    def main(self):
        return self.facts.need(MAIN)

    @property
    def memory_rel(self):
        value = self.facts.need(MEMORY)
        rel = PurePosixPath(value.replace("\\", "/").rstrip("/"))
        if rel.is_absolute() or ".." in rel.parts or re.match(r"[A-Za-z]:", value) or not rel.parts:
            raise Refusal(f"Memory {value}: not a folder inside the project root {self.root}")
        return rel

    @property
    def memory(self):
        return self.root / self.memory_rel

    @property
    def status_rel(self):
        return self.memory_rel / "STATUS.md"

    def note_rel(self, day):
        return self.memory_rel / f"{day.isoformat()}.md"

    @property
    def root_hash(self):
        return hash_of(self.root)

    @property
    def landing_lock(self):
        if self.git:
            return self.common_dir / "harness-landing.lock"
        return slots_dir() / f"landing-{self.root_hash}.lock"

    @property
    def lander_lock(self):
        if self.git:
            return self.common_dir / "harness-lander.lock"
        return slots_dir() / f"lander-{self.root_hash}.lock"

    def state_store(self, caller):
        name = re.sub(r"[^A-Za-z0-9._-]", "_", caller)
        if self.git:
            return self.common_dir / f"harness-state-{name}.json"
        return slots_dir() / f"state-{self.root_hash}-{name}.json"

    @property
    def old_queue_store(self):
        if self.git:
            return self.common_dir / "harness-queue.json"
        return slots_dir() / f"queue-{self.root_hash}.json"

    def status_text(self):
        path = self.root / self.status_rel
        if not path.is_file():
            raise Refusal(f"no STATUS at {path}")
        return read_text(path)


def hash_of(root):
    normalised = os.path.normcase(os.path.realpath(root))
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()[:12]


def stated_system(folder):
    claude_md = folder / "CLAUDE.md"
    try:
        return read_facts(claude_md).values.get(SYSTEM) if claude_md.is_file() else None
    except Refusal:
        return None


def outside_git_project(start):
    for folder in (start, *start.parents):
        system = stated_system(folder)
        if system == "none" or system == "plastic" and (folder / ".plastic").is_dir():
            return folder
        if system is not None:
            return None
    return None


def inside_git(start):
    project = outside_git_project(start)
    if project is None or shutil.which("git") is None:
        return True
    top = run_git(start, "rev-parse", "--show-toplevel")
    return top.returncode != 0 or Path(top.stdout.strip()).resolve() not in project.parents


def find_root(start):
    start = Path(start).resolve()
    if shutil.which("git") and inside_git(start):
        probe = run_git(start, "rev-parse", "--path-format=absolute", "--git-common-dir")
        if probe.returncode == 0:
            listing = run_git(start, "worktree", "list", "--porcelain")
            first = listing.stdout.split("\n", 1)[0]
            if listing.returncode == 0 and first.startswith("worktree "):
                return Path(first[len("worktree "):]), Path(probe.stdout.strip())
    for folder in (start, *start.parents):
        if (folder / "CLAUDE.md").is_file():
            return folder, None
    raise Refusal(f"no CLAUDE.md in {start} or above it")


def side_for(system):
    import vc
    return vc.side(system)


def open_project(start, slots, git_slots=()):
    root, common_dir = find_root(start)
    facts = read_facts(root / "CLAUDE.md")
    system = facts.need(SYSTEM)
    if system not in SYSTEMS:
        raise Refusal(f"System {system}: not supported by these calls")
    side = side_for(system)
    if side is not None and common_dir is None:
        main = Path(side.main_checkout(root))
        if not same_path(main, root):
            root, facts = main, read_facts(main / "CLAUDE.md")
    for slot in slots + (git_slots if system != "none" else ()):
        facts.need(slot)
    if system == "git":
        if shutil.which("git") is None:
            raise Refusal("git not found")
        if common_dir is None:
            raise Refusal(f"System git, but {root} is not in a git repository")
    project = Project(root, facts, system, common_dir, side)
    if MEMORY in slots or system != "none" and MEMORY in git_slots:
        project.memory_rel
    return project


@dataclasses.dataclass(frozen=True)
class Work:
    name: str
    id: str | None = None
    stage: str | None = None
    state: str | None = None
    kind: str | None = None
    branch: str | None = None
    tree: str | None = None
    trail: str | None = None
    session: str | None = None
    parent: str | None = None
    pr: str | None = None
    at: str | None = None
    after: str | None = None
    model: str | None = None
    chrome: bool = False
    said: str | None = None

    @property
    def started(self):
        return self.id is not None

    @property
    def live(self):
        return self.state in LIVE

    def text(self):
        text = " · ".join(f"{field} {getattr(self, field) or 'none'}" for field in WORK_FIELDS)
        text += "".join(f" · {field} {getattr(self, field)}"
                        for field in (*EXTRA_FIELDS, MODEL_FIELD) if getattr(self, field))
        text += f" · {CHROME_FIELD} {CHROME_ON}" if self.chrome else ""
        return text + (f" · {SAID_FIELD} {' '.join(self.said.split())}" if self.said else "")

    def line(self):
        return f"- **`{self.name}`**: {self.text()}"


def line_key(line):
    match = ENTRY_KEY.match(line)
    if match is None:
        return None
    return match[1] if match[1] is not None else match[2].strip().rstrip(":")


def landed_form(head, work, url=None):
    return f"head {head} · last landed {work}" + (f" ({url})" if url else "")


def free_text(line):
    match = ENTRY_KEY.match(line)
    if match is None:
        return line
    rest = line[match.end():].strip()
    form = LANDED_FORM.match(rest)
    return rest[form.end():] if form else rest


def without_landed(line):
    match = ENTRY_KEY.match(line)
    return line if match is None else f"{line[:match.end()]} {free_text(line)}"


def parse_work(line):
    match = ENTRY_KEY.match(line)
    if match is None:
        return None
    name = line_key(line)
    rest = line[match.end():].strip()
    if OLD_START.match(rest):
        raise ValueError("a 2.x started-work line (entry ...): the record migration call, "
                         "migrate_records.py, gives it a record")
    if not RECORD_START.match(rest):
        return Work(name)
    rest, _, said = rest.partition(f" · {SAID_FIELD} ")
    segments = rest.split(" · ")
    pairs = [segment.partition(" ") for segment in segments[:len(WORK_FIELDS)]]
    if [pair[0] for pair in pairs] != list(WORK_FIELDS) or not all(pair[2] for pair in pairs):
        raise ValueError(f"a work record holds {', '.join(WORK_FIELDS)}, in that order")
    values = {field: None if field in NONE_FIELDS and value == "none" else value
              for field, _, value in pairs}
    if WORK_ID.fullmatch(values["id"]) is None:
        raise ValueError(f"the id {values['id']!r} is not w and 6 to 12 of a-z and 0-9")
    for field, allowed in (("stage", STAGES), ("state", STATES)):
        if values[field] not in allowed:
            raise ValueError(f"the {field} {values[field]!r} is not one of {', '.join(allowed)}")
    # A segment this plugin does not know is left alone, so a newer plugin's line still reads.
    for field, _, value in (segment.partition(" ") for segment in segments[len(WORK_FIELDS):]):
        if field in EXTRA_FIELDS and value:
            values[field] = value
        elif field == MODEL_FIELD:
            if session_words(value) is None:
                raise ValueError(f"the model segment is {value!r}: {SESSION_FORM}")
            values[MODEL_FIELD] = value
        elif field == CHROME_FIELD:
            if value != CHROME_ON:
                raise ValueError(f"the chrome segment is {value!r}: not {CHROME_ON}")
            values[CHROME_FIELD] = True
    if values.get("parent") is not None and WORK_ID.fullmatch(values["parent"]) is None:
        raise ValueError(f"the parent {values['parent']!r} is not a work id")
    if values.get("after") is not None and not all(
            WORK_ID.fullmatch(wait) or SLUG.fullmatch(wait) for wait in values["after"].split(",")):
        raise ValueError(f"the after {values['after']!r} is not work ids or names joined by "
                         f"commas")
    if said.strip():
        values[SAID_FIELD] = said.strip()
    if values["state"] in ("landed", "dropped") and not values.get("at"):
        raise ValueError(f"a {values['state']} record holds at <change>")
    if values["state"] == "dropped" and not values.get(SAID_FIELD):
        raise ValueError("a dropped record ends in said <the human's words>")
    return Work(name, **values)


def current_span(lines, source):
    if "## Current" not in lines:
        raise Refusal(f"no ## Current section in {source}")
    start = lines.index("## Current") + 1
    end = next((index for index in range(start, len(lines)) if lines[index].startswith("## ")),
               len(lines))
    return start, end


def current_works(text, source):
    lines = text.split("\n")
    start, end = current_span(lines, source)
    works = []
    for index in range(start, end):
        if not lines[index].startswith("- "):
            continue
        try:
            work = parse_work(lines[index])
        except ValueError as error:
            raise Refusal(f"{source}:{index + 1}: {error}") from None
        if work is None:
            raise Refusal(f"{source}:{index + 1}: not a STATUS entry line (- **`<key>`**: <text>)")
        works.append(work)
    return works


def continuation_end(lines, index, end):
    index += 1
    while index < end and lines[index][:1] in (" ", "\t") and lines[index].strip():
        index += 1
    return index


def set_updated(lines, today):
    first = next((index for index, line in enumerate(lines) if line.startswith("## ")), len(lines))
    for index in range(first):
        if UPDATED_LINE.fullmatch(lines[index]):
            lines[index] = f"updated: {today.isoformat()}"


def is_record(line):
    match = ENTRY_KEY.match(line)
    rest = line[match.end():].strip() if match else ""
    return bool(RECORD_START.match(rest) or OLD_START.match(rest))


def record_id(line):
    try:
        work = parse_work(line)
    except ValueError:
        return None
    return work.id if work is not None else None


def change_current(text, key, line, today, source, ident=None):
    # A work record is found by its id; a free-text entry by its key, records left out.
    lines = text.split("\n")
    start, end = current_span(lines, source)
    matches = [index for index in range(start, end)
               if (record_id(lines[index]) == ident if ident is not None
                   else line_key(lines[index]) == key and not is_record(lines[index]))]
    if len(matches) > 1:
        raise Refusal(f"{len(matches)} entries for {ident or key} in ## Current of {source}")
    if line is None:
        if not matches:
            raise Refusal(f"no entry for {ident or key} in ## Current of {source}")
        stop = continuation_end(lines, matches[0], end)
        del lines[matches[0]:stop]
        if 0 < matches[0] < len(lines) and not lines[matches[0] - 1].strip() \
                and not lines[matches[0]].strip():
            del lines[matches[0]]
    elif matches:
        lines[matches[0]] = line
    else:
        bullets = [index for index in range(start, end) if lines[index].startswith("- ")]
        if bullets:
            lines.insert(continuation_end(lines, bullets[-1], end), line)
        else:
            last = max(index for index in range(start - 1, end) if lines[index].strip())
            closing = [""] if last + 1 == end and end < len(lines) else []
            lines[last + 1:last + 1] = ["", line] + closing
    set_updated(lines, today)
    return "\n".join(lines)


def table_cells(line):
    inner = line.strip()
    inner = inner[1:] if inner.startswith("|") else inner
    if inner.endswith("|") and not inner.endswith("\\|"):
        inner = inner[:-1]
    return [cell.strip() for cell in CELL_SPLIT.split(inner)]


def read_table(text, source, is_header):
    lines = text.split("\n")
    for index, line in enumerate(lines):
        if not line.lstrip().startswith("|") or not is_header(table_cells(line)):
            continue
        header = table_cells(line)
        body = index + 1
        if body < len(lines) and lines[body].lstrip().startswith("|") and all(
                SEPARATOR_CELL.fullmatch(cell) for cell in table_cells(lines[body])):
            body += 1
        rows = []
        for number in range(body, len(lines)):
            if not lines[number].lstrip().startswith("|"):
                break
            cells = table_cells(lines[number])
            if len(cells) != len(header):
                raise Refusal(f"{source}:{number + 1}: {len(cells)} cells, the table has "
                              f"{len(header)}")
            rows.append((number + 1, dict(zip(header, cells))))
        return header, rows
    return None, []


@dataclasses.dataclass(frozen=True)
class TrailRow:
    line: int
    ts: str
    phase: str
    decision: str
    why: str
    evidence: str
    result: str


def trail_rows(path, text=None):
    _, rows = read_table(read_text(path) if text is None else text, str(path),
                         lambda cells: [cell.lower() for cell in cells] == list(TRAIL_HEADER))
    return [TrailRow(line, *(cells[name] for name in cells)) for line, cells in rows]


def now_ts():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def cell(value):
    return " ".join(str(value).split()).replace("|", "\\|")


def append_row(path, phase, decision, why, evidence, result, before=None):
    cells = (now_ts(), phase, decision, why, evidence, result)
    append_line(path, "| " + " | ".join(map(cell, cells)) + " |", before)


def append_line(path, row, before=None):
    lines = read_text(path).split("\n")
    header = next((index for index, line in enumerate(lines) if line.lstrip().startswith("|")
                   and [part.lower() for part in table_cells(line)]
                   == list(TRAIL_HEADER)), None)
    if header is None:
        raise Refusal(f"{path.as_posix()}: no trail table (| {' | '.join(TRAIL_HEADER)} |)")
    end = header + 1
    while end < len(lines) and lines[end].lstrip().startswith("|"):
        end += 1
    if before is not None and end - 1 > header + 1 \
            and table_cells(lines[end - 1])[1:2] == [before]:
        end -= 1
    lines.insert(end, row)
    write_text(path, "\n".join(lines))


def front_matter(text):
    lines = text.split("\n")
    if lines[0] != "---" or "---" not in lines[1:]:
        return {}
    pairs = (line.partition(":") for line in lines[1:lines.index("---", 1)])
    return {key.strip(): value.strip() for key, _, value in pairs}


@dataclasses.dataclass(frozen=True)
class Tree:
    path: Path
    head: str | None
    branch: str | None
    lock: str | None
    listed: bool = True


def worktrees(root):
    found = []
    for block in git(root, "worktree", "list", "--porcelain").split("\n\n"):
        if not block.strip():
            continue
        fields = dict(line.partition(" ")[::2] for line in block.split("\n"))
        branch = re.sub(r"^refs/heads/", "", fields.get("branch", ""))
        found.append(Tree(Path(fields["worktree"]), fields.get("HEAD"), branch or None,
                          fields.get("locked")))
    return found


def lock_byte(fd, take):
    os.lseek(fd, 0, os.SEEK_SET)
    if os.name == "nt":
        msvcrt.locking(fd, msvcrt.LK_NBLCK if take else msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB if take else fcntl.LOCK_UN)


def try_take(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        lock_byte(fd, True)
    except OSError:
        os.close(fd)
        return None
    return fd


def release(fd):
    try:
        lock_byte(fd, False)
    finally:
        os.close(fd)


def sidecar(path):
    return path.with_name(path.name + ".json")


def holder_of(path):
    try:
        info = json.loads(sidecar(path).read_bytes().decode("utf-8"))
    except (OSError, ValueError):
        return "an unknown holder"
    return f"pid {info.get('pid')} ({info.get('purpose')}) since {info.get('started')}"


def lock_state(path):
    if not path.exists():
        return None
    fd = try_take(path)
    if fd is None:
        return holder_of(path)
    release(fd)
    return None


def stamp_now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclasses.dataclass(frozen=True)
class Wait:
    pid: int
    label: str
    state: str
    cwd: str
    since: str


def waits_dir():
    return slots_dir() / "waits"


@contextlib.contextmanager
def wait_record(label):
    path = waits_dir() / f"{os.getpid()}.json"
    since = None

    def note(state):
        nonlocal since
        since = since or stamp_now()
        with contextlib.suppress(OSError):
            write_json(path, dataclasses.asdict(Wait(os.getpid(), label, state, os.getcwd(),
                                                     since)))
    try:
        yield note
    finally:
        if since is not None:
            with contextlib.suppress(OSError):
                path.unlink()


def live_waits():
    found = []
    for path in sorted(waits_dir().glob("*.json")):
        raw = read_json(path, {})
        fields = {field.name: raw.get(field.name) for field in dataclasses.fields(Wait)}
        if isinstance(fields["pid"], int) and all(isinstance(value, str) for name, value
                                                  in fields.items() if name != "pid") \
                and not process_gone(fields["pid"]):
            found.append(Wait(**fields))
    return found


def first_free(paths, blocked):
    # A lock taken while something outside it still holds what it guards is let go at once.
    for path in paths:
        fd = try_take(path)
        if fd is None:
            continue
        try:
            reason = blocked()
        except BaseException:
            release(fd)
            raise
        if reason is None:
            return (path, fd), None
        release(fd)
        return None, reason
    return None, None


def held_by(paths):
    # A free lock another waiter probes for a moment still carries a finished run's sidecar.
    holders = [holder_of(path) for path in paths
               for pid in [read_json(sidecar(path), {}).get("pid")]
               if not (isinstance(pid, int) and process_gone(pid))]
    return f"held by {', '.join(holders)}" if holders else None


def behind(paths, blocked):
    reason = held_by([path for path in paths if lock_state(path) is not None]) or blocked()
    return f"behind an earlier waiter, {reason}" if reason else "behind an earlier waiter"


@contextlib.contextmanager
def hold(paths, role, label, purpose, turn=lambda: True, blocked=lambda: None):
    waited = None
    with wait_record(label) as note:
        while True:
            ours = turn()
            taken, reason = first_free(paths, blocked) if ours else (None, None)
            if taken is not None:
                break
            state = reason or ((held_by(paths) or "held by an unknown holder") if ours
                               else behind(paths, blocked))
            if state != waited:
                say(role, f"waiting for {label}, {state}")
                note(state)
                waited = state
            time.sleep(POLL_SECONDS)
    path, fd = taken
    info = {"pid": os.getpid(), "label": label, "purpose": purpose, "cwd": os.getcwd(),
            "command": subprocess.list2cmdline(sys.argv), "started": stamp_now()}
    try:
        sidecar(path).write_bytes(json.dumps(info).encode("utf-8"))
        yield path
    finally:
        release(fd)


def landing_lock(project, role, purpose):
    return hold([project.landing_lock], role, "the landing lock", purpose)


@contextlib.contextmanager
def line_guard(line):
    path = line / "guard.lock"
    while (fd := try_take(path)) is None:
        time.sleep(0.01)
    try:
        yield
    finally:
        release(fd)


def first_in_line(line, mine):
    # A place is locked from its making to its removal, both under the guard, so a place that
    # can be taken belongs to a waiter that died.
    with line_guard(line):
        for place in sorted(line.glob("*.place")):
            if place == mine:
                return True
            fd = try_take(place)
            if fd is None:
                return False
            release(fd)
            with contextlib.suppress(OSError):
                place.unlink()
    return True


@contextlib.contextmanager
def place_in_line(path):
    line = path.with_name(path.name + ".line")
    with line_guard(line):
        places = sorted(line.glob("*.place"))
        mine = line / f"{int(places[-1].stem) + 1 if places else 1:012d}.place"
        fd = try_take(mine)
    try:
        yield lambda: first_in_line(line, mine)
    finally:
        with line_guard(line):
            release(fd)
            with contextlib.suppress(OSError):
                mine.unlink()


@contextlib.contextmanager
def lander_lock(project, role, purpose):
    with place_in_line(project.lander_lock) as turn, \
            hold([project.lander_lock], role, "the lander lock", purpose, turn) as path:
        yield path


def name_lock_path(project, name):
    return (project.common_dir / f"harness-start-{name}.lock" if project.git
            else slots_dir() / f"start-{project.root_hash}-{name}.lock")


def name_lock(project, name, role, purpose):
    return hold([name_lock_path(project, name)], role, f"the lock on the name {name}", purpose)


def store_lock(path, role, purpose):
    return hold([path.with_name(path.name + ".lock")], role, f"the lock on {path.name}", purpose)


def slots_dir():
    configured = os.environ.get("HARNESS_SLOTS_DIR")
    return Path(configured) if configured else Path.home() / ".harness-slots"


def slot_paths():
    return [slots_dir() / f"slot-{index}.lock" for index in range(HEAVY_SLOTS)]


@contextlib.contextmanager
def heavy_slot(role, purpose):
    held = os.environ.get(HEAVY_HELD)
    if held in map(str, slot_paths()) and lock_state(Path(held)) is not None:
        yield dict(os.environ)
        return
    with hold(slot_paths(), role, "a heavy slot", purpose) as path:
        yield dict(os.environ, **{HEAVY_HELD: str(path)})


@contextlib.contextmanager
def check_slot(check, role, purpose):
    # A self-capped check takes a heavy slot for each heavy step itself, so a step that waits on
    # another lock leaves the machine's heavy slots to others meanwhile.
    if check.startswith(SELF_CAPPED):
        yield check[len(SELF_CAPPED):].strip(), dict(os.environ)
        return
    with heavy_slot(role, purpose) as env:
        yield check, env


def read_json(path, empty):
    try:
        found = json.loads(Path(path).read_bytes().decode("utf-8"))
    except (OSError, ValueError):
        return empty
    return found if isinstance(found, type(empty)) else empty


def write_json(path, value):
    # A reaped writer must not leave a truncated machine queue that reads back as empty.
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    fresh.write_bytes(json.dumps(value, indent=1).encode("utf-8"))
    os.replace(fresh, path)


def build_cap():
    value = os.environ.get(BUILD_CAP, "").strip()
    if not value:
        return None
    if not value.isdigit() or int(value) < 1:
        raise Refusal(f"{BUILD_CAP} {value}: not a whole number of at least 1")
    return int(value)


def build_lock(role, purpose):
    return hold([slots_dir() / "builds.lock"], role, "the build count", purpose)


def builds_store():
    return slots_dir() / "builds.json"


def queue_store():
    return slots_dir() / "queue.json"


def mains_store():
    return slots_dir() / "main-sessions.json"


@dataclasses.dataclass(frozen=True)
class Waiting:
    project: str
    hash: str
    name: str
    id: str
    role: str
    entry: str
    kind: str
    trail: str
    queued: str
    held: str | None = None
    caller: str | None = None
    model: str | None = None
    chrome: str | None = None

    @property
    def key(self):
        return f"{self.hash} {self.id}"


@dataclasses.dataclass(frozen=True)
class Machine:
    cap: int | None
    builds: dict
    queue: list
    mains: dict
    live: frozenset | None

    def is_live(self, record):
        return isinstance(record, dict) and record.get("session") in (self.live or ())

    def eligible(self, entry):
        return entry.held is None and self.is_live(self.mains.get(entry.hash))

    def running(self, key):
        return len([other for other, record in self.builds.items()
                    if other != key and self.is_live(record)])

    def replacing(self, key):
        return self.is_live(self.builds.get(key))

    def ahead(self, key):
        # A launch replacing the work's own live session takes the place that session holds.
        if self.replacing(key):
            return 0
        keys = [entry.key for entry in self.queue]
        older = self.queue[:keys.index(key)] if key in keys else self.queue
        return len([entry for entry in older if self.eligible(entry)])

    def may_start(self, key):
        return self.running(key) + self.ahead(key) < self.cap


def build_key(project, ident):
    return f"{project.root_hash} {ident}"


def waiting(raw):
    if not isinstance(raw, dict):
        return None
    fields = {field.name: raw.get(field.name) for field in dataclasses.fields(Waiting)}
    optional = {name: value if isinstance(value, str) else None
                for name, value in ((name, fields.pop(name))
                                    for name in ("held", "caller", MODEL_FIELD, CHROME_FIELD))}
    if not all(isinstance(value, str) for value in fields.values()):
        return None
    return Waiting(**fields, **optional)


def read_queue():
    return [entry for entry in map(waiting, read_json(queue_store(), [])) if entry]


def write_queue(entries):
    # An entry from before ids, another project's included, is the record migration's to rekey.
    unread = [raw for raw in read_json(queue_store(), [])
              if isinstance(raw, dict) and waiting(raw) is None]
    ordered = sorted(entries, key=lambda entry: entry.queued)
    write_json(queue_store(), unread + [{field: value for field, value in
                                         dataclasses.asdict(entry).items() if value is not None}
                                        for entry in ordered])
    return ordered


def project_queue(project):
    entries = read_queue()
    old = project.old_queue_store
    if not old.exists():
        return entries
    keys = {entry.key for entry in entries}
    unread = False
    for raw in read_json(old, []):
        found = waiting(dict(raw, project=project.root.as_posix(), hash=project.root_hash)) \
            if isinstance(raw, dict) else None
        unread = unread or found is None
        if found and found.key not in keys:
            entries.append(found)
            keys.add(found.key)
    entries = write_queue(entries)
    # An entry from before ids is the record migration's to rekey, so its store stays.
    if not unread:
        old.unlink(missing_ok=True)
    return entries


def holds_line(record):
    # A STATUS that exists but cannot be parsed holds the build; a missing STATUS holds none.
    status = record.get("status") if isinstance(record, dict) else None
    if not isinstance(status, str):
        return True
    if not Path(status).is_file():
        return False
    try:
        works = current_works(read_text(status), status)
    except Refusal:
        return True
    return any(work.live and work.id == record.get("id") for work in works)


def read_machine(project, live, cap):
    builds = {key: record for key, record in read_json(builds_store(), {}).items()
              if holds_line(record)}
    return Machine(cap, builds, project_queue(project), read_json(mains_store(), {}), live)


def queued_why(machine, key):
    if machine.live is None:
        return (f"the session list is unavailable, so the count against the cap {machine.cap} "
                f"({BUILD_CAP}) is unknown")
    if machine.may_start(key):
        return None
    ahead = machine.ahead(key)
    owed = f" and {ahead} older queued works owed a place" if ahead else ""
    return (f"{machine.running(key)} build sessions running{owed}, at the cap {machine.cap} "
            f"({BUILD_CAP})")


def put(queue, project, work, role, call):
    key = build_key(project, work.id)
    kept = next((entry for entry in queue if entry.key == key), None)
    call = dict(call, caller=call.get("caller") or (kept.caller if kept else None))
    fresh = Waiting(project=project.root.as_posix(), hash=project.root_hash, name=work.name,
                    id=work.id, role=role, queued=kept.queued if kept else stamp_now(), **call)
    write_queue([fresh if entry.key == key else entry for entry in queue]
                + ([] if kept else [fresh]))


def drop(queue, key):
    if any(entry.key == key for entry in queue):
        write_queue([entry for entry in queue if entry.key != key])


def note_build(project, work, session):
    builds = read_json(builds_store(), {})
    builds[build_key(project, work.id)] = {
        "project": project.root.as_posix(), "name": work.name, "id": work.id, "session": session,
        "status": (project.root / project.status_rel).as_posix()}
    write_json(builds_store(), builds)


def queued_entry(project, ident):
    key = build_key(project, ident)
    return next((entry for entry in read_queue() if entry.key == key), None)


def took_place(project, work, session):
    note_build(project, work, session)
    drop(project_queue(project), build_key(project, work.id))


@contextlib.contextmanager
def build_place(project, work, role, call, cap):
    started = []
    if cap is None:
        yield started.append
        for session in started:
            with build_lock(role, f"{role} {work.name}"):
                took_place(project, work, session)
        return
    import sessions  # sessions imports common
    with build_lock(role, f"{role} {work.name}"):
        machine = read_machine(project, sessions.live_ids(sessions.listing()), cap)
        why = queued_why(machine, build_key(project, work.id))
        if why:
            put(machine.queue, project, work, role, call)
            raise Queued(why)
        yield started.append
        for session in started:
            took_place(project, work, session)


def note_session(project, work, session, role):
    with build_lock(role, f"{role} {work.name}"):
        note_build(project, work, session)


def dequeue(project, work, role):
    with build_lock(role, f"{role} {work.name}"):
        drop(project_queue(project), build_key(project, work.id))


def mark_held(start, name, ident, role, refusal):
    try:
        root, _ = find_root(start)
    except Refusal:
        return
    key = f"{hash_of(root)} {ident}"
    if all(entry.key != key for entry in read_queue()):
        return
    with build_lock(role, f"{role} {name}"):
        entries = read_queue()
        if any(entry.key == key for entry in entries):
            write_queue([dataclasses.replace(entry, held=refusal) if entry.key == key else entry
                         for entry in entries])


@contextlib.contextmanager
def held_on_refusal(start, name, ident, role):
    try:
        yield
    except Refusal as refusal:
        if ident is not None:
            mark_held(start, name, ident, role, str(refusal))
        raise


def register_main(project, session, role):
    with build_lock(role, f"{role} main session"):
        mains = read_json(mains_store(), {})
        mains[project.root_hash] = {"project": project.root.as_posix(), "session": session}
        write_json(mains_store(), mains)


def queue_command(entry):
    fields = ("name", "id", "entry", "kind", "trail") + ((MODEL_FIELD,) if entry.model else ())
    chrome = [f"--{CHROME_FIELD}"] if entry.chrome == CHROME_ON else []
    return " ".join([entry.role] + [f"--{field} {shlex.quote(getattr(entry, field))}"
                                    for field in fields] + chrome)


def lock_line(project):
    def shown(path):
        holder = lock_state(path)
        return "free" if holder is None else f"held by {holder}"
    heavy = ", ".join(shown(path) for path in slot_paths())
    return (f"locks · lander {shown(project.lander_lock)} · landing {shown(project.landing_lock)} "
            f"· heavy {heavy}")


def tool_argv(variable, name):
    configured = os.environ.get(variable)
    if configured:
        return [sys.executable, configured] if configured.lower().endswith(".py") else [configured]
    found = shutil.which(name)
    return [found] if found else None


def claude_argv():
    return tool_argv("HARNESS_CLAUDE", "claude")


def run_claude(args, cwd=None, timeout=LAUNCH_TIMEOUT):
    argv = claude_argv()
    if argv is None:
        return None
    limit = float(os.environ.get("HARNESS_CLAUDE_TIMEOUT") or timeout)
    try:
        return subprocess.run(argv + list(args), cwd=cwd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                              timeout=limit)
    except subprocess.TimeoutExpired:
        raise Refusal(f"claude {args[0]} timed out after {limit:g} s") from None
    except OSError:
        return None


def process_gone(pid):
    if not 0 < pid < 2 ** 31:
        return False
    if os.name != "nt":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        except OSError:
            pass
        return False
    api = kernel32()
    handle = api.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ctypes.get_last_error() == ERROR_INVALID_PARAMETER
    try:
        code = exit_code(api, handle)
        return code is not None and code != STILL_ACTIVE
    finally:
        api.CloseHandle(handle)


def kernel32():
    global KERNEL32
    if KERNEL32 is None:
        api = ctypes.WinDLL("kernel32", use_last_error=True)
        handle, dword, flag = wintypes.HANDLE, wintypes.DWORD, wintypes.BOOL
        filetime = ctypes.POINTER(wintypes.FILETIME)
        for name, args, result in (
                ("OpenProcess", (dword, flag, dword), handle),
                ("GetExitCodeProcess", (handle, ctypes.POINTER(dword)), flag),
                ("CloseHandle", (handle,), flag),
                ("CreateToolhelp32Snapshot", (dword, dword), handle),
                ("Process32FirstW", (handle, ctypes.POINTER(ProcessEntry)), flag),
                ("Process32NextW", (handle, ctypes.POINTER(ProcessEntry)), flag),
                ("GetProcessTimes", (handle, filetime, filetime, filetime, filetime), flag),
                ("TerminateProcess", (handle, wintypes.UINT), flag),
                ("GetSystemTimeAsFileTime", (filetime,), None)):
            function = getattr(api, name)
            function.argtypes, function.restype = args, result
        KERNEL32 = api
    return KERNEL32


def exit_code(api, handle):
    code = wintypes.DWORD()
    return code.value if api.GetExitCodeProcess(handle, ctypes.byref(code)) else None


def now_filetime(api):
    stamp = wintypes.FILETIME()
    api.GetSystemTimeAsFileTime(ctypes.byref(stamp))
    return stamp.dwHighDateTime << 32 | stamp.dwLowDateTime


def process_parents(api):
    snapshot = api.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snapshot in (None, ctypes.c_void_p(-1).value):
        return {}
    try:
        entry = ProcessEntry()
        entry.dwSize = ctypes.sizeof(entry)
        parents = {}
        listed = api.Process32FirstW(snapshot, ctypes.byref(entry))
        while listed:
            parents[entry.th32ProcessID] = entry.th32ParentProcessID
            listed = api.Process32NextW(snapshot, ctypes.byref(entry))
        return parents
    finally:
        api.CloseHandle(snapshot)


def started_at(api, handle):
    times = [wintypes.FILETIME() for _ in range(4)]
    if not api.GetProcessTimes(handle, *map(ctypes.byref, times)):
        return None
    return times[0].dwHighDateTime << 32 | times[0].dwLowDateTime


def open_descendants(api, root, born_by):
    handle = api.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, root)
    if not handle:
        return []
    try:
        return walk_descendants(api, root, started_at(api, handle), born_by)
    finally:
        api.CloseHandle(handle)


def walk_descendants(api, root, root_birth, born_by):
    # A root born after the session started is another process that took a dead session's id.
    if root_birth is None or root_birth >= (int(born_by) + 1 + FILETIME_EPOCH_MS) * 10000:
        return []
    born = {root: root_birth}
    # A child born after the snapshot took the id of one that exited before it was opened.
    snapshot = now_filetime(api)
    children = {}
    for child, parent in process_parents(api).items():
        children.setdefault(parent, []).append(child)
    held, frontier = [], [root]
    while frontier:
        parent = frontier.pop()
        for child in children.get(parent, ()):
            if child in born:
                continue
            handle = api.OpenProcess(PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION,
                                     False, child)
            if not handle:
                continue
            birth = started_at(api, handle)
            # A child born before its parent names a parent whose id the parent later reused.
            if birth is None or not born[parent] <= birth <= snapshot:
                api.CloseHandle(handle)
                continue
            born[child] = birth
            held.append(handle)
            frontier.append(child)
    return held


@contextlib.contextmanager
def descendants(pid, born_by):
    held = []
    try:
        if os.name == "nt" and isinstance(pid, int) and 0 < pid < 2 ** 31 \
                and isinstance(born_by, (int, float)):
            held = open_descendants(kernel32(), pid, born_by)
        yield held
    finally:
        for handle in held:
            kernel32().CloseHandle(handle)


def end_processes(handles):
    ended = 0
    for handle in handles:
        api = kernel32()
        if exit_code(api, handle) == STILL_ACTIVE and api.TerminateProcess(handle, 1):
            ended += 1
    return ended
