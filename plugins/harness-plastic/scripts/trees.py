import json
import os
import re
import shutil
import stat
import sys
import time
from pathlib import Path

import plastic
from plastic import Refusal, TreeRecord

PREFIX = "harness-plastic trees: "
PLAIN_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
PROBE_SUFFIX = ".held-probe"
CUT_SECONDS = 1200
ROLLBACK_SECONDS = 60


class CutFailed(Exception):
    pass


def payload_of(data):
    try:
        document = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        document = None
    if not isinstance(document, dict):
        raise Refusal("the hook input is not a JSON object")
    return document


def plan(payload, deadline):
    cwd, name = payload.get("cwd"), payload.get("name")
    if not isinstance(cwd, str) or not cwd or not Path(cwd).is_dir():
        raise Refusal("the hook input's cwd is missing or names no folder")
    if not isinstance(name, str) or not PLAIN_NAME.fullmatch(name):
        raise Refusal("the hook input's name is missing or not a plain name")
    requester = Path(cwd).resolve()
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or cwd).resolve()
    main = plastic.main_checkout(requester, project)
    trees = plastic.trees_folder(main, plastic.read_facts(main / "CLAUDE.md"))
    if shutil.which("cm") is None:
        raise Refusal("cm not found on PATH; nothing was made")
    try:
        here = plastic.where(requester, deadline.timeout(plastic.READ_SECONDS))
    except Refusal as refusal:
        raise Refusal(f"{requester} is not a Plastic workspace: {refusal}") from None
    if plastic.inside(trees, main):
        raise Refusal(f"the Trees folder {trees} is inside the main checkout {main}; Plastic "
                      "refuses a workspace inside another")
    path = trees / name
    branch = f"{plastic.branch_name(here.branch).rstrip('/')}/{name}"
    if os.path.lexists(path) or plastic.record_file(path).exists():
        record = reused(path, main, f"{main.name}-{name}", branch)
        if plastic.take_handoff(path):
            return requester, record, True
        working = plastic.sessions_in(path, payload.get("session_id"))
        if working is None:
            raise Refusal(f"the session list is unavailable, so no session working in {path} "
                          "can be ruled out")
        if working:
            raise Refusal(f"session {', '.join(working)} works in {path}; a second session "
                          "there would put two writers in one tree")
        return requester, record, True
    if branch_exists(branch, requester, deadline.timeout(plastic.READ_SECONDS)):
        raise Refusal(f"the tree's branch {branch} already exists")
    return requester, TreeRecord(main=str(main), workspace=f"{main.name}-{name}", path=str(path),
                                 branch=branch, parent=plastic.branch_name(here.branch),
                                 repository=here.repository), False


def reused(path, main, workspace, branch):
    record = plastic.record_at(path)
    if record is None:
        raise Refusal(f"the tree's path {path} already exists, with no tree record beside it")
    if os.path.normcase(str(Path(record.main).resolve())) != os.path.normcase(str(main)):
        why = f"names the main checkout {record.main}, not {main}"
    elif record.workspace != workspace:
        why = f"names the workspace {record.workspace}, not {workspace}"
    elif plastic.branch_key(record.branch) != plastic.branch_key(branch):
        why = f"names the branch {record.branch}, not {branch}"
    elif not path.is_dir():
        why = "names a tree whose folder is missing"
    else:
        return record
    raise Refusal(f"the tree's path {path} already exists, and its record {record.file} {why}")


def branch_exists(branch, cwd, timeout=plastic.READ_SECONDS):
    leaf = branch.rsplit("/", 1)[-1]
    found = plastic.cm(["find", "branch", f"where name='{leaf}'", "--nototal", "--format={name}"],
                       cwd=cwd, timeout=timeout)
    return any(plastic.branch_key(line) == plastic.branch_key(branch) for line in found)


def cut(requester, record, deadline):
    spec = plastic.branch_spec(record.branch)
    comment = f"-c=harness-plastic: the tree {record.workspace}"
    steps = (("branch", ["branch", "create", spec, comment], plastic.READ_SECONDS),
             ("workspace", ["workspace", "create", record.workspace, record.path,
                            f"rep:{record.repository}"], plastic.READ_SECONDS),
             ("switch", ["switch", spec, f"--workspace={record.path}"], CUT_SECONDS))
    made = []
    try:
        Path(record.path).parent.mkdir(parents=True, exist_ok=True)
        for made_thing, args, most in steps:
            timeout = deadline.timeout(most)
            made.append(made_thing)
            plastic.cm(args, cwd=requester, timeout=timeout)
        record.save()
    except (Refusal, OSError) as failure:
        left = roll_back(requester, record, made)
        raise CutFailed(f"the cut failed and was undone: {failure}"
                        + (f"; left behind: {', '.join(left)}" if left else "")) from None


def roll_back(requester, record, made):
    path = Path(record.path)
    undo = []
    if "workspace" in made:
        undo.append(lambda: plastic.run(["workspace", "delete", record.path], cwd=requester,
                                        timeout=ROLLBACK_SECONDS))
    if "branch" in made:
        undo.append(lambda: plastic.run(["branch", "delete", plastic.branch_spec(record.branch)],
                                        cwd=requester, timeout=ROLLBACK_SECONDS))
    undo += [lambda: delete_directory(path), lambda: record.file.unlink(missing_ok=True)]
    for step in undo:
        try:
            step()
        except (Refusal, OSError):
            pass
    left = [str(found) for found in (path, record.file) if os.path.lexists(found)]
    try:
        if "workspace" in made and registered(path, ROLLBACK_SECONDS):
            left.append(f"the workspace registration {path}")
        if "branch" in made and branch_exists(record.branch, requester, ROLLBACK_SECONDS):
            left.append(record.branch)
    except Refusal as refusal:
        left.append(f"{record.branch} and {path}'s registration (not read back: {refusal})")
    return left


def registered(path, timeout=plastic.READ_SECONDS):
    key = " " + os.path.normcase(os.path.normpath(path))
    return any(os.path.normcase(line.strip()).endswith(key)
               for line in plastic.cm(["workspace", "list"], timeout=timeout))


def held(path):
    probe = path.with_name(path.name + PROBE_SUFFIX)
    try:
        os.rename(path, probe)
    except OSError:
        return True
    for _ in range(20):
        try:
            os.rename(probe, path)
            return False
        except OSError:
            time.sleep(0.25)
    raise Refusal(f"the held probe left the tree at {probe}; rename it back to {path}")


def delete_directory(path):
    errors = []

    def retry(function, target, _error):
        try:
            os.chmod(target, stat.S_IWRITE)
            function(target)
        except OSError as error:
            errors.append(str(error))

    if path.exists() and sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=retry)
    elif path.exists():
        shutil.rmtree(path, onerror=retry)
    if path.exists():
        raise Refusal(f"the directory {path} was not wholly deleted: {'; '.join(errors[:3])}; "
                      "a rerun finishes it")


def remove(record, main_branch, retired=False):
    path, main = Path(record.path), Path(record.main)
    tracked = (path / ".plastic").exists() or registered(path)
    if path.exists():
        plastic.on_main(main, main_branch)
        if not retired and not plastic.preview(plastic.branch_spec(record.branch),
                                               main).nothing:
            raise Refusal(f"{plastic.branch_spec(record.branch)} has not landed on "
                          f"{plastic.branch_name(main_branch)}")
        if tracked:
            real = plastic.clean_read(path).real
            if real:
                raise Refusal("pending changes: " + ", ".join(row.text() for row in real))
        if held(path):
            raise Refusal(f"a running program holds {path}")
    if tracked:
        plastic.cm(["workspace", "delete", str(path)])
    delete_directory(path)
    record.file.unlink(missing_ok=True)
    plastic.handoff_file(path).unlink(missing_ok=True)


def main_branch_of(record):
    return plastic.read_facts(Path(record.main) / "CLAUDE.md").need(plastic.MAIN)


def create(data):
    deadline = plastic.Deadline(CUT_SECONDS)
    try:
        requester, record, reuse = plan(payload_of(data), deadline)
    except Refusal as refusal:
        print(PREFIX + str(refusal), file=sys.stderr)
        return 2
    if reuse:
        print(record.path)
        return 0
    try:
        cut(requester, record, deadline)
    except CutFailed as failure:
        print(PREFIX + str(failure), file=sys.stderr)
        return 1
    print(record.path)
    return 0


def removal_record(data):
    payload = payload_of(data)
    given = payload.get("worktree_path") or payload.get("path")
    if not isinstance(given, str) or not given:
        raise Refusal("the hook input names no worktree_path")
    record = plastic.record_at(given)
    if record is None:
        raise Refusal(f"no tree record at {plastic.record_file(Path(given).resolve())}; "
                      "this plugin did not make that tree")
    return record


def remove_event(data):
    try:
        record = removal_record(data)
    except Refusal as refusal:
        print(PREFIX + str(refusal), file=sys.stderr)
        return 1
    try:
        remove(record, main_branch_of(record))
    except Refusal as refusal:
        print(PREFIX + f"kept {record.path}: {refusal}", file=sys.stderr)
        return 1
    print(f"removed {record.path}")
    return 0


EVENTS = {"create": create, "remove": remove_event}


def main(argv):
    if len(argv) != 2 or argv[1] not in EVENTS:
        print(PREFIX + "usage: trees.py create|remove, with the hook input on stdin",
              file=sys.stderr)
        return 2
    return EVENTS[argv[1]](sys.stdin.buffer.read())


if __name__ == "__main__":
    sys.exit(main(sys.argv))
