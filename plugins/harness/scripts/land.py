import argparse
import contextlib
import datetime
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path, PurePosixPath

import common
import write
from common import Refusal

ROLE = "land"
SLOTS = (common.SYSTEM,)
GIT_SLOTS = (common.MAIN, common.LANDING_RULE, common.FULL_CHECK, common.MEMORY)
RULES = ("local", "forge", "none")
ENTRY_WORD = re.compile(r"\b(explore|design|requirements|build)\b")
LOCKED_DOCS = ("requirements.md", "design.md")
NOT_HELD = re.compile(r"(no|-)(?![\w-])")
VERDICT_PHASES = ("verdict", "G2")
NOTE_HEADING = "# {day} - land - {name} landed"
NOTE_TRAIL = "- Trail: `{trail}`."
FAILED = re.compile(r"\b(fail(s|ed|ing|ures?)?|reject(s|ed|ions?)?|(did|does)\s+not\s+pass"
                    r"|not\s+(accepted|passed|verified|proven))\b", re.IGNORECASE)


class Landed(Exception):
    pass


def find_work(project, branch):
    source = str(project.root / project.status_rel)
    works = [work for work in common.current_works(project.status_text(), source)
             if work.branch == branch]
    if not works:
        raise Refusal(f"no ## Current line in {source} names the branch {branch}")
    if len(works) > 1:
        raise Refusal(f"{len(works)} ## Current lines in {source} name the branch {branch}")
    return works[0]


def locked(doc):
    return doc.is_file() and common.front_matter(common.read_text(doc)).get("status") == "locked"


def grant(trail_path, rows, building=False):
    docs = LOCKED_DOCS[:1] if building else LOCKED_DOCS
    for row in rows:
        entry = ENTRY_WORD.search(row.decision)
        if (row.phase == "G0" and entry and entry[1] == "build"
                or row.phase == "G1" and any(locked(trail_path.parent / name) for name in docs)
                or row.phase == "G2" and not building):
            return row
    return None


def check_held(trail_path, work, rows):
    doc = trail_path.parent / "requirements.md"
    if not doc.is_file():
        return
    header, criteria = common.read_table(common.read_text(doc), str(doc),
                                         lambda cells: "Held" in cells)
    if header is None:
        return
    column = "#" if "#" in header else header[0]
    verdicts = [row for row in rows if row.phase in VERDICT_PHASES]
    for _, criterion in criteria:
        cell = criterion["Held"].strip(" \t`.").lower()
        if not cell or NOT_HELD.match(cell):
            continue
        name = re.compile(rf"(?<![\w-]){re.escape(criterion[column])}(?![\w-])")
        last = next((row for row in reversed(verdicts) if name.search(row.decision)), None)
        if last is None:
            raise Refusal(f"held criterion {criterion[column]} has no verdict row in {work.trail}")
        if FAILED.search(last.decision) or FAILED.search(last.result):
            raise Refusal(f"held criterion {criterion[column]} failed in its last verdict row, "
                          f"{work.trail}:{last.line}")


def head(directory):
    return common.git(directory, "rev-parse", "HEAD")


def main_head(project):
    return common.git(project.root, "rev-parse", f"refs/heads/{project.main}")


def memory_only(project, before, after):
    if common.run_git(project.root, "merge-base", "--is-ancestor", before, after).returncode:
        return False
    log = common.git(project.root, "log", "--diff-merges=separate", "--no-renames", "--name-only", "--format=%x00",
                     f"{before}..{after}")
    memory = project.memory_rel.as_posix() + "/"
    commits = [[path for path in chunk.splitlines() if path] for chunk in log.split("\0")[1:]]
    return all(paths and all(path.startswith(memory) for path in paths) for paths in commits)


def path_rule(value, folder):
    value = value.replace("\\", "/").strip().strip("`").strip()
    path = (value[2:] if value.startswith("./") else value).rstrip("/")
    if not path or path.startswith("/") or ".." in path.split("/"):
        return None
    parts = common.PLACEHOLDER.split(path)
    if not parts[0]:
        return None
    folder = folder or value.endswith("/")
    pattern = "[^/]+".join(map(re.escape, parts)) + ("/.+" if folder else "")
    return path + ("/" if folder else ""), re.compile(pattern)


def unchecked_paths(project):
    values = project.facts.values
    named = values.get(common.NO_CHECK_PATHS, "")
    entries = [] if named.strip().lower() == "none" else named.split(",")
    rules = [path_rule(values.get(common.DESIGN_DOCS, ""), True)]
    rules += [path_rule(entry, False) for entry in entries]
    return [rule for rule in rules if rule]


def covering(rules, paths):
    if not paths or not all(any(pattern.fullmatch(path) for _, pattern in rules)
                            for path in paths):
        return None
    return ", ".join(label for label, pattern in rules
                     if any(map(pattern.fullmatch, paths)))


def unchecked_only(project, before, after):
    paths = common.git(project.root, "diff", "--no-renames", "--ignore-submodules=none",
                       "--name-only", before, after).splitlines()
    return covering(unchecked_paths(project), paths)


def take_main_in(tree, branch, main, commit):
    result = common.run_git(tree, "merge", "--no-edit", "-q", "-m",
                            f"Merge branch '{main}' into {branch}", commit)
    if result.returncode == 0:
        return
    conflicts = common.git(tree, "diff", "--name-only", "--diff-filter=U").split()
    common.run_git(tree, "merge", "--abort")
    if conflicts:
        raise Refusal(f"taking {main} into {branch} conflicts in {', '.join(conflicts)}; the "
                      f"merge is undone")
    raise Refusal(f"taking {main} into {branch} failed: "
                  f"{common.last_line(result.stderr, result.stdout)}")


def undo_merge(tree, before, merged):
    if merged == before:
        return None
    if common.commit_of(tree, "HEAD") != merged:
        return f"the merge {merged[:7]} is left in place: the tree's head is no longer the merge"
    status = common.run_git(tree, "status", "--porcelain")
    if status.returncode or status.stdout.strip():
        return f"the merge {merged[:7]} is left in place: the tree has uncommitted changes"
    common.run_git(tree, "reset", "-q", "--hard", before)
    return None


def land_tree(project, tree, branch, check, main_lock=contextlib.nullcontext, before=None):
    main = project.main
    merged = head(tree)
    tree_before = before or merged
    main_seen = main_head(project)
    try:
        take_main_in(tree, branch, main, main_seen)
        merged = head(tree)
        design = unchecked_only(project, main_seen, merged)
        if design:
            common.say(ROLE, f"every path landed is under {design}; no full check")
        elif check != "none":
            with common.check_slot(check, ROLE, f"land {branch} full check") as (command, env):
                common.say(ROLE, f"full check on {merged[:7]}: {check}")
                code = subprocess.run(command, shell=True, cwd=tree, env=env).returncode
            if code:
                raise Refusal(f"full check red (exit {code})")
        with main_lock():
            if common.git(tree, "status", "--porcelain").strip():
                raise Refusal("the tree changed during the check")
            if head(tree) != merged:
                raise Refusal("the tree's head moved during the check")
            while (main_now := main_head(project)) != main_seen:
                if not memory_only(project, main_seen, main_now):
                    raise Refusal(f"main moved during the check, not by commits under "
                                  f"{project.memory_rel.as_posix()}/ alone")
                take_main_in(tree, branch, main, main_now)
                merged = head(tree)
                common.say(ROLE, f"took in {main}'s memory commits "
                                 f"{main_seen[:7]}..{main_now[:7]} with no re-check")
                main_seen = main_now
            if common.current_branch(project.root) != main:
                raise Refusal(f"the main checkout {project.root} left {main} during the check")
            moved = common.run_git(project.root, "merge", "--ff-only", "-q", merged)
            if moved.returncode:
                raise Refusal(f"the main checkout did not fast-forward to {merged[:7]}: "
                              f"{common.last_line(moved.stderr, moved.stdout)}")
    except Refusal as refusal:
        kept = undo_merge(tree, tree_before, merged)
        if kept is None:
            raise
        raise Refusal(f"{refusal}; {kept}") from None
    except BaseException:
        undo_merge(tree, tree_before, merged)
        raise
    return merged, design


def landing_note(work):
    return PurePosixPath(work.trail).parent / "landing.md"


def report_row(project, work, tree):
    import report  # report imports launch, which imports land
    trail = tree / work.trail
    rows = common.trail_rows(trail)
    kept = report.LOCAL_ROW.fullmatch(report.decision_line(rows[-1])) \
        if rows and rows[-1].phase == "report" else None
    if kept is not None and kept["name"] == work.name:
        return kept["note"], False
    folder = PurePosixPath(work.trail).parent
    note = next((rel for rel in (landing_note(work), folder / "design.md")
                 if (tree / rel).is_file()), PurePosixPath(work.trail)).as_posix()
    evidence = report.landing_evidence(project, work, tree) if work.entry == "design" else note
    common.append_row(trail, "report", report.local_key(work.name, note),
                      "the landing call records the landing", evidence, "landed")
    return note, True


def note_text(project, work, tree, landed, check, design, today):
    trail = PurePosixPath(work.trail)
    landing = landing_note(work)
    summary = [f"- Landed `{landed}` on `{project.main}` from `{work.branch}`.",
               NOTE_TRAIL.format(trail=trail)]
    if (tree / landing).is_file():
        summary.append(f"- Landing note: `{landing}`.")
    if design:
        summary.append(f"- Full check: not run; every path landed is under `{design}`.")
    elif check == "none":
        summary.append("- Full check: none; landed with no check run.")
    else:
        summary.append(f"- Full check: {check}, green.")
    sections = [NOTE_HEADING.format(day=today.isoformat(), name=work.name), "## Summary",
                "\n".join(summary), "## Changes", "None.", "## Decisions", "None.",
                "## Open issues", "None."]
    return "\n\n".join(sections) + "\n"


def record(project, work, tree, landed, check, design, note):
    import report  # report imports launch, which imports land
    today = datetime.date.today()
    edits = [write.Edit("remove-entry", (work.name,)),
             write.Edit("landed", (project.vc.short(landed), work.name, None)),
             write.Edit("note", (), note_text(project, work, tree, landed, check, design, today),
                        "the landing's note entry")]
    try:
        write.apply(project, edits, common.LANDED_SUBJECT.format(
            name=work.name, change=project.vc.short(landed)), today)
        report.forget(project, work.name, note, ROLE)
    except Refusal as refusal:
        raise Landed(f"landed {project.vc.short(landed)} on {project.main}, but its memory was "
                     f"not written: {refusal}") from None


def main():
    arguments = argparse.ArgumentParser(prog="land.py", description="Land the work in this "
                                        "tree: commit its trail's FINISHED report row unless "
                                        "the trail ends in it, take the main branch in, run "
                                        "the full check "
                                        "unless every path landed is under the Design docs "
                                        "folder or the No-check paths, move the main branch "
                                        "to the tree's head.")
    arguments.add_argument("--project", help="the work's tree (default: here)")
    args = arguments.parse_args()
    here = Path(args.project or os.getcwd())
    project = common.open_project(here, SLOTS, GIT_SLOTS)
    if not project.vc:
        raise Refusal("System none: no landing")
    if not project.git:
        call = project.vc.landing_call()
        common.say(ROLE, f"System {project.system}: handing the landing to {call}")
        return subprocess.run([sys.executable, shlex.split(call)[-1]], cwd=str(here)).returncode
    rule = project.facts.need(common.LANDING_RULE)
    if rule not in RULES:
        raise Refusal(f"landing rule {rule}: not local, forge or none")
    if rule != "local":
        raise Refusal(f"landing rule {rule}: land implements local only")
    check = project.facts.need(common.FULL_CHECK)
    tree = Path(common.git(here, "rev-parse", "--show-toplevel"))
    if common.same_path(tree, project.root):
        raise Refusal(f"land runs from a work's tree, not the main checkout {project.root}")
    branch = common.current_branch(tree)
    if branch is None:
        raise Refusal(f"the tree {tree.as_posix()} is on a detached HEAD")
    purpose = f"land {branch}"

    def main_lock():
        return common.landing_lock(project, ROLE, purpose)
    with common.lander_lock(project, ROLE, purpose):
        with main_lock():
            work = find_work(project, branch)
            trail_path = tree / work.trail
            if not trail_path.is_file():
                raise Refusal(f"no trail at {trail_path.as_posix()}")
            rows = common.trail_rows(trail_path)
            if grant(trail_path, rows) is None:
                raise Refusal(f"no grant on record in {work.trail}: no G1 row with a locked doc, "
                              f"no G0 build row, no G2 row")
            check_held(trail_path, work, rows)
            if common.git(tree, "status", "--porcelain").strip():
                raise Refusal(f"the tree {tree.as_posix()} has uncommitted changes")
            project.vc.gate(project, [project.status_rel, project.note_rel(datetime.date.today())])
            before = head(tree)
            try:
                note, written = report_row(project, work, tree)
                if written:
                    project.vc.commit(project, tree, f"{work.name}: report row", [work.trail])
            except BaseException:
                common.run_git(tree, "reset", "-q", "--hard", before)
                raise
        landed, design = land_tree(project, tree, branch, check, main_lock, before)
        try:
            with main_lock():
                record(project, work, tree, landed, check, design, note)
        except Landed as landed_only:
            common.say(ROLE, str(landed_only))
            return 1
    if design:
        outcome = f"full check not run, every path under {design}"
    elif check == "none":
        outcome = "full check none, no check run"
    else:
        outcome = "full check green"
    common.say(ROLE, f"landed {landed[:7]} on {project.main}; {outcome}")


if __name__ == "__main__":
    sys.exit(common.guarded(ROLE, main))
