import dataclasses
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SECTIONS = ("Docs", "Version control", "Verification", "Sessions")
MAIN = ("Version control", "Main branch")
LANDING_RULE = ("Version control", "Landing rule")
FULL_CHECK = ("Verification", "Full check")
MEMORY = ("Sessions", "Memory")
TREES = ("Sessions", "Trees")

SLOT_LINE = re.compile(r"- ([^:]+):(.*)")
PLACEHOLDER = re.compile(r"<[^<>]*>")
BRANCH_LINE = re.compile(r"Branch ([^@]+)@(.+@.+)")
STATUS_HEADER = re.compile(r"STATUS (\d+)(?: |$)")
CONFLICT_PATH = re.compile(r"FILE_CONFLICT (/.*?)(?: -?\d+)+")
NOTHING_TO_MERGE = (["STATUS", "ALREADY_CONNECTED"], ["STATUS", "NO_MERGES_DETECTED"])
MERGE_KINDS = ("STATUS", "FILE_SRC", "APPLY")
WARNING_KINDS = ("DIS_OP_WARN",)
RECORD_SUFFIX = ".tree.json"
RECORD_FIELDS = ("main", "workspace", "path", "branch", "parent", "repository")

READ_SECONDS = 120
AGENTS_SECONDS = 8
HANDOFF_SUFFIX = ".handoff"
HANDOFF_SECONDS = 300
LONG_SECONDS = 1700
HEAD_ROW = re.compile(r"(\d+) (-?\d+) (.+)")


class Refusal(Exception):
    pass


class Deadline:
    def __init__(self, seconds):
        self.end = time.monotonic() + seconds

    def timeout(self, most):
        left = self.end - time.monotonic()
        if left < 1:
            raise Refusal("out of time: the call's time budget is spent")
        return min(most, left)


@dataclasses.dataclass(frozen=True)
class Facts:
    path: Path
    values: dict

    def need(self, slot):
        value = self.values.get(slot)
        if not value:
            raise Refusal(f"missing line: {slot[0]} / {slot[1]} in {self.path}")
        return value


def slot_value(raw):
    value = raw.strip()
    if len(value) >= 2 and value[0] == value[-1] == "`":
        value = value[1:-1].strip()
    return "" if PLACEHOLDER.fullmatch(value) else value


def read_facts(path):
    path = Path(path)
    try:
        text = path.read_bytes().decode("utf-8")
    except FileNotFoundError:
        raise Refusal(f"no CLAUDE.md at {path}") from None
    except (OSError, UnicodeDecodeError) as error:
        raise Refusal(f"cannot read {path}: {error}") from None
    values = {}
    section = None
    for line in text.replace("\r\n", "\n").split("\n"):
        if line.startswith("#"):
            section = line[3:].strip() if line.startswith("## ") else None
            continue
        match = SLOT_LINE.fullmatch(line.rstrip())
        if section in SECTIONS and match:
            values.setdefault((section, match[1].strip()), slot_value(match[2]))
    return Facts(path, values)


def branch_name(spec):
    name = spec.strip()
    if name[:3].lower() == "br:":
        name = name[3:]
    return "/" + name.split("@", 1)[0].strip("/")


def branch_key(spec):
    return branch_name(spec).casefold()


def branch_spec(spec):
    return "br:" + branch_name(spec)


def text_of(stream):
    if isinstance(stream, bytes):
        return stream.decode("utf-8", "replace")
    return stream or ""


def said(result):
    lines = [line.strip() for stream in (result.stderr, result.stdout)
             for line in text_of(stream).splitlines() if line.strip()]
    return " ".join(lines)[:600] or f"exit {result.returncode}, no output"


def stop_tree(process):
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)],
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
        else:
            os.killpg(process.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        process.kill()


def run(args, cwd=None, timeout=READ_SECONDS):
    client = shutil.which("cm")
    shown = " ".join(args[:2])
    if client is None:
        raise Refusal("cm not found on PATH; nothing changed")
    try:
        process = subprocess.Popen([client, *args], cwd=None if cwd is None else str(cwd),
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, encoding="utf-8", errors="replace",
                                   start_new_session=os.name != "nt")
    except OSError as error:
        raise Refusal(f"cm {shown} did not start: {error}") from None
    with process:
        try:
            out, err = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            stop_tree(process)
            out, err = process.communicate()
            output = said(subprocess.CompletedProcess(args, 1, out, err))
            raise Refusal(f"cm {shown} timed out after {timeout:.0f} s: {output}") from None
    return subprocess.CompletedProcess(args, process.returncode, out, err)


def cm(args, cwd=None, timeout=READ_SECONDS):
    result = run(args, cwd, timeout)
    if result.returncode:
        raise Refusal(f"cm {' '.join(args[:2])} failed: {said(result)}")
    return [line.rstrip("\r") for line in result.stdout.split("\n") if line.strip()]


@dataclasses.dataclass(frozen=True)
class Where:
    branch: str
    repository: str


def where(directory, timeout=READ_SECONDS):
    lines = cm(["wi", str(directory)], timeout=timeout)
    match = BRANCH_LINE.fullmatch(lines[0]) if len(lines) == 1 else None
    if match is None:
        raise Refusal(f"cm wi {directory}: not on a branch: {' / '.join(lines) or 'no output'}")
    return Where(match[1], match[2])


@dataclasses.dataclass(frozen=True)
class Pending:
    kind: str
    path: str
    flag: str
    merge: str

    @property
    def maybe_phantom(self):
        return self.kind == "CH" and self.flag == "False" and self.merge == "NO_MERGES"

    def text(self):
        return f"{self.kind} {self.path}"


def pending_row(line):
    kind, _, rest = line.partition(" ")
    fields = rest.rsplit(" ", 2)
    if len(fields) != 3:
        return Pending(line, "", "", "")
    return Pending(kind, *fields)


@dataclasses.dataclass(frozen=True)
class Status:
    workspace: Path
    changeset: str
    rows: tuple


def status(workspace):
    lines = cm(["status", str(workspace), "--machinereadable"])
    index = next((index for index, line in enumerate(lines) if STATUS_HEADER.match(line)), None)
    if index is None:
        raise Refusal(f"cm status {workspace}: no STATUS header: {lines[0] if lines else 'no output'}")
    rows = tuple(pending_row(line) for line in lines[:index] + lines[index + 1:])
    return Status(Path(workspace), STATUS_HEADER.match(lines[index])[1], rows)


def byte_identical(row, changeset, workspace):
    with tempfile.TemporaryDirectory() as folder:
        base = Path(folder) / "base"
        cm(["cat", f"{row.path}#cs:{changeset}", f"--file={base}"], cwd=workspace)
        try:
            return base.read_bytes() == Path(row.path).read_bytes()
        except OSError:
            return False


def bytes_at(path, changeset, workspace):
    with tempfile.TemporaryDirectory() as folder:
        side = Path(folder) / "side"
        result = run(["cat", f"{path}#cs:{changeset}", f"--file={side}"], cwd=workspace)
        return None if result.returncode or not side.is_file() else side.read_bytes()


def same_bytes(path, changesets, workspace):
    sides = [bytes_at(Path(workspace, path), changeset, workspace) for changeset in changesets]
    return None not in sides and len(set(sides)) == 1


@dataclasses.dataclass(frozen=True)
class Clean:
    status: Status
    real: tuple
    phantoms: tuple


def key(path):
    return os.path.normcase(os.path.normpath(str(path)))


def clean_read(workspace, paths=None):
    read = status(workspace)
    wanted = None if paths is None else {key(path) for path in paths}
    real, phantoms = [], []
    for row in read.rows:
        if wanted is not None and key(row.path) not in wanted:
            continue
        if row.maybe_phantom and byte_identical(row, read.changeset, workspace):
            phantoms.append(row)
        else:
            real.append(row)
    return Clean(read, tuple(real), tuple(phantoms))


@dataclasses.dataclass(frozen=True)
class Preview:
    spec: str
    workspace: Path
    lines: tuple

    @property
    def nothing(self):
        return len(self.lines) == 1 and self.lines[0].split(" ")[:2] in NOTHING_TO_MERGE

    @property
    def warnings(self):
        return tuple(line for line in self.lines if line.split(" ", 1)[0] in WARNING_KINDS)

    @property
    def conflicts(self):
        return tuple(line for line in self.lines
                     if line.split(" ", 1)[0] not in MERGE_KINDS + WARNING_KINDS)

    def conflict_names(self):
        names = []
        for line in self.conflicts:
            match = CONFLICT_PATH.fullmatch(line)
            names.append(match[1] if match else line)
        return ", ".join(names)


def diff_path(line):
    return line.strip().partition(" ")[2].strip().strip('"').replace("\\", "/").strip("/")


def changed_paths(cwd, older, newer):
    lines = cm(["diff", f"cs:{older}", f"cs:{newer}", "--format={status} {path}{newline}"],
               cwd=cwd)
    return {diff_path(line) for line in lines}


def preview(spec, workspace):
    lines = cm(["merge", spec, "--machinereadable"], cwd=workspace)
    if not lines:
        raise Refusal(f"cm merge {spec} --machinereadable printed nothing in {workspace}")
    return Preview(spec, Path(workspace), tuple(lines))


def branch_head(branch, repository, cwd):
    name = branch_name(branch)
    lines = cm(["find", "changeset", f"where branch='{name[1:]}'",
                "--format={changesetid} {parent} {branch}", "--nototal", "on", "repository",
                f"'{repository}'"], cwd=cwd)
    rows = []
    for line in lines:
        match = HEAD_ROW.fullmatch(line)
        if match is None:
            raise Refusal(f"cm find changeset: unrecognised line: {line}")
        if branch_key(match[3]) == branch_key(name):
            rows.append((match[1], match[2]))
    parents = {parent for _, parent in rows}
    heads = [number for number, _ in rows if number not in parents]
    if len(heads) != 1:
        raise Refusal(f"cm find changeset: {len(heads)} head changesets on {name}, not one")
    return heads[0]


def on_main(main, main_branch):
    here = where(main)
    if branch_key(here.branch) != branch_key(main_branch):
        raise Refusal(f"the main checkout {main} is on {here.branch}, not {branch_name(main_branch)}")
    return here


def record_file(folder):
    folder = Path(folder)
    return folder.parent / (folder.name + RECORD_SUFFIX)


@dataclasses.dataclass(frozen=True)
class TreeRecord:
    main: str
    workspace: str
    path: str
    branch: str
    parent: str
    repository: str

    @property
    def file(self):
        return record_file(self.path)

    def save(self):
        text = json.dumps(dataclasses.asdict(self), indent=2) + "\n"
        partial = self.file.with_name(self.file.name + ".partial")
        partial.write_bytes(text.encode("utf-8"))
        os.replace(partial, self.file)


def load_record(file):
    try:
        document = json.loads(Path(file).read_bytes().decode("utf-8"))
    except (OSError, ValueError) as error:
        raise Refusal(f"unreadable tree record {file}: {error}") from None
    if not isinstance(document, dict) or not all(
            isinstance(document.get(field), str) and document[field] for field in RECORD_FIELDS):
        raise Refusal(f"tree record {file} lacks one of {', '.join(RECORD_FIELDS)}")
    record = TreeRecord(**{field: document[field] for field in RECORD_FIELDS})
    path = Path(record.path)
    if not path.is_absolute() or record_file(path.resolve()) != Path(file).resolve():
        raise Refusal(f"tree record {file} names the path {record.path}, which is not the tree "
                      f"beside it in {Path(file).resolve().parent}")
    if inside(path, record.main) or inside(record.main, path):
        raise Refusal(f"tree record {file} names the path {record.path}, which is inside or "
                      f"holds the main checkout {record.main}")
    return record


def record_at(folder):
    file = record_file(Path(folder).resolve())
    return load_record(file) if file.is_file() else None


def main_checkout(*folders):
    for folder in folders:
        folder = Path(folder).resolve()
        for place in (folder, *folder.parents):
            record = record_at(place)
            if record is not None:
                return Path(record.main)
    return Path(folders[0]).resolve()


def trees_folder(main, facts):
    value = facts.need(TREES)
    if re.match(r"native\b", value, re.IGNORECASE):
        raise Refusal("native worktrees need git; name a folder for this project's Plastic trees "
                      f"in the Sessions / Trees line of {facts.path}")
    folder = Path(value)
    return (folder if folder.is_absolute() else Path(main) / folder).resolve()


def handoff_file(folder):
    folder = Path(folder)
    return folder.parent / (folder.name + HANDOFF_SUFFIX)


def mark_handoff(folder):
    handoff_file(folder).write_bytes(f"{os.getpid()}\n".encode("utf-8"))


def take_handoff(folder):
    marker = handoff_file(folder)
    try:
        fresh = time.time() - marker.stat().st_mtime < HANDOFF_SECONDS
    except OSError:
        return False
    marker.unlink(missing_ok=True)
    return fresh


def claude_argv():
    configured = os.environ.get("HARNESS_CLAUDE")
    if configured:
        return [sys.executable, configured] if configured.lower().endswith(".py") else [configured]
    found = shutil.which("claude")
    return [found] if found else None


def sessions_in(folder, asking=None):
    argv = claude_argv()
    if argv is None:
        return None
    with tempfile.TemporaryFile() as out:
        try:
            result = subprocess.run(argv + ["agents", "--json", "--all"], stdout=out,
                                    stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                                    timeout=AGENTS_SECONDS)
        except (OSError, subprocess.TimeoutExpired):
            return None
        out.seek(0)
        try:
            entries = json.loads(out.read().decode("utf-8"))
        except ValueError:
            return None
    if result.returncode or not isinstance(entries, list):
        return None
    return [str(entry.get("id") or entry.get("sessionId")) for entry in entries
            if isinstance(entry, dict) and entry.get("pid") is not None
            and not (asking and entry.get("sessionId") == asking)
            and isinstance(entry.get("cwd"), str) and inside(entry["cwd"], folder)]


def inside(path, folder):
    path, folder = Path(path).resolve(), Path(folder).resolve()
    return path == folder or folder in path.parents
