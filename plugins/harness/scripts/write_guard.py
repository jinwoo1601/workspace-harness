import ntpath
import re
import sys
from pathlib import Path, PurePosixPath

import common
import hooklib

ROLE = "harness write guard"
PLUGIN = Path(__file__).resolve().parents[1]
TARGETS = {"Write": "file_path", "Edit": "file_path", "NotebookEdit": "notebook_path"}
REASON = ("harness write guard: kernel rule 8 - memory is written by one call. {target} lies "
          "under {memory}; draft the change elsewhere and apply it with {call} --project "
          "\"{root}\" and its --note, --entry or item flags (--help lists them).")


def key(path):
    return ntpath.normcase(ntpath.normpath(path))


def memory_rel(facts):
    value = facts.values.get(common.MEMORY, "")
    rel = PurePosixPath(value.replace("\\", "/").rstrip("/"))
    if (not value or rel.is_absolute() or ".." in rel.parts or re.match(r"[A-Za-z]:", value)
            or not rel.parts or rel.parts == (".",)):
        return None
    return rel


def plastic_side():
    try:
        return common.side_for("plastic")
    except common.Refusal:
        return None


def main_root(project, side):
    if side is None:
        return project.root
    try:
        return Path(side.main_checkout(project.root))
    except common.Refusal:
        return project.root


def trees_of(project, side, root):
    if project.system == "git":
        if project.common_dir is None:
            return []
        return common.side_for("git").memory_trees(root, project.facts)
    if side is None:
        return []
    claude_md = root / "CLAUDE.md"
    facts = common.read_facts(claude_md) if claude_md.is_file() else project.facts
    return side.memory_trees(root, facts)


def memory_folders(project, side, root, rel):
    yield root / rel
    for tree in trees_of(project, side, root):
        yield Path(tree) / rel


def beneath(target, folder):
    return target.startswith(key(folder).rstrip("\\") + "\\")


def decide(payload):
    field = TARGETS.get(payload.get("tool_name"))
    tool_input = payload.get("tool_input")
    if field is None or not isinstance(tool_input, dict):
        return None
    target = tool_input.get(field)
    if not isinstance(target, str) or not target:
        return None
    start = hooklib.start_folder(payload)
    project = hooklib.harness_project(start)
    if project is None or project.system not in common.SYSTEMS:
        return None
    rel = memory_rel(project.facts)
    if rel is None:
        return None
    path = key(ntpath.join(start, target))
    if "\\" + key(str(rel)) + "\\" not in path:
        return None
    side = plastic_side() if project.system == "plastic" else None
    root = main_root(project, side)
    for folder in memory_folders(project, side, root, rel):
        if beneath(path, folder):
            call = common.script_call(PLUGIN / "scripts" / "write.py")
            return hooklib.deny(REASON.format(target=target, memory=Path(folder).as_posix(),
                                              call=call, root=root.as_posix()))
    return None


def main():
    return hooklib.run_hook(ROLE, decide, True)


if __name__ == "__main__":
    sys.exit(main())
