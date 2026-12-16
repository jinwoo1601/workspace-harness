import functools
import importlib
import os
import re
import subprocess
import sys
from pathlib import Path

import plastic
from plastic import Refusal

ROLE = "land"
SIDE_ENV = "HARNESS_PLASTIC"
ROOT = Path(__file__).resolve().parent.parent
ABSENT = ("missing kernel part: the landing lock and heavy-run cap (the harness plugin's "
          "scripts/common.py and land.py)")
PARTS = (
    ("common", "open_project", "the project's facts"),
    ("common", "read_facts", "the project's facts"),
    ("common", "landing_lock", "the landing lock"),
    ("common", "lander_lock", "the lander lock"),
    ("common", "check_slot", "the heavy-run cap"),
    ("common", "trail_rows", "the grant read"),
    ("land", "find_work", "the grant read"),
    ("land", "grant", "the grant read"),
    ("land", "check_held", "the grant read"),
    ("land", "report_row", "the report row"),
    ("land", "unchecked_paths", "the no-check paths"),
    ("land", "covering", "the no-check paths"),
    ("land", "record", "the memory record"),
    ("land", "Landed", "the memory record"),
)
SLOTS = (("Version control", "System"),)
PLASTIC_SLOTS = (plastic.MAIN, plastic.LANDING_RULE, plastic.FULL_CHECK, plastic.MEMORY)
COUNTED_ROWS = ("A", "C", "D")
ANCESTOR_ROWS = ("A", "C")


class Kernel:
    def __init__(self, folder):
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(folder))
        try:
            self.common = importlib.import_module("common")
            self.land = importlib.import_module("land")
        except Exception as error:
            raise Refusal(f"{ABSENT}: {folder} did not import: {type(error).__name__}: {error}")
        for module, name, part in PARTS:
            if not callable(getattr(getattr(self, module), name, None)):
                raise Refusal(f"missing kernel part: {part} ({module}.{name} in {folder})")
        refusal = getattr(self.common, "Refusal", None)
        self.refusals = (Refusal, refusal) if isinstance(refusal, type) else (Refusal,)


def version_key(folder):
    return tuple(int(number) for number in re.findall(r"\d+", folder.parent.name))


def kernel_folder():
    cached = sorted(ROOT.parent.parent.glob("harness/*/scripts"), key=version_key, reverse=True)
    for folder in [ROOT.parent / "harness" / "scripts", *cached]:
        if (folder / "common.py").is_file() and (folder / "land.py").is_file():
            return folder
    raise Refusal(ABSENT)


def say(text):
    print(f"{ROLE}: {text}", flush=True)


def make_clean(tree, main):
    reads = [plastic.clean_read(tree), plastic.clean_read(main)]
    heads = [read.status.changeset for read in reads]
    real = [f"{read.status.workspace}: {row.text()}" for read in reads
            for row in blocking(read.status.workspace, read.real, main, heads)]
    if real:
        raise Refusal("pending changes, nothing touched: " + "; ".join(real))
    for read in reads:
        undo_phantoms(read)
    return heads


@functools.cache
def merge_rows(main, before, after):
    lines = plastic.cm(["diff", f"cs:{before}", f"cs:{after}",
                        "--format={status} {path}{newline}"], cwd=main)
    return tuple((line.strip().partition(" ")[0], plastic.diff_path(line)) for line in lines)


def blocking(workspace, rows, main, heads):
    merged = [(status, fold(path)) for status, path in merge_rows(main, heads[1], heads[0])] \
        if any(row.kind == "PR" for row in rows) else ()
    return [row for row in rows if row.kind != "PR" or touches(merged, workspace, row.path)]


def fold(path):
    return os.path.normcase(path.replace("\\", "/")).replace("\\", "/").strip("/")


def touches(merged, workspace, path):
    try:
        private = fold(os.path.relpath(Path(workspace, path), workspace))
    except ValueError:
        return True
    if private == ".." or private.startswith("../"):
        return True
    return any(merged_path == private or merged_path.startswith(private + "/") or (
        status != "C" and private.startswith(merged_path + "/"))
        for status, merged_path in merged)


def undo_phantoms(read):
    for row in read.phantoms:
        plastic.cm(["undo", row.path], cwd=read.status.workspace)
    if read.phantoms:
        still = [row.text() for row in plastic.status(read.status.workspace).rows
                 if row.kind != "PR"]
        if still:
            raise Refusal(f"still pending in {read.status.workspace} after cm undo: "
                          + ", ".join(still))
    for row in read.phantoms:
        say(f"undid {row.path} (byte-identical to its base)")


def clean_after_check(tree):
    read = plastic.clean_read(tree)
    left = [row.text() for row in read.real if row.kind != "PR"]
    if left:
        raise Refusal("the full check left a change in the tree, nothing merged: "
                      + "; ".join(left))
    undo_phantoms(read)


def main_moved(main, main_branch, repository, tree, memory):
    head = plastic.branch_head(main_branch, repository, main)
    taken = plastic.preview(plastic.branch_spec(main_branch), tree)
    if taken.nothing:
        return head, head, set()
    if taken.conflicts:
        why = (f"it conflicts in {taken.conflict_names()}: the later lander resolves it in its "
               "own tree")
    else:
        base, paths, why = memory_moves(main, main_branch, repository, head, memory,
                                        lambda number: plastic.preview(f"cs:{number}", tree).nothing)
        if paths is not None:
            return base, head, paths
    raise Refusal(f"main moved since the proven tree: take it in and prove the tree again ({why})")


def unchecked_only(covering, main, before, after):
    rows = merge_rows(main, before, after)
    present = [path for status, path in rows
               if status in ANCESTOR_ROWS and covering([path])]
    files = [(status, path) for status, path in rows
             if not (status in ANCESTOR_ROWS and folder_above(path, present))]
    if any(status not in COUNTED_ROWS for status, _ in files):
        return None
    return covering([path for _, path in files])


def folder_above(path, present):
    prefix = path + "/" if path else ""
    return any(other.startswith(prefix) for other in present)


def full_check(check_slot, branch, check, tree, design):
    if design:
        say(f"every path landed is under {design}; no full check")
        return
    if check.lower() == "none":
        say("full check none: no check run")
        return
    with check_slot(check, ROLE, f"land {branch} full check") as (command, env):
        say(f"full check in {tree}: {check}")
        code = subprocess.run(command, shell=True, cwd=str(tree), env=env).returncode
    if code:
        raise Refusal(f"full check red (exit {code})")


def memory_moves(main, main_branch, repository, head, memory, held):
    name = plastic.branch_name(main_branch)
    rows = plastic.cm(["find", "changeset", f"where branch='{name[1:]}'",
                       "--format={changesetid} {parent} {branch}", "--nototal", "on",
                       "repository", f"'{repository}'"], cwd=main)
    parents = {}
    for line in rows:
        match = plastic.HEAD_ROW.fullmatch(line.strip())
        if match is None:
            raise Refusal(f"cm find changeset: unrecognised line: {line}")
        if plastic.branch_key(match[3]) == plastic.branch_key(main_branch):
            parents[match[1]] = match[2]
    taken, number = set(), head
    while True:
        parent = parents.get(number)
        if parent is None or parent == "-1":
            return None, None, f"no changeset below cs:{number} on the main branch is in the tree"
        rows = merge_rows(main, parent, number)
        paths = {path for _, path in rows}
        outside = sorted(path for status, path in rows
                         if status not in COUNTED_ROWS or not under(path, memory))
        if not paths or outside:
            return None, None, f"cs:{number} changes {', '.join(outside) or 'nothing'}"
        taken |= paths
        number = parent
        if held(number):
            return number, taken, None


def under(path, memory):
    path = path.strip("/")
    return not path or path.startswith(memory) or memory.startswith(path + "/")


def main_checkout_moved(main, main_branch, repository, tree, heads):
    again = plastic.status(main)
    if again.changeset == heads[1]:
        return False
    changed = blocking(main, again.rows, main, heads)
    if changed:
        raise Refusal("the main checkout changed during the full check, nothing merged: "
                      + ", ".join(row.text() for row in changed))
    if plastic.status(tree).changeset != heads[0]:
        raise Refusal("the tree or the main checkout moved during the full check")
    head = plastic.branch_head(main_branch, repository, main)
    if head != again.changeset:
        raise Refusal(f"main moved during the check (its head cs:{head} is past the main "
                      f"checkout's cs:{again.changeset}): take it in and prove the tree again")
    return True


def offer(spec, main, main_branch):
    offered = plastic.preview(spec, main)
    if offered.conflicts:
        raise Refusal(f"conflict in {offered.conflict_names()}, nothing merged: the later "
                      "lander resolves it in its own tree")
    if offered.nothing:
        raise Refusal(f"nothing to merge: {offered.spec} is already on "
                      f"{plastic.branch_name(main_branch)}")
    return offered


def unmoved(tree, main, heads, offered):
    tree_head = plastic.status(tree).changeset
    again = plastic.status(main)
    if [tree_head, again.changeset] != heads:
        raise Refusal("the tree or the main checkout moved during the full check")
    changed = blocking(main, again.rows, main, heads)
    if changed:
        raise Refusal("the main checkout changed during the full check, nothing merged: "
                      + ", ".join(row.text() for row in changed))
    if plastic.preview(offered.spec, main).lines != offered.lines:
        raise Refusal(f"the main checkout's preview of {offered.spec} changed during the full "
                      "check, nothing merged")


def merge_in(spec, branch, main):
    try:
        plastic.cm(["merge", spec, "--merge", "--nointeractiveresolution"], cwd=main,
                   timeout=plastic.LONG_SECONDS)
        plastic.cm(["ci", "-c", f"land: merge {branch} at {spec}"], cwd=main,
                   timeout=plastic.LONG_SECONDS)
    except Refusal as refusal:
        undone = plastic.run(["undo", "-r", "."], cwd=main)
        state = "undone by cm undo -r ." if undone.returncode == 0 else (
            f"cm undo -r . failed too: {plastic.said(undone)}")
        raise Refusal(f"{refusal}; the merge in {main} is {state}") from None
    return plastic.status(main).changeset


def own_side(opened):
    held = os.environ.get(SIDE_ENV)
    os.environ[SIDE_ENV] = str(ROOT / "scripts")
    try:
        return opened()
    finally:
        if held is None:
            os.environ.pop(SIDE_ENV, None)
        else:
            os.environ[SIDE_ENV] = held


def before_check(tree, record, main_branch, memory, covering):
    main, branch = Path(record.main), record.branch
    plastic.on_main(main, main_branch)
    here = plastic.where(tree)
    if plastic.branch_key(here.branch) != plastic.branch_key(branch):
        raise Refusal(f"the tree {tree} is on {here.branch}, not its record's {branch}")
    heads = make_clean(tree, main)
    head = plastic.branch_head(branch, record.repository, tree)
    if head != heads[0]:
        raise Refusal(f"{branch}'s head on the server is cs:{head}, not the tree's "
                      f"cs:{heads[0]}: bring the tree to its branch's head and prove it again")
    base, main_head, _ = main_moved(main, main_branch, record.repository, tree, memory)
    if main_head != heads[1]:
        raise Refusal(f"the main checkout {main} is at cs:{heads[1]}, not "
                      f"{plastic.branch_name(main_branch)}'s head cs:{main_head}: bring it to the "
                      "head and land again")
    offered = offer(f"cs:{heads[0]}", main, main_branch)
    for line in offered.warnings:
        say(f"not a conflict, Plastic discards an operation that changes nothing: {line}")
    design = None if covering is None else unchecked_only(covering, main, base, heads[0])
    if base != main_head and not design:
        raise Refusal(f"main moved since the proven tree, by memory changesets cs:{base}.."
                      f"cs:{main_head}: a landing that runs the full check takes them in and "
                      "proves the tree again")
    return heads, offered, design


def after_check(tree, record, main_branch, memory, heads, offered):
    main, branch = Path(record.main), record.branch
    moved = main_checkout_moved(main, main_branch, record.repository, tree, heads)
    base, head, allowed = main_moved(main, main_branch, record.repository, tree, memory)
    if moved:
        offered = offer(offered.spec, main, main_branch)
    else:
        unmoved(tree, main, heads, offered)
    if allowed:
        say(f"took in {plastic.branch_name(main_branch)}'s memory changesets "
            f"cs:{base}..cs:{head} with no re-check")
    landed = merge_in(offered.spec, branch, main)
    listed = [line for line in plastic.cm(["diff", f"cs:{landed}", f"cs:{heads[0]}",
                                           "--format={status} {path}{newline}"], cwd=main)
              if plastic.diff_path(line) not in allowed]
    differs = []
    for line in listed:
        if plastic.same_bytes(plastic.diff_path(line), (landed, heads[0]), main):
            say(f"not a difference, the same bytes at cs:{landed} and cs:{heads[0]}: {line}")
        else:
            differs.append(line)
    if differs:
        return landed, (f"FAILED PROOF: cs:{landed} on {plastic.branch_name(main_branch)} is "
                        f"checked in but differs from the proven tree cs:{heads[0]}: "
                        + "; ".join(differs))
    return landed, None


def land_tree(check_slot, tree, record, main_branch, check, memory, covering):
    heads, offered, design = before_check(tree, record, main_branch, memory, covering)
    full_check(check_slot, record.branch, check, tree, design)
    clean_after_check(tree)
    landed, failed = after_check(tree, record, main_branch, memory, heads, offered)
    return landed, design, failed


def land(kernel, tree, record, facts):
    main, branch = Path(record.main), record.branch
    main_branch, check = facts.need(plastic.MAIN), facts.need(plastic.FULL_CHECK)
    memory = facts.need(plastic.MEMORY).replace("\\", "/").strip("/") + "/"
    project = own_side(lambda: kernel.common.open_project(main, SLOTS, PLASTIC_SLOTS))
    purpose = f"land {branch}"

    def main_lock():
        return kernel.common.landing_lock(project, ROLE, purpose)
    with kernel.common.lander_lock(project, ROLE, purpose):
        with main_lock():
            work = kernel.land.find_work(project, branch)
            trail = tree / work.trail
            if not trail.is_file():
                raise Refusal(f"no trail at {trail}")
            rows = kernel.common.trail_rows(trail)
            if kernel.land.grant(trail, rows) is None:
                raise Refusal(f"no grant on record in {work.trail}")
            kernel.land.check_held(trail, work, rows)
            before = trail.read_bytes()
            note, written = kernel.land.report_row(project, work, tree)
            if written:
                # A row checked in stays on the branch after a later refusal; a rerun keeps it.
                # A row not checked in is taken out, or the rerun would find the tree pending.
                try:
                    project.vc.commit(project, tree, f"{work.name}: report row", [work.trail])
                except kernel.refusals as refusal:
                    if not isinstance(refusal, kernel.common.Recorded):
                        trail.write_bytes(before)
                    raise
            rules = kernel.land.unchecked_paths(project)
            heads, offered, design = before_check(tree, record, main_branch, memory,
                                                  functools.partial(kernel.land.covering, rules)
                                                  if rules else None)
        full_check(kernel.common.check_slot, branch, check, tree, design)
        clean_after_check(tree)
        with main_lock():
            landed, failed = after_check(tree, record, main_branch, memory, heads, offered)
            if failed:
                say(failed)
                return 1
            try:
                kernel.land.record(project, work, tree, f"cs:{landed}", check, design, note)
            except kernel.land.Landed as landed_only:
                say(str(landed_only))
                return 1
    say(f"landed cs:{landed} on {plastic.branch_name(main_branch)}")
    return 0


def main():
    refusals = (Refusal,)
    try:
        kernel = Kernel(kernel_folder())
        refusals = kernel.refusals
        tree = Path.cwd().resolve()
        record = plastic.record_at(tree)
        if record is None:
            raise Refusal(f"no tree record at {plastic.record_file(tree)}: land runs from a "
                          "tree this plugin made")
        tree = Path(record.path)
        facts = plastic.read_facts(Path(record.main) / "CLAUDE.md")
        rule = facts.need(plastic.LANDING_RULE)
        if rule != "local":
            raise Refusal(f"landing rule {rule}: this call lands only where the Version control "
                          "/ Landing rule line is local")
        facts.need(plastic.MEMORY)
        return land(kernel, tree, record, facts)
    except refusals as refusal:
        say(f"refused: {refusal}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
