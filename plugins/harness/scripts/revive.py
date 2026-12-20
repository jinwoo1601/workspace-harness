from __future__ import annotations

import argparse
import dataclasses
import datetime
import os
import re
import sys
import time
from pathlib import Path, PurePosixPath

import close
import common
import launch
import lifecycle
import report
import sessions
import start
import state
from common import Refusal

ROLE = "revive"
SLOTS = report.SLOTS + (common.BUILD_SESSION,)
GIT_SLOTS = report.GIT_SLOTS
IDLE_QUIET = 60 * 60
WORKING_QUIET = 4 * 60 * 60
NEEDED = "the watch is needed"
UNNEEDED = "nothing needs the watch"
STOP = "stop"
TS = re.compile(r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?(?:Z|\+00:00)")


@dataclasses.dataclass(frozen=True)
class Seen:
    work: common.Work
    place: Path
    rule: str
    landed: bool
    report: common.TrailRow | None
    conditions: tuple
    last: common.TrailRow | None
    session: sessions.Session
    quiet: float
    wait: common.Wait | None
    ended: str | None


def row_time(path, row):
    match = TS.fullmatch(row.ts.strip())
    try:
        if match is None:
            raise ValueError(row.ts)
        parts = [int(part or 0) for part in match.groups()]
        return datetime.datetime(*parts, tzinfo=datetime.timezone.utc).timestamp()
    except ValueError:
        raise Refusal(f"{path.as_posix()}:{row.line}: ts {row.ts}: not a UTC time "
                      f"(YYYY-MM-DDTHH:MMZ)") from None


@dataclasses.dataclass(frozen=True)
class Heads:
    times: dict
    landed: frozenset
    unread: dict


def heads(project, works):
    times, landed, unread = {}, set(), {}
    for branch in sorted({work.branch for work in works if work.branch} if project.vc else ()):
        try:
            found, merged = project.vc.heads(project, [branch])
        except Refusal as refusal:
            unread[branch] = str(refusal)
            continue
        times.update(found)
        landed |= merged
    return Heads(times, frozenset(landed), unread)


def observe(project, work, entries, branches, now):
    if work.branch in branches.unread:
        raise Refusal(branches.unread[work.branch])
    place = lifecycle.place_of(project, work)
    trail = place / work.trail
    rows = lifecycle.rows(trail, work.id)
    reports = [index for index, row in enumerate(rows) if row.phase == "report"]
    times = [row_time(trail, rows[-1])] if rows else []
    times += [branches.times[work.branch]] if work.branch in branches.times else []
    rule = project.facts.need(common.LANDING_RULE)
    merged = work.branch in branches.landed
    return Seen(work, place, rule, work.state == "landed" or merged,
                rows[reports[-1]] if reports else None,
                lifecycle.conditions_of(rows, trail.parent / "requirements.md"),
                rows[-1] if rows else None, sessions.of(entries, work.session),
                now - max(times, default=0), wait_in(place),
                lifecycle.finished(work, rows, rule, merged))


def wait_in(place):
    root = os.path.normcase(os.path.realpath(place))
    for wait in common.live_waits():
        folder = os.path.normcase(os.path.realpath(wait.cwd))
        if folder == root or folder.startswith(root.rstrip(os.sep) + os.sep):
            return wait
    return None


def is_build(work):
    return work.stage == "build"


def record_row(project, seen, decision, why, evidence, result, phase=ROLE):
    work = seen.work
    common.append_row(seen.place / work.trail, phase, decision, why, evidence, result,
                      before="report")
    if not project.vc:
        return ""
    try:
        project.vc.commit(project, seen.place, f"{work.name}: revive ({why})", [work.trail])
    except Refusal as refusal:
        return f"; the trail row is left uncommitted: {refusal}"
    return ""


def adopt(project, work, session):
    common.note_session(project, work, session, ROLE)
    start.record(project, lifecycle.move(work, "session", session=session), session, ROLE)


def opening(project, work, cause):
    if is_build(work):
        return launch.pickup_prompt(project, work)
    return start.restart_prompt(project, work, cause)


def replace_session(project, seen, failure, cause=start.FRESH):
    work = seen.work
    try:
        prompt = opening(project, work, cause)
    except Refusal as refusal:
        raise Refusal(f"{failure}; no fresh session: {refusal}") from None
    if not sessions.stop(work.session, project.root):
        raise Refusal(f"{failure}; the session {work.session} could not be stopped, so no fresh "
                      f"session")
    try:
        session = start.launch(project, work.name, prompt, seen.place if project.vc else None,
                               start.session_options(project, work.model, work.chrome))
        adopt(project, work, session)
    except Refusal as refusal:
        raise Refusal(f"{failure}; a fresh session failed: {refusal}") from None
    return session


def first_turn_note(project, seen, session):
    verdict = start.watch(project, session, seen.place, seen.place if project.vc else None,
                          start.first_turn_wait())
    return start.turn_note(session, verdict)


def adopt_copy(project, seen, why, copy):
    work = seen.work
    session = start.full_id(copy)
    if session is None:
        stopped = sessions.stop(copy, project.root)
        raise Refusal(f"resume of {work.session} started session {copy}, which claude agents "
                      f"does not list; it {'is stopped' if stopped else 'could not be stopped'}")
    adopt(project, work, session)
    kept = record_row(project, seen, f"resume of {work.session} started session {session}", why,
                      "claude --bg --resume", "resumed")
    common.say(ROLE, f"{work.name} resume of {work.session} started session {session}, which "
                     f"STATUS now names ({why}){kept}")


def resume(project, seen, why):
    work = seen.work
    reason, copy = sessions.resume(work.session, seen.place, launch.resume_prompt(work))
    if reason is None and copy is not None:
        adopt_copy(project, seen, why, copy)
        return
    if reason is None:
        kept = record_row(project, seen, f"resumed session {work.session}", why,
                          "claude agents --json", "resumed")
        common.say(ROLE, f"{work.name} resumed session {work.session} ({why}){kept}")
        return
    session = replace_session(project, seen, f"resume of {work.session} failed: {reason}")
    kept = record_row(project, seen, f"resume of {work.session} failed: {reason}; fresh session "
                                     f"{session}", why, "claude --bg --resume", "fresh")
    turn = first_turn_note(project, seen, session)
    common.say(ROLE, f"{work.name} resume failed ({reason}); fresh session {session}{kept}{turn}")


def seen_for(flag, project, work, entries, branches, now):
    if not work.started or not work.session:
        raise Refusal(f"{flag}: {work.name} has no session")
    return observe(project, work, entries, branches, now)


def unruled_block(seen):
    return "blocked" in seen.conditions


def stays(seen, kind):
    return None if kind is None else f"{seen.work.name} is {kind}, so its session stays"


def closing(seen):
    # A landed or dropped record waits for its close, which ends its session.
    work = seen.work
    return f"{work.name} is {work.state}, so its close ends it" \
        if work.state in lifecycle.TERMINAL else None


def words(seen):
    if is_build(seen.work) and not unruled_block(seen):
        return launch.resume_prompt(seen.work)
    return start.RESUMED


LIVE_LINES = {
    "idle": lambda seen: (f"{seen.work.name} session {seen.work.session} is idle, so it is not "
                          f"resumed; the main session sends it by cross-session messaging: "
                          f"{words(seen)}"),
    "working": lambda seen: (f"{seen.work.name} session {seen.work.session} is working, so "
                             f"nothing is changed"),
    "waiting": lambda seen: (f"{seen.work.name} session {seen.work.session} waits on a "
                             f"permission prompt, so nothing is changed; only the human can "
                             f"answer it: tell the human")}


def resume_by_condition(project, seen, flag, why, state="nothing is changed"):
    work, condition = seen.work, seen.session.condition
    if condition != "gone":
        # A session the human woke by hand after --stop must come back under the tick.
        kept = record_row(project, seen, f"session {work.session} is live; the stop is lifted",
                          why, f"revive {flag}", "live") if "stopped" in seen.conditions else ""
        common.say(ROLE, f"{LIVE_LINES[condition](seen)}{kept}")
        return
    reason, copy = sessions.resume(work.session, seen.place, words(seen))
    if reason is not None:
        raise Refusal(f"{flag}: resume of {work.session} failed: {reason}; {state}, and --fresh "
                      f"or --clean starts a new session")
    if copy is not None:
        adopt_copy(project, seen, why, copy)
        return
    kept = record_row(project, seen, f"resumed session {work.session}", why, f"revive {flag}",
                      "resumed")
    common.say(ROLE, f"{work.name} resumed session {work.session} ({why}){kept}")


def renew(project, seen, act, cause):
    work, why = seen.work, f"{act} on request"
    session = replace_session(project, seen, f"--{act} for session {work.session}", cause)
    kept = record_row(project, seen, f"session {work.session} replaced by fresh session {session}",
                      why, f"revive --{act}", "fresh")
    turn = first_turn_note(project, seen, session)
    common.say(ROLE, f"{work.name} session {work.session} replaced by fresh session {session} "
                     f"({why}){kept}{turn}")


def stopping(project, seen, flag):
    if not sessions.stop(seen.work.session, project.root):
        raise Refusal(f"{flag}: the session {seen.work.session} could not be stopped")


def adopt_back(project, seen, entries, ident):
    work, other = seen.work, sessions.of(entries, ident)
    why, state = "adopt on request", "nothing is changed"
    if other.ident != work.session:
        stopping(project, seen, "--adopt")
        adopt(project, work, other.ident)
        seen = dataclasses.replace(seen, work=dataclasses.replace(work, session=other.ident),
                                   session=other)
        kept = record_row(project, seen, f"session {work.session} replaced by adopted session "
                                         f"{other.ident}", why, "revive --adopt", "adopted")
        common.say(ROLE, f"{work.name} session {work.session} replaced by adopted session "
                         f"{other.ident}, which STATUS now names ({why}){kept}")
        state = "STATUS names it"
    resume_by_condition(project, seen, "--adopt", why, state)


def stop(project, seen):
    work, why = seen.work, "stop on request"
    stopping(project, seen, "--stop")
    kept = record_row(project, seen, f"stopped session {work.session}", why, "revive --stop",
                      "stopped", STOP)
    common.say(ROLE, f"{work.name} session {work.session} stopped ({why}); its STATUS line and "
                     f"tree stay{kept}")


def chrome(project, name, value):
    on = value == common.CHROME_ON
    with common.landing_lock(project, ROLE, f"revive {name} chrome"):
        work = lifecycle.live(project, name)
        if work.chrome != on:
            lifecycle.put(project, [lifecycle.move(work, "options", chrome=on)],
                          f"memory: {name} chrome {value}")
    key = common.build_key(project, work.id)
    with common.build_lock(ROLE, f"{ROLE} {name}"):
        queue = common.read_queue()
        if any(entry.key == key for entry in queue):
            common.write_queue([dataclasses.replace(entry, chrome=common.CHROME_ON if on else None)
                                if entry.key == key else entry for entry in queue])
    common.say(ROLE, f"{name} chrome {value}: it takes effect at the work's next new session "
                     f"(fresh, clean or the tick's replacement); its running session is left as "
                     f"it is")


def dropped_text(name, said):
    return (f"# Dropped - {name}\n\nDropped on the human's word, quoted in the main session: "
            f"\"{said}\".\n\nNothing of it lands.\n")


def unmerged(project, seen):
    line = report.parse(report.decision_line(seen.report), project) if seen.report else None
    if seen.landed or line is None or line.rule != "forge":
        return False
    url = line.fields["url"]
    state = (report.pull_request(url, "state") or {}).get("state")
    if state != "CLOSED":
        raise Refusal(f"--drop: {seen.work.name}'s pull request {url} is "
                      f"{state or 'unread by the forge CLI'}; only one closed unmerged is dropped")
    return True


def drop(project, seen, said):
    work = seen.work
    note = f"{PurePosixPath(work.trail).parent}/dropped.md"
    line = f"FINISHED - {work.name}; dropped; note {note}"
    written = seen.report is not None and seen.last is seen.report \
        and report.decision_line(seen.report) == line
    again = work.state == "dropped" or written
    kind = None if again or unmerged(project, seen) else seen.ended
    if kind is not None:
        raise Refusal(f"--drop: {work.name} is {kind}, so its own close ends it")
    stopping(project, seen, "--drop")
    if not written:
        common.write_text(seen.place / note, dropped_text(work.name, said))
        common.append_row(seen.place / work.trail, "report", line, said, "revive --drop",
                          "dropped")
        if project.vc:
            project.vc.commit(project, seen.place, f"{work.name}: dropped on the human's word",
                              [note, work.trail])
    close.close(project, close.drop(project, work, said), ROLE)
    state.start_queued(project)
    return 0


def leave(project, seen):
    return None


def transcript_size(session):
    path = sessions.transcript_of(session)
    if path is None:
        return 0
    paths = [path, *path.with_suffix("").joinpath("subagents").glob("*.jsonl")]
    total = 0
    for each in paths:
        try:
            total += each.stat().st_size
        except OSError:
            continue
    return total


def waiting_notice(work):
    # A session blocked on one prompt writes nothing; one that answered a prompt and met the
    # next has grown its transcripts, its subagents' among them, so the size tells a new prompt
    # from the one already named.
    return (f"waiting {work.session} {transcript_size(work.session)}",
            f"{work.name} waits on a prompt in session {work.session}")


def idle_notice(seen):
    work = seen.work
    return (f"idle {work.session}", f"{work.name} idle, nothing new for {state.age(seen.quiet)} "
                                    f"in session {work.session}, which is live, so it is not "
                                    f"resumed: message it to carry on")


def lock_notice(seen):
    work, wait = seen.work, seen.wait
    return (f"lock {work.session} {wait.label} {wait.state}",
            f"{work.name} waits on {wait.label}, {wait.state}")


def held(seen):
    # Blocked, or the trail ends at the human's word on its BLOCKED: the build waits on the human.
    return "blocked" in seen.conditions or seen.report is not None \
        and seen.last.phase == "ruling" and report.decision_line(seen.report).startswith("BLOCKED - ")


def working_notice(seen):
    work = seen.work
    return (f"working {work.session}", f"{work.name} working, nothing new for "
                                       f"{state.age(seen.quiet)} in session {work.session}")


def resume_because(why):
    return lambda project, seen: resume(project, seen, why(seen))


@dataclasses.dataclass(frozen=True)
class Class:
    name: str
    test: object
    act: object
    resumes: bool = False
    notice: object = None


def condition(name):
    return lambda seen: seen.session.condition == name


CLASSES = (Class("ended", lambda seen: seen.ended is not None or unruled_block(seen), leave),
           Class("stopped", lambda seen: "stopped" in seen.conditions, leave),
           Class("waiting", condition("waiting"), leave,
                 notice=lambda seen: waiting_notice(seen.work)),
           Class("gone", condition("gone"), resume_because(lambda seen: "session gone"), True),
           Class("lock-waiting", lambda seen: seen.wait is not None, leave, notice=lock_notice),
           Class("held", lambda seen: condition("idle")(seen) and held(seen), leave),
           Class("idle-quiet", lambda seen: condition("idle")(seen) and seen.quiet >= IDLE_QUIET,
                 leave, notice=idle_notice),
           Class("working-quiet", lambda seen: seen.quiet >= WORKING_QUIET, leave,
                 notice=working_notice),
           Class("healthy", lambda seen: True, leave))


def classify(seen):
    return next(kind for kind in CLASSES if kind.test(seen))


def parked(rows):
    conditions = lifecycle.conditions_of(rows)
    return "stopped" in conditions or "blocked" in conditions


def queued(project):
    return any(entry.hash == project.root_hash for entry in common.read_queue())


def watch_needed(project):
    for work in lifecycle.records(project):
        if work.state in lifecycle.TERMINAL:
            return True
        if work.state == "queued":
            continue
        place = lifecycle.place_of(project, work)
        if place is None or not work.trail or not (place / work.trail).is_file():
            continue
        try:
            rows = lifecycle.rows(place / work.trail, work.id)
        except Refusal:
            return True
        if close.waits_on_tick(project, work, rows) or is_build(work) and not parked(rows):
            return True
    return queued(project)


def nothing(project, seen, entries, args):
    return None


def resume_guard(project, seen, entries, args):
    return closing(seen) or stays(seen, seen.ended)


def renewable(act):
    def guard(project, seen, entries, args):
        work, session = seen.work, seen.session
        blocked = "blocked" if is_build(work) and unruled_block(seen) else None
        refusal = closing(seen) or stays(seen, seen.ended or blocked)
        if refusal is None and session.live:
            refusal = (f"{work.name} session {work.session} is {session.condition}, so it is not "
                       f"replaced unasked: --stop stops it, then --{act} starts a new one")
        return refusal
    return guard


def adopt_guard(project, seen, entries, args):
    refusal = resume_guard(project, seen, entries, args)
    if refusal is not None:
        return refusal
    other = sessions.of(entries, args.adopt)
    if not other.listed:
        return f"claude agents lists no session {args.adopt}"
    if not other.is_in(seen.place):
        return (f"session {args.adopt} is in {Path(str(other.cwd)).as_posix()}, not in "
                f"{seen.work.name}'s folder {seen.place.as_posix()}")
    return None


def chrome_guard(project, seen, entries, args):
    if lifecycle.live(project, args.name) is not None:
        return None
    waiting = next(work for work in lifecycle.named(project, args.name)
                   if work.state in lifecycle.TERMINAL)
    return f"{args.name} is {waiting.state}, so its close ends it"


@dataclasses.dataclass(frozen=True)
class Act:
    guard: object
    run: object
    observes: bool = True


ACTS = {"resume": Act(resume_guard, lambda project, seen, entries, args: resume_by_condition(
            project, seen, "--resume", "resume on request")),
        "fresh": Act(renewable("fresh"), lambda project, seen, entries, args: renew(
            project, seen, "fresh", start.FRESH)),
        "clean": Act(renewable("clean"), lambda project, seen, entries, args: renew(
            project, seen, "clean", start.CLEAN)),
        "adopt": Act(adopt_guard, lambda project, seen, entries, args: adopt_back(
            project, seen, entries, args.adopt)),
        "stop": Act(nothing, lambda project, seen, entries, args: stop(project, seen)),
        "chrome": Act(chrome_guard, lambda project, seen, entries, args: chrome(
            project, args.name, args.chrome), observes=False),
        "drop": Act(nothing, lambda project, seen, entries, args: drop(
            project, seen, args.said.strip()))}
ONE_OF = f"{', '.join(f'--{act}' for act in list(ACTS)[:-1])} and --{list(ACTS)[-1]}"


def asked(project, flag, seen, entries, args):
    act = ACTS[flag]
    refusal = act.guard(project, seen, entries, args)
    if refusal is not None:
        raise Refusal(f"--{flag}: {refusal}")
    return act.run(project, seen, entries, args) or 0


def main():
    arguments = argparse.ArgumentParser(prog="revive.py", description="The tick: close each "
                                        "work whose record is landed or dropped, marking first "
                                        "a forge's merge, a done-in-place row or a dropped row; "
                                        "resume or replace each stalled build from what is on "
                                        "disk; name each work session waiting on a prompt and "
                                        "each BLOCKED row once; print only "
                                        "what it did, and, once nothing needs the watch, the "
                                        f"line '{ROLE}: {UNNEEDED}'. With --name and one of "
                                        "--resume, --fresh, --clean, --adopt, --stop, --chrome or "
                                        "--drop, act on that work's session at any stage, on the "
                                        "human's word, by the session's condition (working, "
                                        "idle, waiting or gone) read from claude agents by the id "
                                        "on the work's record; each act's guard refuses before "
                                        "anything changes.")
    arguments.add_argument("--name", help="one work (default: every started work on STATUS)")
    arguments.add_argument("--project", default=".", help="a folder of the project (default: here)")
    arguments.add_argument("--resume", action="store_true", help="with --name: the human's "
                           "resume, by the condition of the session the work's record names: a "
                           "working one is left as it is; an idle one is not resumed, and the "
                           "line gives the words the main session sends it by cross-session "
                           "messaging; one waiting on a permission prompt is the human's to "
                           "answer; a gone or stopped one is resumed under its own id by a bare "
                           "claude --bg --resume from the work's place, a build's told to carry "
                           "on, any other's to wait for the human; a failed resume changes "
                           "nothing")
    arguments.add_argument("--fresh", action="store_true", help="with --name: a new "
                           "conversation under a new session id in the work's place, at any "
                           "stage, with Remote Control and the record's model and chrome: a "
                           "build's picked up from its contract, any other's told to read its "
                           "trail and wait for the human; refused while the session is live, so "
                           "--stop comes first")
    arguments.add_argument("--clean", action="store_true", help="with --name: as --fresh, the "
                           "new session told the human asked for a clean new session")
    arguments.add_argument("--chrome", choices=(common.CHROME_ON, "off"), help="with --name: "
                           "turn the work's Claude in Chrome option (claude --chrome) on or off "
                           "on its record, and on its queue entry while it is queued; it takes "
                           "effect at the work's next new session, the running session left as "
                           "it is")
    arguments.add_argument("--adopt", metavar="SESSION", help="with --name: after a mistaken "
                           "replace, put back SESSION, full or short id, one claude agents lists "
                           "in the work's place: stop the session the record names, point the "
                           "record at SESSION, then act on it as --resume does")
    arguments.add_argument("--stop", action="store_true", help="with --name: stop that work's "
                           "session by the one stop, which waits until it is no longer listed "
                           "with a process; its record and tree stay, and the tick resumes it no "
                           "more until --resume, --fresh, --clean or --adopt brings it back")
    arguments.add_argument("--drop", action="store_true", help="with --name and --said: drop "
                           "that work, which has not landed: stop its session, write its "
                           "dropped note and report row, and close it as report does a dropped "
                           "line, its items open again and its branch kept")
    arguments.add_argument("--said", help="with --drop: the human's words, verbatim")
    arguments.add_argument("--needed", action="store_true", help="act on nothing; print "
                           f"'{ROLE}: {NEEDED}' or '{ROLE}: {UNNEEDED}' by the rule the tick "
                           "ends on")
    args = arguments.parse_args()
    acts = [act for act in ACTS if getattr(args, act) not in (None, False)]
    if len(acts) > 1:
        raise Refusal(f"--{acts[0]} and --{acts[1]}: give one of {ONE_OF}")
    if acts and args.name is None:
        raise Refusal(f"--{acts[0]} needs --name: it acts on one work's session")
    if args.needed and (args.name is not None or acts):
        raise Refusal(f"--needed takes no --name or --{acts[0] if acts else 'fresh'}: it answers "
                      f"for the whole project")
    if args.drop != (args.said is not None) or args.said is not None and not args.said.strip():
        raise Refusal("--drop needs --said with the human's words, and --said goes only with "
                      "--drop")
    project = common.open_project(args.project, SLOTS, GIT_SLOTS)
    if args.needed:
        common.say(ROLE, NEEDED if watch_needed(project) else UNNEEDED)
        return 0
    start.session_options(project)
    start.first_turn_wait()
    source = str(project.root / project.status_rel)
    works = lifecycle.records(project)
    if args.name is not None:
        works = [work for work in works if work.name == args.name]
        works.sort(key=lambda work: not work.live)
        if not works:
            raise Refusal(f"no work record in {source} for {args.name}; going on means a new "
                          f"work")
    if acts == ["drop"] and works[0].state == "queued":
        # A queued work has no session or place yet: the drop goes straight to its close.
        common.dequeue(project, works[0], ROLE)
        close.close(project, close.drop(project, works[0], args.said.strip()), ROLE)
        if project.vc:
            with common.landing_lock(project, ROLE, f"drop {works[0].name}"):
                project.vc.clear_copy(project, PurePosixPath(works[0].trail))
        return 0
    if acts and not ACTS[acts[0]].observes:
        return asked(project, acts[0], None, None, args)
    entries = sessions.listing()
    if entries is None:
        raise Refusal("the session list is unavailable")
    now = time.time()
    if acts:
        seen = seen_for(f"--{acts[0]}", project, works[0], entries, heads(project, works[:1]),
                        now)
        return asked(project, acts[0], seen, entries, args)
    _, skipped = close.close_all(project, ROLE, None if args.name is None else {args.name})
    refused = len(skipped)
    live = [work for work in lifecycle.records(project) if work.live and work.state != "queued"
            and (args.name is None or work.name == args.name) and work.id not in skipped]
    told = report.Told(project, None if args.name is None else {work.id for work in works})
    for work in live:
        try:
            own = lifecycle.own_rows(project, work)
            block = lifecycle.blocked_row(own)
            if block is not None:
                told.tell(ROLE, work, report.blocked_notice(work, block), "blocked")
            if not is_build(work):
                if work.session and sessions.of(entries, work.session).condition == "waiting":
                    told.tell(ROLE, work, waiting_notice(work))
                continue
            seen = observe(project, work, entries, heads(project, [work]), now)
            kind = classify(seen)
            if kind.notice is not None:
                told.tell(ROLE, work, kind.notice(seen))
            kind.act(project, seen)
        except Refusal as refusal:
            common.say(ROLE, f"{work.name} refused: {refusal}")
            refused += 1
    told.keep()
    if args.name is None:
        state.start_queued(project)
        if not watch_needed(project):
            common.say(ROLE, UNNEEDED)
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(common.guarded(ROLE, main))
