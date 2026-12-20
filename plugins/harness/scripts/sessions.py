"""The one place a work's session is decided and acted on: one read of Claude Code's session list,
each session's condition by its id, the one stop and the bare resume."""

from __future__ import annotations

import dataclasses
import datetime
import json
import os
import re
import subprocess
import tempfile
import time

import common
from common import Refusal
from project import config_dir

FINISHED_STATES = ("done", "failed", "stopped")
CONDITIONS = ("working", "idle", "waiting", "gone")
COPY = re.compile(r"(?:started a copy as|claude logs) ([0-9a-f]{8})")
LIST_TIMEOUT = 8
STOP_TIMEOUT = 60
STOP_WAIT = "HARNESS_STOP_WAIT"
STOP_SECONDS = 30


def listing():
    argv = common.claude_argv()
    if argv is None:
        return None
    with tempfile.TemporaryFile() as out:
        try:
            result = subprocess.run(argv + ["agents", "--json", "--all"], stdout=out,
                                    stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                                    timeout=LIST_TIMEOUT)
        except (OSError, subprocess.TimeoutExpired):
            return None
        if result.returncode:
            return None
        out.seek(0)
        try:
            entries = json.loads(out.read().decode("utf-8"))
        except ValueError:
            return None
    if not isinstance(entries, list):
        return None
    return [entry for entry in entries if isinstance(entry, dict)]


def short_of(ident):
    return ident[:common.SHORT_ID] if ident and common.FULL_ID.fullmatch(ident) else ident


def inside(cwd, place):
    child, parent = (os.path.normcase(os.path.realpath(path)) for path in (cwd, place))
    try:
        return os.path.commonpath([child, parent]) == parent
    except ValueError:
        return False


@dataclasses.dataclass(frozen=True)
class Session:
    ident: str | None
    entry: dict | None = None

    def field(self, key):
        value = (self.entry or {}).get(key)
        return value if isinstance(value, str) and value else None

    @property
    def condition(self):
        entry = self.entry
        # A ghost stays listed, often as working, with no process behind it.
        if entry is None or entry.get("pid") is None:
            return "gone"
        # Claude Code 2.1.353 lists a permission prompt as status waiting, and a turn ended for
        # the human's reply as state blocked with status idle; state alone counts only with no status.
        status = entry.get("status")
        if status == "waiting" or status is None and entry.get("state") == "blocked":
            return "waiting"
        if entry.get("status") == "idle" or entry.get("state") in FINISHED_STATES:
            return "idle"
        return "working"

    @property
    def listed(self):
        return self.entry is not None

    @property
    def live(self):
        return self.condition != "gone"

    @property
    def state(self):
        return self.field("state") or self.field("status")

    @property
    def ended(self):
        return self.state in FINISHED_STATES

    @property
    def short(self):
        return self.field("id") or short_of(self.ident)

    @property
    def name(self):
        return self.field("name")

    @property
    def cwd(self):
        return self.field("cwd")

    def is_in(self, place):
        return self.cwd is not None and inside(self.cwd, place)


def from_entry(entry):
    return Session(entry.get("sessionId") or entry.get("id"), entry)


def of(entries, ident):
    entry = next((entry for entry in entries
                  if ident and ident in (entry.get("sessionId"), entry.get("id"))), None)
    return from_entry(entry) if entry is not None else Session(ident)


def in_place(entries, place):
    return [session for session in map(from_entry, entries) if session.is_in(place)]


def live_ids(entries):
    if entries is None:
        return None
    return frozenset(session.ident for session in map(from_entry, entries) if session.live)


def transcript_of(ident):
    return next((config_dir() / "projects").glob(f"*/{ident}.jsonl"), None) if ident else None


def transcript_start(path):
    try:
        with open(path, "rb") as handle:
            for raw in handle:
                try:
                    record = json.loads(raw.decode("utf-8", "replace"))
                except ValueError:
                    continue
                stamp = record.get("timestamp") if isinstance(record, dict) else None
                if not isinstance(stamp, str):
                    continue
                try:
                    moment = datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
                except ValueError:
                    continue
                return moment.timestamp() * 1000
    except (OSError, TypeError):
        return None
    return None


def first_seen(session):
    # A respawn or a wake resets startedAt, so the transcript's first moment tells which is older.
    begun = transcript_start(transcript_of(session.ident))
    if begun is not None:
        return begun
    started = (session.entry or {}).get("startedAt")
    return started if isinstance(started, (int, float)) else float("inf")


def main_session(entries, root, taken):
    candidates = [session for session in in_place(entries, root)
                  if common.same_path(session.cwd, root) and session.live and session.name
                  and session.ident not in taken]
    return min(candidates, key=first_seen, default=None)


def stop_wait():
    value = os.environ.get(STOP_WAIT, "").strip()
    try:
        return max(0.0, float(value)) if value else STOP_SECONDS
    except ValueError:
        return STOP_SECONDS


def running(handles):
    return any(common.exit_code(common.kernel32(), handle) == common.STILL_ACTIVE
               for handle in handles)


def stopped(ident, children, deadline):
    while True:
        entries = listing()
        if entries is not None and not of(entries, ident).live and not running(children):
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(common.POLL_SECONDS)


def stop(ident, cwd=None):
    session = of(listing() or [], ident)
    if session.listed and not session.live:
        return True
    entry = session.entry or {}
    # The session running this call holds this process among its children: claude stop ends it.
    own = session.ident is not None and session.ident == os.environ.get("CLAUDE_CODE_SESSION_ID")
    with common.descendants(None if own else entry.get("pid"), entry.get("startedAt")) as children:
        try:
            result = common.run_claude(["stop", session.short], cwd=cwd, timeout=STOP_TIMEOUT)
        except Refusal:
            result = None
        # An unlisted session may be a copy the list does not show yet: only the list decides.
        if session.live and (result is None or result.returncode):
            return False
        common.end_processes(children)
        return stopped(session.ident, children, time.monotonic() + stop_wait())


def resume(ident, place, prompt):
    try:
        result = common.run_claude(["--bg", "--resume", ident, prompt], cwd=place)
    except Refusal as refusal:
        return str(refusal), None
    if result is None:
        return "claude not found", None
    if result.returncode:
        return f"exit {result.returncode}: {common.last_line(result.stderr, result.stdout)}", None
    # Any flag beside --bg and --resume, or a session still live, makes the CLI start a copy.
    started = COPY.search(f"{result.stdout or ''}\n{result.stderr or ''}")
    copy = started[1] if started and not ident.startswith(started[1]) else None
    return None, copy
