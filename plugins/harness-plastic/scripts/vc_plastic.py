import contextlib
import datetime
import functools
import importlib.util
import os
import re
import shutil
import tempfile
from pathlib import Path

import common
import plastic
import trees as hooks
from common import Refusal

CHANGE = r"cs:\d+"
PLUGIN = Path(__file__).resolve().parents[1]
CM_PAGE = (PLUGIN / "references" / "cm.md").as_posix()
SESSION_RULE = (f"before the first `cm diff` or `cm merge`, read harness-plastic's page {CM_PAGE}: "
                f"`cm diff` on file content, and a content conflict in `cm merge --merge`, open "
                f"a GUI tool that hangs the session")
ADDED_ITEM = re.compile(r"Item (.+) was correctly added")
CHANGESET_ROW = re.compile(r"(\d+) (-?\d+) (\S+) (.+)")
CHANGE_ID = re.compile(r"cs:(\d+)")
DATE_FORMAT = "yyyy-MM-ddTHH:mm:sszzz"
CHECKED_IN = ("CH", "CO", "AD", "DE")
UNDONE = "launch undone"
LOADED = {}


def kernel_refusal(function):
    @functools.wraps(function)
    def converted(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except plastic.Refusal as refusal:
            raise Refusal(str(refusal)) from None
        except hooks.CutFailed as failure:
            raise Refusal(str(failure)) from None
    return converted


key = plastic.key


def repository(root):
    return plastic.where(root).repository


def non_ascii(paths):
    odd = next((str(path) for path in paths if not str(path).isascii()), None)
    if odd is not None:
        raise Refusal(f"{odd}: a non-ASCII name; cm prints such a name lossily, so it is refused "
                      f"before any cm call")


def undo_adds(workspace, added):
    left = []
    for item in sorted(added, key=lambda item: len(Path(item).parts), reverse=True):
        result = plastic.run(["undo", item], cwd=workspace)
        if result.returncode:
            left.append(f"{item} ({plastic.said(result)})")
    return left


def check_in(workspace, paths, message):
    non_ascii(paths)
    clean = plastic.clean_read(workspace, paths)
    read = clean.status
    wanted = {key(path) for path in paths}
    for row in clean.phantoms:
        if key(row.path) in wanted:
            plastic.cm(["undo", row.path], cwd=workspace)
    kinds = {key(row.path): row.kind for row in clean.real}
    named, private, everything = [], [], False
    for path in paths:
        kind = kinds.get(key(path))
        if kind is None:
            continue
        named.append(path)
        if kind == "PR":
            private.append(path)
        elif kind == "LD":
            everything = True
        elif kind not in CHECKED_IN:
            raise Refusal(f"{path}: pending as {kind}, which this call does not check in")
    if not named:
        return None
    added = []
    with tempfile.TemporaryDirectory() as folder:
        comments = Path(folder) / "comment.txt"
        comments.write_bytes(message.encode("utf-8"))
        try:
            for path in private:
                lines = plastic.cm(["add", str(path)], cwd=workspace)
                items = [match[1] for match in map(ADDED_ITEM.fullmatch, map(str.strip, lines))
                         if match]
                added += items if any(key(item) == key(path) for item in items) else items + [
                    str(path)]
            plastic.cm(["ci", *map(str, named), *(["--all"] if everything else []),
                        f"-commentsfile={comments}"], cwd=workspace, timeout=plastic.LONG_SECONDS)
        except plastic.Refusal as failure:
            if plastic.status(workspace).changeset != read.changeset:
                raise common.Recorded(f"cm ci made a changeset in {workspace} but failed: "
                                      f"{failure}") from None
            left = undo_adds(workspace, added)
            raise Refusal(f"the check-in in {workspace} failed, its own adds undone: {failure}"
                          + (f"; not undone: {', '.join(left)}" if left else "")) from None
    try:
        after = plastic.status(workspace).changeset
    except plastic.Refusal as refusal:
        raise common.Recorded(f"cm ci in {workspace} exited 0, but its changeset could not be "
                              f"read: {refusal}") from None
    if after == read.changeset:
        raise Refusal(f"cm ci in {workspace} exited 0 but made no changeset")
    return after


def read_back(root, changeset, paths):
    with tempfile.TemporaryDirectory() as folder:
        for number, path in enumerate(paths):
            if not path.is_file():
                continue
            copy = Path(folder) / str(number)
            plastic.cm(["cat", f"{path}#cs:{changeset}", f"--file={copy}"], cwd=root)
            if copy.read_bytes() != path.read_bytes():
                return path
    return None


@kernel_refusal
def main_checkout(folder):
    return plastic.main_checkout(folder)


def short(change):
    return change


@kernel_refusal
def gate(project, rels):
    non_ascii([project.root, *rels])
    plastic.on_main(project.root, project.main)
    if not rels:
        return
    wanted = {key(project.root / rel): str(rel) for rel in rels}
    real = [wanted[key(row.path)]
            for row in plastic.clean_read(project.root, [project.root / rel for rel in rels]).real]
    if real:
        raise Refusal(f"uncommitted changes in the main checkout under {', '.join(real)}")


@kernel_refusal
def record(project, rels, message):
    paths = [project.root / rel for rel in rels]
    changeset = check_in(project.root, paths, message)
    if changeset is None:
        raise Refusal(f"nothing pending to check in under {', '.join(map(str, rels))}")
    try:
        differs = read_back(project.root, changeset, paths)
    except plastic.Refusal as refusal:
        raise common.Recorded(f"cs:{changeset} is checked in on {project.main}, but its read-back "
                              f"failed: {refusal}") from None
    if differs is not None:
        raise common.Recorded(f"cs:{changeset} is checked in on {project.main}, but {differs} "
                              f"reads back other bytes than were written")
    return f"cs:{changeset}"


def prune(root, path, rows):
    folder = Path(path).parent
    while key(folder) != key(root) and rows.get(key(folder)) in ("PR", "AD") \
            and folder.is_dir() and not any(folder.iterdir()):
        if rows[key(folder)] == "AD" and plastic.run(["undo", str(folder)], cwd=root).returncode:
            return
        folder.rmdir()
        folder = folder.parent


def unstage(project, place, rels):
    try:
        read = plastic.clean_read(place, [Path(place) / rel for rel in rels])
        for row in read.phantoms + tuple(row for row in read.real if row.kind == "AD"):
            plastic.run(["undo", row.path], cwd=place)
        rows = {key(row.path): row.kind for row in plastic.status(place).rows}
        for rel in rels:
            prune(place, Path(place) / rel, rows)
    except plastic.Refusal:
        return


@kernel_refusal
def place(project, name, role):
    folder = plastic.trees_folder(project.root, project.facts)
    non_ascii([project.root, folder / name])
    if plastic.inside(folder, project.root):
        raise Refusal(f"the Trees folder {folder} is inside the main checkout {project.root}; "
                      f"Plastic refuses a workspace inside another")
    return folder / name, f"{plastic.branch_name(project.main).rstrip('/')}/{name}"


@kernel_refusal
def vacant(project, tree, branch):
    if os.path.lexists(tree) or plastic.record_file(tree).exists():
        raise Refusal(f"the tree {tree.as_posix()} already exists")
    if hooks.branch_exists(branch, project.root) and not spent(project, branch):
        raise Refusal(f"the branch {branch} already exists")


def spent(project, branch):
    # The sweep keeps a landed branch, as Plastic cannot delete one holding changesets; such a
    # branch is set aside so a later work can take its name.
    return bool(changesets(project.root, branch)) and landed(project, branch)


def set_aside(project, branch):
    if not spent(project, branch):
        raise Refusal(f"the branch {branch} already exists")
    number = head_row(changesets(project.root, branch), branch)[0]
    name = plastic.branch_name(branch)
    aside = f"{name.rsplit('/', 1)[-1]}-landed-{number}"
    plastic.cm(["branch", "rename", plastic.branch_spec(name), aside], cwd=project.root)
    return f"the landed branch {name} set aside as {name.rsplit('/', 1)[0]}/{aside}"


@kernel_refusal
def cut(project, name, trail, tree, branch):
    aside = set_aside(project, branch) if hooks.branch_exists(branch, project.root) else None
    here = plastic.where(project.root)
    record = plastic.TreeRecord(main=str(project.root), workspace=f"{project.root.name}-{name}",
                                path=str(tree), branch=branch,
                                parent=plastic.branch_name(here.branch),
                                repository=here.repository)
    hooks.cut(project.root, record, plastic.Deadline(hooks.CUT_SECONDS))
    if trail is not None:
        copy = tree / trail
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(project.root / trail, copy)
        check_in(tree, [copy], f"{name}: trail from G0")
    return aside


def changesets(root, branch, spec=None):
    name = plastic.branch_name(branch)
    lines = plastic.cm(["find", "changeset", f"where branch='{name[1:]}'",
                        "--format={changesetid} {parent} {date} {branch}",
                        f"--dateformat={DATE_FORMAT}", "--nototal", "on", "repository",
                        f"'{spec or repository(root)}'"], cwd=root)
    rows = []
    for line in lines:
        match = CHANGESET_ROW.fullmatch(line.strip())
        if match is None:
            raise Refusal(f"cm find changeset: unrecognised line: {line}")
        if plastic.branch_key(match[4]) == plastic.branch_key(name):
            rows.append((match[1], match[2], match[3]))
    return rows


def head_row(rows, branch):
    parents = {parent for _, parent, _ in rows}
    heads = [row for row in rows if row[0] not in parents]
    if len(heads) > 1:
        raise Refusal(f"cm find changeset: {len(heads)} head changesets on {branch}, not one")
    return heads[0] if heads else None


def drop(project, tree, branch):
    root = project.root

    def changesets_gone():
        for number, _, _ in sorted(changesets(root, branch), key=lambda row: -int(row[0])):
            plastic.run(["changeset", "delete", f"cs:{number}"], cwd=root)

    steps = (lambda: plastic.run(["workspace", "delete", str(tree)], cwd=root),
             lambda: hooks.delete_directory(Path(tree)),
             lambda: plastic.record_file(tree).unlink(missing_ok=True),
             lambda: plastic.handoff_file(tree).unlink(missing_ok=True),
             changesets_gone,
             lambda: plastic.run(["branch", "delete", plastic.branch_spec(branch)], cwd=root))
    for step in steps:
        try:
            step()
        except (plastic.Refusal, Refusal, OSError):
            pass


@kernel_refusal
def clear_copy(project, trail):
    root = project.root
    path = root / trail
    rows = {key(row.path): row.kind for row in plastic.status(root).rows}
    kind = rows.get(key(path))
    if kind is None:
        return
    if kind != "PR":
        plastic.cm(["undo", str(path)], cwd=root)
        if kind != "AD":
            return
    path.unlink(missing_ok=True)
    prune(root, path, rows)


@kernel_refusal
def pending(project, tree):
    return [row.text() for row in plastic.clean_read(tree).real]


@kernel_refusal
def pending_paths(project, tree):
    return [Path(os.path.relpath(row.path, tree)).as_posix()
            for row in plastic.clean_read(tree).real]


@kernel_refusal
def branch(project, folder):
    here = plastic.where(folder)
    return here.branch, plastic.branch_key(here.branch) == plastic.branch_key(project.main)


@kernel_refusal
def home(folder):
    main = plastic.main_checkout(folder)
    return next((place for place in (main, *main.parents) if (place / ".plastic").is_dir()), main)


def landing_module():
    if "landing" not in LOADED:
        spec = importlib.util.spec_from_file_location("harness_plastic_land",
                                                      PLUGIN / "scripts" / "land.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        LOADED["landing"] = module
    return LOADED["landing"]


@kernel_refusal
def land_tree(project, tree, branch, check):
    record = plastic.record_at(tree)
    if record is None:
        raise Refusal(f"no tree record at {plastic.record_file(Path(tree).resolve())}: the tree "
                      f"lands only where this plugin cut it")
    if plastic.branch_key(record.branch) != plastic.branch_key(branch):
        raise Refusal(f"the tree {tree} is recorded on {record.branch}, not {branch}")
    landed, _, failed = landing_module().land_tree(common.check_slot, Path(record.path), record,
                                                   project.main, check,
                                                   project.memory_rel.as_posix() + "/", None)
    if failed:
        raise common.Recorded(failed)
    return f"cs:{landed}"


@kernel_refusal
def tree_head(project, tree):
    return plastic.status(tree).changeset


def rewind(project, tree, head, files):
    try:
        for rel, text in files.items():
            path = Path(tree) / rel
            if text is None:
                path.unlink(missing_ok=True)
            else:
                common.write_text(path, text)
        if plastic.status(tree).changeset != head:
            check_in(tree, [Path(tree) / rel for rel in files], UNDONE)
            return
        unstage(project, tree, list(files))
    except (plastic.Refusal, Refusal, OSError):
        return


@kernel_refusal
def commit(project, tree, message, rels):
    if check_in(tree, [Path(tree) / rel for rel in rels], message) is None:
        raise Refusal(f"nothing pending to check in in {tree} under "
                      f"{', '.join(map(str, rels))}")


def changeset_row(root, number):
    lines = plastic.cm(["find", "changeset", f"where changesetid={number}",
                        "--format={changesetid} {parent} {date} {branch}",
                        f"--dateformat={DATE_FORMAT}", "--nototal", "on", "repository",
                        f"'{repository(root)}'"], cwd=root)
    rows = [CHANGESET_ROW.fullmatch(line.strip()) for line in lines]
    return next(((match[1], match[2], match[3], match[4]) for match in rows
                 if match and match[1] == str(number)), None)


def branch_base(root, branch):
    leaf = plastic.branch_name(branch).rsplit("/", 1)[-1]
    lines = plastic.cm(["find", "branch", f"where name='{leaf}'", "--format={name} {changeset}",
                        "--nototal", "on", "repository", f"'{repository(root)}'"], cwd=root)
    rows = [line.strip().rpartition(" ") for line in lines]
    return next((number for name, _, number in rows
                 if plastic.branch_key(name) == plastic.branch_key(branch)), None)


@kernel_refusal
def head(project, branch):
    found = head_row(changesets(project.root, branch), branch)
    if found is None:
        base = branch_base(project.root, branch)
        found = changeset_row(project.root, base) if base is not None else None
    if found is None:
        return None
    number, _, date = found[:3]
    return f"cs:{number}", int(datetime.datetime.fromisoformat(date).timestamp())


@kernel_refusal
def landed(project, branch):
    spec = plastic.branch_spec(branch)
    result = plastic.run(["merge", spec, f"--to={plastic.branch_spec(project.main)}",
                          "--machinereadable"], cwd=project.root)
    if result.returncode:
        if not hooks.branch_exists(branch, project.root):
            return False
        raise Refusal(f"cm merge {spec} --to failed: {plastic.said(result)}")
    lines = [line.rstrip("\r") for line in result.stdout.split("\n") if line.strip()]
    if not lines:
        raise Refusal(f"cm merge {spec} --to printed nothing in {project.root}")
    return plastic.Preview(spec, project.root, tuple(lines)).nothing


@kernel_refusal
def heads(project, branches):
    times, merged = {}, set()
    for branch in branches:
        found = head(project, branch)
        if found is not None:
            times[branch] = found[1]
        if landed(project, branch):
            merged.add(branch)
    return times, frozenset(merged)


def records(root, facts):
    try:
        folder = plastic.trees_folder(root, facts)
    except (plastic.Refusal, Refusal):
        return []
    found = []
    for file in sorted(folder.glob("*" + plastic.RECORD_SUFFIX)):
        try:
            record = plastic.load_record(file)
        except plastic.Refusal:
            continue
        if common.same_path(record.main, root):
            found.append(record)
    return found


@kernel_refusal
def trees(project):
    plastic.trees_folder(project.root, project.facts)
    return [common.Tree(Path(record.path), None, record.branch, None)
            for record in records(project.root, project.facts)]


@kernel_refusal
def keep_reason(project, tree):
    if plastic.record_at(tree.path) is None:
        return "no tree record"
    if not landed(project, tree.branch):
        return "not landed"
    if not tree.path.is_dir():
        return "folder missing"
    # A private item, such as a live session's .claude/scheduled_tasks.lock, does not keep the tree
    # from sweep's stop-sessions step; the removal after it still refuses any left (adr-0354).
    if (tree.path / ".plastic").exists() and any(
            row.kind != "PR" for row in plastic.clean_read(tree.path).real):
        return "uncommitted changes"
    return None


@kernel_refusal
def remove_tree(project, tree, retired=False):
    record = plastic.record_at(tree.path)
    if record is None:
        return "no tree record"
    try:
        hooks.remove(record, project.main, retired)
    except (plastic.Refusal, OSError) as refusal:
        return f"remove failed: {refusal}"
    return None


@contextlib.contextmanager
def handoff(project, tree):
    try:
        plastic.mark_handoff(tree)
    except OSError as error:
        raise Refusal(f"cannot mark the launch into {tree}: {error}") from None
    try:
        yield
    except BaseException:
        spend_handoff(project, tree)
        raise


def spend_handoff(project, tree):
    with contextlib.suppress(OSError):
        plastic.handoff_file(tree).unlink(missing_ok=True)


class MainView:
    def __init__(self, project):
        self.root = project.root
        read = plastic.status(project.root)
        head = plastic.branch_head(project.main, repository(project.root), project.root)
        if read.changeset != head:
            raise Refusal(f"the main checkout {project.root} is at cs:{read.changeset}, behind "
                          f"{project.main}'s head cs:{head}: update it to read the main branch")
        self.changeset = read.changeset
        self.pending = {key(row.path) for row in read.rows}
        self.private = [key(row.path) for row in read.rows if row.kind in ("PR", "AD")]

    def absent(self, path):
        wanted = key(path)
        return any(wanted == item or wanted.startswith(item.rstrip("\\/") + os.sep)
                   for item in self.private)

    @kernel_refusal
    def text(self, rel):
        path = self.root / rel
        if self.absent(path):
            return None
        if key(path) not in self.pending:
            return common.read_text(path) if path.is_file() else None
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder) / "base"
            if plastic.run(["cat", f"{path}#cs:{self.changeset}", f"--file={copy}"],
                           cwd=self.root).returncode or not copy.is_file():
                return None
            return copy.read_bytes().decode("utf-8", "replace").replace("\r\n", "\n")

    def folders(self, base):
        folder = self.root / base
        if not folder.is_dir():
            return []
        return sorted(path.name for path in folder.iterdir()
                      if path.is_dir() and not self.absent(path))

    def trails(self, base):
        import report
        found = []
        for rel in (report.trail_of(base, name) for name in self.folders(base)):
            try:
                text = self.text(rel)
            except Refusal:
                continue
            if text is not None:
                found.append((rel, text))
        return found

    def where(self, rel):
        return (self.root / rel).as_posix()


@kernel_refusal
def view(project):
    return MainView(project)


@kernel_refusal
def landing(project, name, rel):
    rows = changesets(project.root, project.main)
    parents = {number: parent for number, parent, _ in rows}
    found = head_row(rows, project.main)
    number = found[0] if found else None
    wanted = path_key(rel)
    while number is not None and parents.get(number, "-1") != "-1":
        parent = parents[number]
        changed = plastic.changed_paths(project.root, parent, number)
        if wanted in {path_key(path) for path in changed}:
            return f"cs:{number}"
        number = parent if parent in parents else None
    return None


def path_key(rel):
    return str(rel).replace("\\", "/").strip("/").casefold()


@kernel_refusal
def on_main(project, change):
    match = CHANGE_ID.fullmatch(change)
    if match is None:
        return False
    found = changeset_row(project.root, match[1])
    return found is not None and plastic.branch_key(found[3]) == plastic.branch_key(project.main)


def landing_call():
    return common.script_call(PLUGIN / "scripts" / "land.py")


@kernel_refusal
def contract(project, name, rule):
    if rule != "local":
        raise Refusal(f"Landing rule {rule} with System plastic: harness-plastic lands locally "
                      f"only")
    _, branch = place(project, name, "launch")
    return {"grant": "plastic", "landing": "plastic", "branch": branch, "land": landing_call(),
            "cm_page": CM_PAGE}


def memory_trees(root, facts):
    return [Path(record.path) for record in records(root, facts)]

