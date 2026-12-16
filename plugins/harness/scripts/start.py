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
RESTARTED = "Restarted at the human's request: wait for their next instruction."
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


def restart_prompt(project, work):
    head = (f"Restarted at the human's request: work {work.name}, entry {work.entry}, trail "
            f"{work.trail}; its earlier session could not be resumed, so read the trail, then wait "
            f"for the human's next instruction")
    return joined(head, project.vc is not None, project.vc.SESSION_RULE if project.vc else None,
                  explore_ending(project, work.name, work.trail) if work.entry == "explore"
                  else None)


def explore_ending(project, name, trail):
    # launch imports this module, so it is imported here.
    import launch
    main = main_session(project, status_works(project))
    return launch.explore_ending(project, name, trail, main["name"] if main else None)


def session_options(project, model=None):
    value = project.facts.need(common.BUILD_SESSION)
    if common.session_words(value) is None:
        raise Refusal(f"Build session {value}: {common.SESSION_FORM}, in {project.facts.path}")
    words = common.session_words(value if model is None else model)
    if words is None:
        raise Refusal(f"--model {model}: {common.SESSION_FORM}")
    options = ["--permission-mode", "auto", "--model", words[0]]
    return options + (["--effort", words[1]] if len(words) == 2 else [])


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


def item_edits(args):
    new = [write.resolve("item-new", (path,)) for path in args.item_new]
    slugs = [write.parse_item(edit.text, edit.source)["slug"] for edit in new] + args.item
    return tuple(new) + tuple(write.Edit("take-item", (slug, args.name))
                              for slug in dict.fromkeys(slugs))


def g0_row(project, args, edits):
    taken = [edit.values[0] for edit in edits if edit.kind == "take-item"]
    items = f": items {', '.join(f'`{slug}`' for slug in taken)}" if taken else ""
    evidence = ", ".join(f"{project.memory_rel.as_posix()}/items/{slug}.md" for slug in taken)
    return f"entry {args.entry}, kind {args.kind}{items}", evidence or "the human's words"


def design_lock(project, value):
    path = project.root / trail_rel(project, value)
    if not path.is_file():
        raise Refusal(f"no design trail at {path.as_posix()}")
    text = common.read_text(path)
    lock = next((row for row in reversed(common.trail_rows(path, text)) if row.phase == "G1"),
                None)
    if lock is None:
        raise Refusal(f"{path.as_posix()}: no G1 row, so no locked design to open a piece under")
    return text.split("\n")[lock.line - 1].strip()


def open_g0(project, args, trail):
    edits = item_edits(args)
    if edits:
        today = datetime.date.today()
        write.plan(project, list(edits), today, today)
    lock = design_lock(project, args.design) if args.design else None
    path = project.root / trail
    before = common.read_text(path) if path.is_file() else None
    if not args.said and lock is None:
        return Opening(path, before, False, edits)
    decision, evidence = g0_row(project, args, edits)
    opening = Opening(path, before, True, edits)
    try:
        if before is None:
            common.write_text(path, TRAIL_TOP)
        if lock is not None and lock not in map(str.strip, common.read_text(path).split("\n")):
            common.append_line(path, lock)
        for words in args.said:
            common.append_row(path, "G0", decision, words, evidence, "open")
    except BaseException:
        opening.undo()
        raise
    return opening


@contextlib.contextmanager
def kept_open(project, opening, name, role):
    try:
        yield
    except common.Queued:
        try:
            if opening.edits:
                with common.landing_lock(project, role, f"{role} {name} queued"):
                    write.apply(project, list(opening.edits), f"memory: queue {name}")
        except BaseException:
            opening.undo()
            raise
        raise
    except BaseException:
        opening.undo()
        raise


def model_argument(found):
    found.add_argument("--model", metavar="'MODEL [EFFORT]'", help="the work's session model, in "
                       "the Build session slot's form: <model> or <model> <effort>; kept on the "
                       "work's STATUS line for revive and launch (default: the work's, else the "
                       "slot)")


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


def preflight(project, name, trail, tree, branch, queue_landed=False):
    status = project.status_text()
    source = str(project.root / project.status_rel)
    common.current_works(status, source)
    lines = status.split("\n")
    start, end = common.current_span(lines, source)
    if any(common.line_key(lines[index]) == name for index in range(start, end)):
        raise Refusal(f"{source} already has a line for {name}")
    stands = False
    if project.vc:
        stands = queue_landed and os.path.lexists(tree) and landed_tree(project, tree)
        if not stands:
            project.vc.vacant(project, tree, branch)
        project.vc.gate(project, [project.status_rel])
    if not (project.root / trail).is_file():
        raise Refusal(f"no trail at {(project.root / trail).as_posix()}")
    return stands


def landed_tree(project, tree):
    # Such as a no-backlog design's tree, whose one piece takes the design's name.
    found = next((listed for listed in project.vc.trees(project)
                  if common.same_path(listed.path, tree)), None)
    return found is not None and project.vc.keep_reason(project, found) is None


def queue_behind(project, args, trail, tree):
    with common.build_lock(ROLE, f"{ROLE} {args.name}"):
        common.put(common.project_queue(project), project, args.name, ROLE,
                   queue_call(args, trail))
    raise common.Queued(f"the landed tree {tree.as_posix()} of the name still stands, and the "
                        f"sweep removes it once the main session's tick has handled its work")


SHORT_ID = re.compile(r"claude logs (\S+)")


def full_id(short):
    for _ in range(FULL_ID_TRIES):
        found = [entry.get("sessionId") for entry in common.agents() or []
                 if entry.get("id") == short and isinstance(entry.get("sessionId"), str)]
        if found:
            return found[0]
        time.sleep(1)
    return None


def stop_launched(project, name, place, began):
    entries = common.agents()
    if entries is None:
        return f"the session list is unavailable, so a session named {name} may still run"
    launched = [entry for entry in common.sessions_at(entries, place)
                if entry.get("name") == name and isinstance(entry.get("startedAt"), (int, float))
                and entry["startedAt"] >= int(began * 1000)]
    stopped = common.stop_sessions(launched, project.root)
    if not stopped:
        return f"no live session named {name} started since the launch is listed"
    return ", ".join(f"session {ident} {'stopped' if ok else 'could not be stopped'}"
                     for ident, ok in stopped)


def launch(project, name, prompt, tree, options=()):
    flags = ["--worktree", name] if tree else []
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
            stopped = common.stop_session(short[1], project.root)
            raise Refusal(f"session {short[1]} is not listed by claude agents; it "
                          f"{'is stopped' if stopped else 'could not be stopped'}")
    return session


@dataclasses.dataclass(frozen=True)
class Turn:
    entry: dict | None
    acted: bool
    unknown: str | None
    detail: str


def transcript_of(session):
    return next((config_dir() / "projects").glob(f"*/{session}.jsonl"), None)


def api_error(record):
    message = record.get("message")
    model = message.get("model") if isinstance(message, dict) else None
    return record.get("isApiErrorMessage") is True or model == SYNTHETIC_MODEL


def inside(cwd, place):
    child, parent = (os.path.normcase(os.path.realpath(path)) for path in (cwd, place))
    try:
        return os.path.commonpath([child, parent]) == parent
    except ValueError:
        return False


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


def job_detail(entry):
    short = entry.get("id") if entry else None
    if not isinstance(short, str) or not short:
        return ""
    try:
        state = json.loads((config_dir() / "jobs" / short / "state.json").read_bytes())
    except (OSError, ValueError):
        return ""
    detail = state.get("detail") if isinstance(state, dict) else None
    return " ".join(detail.split()) if isinstance(detail, str) else ""


def read_turn(entry, session):
    acted, unknown = read_transcript(transcript_of(session))
    return Turn(entry, acted, unknown, job_detail(entry))


def turn_verdict(turn, place, limit, final):
    entry = turn.entry
    if turn.unknown:
        return f"failed its first turn: {turn.unknown}"
    if entry is None:
        return "is not listed by claude agents" if final else None
    state = entry.get("state") or entry.get("status")
    why = f": {turn.detail}" if turn.detail else ""
    if state == "blocked":
        return "waits on a permission prompt"
    if state == "failed":
        return f"failed its first turn: its process ended (state failed){why}"
    if state in common.FINISHED_STATES:
        return None if turn.acted else (
            f"ended its first turn with nothing done (state {state}): claude logs "
            f"{entry.get('id') or entry.get('sessionId')} shows it")
    if not final:
        return None
    if entry.get("pid") is None:
        return f"has no process after {limit:g} s (state {state or 'unknown'}){why}"
    cwd = entry.get("cwd")
    if not isinstance(cwd, str) or not inside(cwd, place):
        return f"is not in {Path(place).as_posix()} after {limit:g} s (cwd {cwd}){why}"
    if entry.get("status") == "idle" and not turn.acted:
        return (f"is idle after {limit:g} s with nothing done: claude logs "
                f"{entry.get('id') or entry.get('sessionId')} shows it")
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


def first_turn(session, place, limit):
    deadline = time.time() + limit
    while True:
        entries = common.agents()
        final = time.time() >= deadline
        if entries is None:
            if final:
                return "has no confirmed first turn: the session list is unavailable", None
        else:
            entry = next((entry for entry in entries if entry.get("sessionId") == session), None)
            verdict = turn_verdict(read_turn(entry, session), place, limit, final)
            if verdict or final:
                return verdict, entry
        time.sleep(1)


def ended(entry):
    state = entry and (entry.get("state") or entry.get("status"))
    return state in common.FINISHED_STATES


def watch(project, session, place, tree, limit):
    # An ended session never runs the worktree hook that spends the launch's handoff mark.
    verdict, entry = first_turn(session, place, limit)
    if tree is not None and ended(entry):
        project.vc.spend_handoff(project, tree)
    return verdict


def turn_note(session, verdict):
    return f"; session {session} {verdict}" if verdict else ""


def queue_call(args, trail):
    return {"entry": args.entry, "kind": args.kind, "trail": str(trail), "model": args.model}


def status_works(project):
    return common.current_works(project.status_text(), str(project.root / project.status_rel))


def started_at(entry):
    value = entry.get("startedAt")
    return value if isinstance(value, (int, float)) else float("inf")


def main_session(project, works):
    entries = common.agents()
    if entries is None:
        return None
    taken = {work.session for work in works if work.session}
    found = [entry for entry in common.sessions_at(entries, project.root)
             if entry.get("pid") is not None and entry.get("sessionId") not in taken
             and isinstance(entry.get("name"), str) and entry["name"]]
    return min(found, key=started_at) if found else None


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
    return main["name"] if main and main.get("sessionId") != calling else None


def queued_line(name, why, main=None):
    told = f" `{main}`" if main else ""
    return (f"queued {name}: {why}; the state call lists it, and the main session{told} starts it "
            f"when a place frees")


@contextlib.contextmanager
def queueing(project, role, args):
    held = {"queued": False}
    try:
        yield held
    except common.Queued as why:
        common.say(role, queued_line(args.name, why, main_to_tell(project)))
        held["queued"] = True
    except Refusal:
        common.dequeue(project, args.name, role)
        raise


def record(project, work, session, verb="start", edits=()):
    try:
        with common.landing_lock(project, verb, f"{verb} {work.name}"):
            write.apply(project, [*edits, write.Edit("entry", (work.name, work.text()))],
                        f"memory: {verb} {work.name}")
    except BaseException:
        common.stop_session(session, project.root)
        raise


def start_in_tree(project, args, trail, prompt, tree, branch, options, edits):
    try:
        moved = project.vc.cut(project, args.name, trail, tree, branch)
        if moved:
            common.say(ROLE, moved)
        session = launch(project, args.name, prompt, tree, options)
        work = common.Work(args.name, args.entry, args.kind, branch, tree.as_posix(), str(trail),
                           session, args.model)
        record(project, work, session, edits=edits)
    except BaseException:
        project.vc.drop(project, tree, branch)
        raise
    with common.landing_lock(project, ROLE, f"start {args.name}"):
        project.vc.clear_copy(project, trail)
    return session, tree.as_posix()


def start_in_place(project, args, trail, prompt, options, edits):
    session = launch(project, args.name, prompt, None, options)
    work = common.Work(args.name, args.entry, args.kind, None, None, str(trail), session,
                       args.model)
    record(project, work, session, edits=edits)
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
    model_argument(found)
    g0_arguments(found)
    return found


def main():
    args = parser().parse_args()
    if args.entry == "build":
        return hand_to_launch(sys.argv[1:])
    if common.SLUG.fullmatch(args.name) is None:
        raise Refusal(f"name {args.name}: not a slug (lower-case words joined by -)")
    with common.held_on_refusal(args.project, args.name, ROLE):
        project = common.open_project(args.project, SLOTS, GIT_SLOTS)
        tree, branch = project.vc.place(project, args.name, ROLE) if project.vc else (None, None)
        options = session_options(project, args.model)
        trail = trail_rel(project, args.trail)
        prompt = first_prompt(args.entry, args.name, trail, tree,
                              project.vc.SESSION_RULE if project.vc else None,
                              explore_ending(project, args.name, trail)
                              if args.entry == "explore" else None)
        wait = first_turn_wait()
        cap = common.build_cap()
    with common.name_lock(project, args.name, ROLE, f"start {args.name}"), \
            queueing(project, ROLE, args) as held:
        with common.landing_lock(project, ROLE, f"start {args.name}"):
            opening = open_g0(project, args, trail)
        with kept_open(project, opening, args.name, ROLE):
            with common.landing_lock(project, ROLE, f"start {args.name}"):
                stands = preflight(project, args.name, trail, tree, branch, queue_landed=True)
            if stands:
                queue_behind(project, args, trail, tree)
            with common.build_place(project, args.name, ROLE, queue_call(args, trail),
                                    cap) as started:
                if project.vc:
                    session, place = start_in_tree(project, args, trail, prompt, tree, branch,
                                                   options, opening.edits)
                else:
                    session, place = start_in_place(project, args, trail, prompt, options,
                                                    opening.edits)
                started(session)
    if held["queued"]:
        return 0
    common.say(ROLE, f"session {session}")
    common.say(ROLE, f"tree {place or 'none'}")
    where = place or project.root.as_posix()
    verdict = watch(project, session, where, tree, wait)
    common.say(ROLE, f"started {args.name} ({args.entry}, {args.kind}) in {where}"
                     f"{turn_note(session, verdict)}")


if __name__ == "__main__":
    sys.exit(common.guarded(ROLE, main))
