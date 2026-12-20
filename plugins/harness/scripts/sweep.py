import argparse
import os
import sys
import time

import common
import lifecycle
import sessions
from common import Refusal

ROLE = "sweep"
SLOTS = (common.SYSTEM,)
GIT_SLOTS = (common.MAIN, common.MEMORY)
RELEASE_WAIT = 30
PROBE_SUFFIX = ".release-probe"


def keep_reason(project, tree, open_branches, closing, entries):
    if tree.branch is not None and tree.branch in open_branches:
        return "open in STATUS"
    if tree.branch is not None and tree.branch in closing:
        return "its work is landed or dropped, and its close removes it"
    reason = project.vc.keep_reason(project, tree)
    if reason is not None:
        return reason
    if entries is None:
        return "the session list is unavailable"
    return None


def stop_sessions(tree, entries, quiet=False):
    shown = tree.path.as_posix()
    for session in sessions.in_place(entries, tree.path):
        if not session.live:
            continue
        if not sessions.stop(session.ident):
            common.say(ROLE, f"could not stop session {session.short} in {shown}")
        elif not quiet:
            common.say(ROLE, f"stopped session {session.short} in {shown}")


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


def removals(project, trees, entries, quiet=False, retired=False, keep_branch=False):
    for tree in trees:
        stop_sessions(tree, entries, quiet)
    wait = float(os.environ.get("HARNESS_RELEASE_WAIT") or RELEASE_WAIT)
    deadline = time.monotonic() + wait
    return [attempt(project.vc.remove_tree, project, tree, retired, keep_branch)
            if not tree.path.exists() or released_by(tree.path, deadline)
            else f"still in use after a {wait:g} s wait for its release" for tree in trees]


def sweep(project, quiet=False):
    if not project.vc:
        if not quiet:
            common.say(ROLE, "removed 0, kept 0")
        return
    # A free-text line still keeps a tree it names, such as one another tool cut; a record that
    # waits for its close keeps its tree for that close, the one path that removes it.
    works = common.current_works(project.status_text(), str(project.root / project.status_rel))
    open_branches = {value for work in works if not work.started or work.live
                     for value in (work.name, work.branch) if value}
    closing = {work.branch for work in works if work.state in lifecycle.TERMINAL and work.branch}
    entries = sessions.listing()
    outcomes = [[tree, attempt(keep_reason, project, tree, open_branches, closing, entries)]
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
    works = [work for work in common.current_works(project.status_text(), source)
             if not work.started or work.live]
    open_names = {value for work in works for value in (work.name, work.branch) if value}
    open_trees = [work.tree for work in works if work.tree]
    if name in open_names:
        raise Refusal(f"{name} is open in STATUS: land it, or drop it, first")
    found = [tree for tree in project.vc.trees(project) if name in
             (tree.path.name, lifecycle.name_of_place(tree.path.name))] if project.vc else []
    if any(common.same_path(tree.path, other) for tree in found for other in open_trees):
        raise Refusal(f"the tree of {name} is an open work's place in STATUS")
    closing = [work for work in common.current_works(project.status_text(), source)
               if work.state in lifecycle.TERMINAL and work.tree
               and any(common.same_path(tree.path, work.tree) for tree in found)]
    if closing:
        raise Refusal(f"the tree of {name} is the place of {closing[0].name} "
                      f"({closing[0].id}), {closing[0].state}: its close removes it")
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
    entries = sessions.listing()
    if entries is None:
        raise Refusal("the session list is unavailable")
    shown = tree.path.as_posix()
    reason, = removals(project, [tree], entries, retired=True)
    if reason is not None:
        raise Refusal(f"kept {shown}: {reason}")
    common.say(ROLE, f"retired {name}: removed {shown}")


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
