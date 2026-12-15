from __future__ import annotations

import argparse
import dataclasses
import datetime
import os
import re
import sys
import time
from pathlib import Path, PurePosixPath

import common
import land
import launch
import report
import start
import state
import sweep
import write
from common import Refusal

ROLE = "revive"
SLOTS = report.SLOTS + (common.BUILD_SESSION,)
GIT_SLOTS = report.GIT_SLOTS
IDLE_QUIET = 60 * 60
WORKING_QUIET = 4 * 60 * 60
SAID = "revive-said"
NEEDED = "the watch is needed"
UNNEEDED = "nothing needs the watch"
COPY = re.compile(r"(?:started a copy as|claude logs) ([0-9a-f]{8})")
TS = re.compile(r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?(?:Z|\+00:00)")


@dataclasses.dataclass(frozen=True)
class Seen:
    work: common.Work
    place: Path
    rule: str
    landed: bool
    report: common.TrailRow | None
    ruled: bool
    last: common.TrailRow | None
    entry: dict | None
    quiet: float
    wait: common.Wait | None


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
    place = launch.place_of(project, work)
    trail = place / work.trail
    rows = common.trail_rows(trail)
    reports = [index for index, row in enumerate(rows) if row.phase == "report"]
    after = rows[reports[-1] + 1:] if reports else []
    times = [row_time(trail, rows[-1])] if rows else []
    times += [branches.times[work.branch]] if work.branch in branches.times else []
    entry = next((entry for entry in entries if entry.get("sessionId") == work.session), None)
    return Seen(work, place, project.facts.need(common.LANDING_RULE),
                work.branch in branches.landed, rows[reports[-1]] if reports else None,
                answered(after), rows[-1] if rows else None, entry,
                now - max(times, default=0), wait_in(place))


def wait_in(place):
    root = os.path.normcase(os.path.realpath(place))
    for wait in common.live_waits():
        folder = os.path.normcase(os.path.realpath(wait.cwd))
        if folder == root or folder.startswith(root.rstrip(os.sep) + os.sep):
            return wait
    return None


def has_pid(entry):
    return entry.get("pid") is not None


def idle(entry):
    return has_pid(entry) and (entry.get("status") == "idle"
                               or entry.get("state") in common.FINISHED_STATES)


def reported(seen):
    if seen.report is None:
        return False
    line = report.decision_line(seen.report)
    if line.startswith("FINISHED - "):
        return seen.rule != "local" or seen.landed
    return line.startswith("BLOCKED - ") and not seen.ruled


def forge_reported(project, work):
    place = launch.place_of(project, work)
    if project.facts.need(common.LANDING_RULE) != "forge" or place is None or not work.trail \
            or not (place / work.trail).is_file():
        return False
    try:
        rows = common.trail_rows(place / work.trail)
    except Refusal:
        return False
    reports = [row for row in rows if row.phase == "report"]
    line = report.parse(report.decision_line(reports[-1]), project) if reports else None
    return line is not None and line.rule == "forge"


def record_row(project, seen, decision, why, evidence, result):
    work = seen.work
    common.append_row(seen.place / work.trail, "revive", decision, why, evidence, result,
                      before="report")
    if not project.vc:
        return ""
    try:
        project.vc.commit(project, seen.place, f"{work.name}: revive ({why})", [work.trail])
    except Refusal as refusal:
        return f"; the trail row is left uncommitted: {refusal}"
    return ""


def resume_failure(work, place):
    try:
        result = common.run_claude(["--bg", "--resume", work.session, launch.resume_prompt(work)],
                                   cwd=place)
    except Refusal as refusal:
        return str(refusal), None
    if result is None:
        return "claude not found", None
    if result.returncode:
        return f"exit {result.returncode}: {common.last_line(result.stderr, result.stdout)}", None
    # claude --bg --resume of a session still live starts a copy under an id of its own.
    started = COPY.search(f"{result.stdout or ''}\n{result.stderr or ''}")
    copy = started[1] if started and not work.session.startswith(started[1]) else None
    return None, copy


def adopt(project, work, session):
    common.note_session(project, work.name, session, ROLE)
    start.record(project, dataclasses.replace(work, session=session), session, ROLE)


def replace_session(project, seen, cause):
    work = seen.work
    try:
        prompt = launch.pickup_prompt(project, work)
    except Refusal as refusal:
        raise Refusal(f"{cause}; no fresh session: {refusal}") from None
    if seen.entry is not None and has_pid(seen.entry) \
            and not common.stop_session(work.session, project.root):
        raise Refusal(f"{cause}; the session {work.session} could not be stopped, so no fresh "
                      f"session")
    try:
        session = start.launch(project, work.name, prompt, seen.place if project.vc else None,
                               start.session_options(project, work.model))
        adopt(project, work, session)
    except Refusal as refusal:
        raise Refusal(f"{cause}; a fresh session failed: {refusal}") from None
    return session


def first_turn_note(project, seen, session):
    verdict = start.watch(project, session, seen.place, seen.place if project.vc else None,
                          start.first_turn_wait())
    return start.turn_note(session, verdict)


def adopt_copy(project, seen, why, copy):
    work = seen.work
    session = start.full_id(copy)
    if session is None:
        stopped = common.stop_session(copy, project.root)
        raise Refusal(f"resume of {work.session} started session {copy}, which claude agents "
                      f"does not list; it {'is stopped' if stopped else 'could not be stopped'}")
    adopt(project, work, session)
    kept = record_row(project, seen, f"resume of {work.session} started session {session}", why,
                      "claude --bg --resume", "resumed")
    common.say(ROLE, f"{work.name} resume of {work.session} started session {session}, which "
                     f"STATUS now names ({why}){kept}")


def resume(project, seen, why):
    work = seen.work
    reason, copy = resume_failure(work, seen.place)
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


def fresh(project, work, entries, branches, now):
    if not work.started or not launch.is_build(project, work):
        raise Refusal(f"--fresh: {work.name} is not a started build")
    seen = observe(project, work, entries, branches, now)
    kind = classify(seen).name
    if kind in ("landed", "reported"):
        raise Refusal(f"--fresh: {work.name} is {kind}, so its session stays")
    why = "fresh on request"
    session = replace_session(project, seen, f"--fresh for session {work.session}")
    kept = record_row(project, seen, f"session {work.session} replaced by fresh session {session}",
                      why, "revive --fresh", "fresh")
    turn = first_turn_note(project, seen, session)
    common.say(ROLE, f"{work.name} session {work.session} replaced by fresh session {session} "
                     f"({why}){kept}{turn}")


def merged_note(work, line, today):
    summary = [f"- Pull request {line.fields['url']} merged.",
               f"- Note: `{line.fields['note']}`.", f"- Trail: `{work.trail}`."]
    sections = [f"# {today.isoformat()} - revive - {work.name} merged", "## Summary",
                "\n".join(summary), "## Changes", "None.", "## Decisions", "None.",
                "## Open issues", "None."]
    return "\n\n".join(sections) + "\n"


def settle(project, seen):
    line = report.parse(report.decision_line(seen.report), project) if seen.report else None
    if line is None or line.rule != "forge":
        return
    fields = report.pull_request(line.fields["url"], "state")
    if fields is None or fields.get("state") != "MERGED":
        return
    if report.handle_once(project, line):
        return True
    work = seen.work
    today = datetime.date.today()
    with common.landing_lock(project, ROLE, f"revive {work.name} merged"):
        if not callable(getattr(project.vc, "take_forge_main", None)):
            raise Refusal(f"Landing rule forge with System {project.system}: only git takes a "
                          f"forge's main in")
        project.vc.gate(project, [])
        taken, how = project.vc.take_forge_main(project)
        head = common.git(project.root, "rev-parse", f"refs/heads/{project.main}")
        edits = [write.Edit("remove-entry", (work.name,)),
                 write.Edit("landed", (project.vc.short(head), work.name, line.fields["url"])),
                 write.Edit("note", (), merged_note(work, line, today), "the merge's note entry")]
        write.apply(project, edits, f"memory: {work.name} merged", today)
    report.mark(project, line)
    common.say(ROLE, f"{work.name} pull request {line.fields['url']} merged; {taken} taken into "
                     f"{project.main} ({how}); STATUS line removed; push it: "
                     f"{project.vc.push_command(project)}")
    still = report.named_line(project, work.name)
    if still is not None:
        common.say(ROLE, still)
    rows = report.freed(project, work.name)
    names = {row.name for row, _ in rows}
    rows += [(row, rel) for row, rel in report.design_rows(project, work) if row.name not in names]
    for row, rel in rows:
        common.say(ROLE, report.open_line(row, rel))


def leave(project, seen):
    return None


def waiting(entry):
    return entry is not None and entry.get("state") == "blocked"


def transcript_size(session):
    path = start.transcript_of(session)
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
    # The trail ends at the BLOCKED or at the human's word on it, so the build waits on the human.
    return seen.report is not None and seen.last.phase in ("report", "ruling") \
        and report.decision_line(seen.report).startswith("BLOCKED - ")


def working_notice(seen):
    work = seen.work
    return (f"working {work.session}", f"{work.name} working, nothing new for "
                                       f"{state.age(seen.quiet)} in session {work.session}")


class Said:
    def __init__(self, project, names):
        self.path = project.state_store(SAID)
        self.last = common.read_json(self.path, {})
        self.now = {}
        self.only = names

    def tell(self, work, notice):
        key, text = notice
        self.now[work.name] = key
        if self.last.get(work.name) != key:
            common.say(ROLE, text)

    def keep(self):
        kept = {name: key for name, key in self.last.items()
                if self.only is not None and name not in self.only}
        common.write_json(self.path, {**kept, **self.now})


def resume_because(why):
    return lambda project, seen: resume(project, seen, why(seen))


@dataclasses.dataclass(frozen=True)
class Class:
    name: str
    test: object
    act: object
    resumes: bool = False
    notice: object = None


CLASSES = (Class("landed", lambda seen: seen.landed, settle),
           Class("reported", reported, settle),
           Class("waiting", lambda seen: waiting(seen.entry), leave,
                 notice=lambda seen: waiting_notice(seen.work)),
           Class("gone", lambda seen: seen.entry is None,
                 resume_because(lambda seen: "session gone"), True),
           Class("finished", lambda seen: not has_pid(seen.entry),
                 resume_because(lambda seen: "session finished"), True),
           Class("lock-waiting", lambda seen: seen.wait is not None, leave, notice=lock_notice),
           Class("held", lambda seen: idle(seen.entry) and held(seen), leave),
           Class("idle-quiet", lambda seen: idle(seen.entry) and seen.quiet >= IDLE_QUIET, leave,
                 notice=idle_notice),
           Class("working-quiet", lambda seen: seen.quiet >= WORKING_QUIET, leave,
                 notice=working_notice),
           Class("healthy", lambda seen: True, leave))


def classify(seen):
    return next(kind for kind in CLASSES if kind.test(seen))


@dataclasses.dataclass(frozen=True)
class Ended:
    name: str
    where: str
    rel: str
    row: common.TrailRow
    on_main: bool


def tree_end(work, place, row):
    return Ended(work.name, (place / work.trail).as_posix(), work.trail, row, False)


def explore_end(project, work):
    place = launch.place_of(project, work)
    if work.entry != "explore" or place is None or not work.trail \
            or not (place / work.trail).is_file():
        return None
    rows = common.trail_rows(place / work.trail)
    return tree_end(work, place, rows[-1]) if rows and rows[-1].phase == "report" else None


def landed_trails(project, name):
    before, after = land.NOTE_TRAIL.split("{trail}")
    trail = re.compile(f"{re.escape(before)}(.+){re.escape(after)}")
    for path in sorted(project.memory.glob("*.md")):
        if not common.DATE.fullmatch(path.stem):
            continue
        lines = common.read_text(path).split("\n")
        heading = land.NOTE_HEADING.format(day=path.stem, name=name)
        for start in (index for index, line in enumerate(lines) if line == heading):
            end = next((index for index in range(start + 1, len(lines))
                        if lines[index].startswith("# ")), len(lines))
            yield from (match[1] for match in map(trail.fullmatch, lines[start + 1:end]) if match)


def finished(row):
    return row.phase == "report" and report.decision_line(row).startswith("FINISHED - ")


def unreported_explore(path):
    try:
        rows = common.trail_rows(path) if path.is_file() else []
    except Refusal:
        return False
    # A FINISHED row ends a work; the rows after it are a later work reusing the trail.
    last = max((index for index, row in enumerate(rows) if finished(row)), default=-1)
    return any(row.phase == "G0" and (entry := land.ENTRY_WORD.search(row.decision))
               and entry[1] == "explore" for row in rows[last + 1:])


def landed_unreported(project, tree, name):
    # The tree is the latest work of its name, so the latest landing entry names its trail.
    rel = next(reversed([*landed_trails(project, name)]), None)
    return rel is not None and unreported_explore(tree.path / rel)


def leftovers(project):
    works = common.current_works(project.status_text(), str(project.root / project.status_rel))
    open_names = {value for work in works for value in (work.name, work.branch) if value}
    for tree in project.vc.trees(project) if project.vc else ():
        name = tree.path.name
        if name in open_names or tree.branch in open_names \
                or not landed_unreported(project, tree, name):
            continue
        try:
            if project.vc.keep_reason(project, tree) is None:
                yield tree, None
        except Refusal as refusal:
            yield tree, refusal


def close_leftovers(project, entries, said):
    refused = 0
    for tree, refusal in leftovers(project):
        name, where = tree.path.name, tree.path.as_posix()
        if refusal is not None:
            common.say(ROLE, f"{name} refused: {refusal}")
            refused += 1
            continue
        how = "landed with no report"
        with common.landing_lock(project, ROLE, f"revive {name} {how}"):
            close, _, left = report.sorted_items(project, name, [])
            edits = [write.Edit("close-item", (slug, "done")) for slug in close]
            if edits:
                note = write.Edit("note", (), report.items_note(name, how, close, []),
                                  f"the tick's note entry for {name}")
                write.apply(project, [note, *edits], f"memory: {name} items")
        reason, = sweep.removals(project, [tree], entries, quiet=True)
        items = report.items_said(close, [], left)
        told = f"{name} {how}; " + (f"items {items}; " if items else "") + f"tree {where}"
        if reason is None:
            common.say(ROLE, f"{told} removed")
        else:
            said.tell(common.Work(name), (f"leftover {where} {reason}", f"{told} kept: {reason}"))
    return refused


def ended(project, trees, whole, tell=True):
    found, refused = [], 0
    if whole:
        view = report.main_view(project)
        base = project.facts.need(common.REQUIREMENTS).split("<", 1)[0].strip("/")
        for rel, text in view.trails(base):
            name = PurePosixPath(rel).parent.name
            try:
                rows = common.trail_rows(view.where(rel), text)
            except Refusal as refusal:
                if tell:
                    common.say(ROLE, f"{name} refused: {refusal}")
                refused += 1
                continue
            if rows:
                found.append(Ended(name, view.where(rel), rel, rows[-1], True))
    found += trees
    return [end for end in found if end.row.phase == "report"], refused


def row_line(project, end, decision):
    local = report.LOCAL_ROW.fullmatch(decision)
    if local is None or not project.vc:
        line = report.parse(decision, project)
        if line is None:
            raise Refusal(f"{end.where}:{end.row.line}: not a FINISHED or BLOCKED line: "
                          f"{decision}")
        return line
    if not end.on_main:
        return None
    commit = project.vc.landing(project, local["name"], end.rel)
    return report.parse(f"FINISHED - {local['name']}; landed {commit}; note {local['note']}",
                        project) if commit else None


def unhandled(project, found):
    done = set(report.handled(project))
    for end in found:
        decision = report.decision_line(end.row)
        if decision in done:
            continue
        done.add(decision)
        try:
            yield end, row_line(project, end, decision), None
        except Refusal as refusal:
            yield end, None, refusal


def scan(project, trees, skip, whole):
    found, refused = ended(project, trees, whole)
    for end, line, refusal in unhandled(project, found):
        if refusal is None and line is not None and line.fields["name"] not in skip:
            try:
                report.handle_once(project, line)
            except Refusal as error:
                refusal = error
        if refusal is not None:
            common.say(ROLE, f"{end.name} refused: {refusal}")
            refused += 1
    return refused


def answered(rows):
    return any(row.phase == "ruling" or launch.launch_row(row) for row in rows)


def parked(rows):
    reports = [index for index, row in enumerate(rows) if row.phase == "report"]
    return bool(reports) and report.decision_line(rows[reports[-1]]).startswith("BLOCKED - ") \
        and not answered(rows[reports[-1] + 1:])


def queued(project):
    return any(entry.hash == project.root_hash for entry in common.read_queue()) \
        or bool(common.read_json(project.old_queue_store, []))


def watch_needed(project):
    trees = []
    for work in common.current_works(project.status_text(),
                                     str(project.root / project.status_rel)):
        if not work.started:
            continue
        if not (launch.is_build(project, work) or forge_reported(project, work)):
            try:
                end = explore_end(project, work)
            except Refusal:
                return True
            trees += [end] if end else []
            continue
        place = launch.place_of(project, work)
        try:
            rows = common.trail_rows(place / work.trail)
        except Refusal:
            return True
        if not parked(rows):
            return True
        trees.append(tree_end(work, place, rows[-1]))
    if queued(project) or any(True for _ in leftovers(project)):
        return True
    found, refused = ended(project, trees, True, tell=False)
    return bool(refused) or any(line is not None or refusal is not None
                                for _, line, refusal in unhandled(project, found))


def main():
    arguments = argparse.ArgumentParser(prog="revive.py", description="The tick: resume or "
                                        "replace each stalled build from what is on disk, name "
                                        "each work session waiting on a prompt, handle each "
                                        "report row no message handled, a build's or an "
                                        "explore's, and close a landed explore whose line never "
                                        "came; print only "
                                        "what it did, and, once nothing needs the watch, the "
                                        f"line '{ROLE}: {UNNEEDED}'.")
    arguments.add_argument("--name", help="one work (default: every started work on STATUS)")
    arguments.add_argument("--project", default=".", help="a folder of the project (default: here)")
    arguments.add_argument("--fresh", action="store_true", help="with --name: replace that "
                           "build's session with a fresh launch, which gains Remote Control")
    arguments.add_argument("--needed", action="store_true", help="act on nothing; print "
                           f"'{ROLE}: {NEEDED}' or '{ROLE}: {UNNEEDED}' by the rule the tick "
                           "ends on")
    args = arguments.parse_args()
    if args.fresh and args.name is None:
        raise Refusal("--fresh needs --name: it replaces one build's session")
    if args.needed and (args.name is not None or args.fresh):
        raise Refusal("--needed takes no --name or --fresh: it answers for the whole project")
    project = common.open_project(args.project, SLOTS, GIT_SLOTS)
    if args.needed:
        common.say(ROLE, NEEDED if watch_needed(project) else UNNEEDED)
        return 0
    start.session_options(project)
    start.first_turn_wait()
    source = str(project.root / project.status_rel)
    works = common.current_works(project.status_text(), source)
    if args.name is not None:
        works = [work for work in works if work.name == args.name]
        if not works:
            raise Refusal(f"no ## Current line in {source} for {args.name}")
    entries = common.agents()
    if entries is None:
        raise Refusal("the session list is unavailable")
    branches = heads(project, works)
    now = time.time()
    if args.fresh:
        fresh(project, works[0], entries, branches, now)
        return 0
    refused, observed, explored, skip = 0, [], [], set()
    said = Said(project, None if args.name is None else {args.name})
    handled = report.handled(project)
    for work in works:
        if not work.started:
            continue
        if not (launch.is_build(project, work) or forge_reported(project, work)):
            try:
                end = explore_end(project, work)
            except Refusal as refusal:
                common.say(ROLE, f"{work.name} refused: {refusal}")
                refused += 1
                continue
            explored += [end] if end else []
            if work.session and waiting(next((entry for entry in entries
                                              if entry.get("sessionId") == work.session), None)):
                said.tell(work, waiting_notice(work))
            continue
        try:
            seen = observe(project, work, entries, branches, now)
            kind = classify(seen)
            if kind.resumes:
                skip.add(work.name)
            else:
                observed.append(seen)
            if kind.notice is not None:
                said.tell(work, kind.notice(seen))
            if kind.act(project, seen):
                skip.add(work.name)
        except Refusal as refusal:
            common.say(ROLE, f"{work.name} refused: {refusal}")
            skip.add(work.name)
            refused += 1
    trees = [tree_end(seen.work, seen.place, seen.last) for seen in observed
             if seen.last is not None]
    refused += scan(project, trees + explored, skip, args.name is None)
    marked = report.handled(project)
    if any(not line.startswith("BLOCKED - ") and handled.get(line) != stamp
           for line, stamp in marked.items()):
        sweep.quietly(project)
    if args.name is None:
        refused += close_leftovers(project, entries, said)
    said.keep()
    if args.name is None:
        state.start_queued(project)
        if not watch_needed(project):
            common.say(ROLE, UNNEEDED)
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(common.guarded(ROLE, main))
