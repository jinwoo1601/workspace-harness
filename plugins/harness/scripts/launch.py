from __future__ import annotations

import argparse
import dataclasses
import json
import os
import re
import sys
from pathlib import Path, PurePosixPath

import common
import land
import lifecycle
import machine
import sessions
import start
from common import Refusal

ROLE = "launch"
SLOTS = (common.SYSTEM, common.MEMORY, common.FULL_CHECK, common.HOLD_LIST, common.LANDING_RULE,
         common.BUILD_SESSION, common.REQUIREMENTS)
GIT_SLOTS = (common.MAIN, common.TREES)
ENTRIES = ("requirements", "build")
PLUGIN = Path(__file__).resolve().parents[1]
TEMPLATE = PLUGIN / "templates" / "contract.md"
CONTRACT = "contract.md"
TRAIL = common.TRAIL
FRAGMENT = re.compile(r"<!-- fragment (\S+) (\S+) -->")
KEY = re.compile(r"\{\{(\w+)\}\}")
PSTACK = "pstack@"
POTETO = PurePosixPath("skills/poteto-mode/SKILL.md")
LANDING_CALL = "the landing call"
LAUNCHED = "launched the build session "

BUILDERS = {"development": "pstack", "not": "bare Claude Code"}

PICKUPS = {("development", True): "Session pickup: pick up this build from disk under the build "
                                  "contract at {contract}, from the trail {trail} and the branch "
                                  "{branch}",
           ("development", False): "Session pickup: pick up this build from disk under the build "
                                   "contract at {contract}, from the trail {trail}",
           ("not", True): "Pick up this build from disk under the build contract at {contract}: "
                          "read it, the trail {trail} and the branch's log",
           ("not", False): "Pick up this build from disk under the build contract at {contract}: "
                           "read it and the trail {trail}"}


def folder_of(trail):
    return PurePosixPath(trail).parent


def contract_rel(trail):
    return folder_of(trail) / CONTRACT


def install_rank(project, entry):
    where = entry.get("projectPath")
    if not isinstance(where, str):
        return 1, 0
    try:
        return 0, len(project.root.resolve().relative_to(Path(where).resolve()).parts)
    except ValueError:
        return 2, 0


def poteto_mode(project):
    found = [entry for entry in machine.listing(machine.PLUGINS, project.root)
             if str(entry.get("id")).startswith(PSTACK) and entry.get("enabled") is True
             and isinstance(entry.get("installPath"), str)
             and (Path(entry["installPath"]) / POTETO).is_file()]
    if found:
        best = min(found, key=lambda entry: install_rank(project, entry))
        return (Path(best["installPath"]) / POTETO).as_posix()
    raise Refusal(f"pstack's poteto-mode skill is not found: claude plugin list --json lists no "
                  f"enabled {PSTACK}<marketplace> whose installPath holds {POTETO}")


def builder_prompt(project, kind, task):
    if kind == "not":
        return task
    return f"Read {poteto_mode(project)} in full and follow it, with this task: {task}"


def in_tree(project, task):
    return f"{task}; {start.TREE_RULE}." if project.vc else f"{task}."


def first_prompt(project, kind, trail):
    return builder_prompt(project, kind, in_tree(project, f"Read the build contract at "
                                                          f"{contract_rel(trail)} and do it"))


def pickup_prompt(project, work):
    pickup = PICKUPS[work.kind, project.vc is not None].format(contract=contract_rel(work.trail),
                                                     trail=work.trail, branch=work.branch)
    return builder_prompt(project, work.kind, in_tree(project, pickup + ", then carry on to its "
                                                                        "landing"))


def resume_prompt(work):
    return f"Carry on under the build contract at {contract_rel(work.trail)}; the trail is {work.trail}."


def landing_rule(project):
    rule = project.facts.need(common.LANDING_RULE)
    if rule not in land.RULES:
        raise Refusal(f"Landing rule {rule}: not local, forge or none")
    if (rule == "none") != (project.system == "none"):
        raise Refusal(f"Landing rule {rule} with System {project.system}: the landing rule is none "
                      f"exactly when the System is none")
    if rule == "forge":
        project.facts.need(common.WHO_MERGES)
    return rule


def template_parts(text):
    lines = text.split("\n")
    marks = [(index, match) for index, match in
             ((index, FRAGMENT.fullmatch(line)) for index, line in enumerate(lines)) if match]
    ends = [index for index, _ in marks[1:]] + [len(lines)]
    fragments = {(match[1], match[2]): "\n".join(lines[index + 1:end]).strip("\n")
                 for (index, match), end in zip(marks, ends)}
    return "\n".join(lines[:marks[0][0]] if marks else lines), fragments


def fill(template, choices, values, body=None):
    text, fragments = template_parts(template)
    text = text if body is None else body
    for _ in range(len(fragments) + 1):
        text = KEY.sub(lambda match: fragments[match[1], choices[match[1]]]
                       if match[1] in choices else match[0], text)
    filled = KEY.sub(lambda match: values[match[1]], text)
    if "{{" in KEY.sub("", text) or FRAGMENT.search(filled):
        raise ValueError(f"{TEMPLATE}: the filled contract keeps a placeholder or a marker")
    return filled.rstrip("\n") + "\n"


def plugin_call(role):
    return common.script_call(PLUGIN / "scripts" / f"{role}.py")


def ending_parts(project, name, trail, rule, address, branch):
    folder = folder_of(trail)
    if project.vc:
        side = project.vc.contract(project, branch, rule)
    else:
        side = {"grant": "none", "landing": rule, "branch": f"worktree-{name}",
                "land": plugin_call("land")}
    choices = {"grant": side["grant"], "landing": side["landing"], "finished": "line",
               "blocked": "line", "last_row": "local" if rule == "local" else "line",
               "send": "none" if address is None else "session"}
    values = {"name": name, "trail": str(trail), "note": f"{folder}/landing.md",
              "write_up": f"{folder}/blocked.md", "branch": side["branch"], "land": side["land"],
              "run": plugin_call("run"), "write": plugin_call("write"), "session": address,
              "tree_rule": start.TREE_RULE}
    if project.vc:
        values["main"] = project.main
    if "cm_page" in side:
        values["cm_page"] = side["cm_page"]
    if rule == "forge":
        who = project.facts.need(common.WHO_MERGES)
        choices["merge"] = "call" if who.lower() == LANDING_CALL else "person"
        values["who_merges"] = who
    return choices, values


def contract_text(project, work, entry, trail, rule, address):
    name, kind = work.name, work.kind
    choices, values = ending_parts(project, name, trail, rule, address, work.branch)
    hold = project.facts.need(common.HOLD_LIST)
    choices.update(builder=kind, goal=entry, held="none" if hold.lower() == "none" else "list",
                   ending="build", address="none" if address is None else "session")
    values.update(doc=f"{folder_of(trail)}/requirements.md",
                  items=f"{project.memory_rel.as_posix()}/items/",
                  full_check=project.facts.need(common.FULL_CHECK), hold_list=hold)
    return fill(common.read_text(TEMPLATE), choices, values)


def explore_ending(project, name, trail, address, branch):
    choices, values = ending_parts(project, name, trail, landing_rule(project), address, branch)
    values["carry"] = plugin_call("lifecycle")
    return fill(common.read_text(TEMPLATE), dict(choices, ending="explore"), values,
                "{{ending}}").rstrip("\n")


def settings_files(project):
    return [project.root / ".claude" / "settings.local.json",
            project.root / ".claude" / "settings.json", Path.home() / ".claude" / "settings.json"]


def pstack_enabled(files):
    for path in files:
        if not path.is_file():
            continue
        try:
            settings = json.loads(common.read_text(path))
        except ValueError as error:
            raise Refusal(f"{path.as_posix()}: not JSON: {error}") from None
        plugins = settings.get("enabledPlugins") if isinstance(settings, dict) else None
        keys = [key for key in plugins if key.startswith(PSTACK)] if isinstance(plugins, dict) else []
        if keys:
            return any(plugins[key] is True for key in keys)
    return False


@dataclasses.dataclass(frozen=True)
class Site:
    work: common.Work
    source: Path
    place: Path
    tree: Path | None
    cut: bool
    relock: tuple[common.TrailRow, common.TrailRow] | None = None


def requirements_site(project, args, trail, work):
    source = str(project.root / project.status_rel)
    work = lifecycle.require(project, args.name)
    # A build sent back for requirements relaunches from its building record, once checked_site
    # finds a requirements lock newer than its launch row.
    stage, state = ("build", "building") if (work.stage, work.state) == ("build", "building") \
        else ("requirements", "open")
    for field, value in (("stage", stage), ("state", state), ("kind", args.kind),
                         ("trail", str(trail))):
        if getattr(work, field) != value:
            raise Refusal(f"{source}: the line for {args.name} has {field} "
                          f"{getattr(work, field) or 'none'}, not {value}")
    if not project.vc:
        return Site(work, project.root, project.root, None, False)
    tree = Path(work.tree) if work.tree else None
    if tree is None or not tree.is_dir():
        raise Refusal(f"the tree {work.tree or 'none'} of {args.name} does not exist")
    if project.vc.pending(project, tree):
        raise Refusal(f"the tree {tree.as_posix()} has uncommitted changes")
    project.vc.gate(project, [project.status_rel])
    return Site(work, tree, tree, tree, False)


def build_site(project, args, trail, work):
    tree, branch = start.place(project, work)
    start.preflight(project, work, trail, tree, branch)
    if not project.vc:
        return Site(work, project.root, project.root, None, False)
    work = dataclasses.replace(work, branch=branch, tree=tree.as_posix())
    return Site(work, project.root, tree, tree, True)


SITES = {"requirements": requirements_site, "build": build_site}


def undoer(project, site, trail):
    contract = site.place / contract_rel(trail)
    if site.cut:
        return lambda: project.vc.drop(project, site.tree, site.work.branch)
    text = common.read_text(site.place / trail)
    old = common.read_text(contract) if contract.is_file() else None
    if project.vc:
        head = project.vc.tree_head(project, site.tree)
        files = {contract_rel(trail): old, trail: text}
        return lambda: project.vc.rewind(project, site.tree, head, files)

    def back():
        common.write_text(site.place / trail, text)
        if old is None:
            contract.unlink(missing_ok=True)
        else:
            common.write_text(contract, old)
    return back


def launch_row(row):
    return row.phase == "build" and row.decision.startswith(LAUNCHED)


def relock(trail_path, rows):
    if not land.locked(trail_path.parent / "requirements.md"):
        return None
    launches = [row for row in rows if launch_row(row)]
    if not launches:
        return None
    lock = next((row for row in reversed(rows) if row.phase == "G1" and row.line > launches[-1].line
                 and "requirements" in f"{row.decision} {row.why} {row.evidence}".lower()), None)
    return None if lock is None else (launches[-1], lock)


def checked_site(project, args, trail, work):
    site = SITES[args.entry](project, args, trail, work)
    path = site.source / trail
    rows = lifecycle.rows(path, site.work.id)
    if land.grant(path, rows, building=True) is None:
        raise Refusal(f"no grant on record in {trail}: no G1 row with {folder_of(trail)}/"
                      f"requirements.md locked, no G0 build row")
    existing = site.source / contract_rel(trail)
    # An earlier work of the name leaves its contract on the main branch: only this work's own
    # launch row makes it this work's.
    if existing.exists() and any(launch_row(row) for row in rows):
        found = relock(path, rows) if args.entry == "requirements" else None
        if found is None:
            raise Refusal(f"{existing.as_posix()} exists: {args.name} was launched; revive restarts "
                          f"a build; a requirements launch replaces the contract only after a G1 "
                          f"row locking {folder_of(trail)}/requirements.md newer than its launch row")
        site = dataclasses.replace(site, relock=found)
    files = settings_files(project)
    if args.kind == "development" and not pstack_enabled(files):
        raise Refusal(f"pstack is not enabled for the project (no enabledPlugins {PSTACK}"
                      f"<marketplace> true in {', '.join(path.as_posix() for path in files)}); a "
                      f"development build needs it")
    return site


def launch_in(project, args, trail, rule, cap, held):
    if args.entry == "requirements":
        held["work"] = lifecycle.require(project, args.name)
        return launch_opened(project, args, trail, rule, cap, (), held["work"])
    with common.landing_lock(project, ROLE, f"launch {args.name}"):
        work, opening = start.open_g0(project, args, trail)
    held["work"] = work
    with start.kept_open(project, opening, work, ROLE):
        return launch_opened(project, args, trail, rule, cap, opening.edits, work)


def launch_opened(project, args, trail, rule, cap, edits, work):
    with common.landing_lock(project, ROLE, f"launch {args.name}"):
        site = checked_site(project, args, trail, work)
        works = start.status_works(project)
    model = args.model or site.work.model
    chrome = args.chrome or site.work.chrome
    options = start.session_options(project, model, chrome)
    prompt = first_prompt(project, args.kind, trail)
    main = start.main_session(project, works)
    address = main.name if main else None
    text = contract_text(project, site.work, args.entry, trail, rule, address)
    caller = calling_work_session(site.work)
    queued = common.queued_entry(project, site.work.id)
    # A queued launch keeps the work session that called it, so the retry stops that session.
    if caller is None and queued is not None and queued.caller \
            and queued.caller == site.work.session \
            and sessions.of(sessions.listing() or [], queued.caller).live:
        caller = queued.caller
    call = dict(start.queue_call(args, trail, model, chrome), caller=caller)
    with common.build_place(project, site.work, ROLE, call, cap) as started:
        back = undoer(project, site, trail)
        try:
            if site.cut:
                moved = project.vc.cut(project, args.name, trail, site.tree, site.work.branch)
                if moved:
                    common.say(ROLE, moved)
            contract = contract_rel(trail)
            common.write_text(site.place / contract, text)
            if site.relock:
                launched, lock = site.relock
                common.append_row(site.place / trail, "build",
                                  f"superseded the build contract {contract} of the launch row of "
                                  f"{launched.ts}; the new contract's goal is the locked "
                                  f"{folder_of(trail)}/requirements.md",
                                  f"the G1 row of {lock.ts} locks {folder_of(trail)}/"
                                  f"requirements.md after that launch",
                                  f"{trail}:{launched.line}, {trail}:{lock.line}", "superseded")
            common.append_row(site.place / trail, "build",
                              f"{LAUNCHED}{args.name} ({BUILDERS[args.kind]}) "
                              f"under {contract}", "the grant is on record", str(contract),
                              "launched")
            if project.vc:
                project.vc.commit(project, site.tree, f"{args.name}: build contract and launch",
                                  [contract, trail])
            session = start.launch(project, args.name, prompt, site.tree, options)
            start.record(project, lifecycle.move(site.work, "launch", stage="build",
                                                 state="building", session=session, model=model,
                                                 chrome=chrome), session, ROLE, edits)
        except BaseException:
            back()
            raise
        started(session)
    if site.cut:
        with common.landing_lock(project, ROLE, f"launch {args.name}"):
            project.vc.clear_copy(project, trail)
    return site, session, caller


def calling_work_session(work):
    caller = os.environ.get("CLAUDE_CODE_SESSION_ID")
    return caller if caller and caller == work.session else None


def stop_caller(project, caller):
    if not sessions.stop(caller, project.root):
        common.say(ROLE, f"the session that called launch, {caller}, could not be stopped: "
                         f"claude stop {sessions.short_of(caller)} stops it")


def parser():
    found = argparse.ArgumentParser(prog="launch.py", description="Fill and commit a work's build "
                                    "contract, start its build session and put it on the work's "
                                    "STATUS line.")
    found.add_argument("--name", required=True)
    found.add_argument("--entry", required=True, help="requirements or build")
    found.add_argument("--kind", required=True, choices=start.KINDS)
    found.add_argument("--trail", required=True, help="the trail, relative to the project root")
    found.add_argument("--project", default=".", help="a folder of the project (default: here)")
    found.add_argument("--id", help="the id of the queued record to launch, as the main "
                       "session's tick gives it")
    start.session_arguments(found)
    start.g0_arguments(found)
    return found


def main():
    args = parser().parse_args()
    if args.entry not in ENTRIES:
        raise Refusal(f"entry {args.entry}: launch takes requirements or build")
    if args.entry == "requirements" and (args.said or args.design or args.item or args.item_new):
        raise Refusal("--said, --design, --item and --item-new open a work; a requirements launch "
                      "runs on a work start opened")
    if common.SLUG.fullmatch(args.name) is None:
        raise Refusal(f"name {args.name}: not a slug (lower-case words joined by -)")
    with common.held_on_refusal(args.project, args.name, args.id, ROLE):
        project = common.open_project(args.project, SLOTS, GIT_SLOTS)
        if project.vc:
            project.vc.place(project, args.name, ROLE)
        rule = landing_rule(project)
        start.session_options(project, args.model)
        trail = start.trail_rel(project, args.trail)
        if trail.name != TRAIL:
            raise Refusal(f"trail {trail}: not named {TRAIL}; report and the tick read a build's "
                          f"<folder>/{TRAIL}")
        wait = start.first_turn_wait()
        cap = common.build_cap()
    with common.name_lock(project, args.name, ROLE, f"launch {args.name}"), \
            start.queueing(project, ROLE, args) as held:
        site, session, caller = launch_in(project, args, trail, rule, cap, held)
    if held["queued"]:
        return 0
    common.say(ROLE, f"session {session}")
    common.say(ROLE, f"tree {site.tree.as_posix() if site.tree else 'none'}")
    verdict = start.watch(project, session, site.place, site.tree, wait)
    caller = None if verdict else caller
    stopping = f"; it stops the session that called it, {caller}" if caller else ""
    common.say(ROLE, f"launched {args.name} ({args.entry}, {args.kind}) in {site.place.as_posix()}"
                     f"{start.turn_note(session, verdict)}{stopping}")
    if caller:
        stop_caller(project, caller)


if __name__ == "__main__":
    sys.exit(common.guarded(ROLE, main))
