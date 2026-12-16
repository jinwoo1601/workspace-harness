import argparse
import functools
import os
import sys
import time

import common
from common import Refusal

ROLE = "sweep"
SLOTS = (common.SYSTEM,)
GIT_SLOTS = (common.MAIN, common.MEMORY)
RELEASE_WAIT = 30
PROBE_SUFFIX = ".release-probe"


def keep_reason(project, tree, open_branches, entries, held):
    if tree.branch is not None and tree.branch in open_branches:
        return "open in STATUS"
    reason = project.vc.keep_reason(project, tree)
    if reason is not None:
        return reason
    owed = held().get(tree.path.name, ())
    if owed:
        return f"its design waits on the start call for {', '.join(owed)}"
    if entries is None:
        return "the session list is unavailable"
    return None


def stop_sessions(tree, entries, quiet=False):
    shown = tree.path.as_posix()
    for entry in common.sessions_at(entries, tree.path):
        with common.descendants(entry.get("pid"), entry.get("startedAt")) as children:
            for ident, stopped in common.stop_sessions([entry]):
                if not stopped:
                    common.say(ROLE, f"could not stop session {ident} in {shown}")
                    continue
                ended = common.end_processes(children)
                left = f" and ended {ended} process{'es' if ended > 1 else ''} it left" \
                    if ended else ""
                if not quiet:
                    common.say(ROLE, f"stopped session {ident} in {shown}{left}")


def released(path):
    probe = path.with_name(path.name + PROBE_SUFFIX)
    try:
        path.rename(probe)
    except OSError:
        return False
    probe.rename(path)
    return True


def released_by(path, deadline):
    while not released(path):
        if time.monotonic() >= deadline:
            return False
        time.sleep(common.POLL_SECONDS)
    return True


def attempt(step, *args):
    try:
        return step(*args)
    except Refusal as refusal:
        return str(refusal)


def removals(project, trees, entries, quiet=False, retired=False):
    for tree in trees:
        stop_sessions(tree, entries, quiet)
    wait = float(os.environ.get("HARNESS_RELEASE_WAIT") or RELEASE_WAIT)
    deadline = time.monotonic() + wait
    return [attempt(project.vc.remove_tree, project, tree, retired)
            if not tree.path.exists() or released_by(tree.path, deadline)
            else f"still in use after a {wait:g} s wait for its release" for tree in trees]


def sweep(project, quiet=False):
    if not project.vc:
        if not quiet:
            common.say(ROLE, "removed 0, kept 0")
        return
    source = str(project.root / project.status_rel)
    open_branches = {value for work in common.current_works(project.status_text(), source)
                     for value in (work.name, work.branch) if value}
    entries = common.agents()
    import report  # report imports sweep
    held = functools.lru_cache(maxsize=None)(lambda: report.held_designs(project))
    outcomes = [[tree, attempt(keep_reason, project, tree, open_branches, entries, held)]
                for tree in project.vc.trees(project)]
    landed = [outcome for outcome in outcomes if outcome[1] is None]
    reasons = removals(project, [tree for tree, _ in landed], entries, quiet)
    for outcome, reason in zip(landed, reasons):
        outcome[1] = reason
    # Quiet, as a landing's follow-on: only a landed tree that could not be removed is news.
    shown = [outcome for outcome in landed if outcome[1] is not None] if quiet else outcomes
    for tree, reason in shown:
        common.say(ROLE, f"removed {tree.path.as_posix()}" if reason is None
                   else f"kept {tree.path.as_posix()}: {reason}")
    if not quiet:
        kept = sum(reason is not None for _, reason in outcomes)
        common.say(ROLE, f"removed {len(outcomes) - kept}, kept {kept}")


def retire(project, name):
    source = str(project.root / project.status_rel)
    works = common.current_works(project.status_text(), source)
    open_names = {value for work in works for value in (work.name, work.branch) if value}
    if name in open_names:
        raise Refusal(f"{name} is open in STATUS: land it, or close its entry by write first")
    found = [tree for tree in project.vc.trees(project) if tree.path.name == name] \
        if project.vc else []
    if not found:
        raise Refusal(f"no tree named {name}")
    if len(found) > 1:
        raise Refusal(f"{len(found)} trees are named {name}: "
                      f"{', '.join(tree.path.as_posix() for tree in found)}")
    tree = found[0]
    if tree.branch is None:
        raise Refusal(f"{tree.path.as_posix()} is on no branch: its commits would be lost")
    if tree.branch in open_names:
        raise Refusal(f"{tree.branch}, the branch of {name}, is open in STATUS")
    entries = common.agents()
    if entries is None:
        raise Refusal("the session list is unavailable")
    shown = tree.path.as_posix()
    reason, = removals(project, [tree], entries, retired=True)
    if reason is not None:
        raise Refusal(f"kept {shown}: {reason}")
    common.say(ROLE, f"retired {name}: removed {shown}")


def quietly(project):
    try:
        sweep(project, quiet=True)
    except Refusal as refusal:
        common.say(ROLE, f"refused: {refusal}")


def main():
    arguments = argparse.ArgumentParser(prog="sweep.py", description="Remove the project's "
                                        "landed, clean trees, and each one's branch once it is "
                                        "merged into the main branch.")
    arguments.add_argument("--project", default=".", help="a folder of the project (default: here)")
    arguments.add_argument("--retire", metavar="NAME",
                           help="on the human's word, remove the tree NAME whose work has no "
                                "STATUS line, landed or not, and stop its sessions; a branch "
                                "holding what the main branch lacks is kept")
    args = arguments.parse_args()
    project = common.open_project(args.project, SLOTS, GIT_SLOTS)
    if args.retire:
        retire(project, args.retire)
        return
    sweep(project)


if __name__ == "__main__":
    sys.exit(common.guarded(ROLE, main))
