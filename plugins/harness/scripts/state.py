import argparse
import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

import common
import lifecycle
import sessions
from common import Refusal
from project import SETTINGS_REL, enabled_domains, find_marketplace, load_json

ROLE = "state"
SLOTS = (common.SYSTEM, common.MEMORY)
GIT_SLOTS = (common.MAIN,)
QUEUE_ROLES = ("start", "launch")


def age(seconds):
    minutes = max(0, int(seconds // 60))
    if minutes < 60:
        return f"{minutes}m"
    if minutes < 24 * 60:
        return f"{minutes // 60}h"
    return f"{minutes // (24 * 60)}d"


def head_part(project, branch):
    found = project.vc.head(project, branch) if branch else None
    if found is None:
        return "head none", "head none"
    change, stamp = found
    return f"head {change}", f"head {change} {age(time.time() - stamp)}"


def trail_part(project, work):
    if not work.trail:
        return "trail none"
    base = Path(work.tree) if work.tree and Path(work.tree).is_dir() else project.root
    path = base / work.trail
    try:
        rows = common.trail_rows(path) if path.is_file() else []
    except Refusal as refusal:
        return f"trail unread: {refusal}"
    return f"trail {rows[-1].phase} {rows[-1].ts}" if rows else "trail none"


def session_part(entries, session):
    if entries is None:
        return "session unknown"
    return f"session {sessions.of(entries, session).condition}" if session else "session none"


def landed_part(project, branch):
    landed = bool(branch) and project.vc is not None and project.vc.landed(project, branch)
    return f"landed {'yes' if landed else 'no'}"


def record_part(project, work):
    try:
        conditions = lifecycle.conditions(project, work)
    except Refusal as refusal:
        conditions = (f"unread: {refusal}",)
    return " · ".join([f"id {work.id}", f"stage {work.stage}", f"state {work.state}"]
                      + ([f"pr {work.pr}"] if work.pr else []) + ([f"at {work.at}"] if work.at else [])
                      + [f"condition {', '.join(conditions) or 'none'}"])


def line(name, branch, tree, project, entries, session, trail):
    first = [name, f"branch {branch or 'none'}", f"tree {tree or 'none'}"]
    try:
        stable, shown = head_part(project, branch) if project.vc else ("head none", "head none")
        rest = [trail, session_part(entries, session), landed_part(project, branch)]
    except Refusal as refusal:
        text = " · ".join(first + [f"unread: {refusal}"])
        return text, text
    return " · ".join(first + [stable] + rest), " · ".join(first + [shown] + rest)


def mark(machine, entry, bad_cap):
    if bad_cap:
        found = f"waiting, {bad_cap}"
    elif machine.cap is None:
        found = "launchable"
    elif machine.live is None:
        found = "waiting, the session list is unavailable"
    elif machine.may_start(entry.key):
        found = "launchable"
    else:
        found = f"waiting, {machine.ahead(entry.key)} eligible ahead"
    return f"{found}, held: {entry.held}" if entry.held else found


def queue_marks(project, entries):
    try:
        cap, bad_cap = common.build_cap(), None
    except Refusal as refusal:
        cap, bad_cap = None, str(refusal)
    with common.build_lock(ROLE, f"{ROLE} queue"):
        machine = common.read_machine(project, sessions.live_ids(entries), cap)
    return [(entry, mark(machine, entry, bad_cap)) for entry in machine.queue
            if entry.hash == project.root_hash]


def start_queued(project):
    for entry, found in queue_marks(project, sessions.listing()):
        if not found.startswith("launchable") or entry.role not in QUEUE_ROLES:
            continue
        argv = [sys.executable, str(Path(__file__).with_name(f"{entry.role}.py")), "--project",
                str(project.root), *shlex.split(common.queue_command(entry))[1:]]
        try:
            ran = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                                 errors="replace", stdin=subprocess.DEVNULL)
        except OSError as error:
            common.say(entry.role, f"refused: {entry.name} did not run: {error}")
            continue
        last = common.last_line(ran.stdout, ran.stderr)
        if not last.startswith(f"{entry.role}: queued {entry.name}:"):
            print(last, flush=True)


def untracked_trails(project):
    found = []
    for slot in (common.REQUIREMENTS, common.DESIGN_DOCS):
        value = project.facts.values.get(slot, "").replace("\\", "/")
        base = value.split("<", 1)[0].strip("/")
        if not value or not (project.root / base).is_dir():
            continue
        listed = common.git(project.root, "ls-files", "--others", "--exclude-standard", "-z",
                            "--", base or ".")
        prefix = f"{base}/" if base else ""
        found += [rel for rel in listed.split("\0") if rel.startswith(prefix)
                  and rel[len(prefix):].count("/") >= 1 and rel.endswith(f"/{common.TRAIL}")]
    return sorted(set(found))


def orphan_lines(project, works, queued):
    # A start writes the trail in the main checkout before its STATUS line or queue entry, under
    # the work's name lock; a killed start runs no undo and leaves the trail behind.
    if not project.git:
        return []
    owned = {work.name for work in works} | {entry.name for entry in queued}
    owned_trails = {str(work.trail) for work in works if work.trail} \
        | {entry.trail for entry in queued}
    lines = []
    for rel in untracked_trails(project):
        name = rel.split("/")[-2]
        if name in owned or rel in owned_trails \
                or common.lock_state(common.name_lock_path(project, name)) is not None:
            continue
        text = (f"orphan trail {rel} · left by a start: work {name} has no STATUS line and no "
                f"queue entry")
        lines.append((f"orphan {rel}", text, text))
    return lines


def domain_scripts(project):
    settings = project.root / SETTINGS_REL
    try:
        names = enabled_domains(load_json(settings)) if settings.is_file() else []
        marketplace = find_marketplace() if names else None
    except Refusal:
        return
    for name in names:
        try:
            script = marketplace.plugin(name).fill / "scripts" / "state_lines.py"
        except Refusal:
            continue
        if script.is_file():
            yield name, script


def domain_lines(project):
    lines = []
    for name, script in domain_scripts(project):
        ran = subprocess.run([sys.executable, str(script)], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
        if ran.returncode:
            text = (f"{name} · state lines unread: exit {ran.returncode}: "
                    f"{common.last_line(ran.stderr, ran.stdout)}")
            lines.append((f"{name} unread", text, text))
            continue
        lines += [(f"{name} {text.split(' · ', 1)[0]}", text, text)
                  for text in ran.stdout.splitlines() if text.strip()]
    return lines


def read_lines(project):
    source = str(project.root / project.status_rel)
    works = common.current_works(project.status_text(), source)
    entries = sessions.listing()
    lines = []
    named = set()
    for work in works:
        if not work.started:
            text = f"{work.name} · no branch or tree recorded"
            lines.append((f"work {work.name}", text, text))
            continue
        named.add(work.branch)
        stable, shown = line(f"{work.name} · {record_part(project, work)}", work.branch,
                             work.tree, project, entries, work.session, trail_part(project, work))
        lines.append((f"work {work.name} {work.id}", stable, shown))
    if project.vc:
        for tree in project.vc.trees(project):
            if tree.branch is not None and tree.branch in named:
                continue
            stable, shown = line(tree.path.name, tree.branch, tree.path.as_posix(), project,
                                 entries, None, "trail none")
            lines.append((f"tree {tree.path.as_posix()}", stable, shown))
    marks = queue_marks(project, entries)
    for entry, mark in marks:
        text = f"{entry.name} · queued {entry.queued} · {mark} · {common.queue_command(entry)}"
        lines.append((f"queued {entry.name}", text, text))
    lines += orphan_lines(project, works, [entry for entry, _ in marks])
    lines += domain_lines(project)
    locks = common.lock_line(project)
    lines.append(("locks", locks, locks))
    return lines


def changes(project, caller, lines):
    store = project.state_store(caller)
    try:
        last = json.loads(store.read_bytes().decode("utf-8"))
    except (OSError, ValueError):
        last = {}
    current = {key: stable for key, stable, _ in lines}
    shown = [text for key, stable, text in lines if last.get(key) != stable]
    shown += [f"{key.split(' ', 1)[-1]} · gone" for key in last if key not in current]
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_bytes(json.dumps(current, indent=1).encode("utf-8"))
    return shown


def checkout_folder():
    here = Path.cwd().resolve()
    return next((folder for folder in (here, *here.parents) if (folder / "CLAUDE.md").is_file()),
                here)


def where(project, folder):
    root = project.root.as_posix()
    if common.same_path(folder, project.root):
        return f"at the main checkout {root}"
    return f"not at the main checkout: here {folder.as_posix()}, the main checkout is {root}"


def main():
    arguments = argparse.ArgumentParser(prog="state.py", description="One line per piece of "
                                        "work, then each queued work, then each orphan trail, "
                                        "then the lines of each enabled domain plugin, then the "
                                        "locks.")
    arguments.add_argument("--project", default=".", help="a folder of the project (default: here)")
    arguments.add_argument("--changes", action="store_true",
                           help="print only what changed since the caller's last read")
    arguments.add_argument("--caller", help="whose last read --changes compares with")
    arguments.add_argument("--where", action="store_true",
                           help="print only whether the working folder is the main checkout")
    args = arguments.parse_args()
    project = common.open_project(args.project, SLOTS, GIT_SLOTS)
    folder = checkout_folder()
    session = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if session and common.same_path(folder, project.root):
        common.register_main(project, session, ROLE)
    if args.where:
        common.say(ROLE, where(project, folder))
        return 0
    lines = read_lines(project)
    if args.changes:
        caller = args.caller or os.environ.get("CLAUDE_CODE_SESSION_ID") or "default"
        shown = changes(project, caller, lines)
    else:
        shown = [text for _, _, text in lines]
    for text in shown:
        print(text, flush=True)


if __name__ == "__main__":
    sys.exit(common.guarded(ROLE, main))
