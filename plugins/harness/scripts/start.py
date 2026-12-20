from __future__ import annotations

import argparse
import contextlib
import dataclasses
import datetime
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path, PurePosixPath

import common
import lifecycle
import sessions
import write
from common import Refusal
from project import config_dir

ROLE = "start"
SLOTS = (common.SYSTEM, common.MEMORY, common.BUILD_SESSION)
GIT_SLOTS = (common.MAIN, common.TREES)
ENTRIES = ("explore", "design", "requirements", "build")
KINDS = ("development", "not")
LAUNCH_MISSING = "missing call: launch, the build launch call"
FULL_ID_TRIES = 10
FIRST_TURN_WAIT = "HARNESS_FIRST_TURN_WAIT"
FIRST_TURN_SECONDS = 30
UNKNOWN_COMMAND = "Unknown command"
SYNTHETIC_MODEL = "<synthetic>"
TRAIL_TOP = f"| {' | '.join(common.TRAIL_HEADER)} |\n|{'---|' * len(common.TRAIL_HEADER)}\n"
RESUMED = ("Resumed at the human's request: carry on from where you stopped, or, if you were "
           "waiting for the human, wait for their next instruction.")
FRESH = "the human asked for a fresh session"
CLEAN = "the human asked for a clean new session"
TREE_RULE = ("read a file outside this tree with the Read tool and never cd out of it: a cd into "
             "the main checkout keeps that directory, and Claude Code then refuses the session's "
             "later commands")


def skill_prompt(skill, name, trail):
    root = Path(__file__).resolve().parents[1].as_posix()
    return (f"Run the skill harness:{skill} with the Skill tool, for work {name}, trail {trail}. "
            f"If the Skill tool does not list it, Read {root}/skills/{skill}/SKILL.md and follow "
            f"it, reading ${{CLAUDE_PLUGIN_ROOT}} there as {root}")


def joined(head, tree, rule=None, ending=None):
    parts = [head] + ([TREE_RULE] if tree else []) + ([rule] if rule else [])
    return "; ".join(parts + ([ending] if ending else []))


def first_prompt(entry, name, trail, tree, rule=None, ending=None):
    return joined({"design": skill_prompt("system-design-doc", name, trail),
                   "requirements": skill_prompt("requirements", name, trail),
                   "explore": f"Explore {name}; trail {trail}"}[entry], tree, rule, ending)


def restart_prompt(project, work, cause):
    head = (f"Restarted at the human's request: work {work.name}, stage {work.stage}, trail "
            f"{work.trail}; {cause}, so read the trail, then wait for the human's next "
            f"instruction")
    return joined(head, project.vc is not None, project.vc.SESSION_RULE if project.vc else None,
                  explore_ending(project, work.name, work.trail, work.branch)
                  if work.stage == "explore" else None)


def explore_ending(project, name, trail, branch):
    # launch imports this module, so it is imported here.
    import launch
    main = main_session(project, status_works(project))
    return launch.explore_ending(project, name, trail, main.name if main else None, branch)


def opening_prompt(project, args, trail, branch):
    return first_prompt(args.entry, args.name, trail, project.vc is not None,
                        project.vc.SESSION_RULE if project.vc else None,
                        explore_ending(project, args.name, trail, branch)
                        if args.entry == "explore" else None)


def session_options(project, model=None, chrome=False):
    value = project.facts.need(common.BUILD_SESSION)
    if common.session_words(value) is None:
        raise Refusal(f"Build session {value}: {common.SESSION_FORM}, in {project.facts.path}")
    words = common.session_words(value if model is None else model)
    if words is None:
        raise Refusal(f"--model {model}: {common.SESSION_FORM}")
    options = ["--permission-mode", "auto", "--model", words[0]]
    options += ["--effort", words[1]] if len(words) == 2 else []
    return options + (["--chrome"] if chrome else [])


def hand_to_launch(argv):
    found = sorted(Path(__file__).resolve().parent.glob("launch*"))
    if not found:
        print(LAUNCH_MISSING, flush=True)
        return 1
    script = found[0]
    command = [sys.executable, str(script)] if script.suffix == ".py" else [str(script)]
    return subprocess.run(command + argv).returncode


def trail_rel(project, value):
    path = Path(value)
    if path.is_absolute():
        try:
            path = path.resolve().relative_to(project.root.resolve())
        except ValueError:
            raise Refusal(f"trail {value}: not inside the project root {project.root}") from None
    rel = PurePosixPath(path.as_posix())
    if ".." in rel.parts or not rel.parts:
        raise Refusal(f"trail {value}: not a path inside the project root {project.root}")
    return rel


@dataclasses.dataclass(frozen=True)
class Opening:
    path: Path
    before: str | None
    wrote: bool
    edits: tuple

    def undo(self):
        if not self.wrote:
            return
        if self.before is None:
            self.path.unlink(missing_ok=True)
        else:
            common.write_text(self.path, self.before)


def item_edits(args, ident):
    new = [write.resolve("item-new", (path,)) for path in args.item_new]
    slugs = [write.parse_item(edit.text, edit.source)["slug"] for edit in new] + args.item
    return tuple(new) + tuple(write.Edit("take-item", (slug, ident))
                              for slug in dict.fromkeys(slugs))


def g0_row(project, work, edits):
    taken = [edit.values[0] for edit in edits if edit.kind == "take-item"]
    evidence = ", ".join(f"{project.memory_rel.as_posix()}/items/{slug}.md" for slug in taken)
    return lifecycle.g0_decision(work.id, work.stage, work.kind, taken), \
        evidence or "the human's words"


def design_lock(project, value):
    path = project.root / trail_rel(project, value)
    if not path.is_file():
        raise Refusal(f"no design trail at {path.as_posix()}")
    text = common.read_text(path)
    rows = common.trail_rows(path, text)
    lock = next((row for row in reversed(rows) if row.phase == "G1"), None)
    if lock is None:
        raise Refusal(f"{path.as_posix()}: no G1 row, so no locked design to open a piece under")
    parent = next((found[-1] for found in (lifecycle.G0_ID.findall(row.decision)
                                           for row in reversed(rows) if row.phase == "G0")
                   if found), None)
    return text.split("\n")[lock.line - 1].strip(), parent


def opened_work(project, args, trail, parent):
    queued = lifecycle.live(project, args.name) if args.id is None else None
    if queued is not None and queued.state == "queued" and queued.trail == str(trail):
        # A queued work whose start was refused is taken up again by a plain re-run.
        args.id = queued.id
        return queued
    if args.id is None:
        path = project.root / trail
        ident = lifecycle.mint(project, common.read_text(path) if path.is_file() else None)
        return common.Work(args.name, id=ident, stage=args.entry, kind=args.kind,
                           trail=str(trail), parent=parent, model=args.model, chrome=args.chrome)
    found = lifecycle.by_id(project, args.id)
    if found is None or found.name != args.name or found.state != "queued":
        raise Refusal(f"--id {args.id}: no queued record of {args.name} holds it")
    return found


def open_g0(project, args, trail):
    lock, parent = design_lock(project, args.design) if args.design else (None, None)
    work = opened_work(project, args, trail, parent)
    edits = item_edits(args, work.id)
    if edits:
        today = datetime.date.today()
        write.plan(project, list(edits), today, today)
    path = project.root / trail
    before = common.read_text(path) if path.is_file() else None
    if args.id is not None or not args.said and lock is None and before is None:
        return work, Opening(path, before, False, edits)
    decision, evidence = g0_row(project, work, edits)
    opening = Opening(path, before, True, edits)
    try:
        if before is None:
            common.write_text(path, TRAIL_TOP)
        if lock is not None and lock not in map(str.strip, common.read_text(path).split("\n")):
            common.append_line(path, lock)
        for words in args.said or [lifecycle.NO_WORDS]:
            common.append_row(path, "G0", decision, words, evidence, "open")
    except BaseException:
        opening.undo()
        raise
    return work, opening


@contextlib.contextmanager
def kept_open(project, opening, work, role):
    try:
        yield
    except common.Queued:
        try:
            if work.state != "queued":
                with common.landing_lock(project, role, f"{role} {work.name} queued"):
                    lifecycle.put(project, [lifecycle.move(work, "start", state="queued")],
                                  f"memory: queue {work.name}", opening.edits)
        except BaseException:
            opening.undo()
            raise
        raise
    except BaseException:
        opening.undo()
        raise


def session_arguments(found):
    found.add_argument("--model", metavar="'MODEL [EFFORT]'", help="the work's session model, in "
                       "the Build session slot's form: <model> or <model> <effort>; kept on the "
                       "work's STATUS line for revive and launch (default: the work's, else the "
                       "slot)")
    found.add_argument("--chrome", action="store_true", help="give the work's session Claude in "
                       "Chrome (claude --chrome); kept on the work's STATUS line, so each new "
                       "session of the work has it (default: the work's, else none)")


def g0_arguments(found):
    found.add_argument("--said", action="append", default=[], help="the human's words that name "
                       "or confirm the work, verbatim: one G0 row each, in a trail made if missing")
    found.add_argument("--design", metavar="TRAIL", help="the trail of the locked design the work "
                       "is a piece of, relative to the project root: its last G1 row is copied "
                       "into the work's trail, made if missing, before this call's G0 rows")
    found.add_argument("--item", action="append", default=[], metavar="SLUG",
                       help="an open item the work takes")
    found.add_argument("--item-new", action="append", default=[], metavar="FILE",
                       help="a new item's file, filed open and taken by the work")


def place(project, work):
    if not project.vc:
        return None, None
    return project.vc.place(project, lifecycle.next_place(work), ROLE)


def preflight(project, work, trail, tree, branch):
    # A record of the name that waits for its close holds no name: only a live one does.
    other = lifecycle.live(project, work.name)
    if other is not None and other.id != work.id:
        raise Refusal(f"{project.root / project.status_rel} already has an open record for "
                      f"{work.name}, {other.id} ({other.state})")
    if project.vc:
        project.vc.vacant(project, tree, branch)
        project.vc.gate(project, [project.status_rel])
    if not (project.root / trail).is_file():
        raise Refusal(f"no trail at {(project.root / trail).as_posix()}")


SHORT_ID = re.compile(r"claude logs (\S+)")


def full_id(short):
    for _ in range(FULL_ID_TRIES):
        session = sessions.of(sessions.listing() or [], short)
        if session.listed and session.field("sessionId"):
            return session.ident
        time.sleep(1)
    return None


def stop_launched(project, name, place, began):
    entries = sessions.listing()
    if entries is None:
        return f"the session list is unavailable, so a session named {name} may still run"
    launched = [session for session in sessions.in_place(entries, place)
                if session.live and session.name == name
                and sessions.first_seen(session) >= int(began * 1000)]
    if not launched:
        return f"no live session named {name} started since the launch is listed"
    said = []
    for session in launched:
        done = sessions.stop(session.ident, project.root)
        said.append(f"session {session.short} {'stopped' if done else 'could not be stopped'}")
    return ", ".join(said)


def launch(project, name, prompt, tree, options=()):
    flags = ["--worktree", Path(tree).name] if tree else []
    place = tree or project.root
    began = time.time()
    with project.vc.handoff(project, tree) if tree else contextlib.nullcontext():
        try:
            result = common.run_claude(["--bg", *flags, "--remote-control", name, "-n", name,
                                        *options, prompt], cwd=project.root)
        except Refusal as refusal:
            raise Refusal(f"{refusal}; {stop_launched(project, name, place, began)}") from None
        if result is None:
            raise Refusal("claude not found: no session launched")
        if result.returncode:
            raise Refusal(f"the session launch exited {result.returncode}: "
                          f"{common.last_line(result.stderr, result.stdout)}")
        short = SHORT_ID.search(result.stdout)
        if short is None:
            raise Refusal(f"the session launch printed no id: "
                          f"{common.last_line(result.stderr, result.stdout)}; "
                          f"{stop_launched(project, name, place, began)}")
        session = full_id(short[1])
        if session is None:
            stopped = sessions.stop(short[1], project.root)
            raise Refusal(f"session {short[1]} is not listed by claude agents; it "
                          f"{'is stopped' if stopped else 'could not be stopped'}")
    return session


@dataclasses.dataclass(frozen=True)
class Turn:
    session: sessions.Session
    acted: bool
    unknown: str | None
    detail: str


def api_error(record):
    message = record.get("message")
    model = message.get("model") if isinstance(message, dict) else None
    return record.get("isApiErrorMessage") is True or model == SYNTHETIC_MODEL


def read_transcript(path):
    acted, unknown = False, None
    try:
        lines = path.read_bytes().decode("utf-8", "replace").splitlines() if path else []
    except OSError:
        lines = []
    for line in lines:
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict):
            continue
        acted = acted or record.get("type") == "assistant" and not api_error(record)
        content = record.get("content")
        if unknown is None and record.get("type") == "system" and isinstance(content, str) \
                and content.startswith(UNKNOWN_COMMAND):
            unknown = " ".join(content.split())
    return acted, unknown


def job_detail(session):
    short = session.field("id")
    if short is None:
        return ""
    try:
        state = json.loads((config_dir() / "jobs" / short / "state.json").read_bytes())
    except (OSError, ValueError):
        return ""
    detail = state.get("detail") if isinstance(state, dict) else None
    return " ".join(detail.split()) if isinstance(detail, str) else ""


def read_turn(session):
    acted, unknown = read_transcript(sessions.transcript_of(session.ident))
    return Turn(session, acted, unknown, job_detail(session))


def turn_verdict(turn, place, limit, final):
    session = turn.session
    if turn.unknown:
        return f"failed its first turn: {turn.unknown}"
    if not session.listed:
        return "is not listed by claude agents" if final else None
    state = session.state
    why = f": {turn.detail}" if turn.detail else ""
    if session.condition == "waiting":
        return "waits on a permission prompt"
    if state == "failed":
        return f"failed its first turn: its process ended (state failed){why}"
    if session.ended:
        return None if turn.acted else (
            f"ended its first turn with nothing done (state {state}): claude logs "
            f"{session.short} shows it")
    if not final:
        return None
    if session.condition == "gone":
        return f"has no process after {limit:g} s (state {state or 'unknown'}){why}"
    if not session.is_in(place):
        return f"is not in {Path(place).as_posix()} after {limit:g} s (cwd {session.cwd}){why}"
    if session.condition == "idle" and not turn.acted:
        return (f"is idle after {limit:g} s with nothing done: claude logs {session.short} "
                f"shows it")
    return None


def first_turn_wait():
    value = os.environ.get(FIRST_TURN_WAIT, "").strip()
    try:
        limit = float(value) if value else FIRST_TURN_SECONDS
    except ValueError:
        limit = -1
    if not 0 <= limit < float("inf"):
        raise Refusal(f"{FIRST_TURN_WAIT} {value}: not a number of seconds")
    return limit


def first_turn(ident, place, limit):
    deadline = time.time() + limit
    while True:
        entries = sessions.listing()
        final = time.time() >= deadline
        if entries is None:
            if final:
                return "has no confirmed first turn: the session list is unavailable", None
        else:
            session = sessions.of(entries, ident)
            verdict = turn_verdict(read_turn(session), place, limit, final)
            if verdict or final:
                return verdict, session
        time.sleep(1)


def watch(project, ident, place, tree, limit):
    # An ended session never runs the worktree hook that spends the launch's handoff mark.
    verdict, session = first_turn(ident, place, limit)
    if tree is not None and session is not None and session.ended:
        project.vc.spend_handoff(project, tree)
    return verdict


def turn_note(session, verdict):
    return f"; session {session} {verdict}" if verdict else ""


def queue_call(args, trail, model=None, chrome=False):
    return {"entry": args.entry, "kind": args.kind, "trail": str(trail),
            "model": model or args.model,
            "chrome": common.CHROME_ON if chrome or args.chrome else None}


def status_works(project):
    return lifecycle.records(project)


def main_session(project, works):
    entries = sessions.listing()
    if entries is None:
        return None
    return sessions.main_session(entries, project.root,
                                 {work.session for work in works if work.session})


def main_to_tell(project):
    # Only the main session's tick starts a queued work, so another calling session must tell it.
    calling = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not calling:
        return None
    try:
        works = status_works(project)
    except (Refusal, OSError):
        # The work is queued already; a STATUS caught mid-write must not turn that into a refusal.
        return None
    main = main_session(project, works)
    return main.name if main and main.ident != calling else None


def queued_line(name, why, main=None):
    told = f" `{main}`" if main else ""
    return (f"queued {name}: {why}; the state call lists it, and the main session{told} starts it "
            f"when a place frees")


@contextlib.contextmanager
def queueing(project, role, args):
    held = {"queued": False, "work": None}
    try:
        yield held
    except common.Queued as why:
        common.say(role, queued_line(args.name, why, main_to_tell(project)))
        held["queued"] = True
    except Refusal:
        if held["work"] is not None:
            common.dequeue(project, held["work"], role)
        raise


def record(project, work, session, verb="start", edits=()):
    try:
        with common.landing_lock(project, verb, f"{verb} {work.name}"):
            lifecycle.put(project, [work], f"memory: {verb} {work.name}", edits)
    except BaseException:
        sessions.stop(session, project.root)
        raise


def opened(work, **changes):
    return lifecycle.move(work, "place" if work.state == "queued" else "start", state="open",
                          **changes)


def start_in_tree(project, work, trail, prompt, tree, branch, options, edits):
    try:
        moved = project.vc.cut(project, work.name, trail, tree, branch)
        if moved:
            common.say(ROLE, moved)
        session = launch(project, work.name, prompt, tree, options)
        record(project, opened(work, branch=branch, tree=tree.as_posix(), session=session),
               session, edits=edits)
    except BaseException:
        project.vc.drop(project, tree, branch)
        raise
    with common.landing_lock(project, ROLE, f"start {work.name}"):
        project.vc.clear_copy(project, trail)
    return session, tree.as_posix()


def start_in_place(project, work, prompt, options, edits):
    session = launch(project, work.name, prompt, None, options)
    record(project, opened(work, session=session), session, edits=edits)
    return session, None


def parser():
    found = argparse.ArgumentParser(prog="start.py", description="Start a piece of work: its "
                                    "tree, its trail on its branch, its session and its STATUS "
                                    "line.")
    found.add_argument("--name", required=True)
    found.add_argument("--entry", required=True, choices=ENTRIES)
    found.add_argument("--kind", required=True, choices=KINDS)
    found.add_argument("--trail", required=True, help="the trail, relative to the project root")
    found.add_argument("--project", default=".", help="a folder of the project (default: here)")
    found.add_argument("--id", help="the id of the queued record to start, as the main "
                       "session's tick gives it")
    session_arguments(found)
    g0_arguments(found)
    return found


def main():
    args = parser().parse_args()
    if args.entry == "build":
        return hand_to_launch(sys.argv[1:])
    if common.SLUG.fullmatch(args.name) is None:
        raise Refusal(f"name {args.name}: not a slug (lower-case words joined by -)")
    with common.held_on_refusal(args.project, args.name, args.id, ROLE):
        project = common.open_project(args.project, SLOTS, GIT_SLOTS)
        if project.vc:
            project.vc.place(project, args.name, ROLE)
        options = session_options(project, args.model, args.chrome)
        trail = trail_rel(project, args.trail)
        wait = first_turn_wait()
        cap = common.build_cap()
    with common.name_lock(project, args.name, ROLE, f"start {args.name}"), \
            queueing(project, ROLE, args) as held:
        with common.landing_lock(project, ROLE, f"start {args.name}"):
            work, opening = open_g0(project, args, trail)
        held["work"] = work
        with kept_open(project, opening, work, ROLE):
            tree, branch = place(project, work)
            with common.held_on_refusal(args.project, args.name, args.id, ROLE):
                prompt = opening_prompt(project, args, trail, branch)
            with common.landing_lock(project, ROLE, f"start {args.name}"):
                preflight(project, work, trail, tree, branch)
            with common.build_place(project, work, ROLE, queue_call(args, trail),
                                    cap) as started:
                if project.vc:
                    session, where = start_in_tree(project, work, trail, prompt, tree, branch,
                                                   options, opening.edits)
                else:
                    session, where = start_in_place(project, work, prompt, options,
                                                    opening.edits)
                started(session)
    if held["queued"]:
        return 0
    common.say(ROLE, f"session {session}")
    common.say(ROLE, f"tree {where or 'none'}")
    where = where or project.root.as_posix()
    verdict = watch(project, session, where, tree, wait)
    common.say(ROLE, f"started {args.name} {work.id} ({args.entry}, {args.kind}) in {where}"
                     f"{turn_note(session, verdict)}")


if __name__ == "__main__":
    sys.exit(common.guarded(ROLE, main))
