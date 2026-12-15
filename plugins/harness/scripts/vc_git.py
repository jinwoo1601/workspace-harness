import contextlib
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

import common
from common import Refusal

CHANGE = r"[0-9a-f]{7,40}"
SESSION_RULE = None
FETCH_SECONDS = 60
PLUGIN = Path(__file__).resolve().parents[1]
HEADS = "refs/heads/"
TREES_EXCLUDE = "/.claude/worktrees/"
AGENT_LOCK = re.compile(r"claude agent \S+ \(pid (\d+)\)")


def main_checkout(folder):
    return folder


def short(change):
    return change[:7]


def gate(project, rels):
    branch = common.current_branch(project.root)
    if branch != project.main:
        raise Refusal(f"the main checkout {project.root} is on {branch or 'a detached HEAD'}, "
                      f"not {project.main}")
    paths = [str(rel) for rel in rels]
    if paths and common.git(project.root, "status", "--porcelain", "--", *paths).strip():
        raise Refusal(f"uncommitted changes in the main checkout under {', '.join(paths)}")


def record(project, rels, message):
    paths = [str(rel) for rel in rels]
    common.git(project.root, "add", "-A", "--", *paths)
    common.git(project.root, "commit", "-q", "-m", message, "--", *paths)
    try:
        return common.git(project.root, "rev-parse", "HEAD")[:7]
    except Refusal as refusal:
        raise common.Recorded(str(refusal)) from None


def unstage(project, place, rels):
    common.run_git(place, "reset", "-q", "--", *[str(rel) for rel in rels])


def place(project, name, role):
    trees = project.facts.need(common.TREES)
    if not common.native_trees("git", trees):
        raise Refusal(f"Trees {trees}: {role} makes native trees only")
    return project.root / ".claude" / "worktrees" / name, f"worktree-{name}"


def vacant(project, tree, branch):
    if tree.exists():
        raise Refusal(f"the tree {tree.as_posix()} already exists")
    if common.commit_of(project.root, f"{HEADS}{branch}") is not None:
        raise Refusal(f"the branch {branch} already exists")


def exclude_trees(project):
    exclude = Path(common.git(project.root, "rev-parse", "--path-format=absolute",
                              "--git-common-dir")) / "info" / "exclude"
    text = common.read_text(exclude) if exclude.is_file() else ""
    if TREES_EXCLUDE not in text.split("\n"):
        exclude.parent.mkdir(parents=True, exist_ok=True)
        joined = text if not text or text.endswith("\n") else text + "\n"
        exclude.write_bytes((joined + TREES_EXCLUDE + "\n").encode("utf-8"))


def cut(project, name, trail, tree, branch):
    exclude_trees(project)
    moved = None
    if project.facts.values.get(common.LANDING_RULE) == "forge" \
            and common.git(project.root, "remote").strip():
        with common.landing_lock(project, "cut", f"cut {name}"):
            taken, how = take_forge_main(project)
        if how != "already in":
            moved = f"{taken} taken into {project.main} ({how})"
    common.git(project.root, "worktree", "add", str(tree), "-b", branch, project.main)
    if trail is not None:
        copy = tree / trail
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(project.root / trail, copy)
        common.git(tree, "add", "--", str(trail))
        if common.run_git(tree, "diff", "--cached", "--quiet", "--", str(trail)).returncode:
            common.git(tree, "commit", "-q", "-m", f"{name}: trail from G0", "--", str(trail))
    return moved


def drop(project, tree, branch):
    common.run_git(project.root, "worktree", "remove", "--force", "--force", str(tree))
    common.run_git(project.root, "branch", "-D", branch)


def clear_copy(project, trail):
    state = common.git(project.root, "status", "--porcelain", "--", str(trail))
    if state.startswith("??"):
        (project.root / trail).unlink()
    elif state.strip():
        common.git(project.root, "restore", "--source=HEAD", "--staged", "--worktree", "--",
                   str(trail))


def refreshed(tree):
    common.run_git(tree, "update-index", "-q", "--refresh")


def pending(project, tree):
    refreshed(tree)
    found = common.git(tree, "status", "--porcelain").strip()
    return found.split("\n") if found else []


def pending_paths(project, tree):
    refreshed(tree)
    entries = common.git(tree, "status", "--porcelain", "-z", "--untracked-files=all").split("\0")
    paths = []
    while entries:
        entry = entries.pop(0)
        if not entry:
            continue
        paths.append(entry[3:])
        if entry[0] in "RC" and entries:
            paths.append(entries.pop(0))
    return paths


def branch(project, folder):
    name = common.current_branch(folder)
    return name, name is not None and name == project.main


def home(folder):
    inside = common.run_git(folder, "rev-parse", "--is-inside-work-tree")
    if inside.returncode == 0 and inside.stdout.strip() == "true":
        return common.find_root(folder)[0]
    return Path(folder)


def land_tree(project, tree, branch, check):
    import land
    return land.land_tree(project, tree, branch, check)[0]


def tree_head(project, tree):
    return common.git(tree, "rev-parse", "HEAD")


def rewind(project, tree, head, files):
    common.run_git(tree, "reset", "-q", "--hard", head)
    for rel, text in files.items():
        if text is None:
            (tree / rel).unlink(missing_ok=True)


def commit(project, tree, message, rels):
    paths = [str(rel) for rel in rels]
    common.git(tree, "add", "--", *paths)
    common.git(tree, "commit", "-q", "-m", message, "--", *paths)


def head(project, branch):
    sha = common.commit_of(project.root, f"{HEADS}{branch}")
    if sha is None:
        return None
    return sha[:7], int(common.git(project.root, "log", "-1", "--format=%ct", sha))


def landed(project, branch):
    return common.is_ancestor(project.root, f"{HEADS}{branch}", project.main)


def heads(project, branches):
    listed = common.git(project.root, "for-each-ref", "--format=%(refname) %(committerdate:unix)",
                        HEADS)
    times = {ref[len(HEADS):]: int(stamp)
             for ref, stamp in (line.rsplit(" ", 1) for line in listed.split("\n") if line)}
    merged = common.git(project.root, "branch", "--merged", f"{HEADS}{project.main}",
                        "--format=%(refname)")
    return times, frozenset(ref[len(HEADS):] for ref in merged.split("\n")
                            if ref.startswith(HEADS))


def trees(project):
    listed = common.worktrees(project.root)[1:]
    folder = project.root / ".claude" / "worktrees"
    known = {os.path.normcase(os.path.realpath(tree.path)) for tree in listed}
    left = [path for path in sorted(folder.iterdir()) if path.is_dir()
            and os.path.normcase(os.path.realpath(path)) not in known] if folder.is_dir() else []
    return listed + [leftover(project, path) for path in left]


def leftover(project, path):
    branch = f"worktree-{path.name}"
    head = common.commit_of(project.root, f"{HEADS}{branch}")
    return common.Tree(path, head, branch if head else None, None, listed=False)


def agent_pid(tree):
    match = AGENT_LOCK.fullmatch((tree.lock or "").strip())
    return int(match.group(1)) if match else None


def abandoned_agent(project, tree):
    pid = agent_pid(tree)
    if not (tree.listed and pid is not None
            and common.same_path(tree.path.parent, project.root / ".claude" / "worktrees")
            and common.process_gone(pid)):
        return False
    main = f"{HEADS}{project.main}"
    base = common.run_git(project.root, "merge-base", tree.head, main)
    if base.returncode:
        return False
    changed = common.git(project.root, "diff", "--name-only", "--no-renames", base.stdout.strip(),
                         tree.head)
    differs = common.git(project.root, "diff", "--name-only", "--no-renames", tree.head, main)
    return not set(changed.splitlines()) & set(differs.splitlines())


def keep_reason(project, tree):
    if not tree.listed and tree.branch is None:
        return f"not a tree git lists, and no branch worktree-{tree.path.name}"
    if not tree.listed and (tree.path / ".git").exists():
        return "not a tree git lists, but it holds a .git file: git worktree repair may restore it"
    if tree.head is None or not (common.is_ancestor(project.root, tree.head, project.main)
                                 or abandoned_agent(project, tree)):
        return "not landed"
    pid = agent_pid(tree)
    if pid is not None and not common.process_gone(pid):
        return f"the process its agent lock names, {pid}, still runs"
    if not tree.path.is_dir():
        return "folder missing"
    if tree.listed and common.git(tree.path, "status", "--porcelain").strip():
        return "uncommitted changes"
    return None


def long_form(path):
    full = os.path.abspath(path)
    if os.name != "nt" or full.startswith("\\\\?\\"):
        return full
    if full.startswith("\\\\.\\"):
        return "\\\\?\\" + full[4:]
    if full.startswith("\\\\"):
        return "\\\\?\\UNC\\" + full[2:]
    return "\\\\?\\" + full


def delete_folder(path):
    def writable(function, target, _error):
        os.chmod(target, stat.S_IWRITE)
        function(target)
    try:
        if sys.version_info >= (3, 12):
            shutil.rmtree(long_form(path), onexc=writable)
        else:
            shutil.rmtree(long_form(path), onerror=writable)
    except OSError as error:
        return f"remove failed: {error.strerror or error}"
    return None


def retire_reason(tree):
    if not tree.listed:
        return ("not a tree git lists: its folder may hold work that only git worktree repair "
                "restores")
    pid = agent_pid(tree)
    if pid is not None and not common.process_gone(pid):
        return f"the process its agent lock names, {pid}, still runs"
    return None


def remove_tree(project, tree, retired=False):
    reason = retire_reason(tree) if retired else None
    if reason is not None:
        return reason
    reason = remove_folder(project, tree)
    if reason is None and tree.branch == f"worktree-{tree.path.name}" \
            and common.is_ancestor(project.root, f"{HEADS}{tree.branch}", project.main):
        common.run_git(project.root, "branch", "-D", tree.branch)
    return reason


def remove_folder(project, tree):
    if not tree.listed:
        return delete_folder(tree.path)
    if tree.lock is not None:
        common.run_git(project.root, "worktree", "unlock", str(tree.path))
    if not tree.path.exists():
        common.run_git(project.root, "worktree", "prune")
        if not any(common.same_path(listed.path, tree.path)
                   for listed in common.worktrees(project.root)):
            return None
    removed = common.run_git(project.root, "worktree", "remove", str(tree.path))
    if removed.returncode == 0:
        return None
    if tree.lock is not None:
        reason = ["--reason", tree.lock] if tree.lock else []
        common.run_git(project.root, "worktree", "lock", *reason, str(tree.path))
    return f"remove failed: {common.last_line(removed.stderr, removed.stdout)}"


def handoff(project, tree):
    return contextlib.nullcontext()


def spend_handoff(project, tree):
    return None


def view(project):
    import report
    return report.GitView(project.root, f"{HEADS}{project.main}", project.main)


def landing(project, name, rel):
    # A landing merges main into the branch and fast-forwards main, so no commit shows which one
    # main moved to; land's memory commit names it.
    prefix = common.LANDED_SUBJECT.format(name=name, change="")
    subject = re.compile(re.escape(prefix) + f"({CHANGE})")
    subjects = common.git(project.root, "log", "--format=%s", "--fixed-strings",
                          f"--grep={prefix}", f"{HEADS}{project.main}")
    found = next((match[1] for match in map(subject.fullmatch, subjects.splitlines()) if match),
                 None)
    return common.commit_of(project.root, found) if found else None


def on_main(project, change):
    return common.commit_of(project.root, change) is not None \
        and common.is_ancestor(project.root, change, project.main)


def main_config(project, key):
    found = common.run_git(project.root, "config", "--get", f"branch.{project.main}.{key}")
    return found.stdout.strip() if found.returncode == 0 else ""


def remote_of(project):
    configured = main_config(project, "remote")
    if configured not in ("", "."):
        return configured
    names = common.git(project.root, "remote").split()
    if not names:
        raise Refusal(f"no remote in {project.root}: the forge's {project.main} cannot be taken "
                      f"in")
    return "origin" if "origin" in names else names[0]


def forge_of(project):
    merge = main_config(project, "merge") if main_config(project, "remote") != "." else ""
    tracked = re.sub(r"^(refs/)?heads/", "", merge)
    return remote_of(project), project.main if not tracked or tracked.startswith("refs/") \
        else tracked


IN_PROGRESS = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply")


def fetch(project, remote, branch, tracking):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    with tempfile.TemporaryFile() as out:
        try:
            result = subprocess.run(["git", "-C", str(project.root), "-c",
                                     "credential.interactive=false", "fetch", "-q", remote,
                                     f"+{HEADS}{branch}:{tracking}"], stdin=subprocess.DEVNULL,
                                    stdout=out, stderr=subprocess.STDOUT, env=env,
                                    timeout=FETCH_SECONDS)
        except subprocess.TimeoutExpired:
            raise Refusal(f"git fetch {remote} {branch} took over {FETCH_SECONDS} s") from None
        out.seek(0)
        text = out.read().decode("utf-8", "replace")
    if result.returncode:
        raise Refusal(f"git fetch {remote} {branch} failed: {common.last_line(text)}")


def take_forge_main(project):
    remote, branch = forge_of(project)
    tracking = f"refs/remotes/{remote}/{branch}"
    taken = f"{remote}/{branch}"
    git_dir = Path(common.git(project.root, "rev-parse", "--absolute-git-dir"))
    busy = [name for name in IN_PROGRESS if (git_dir / name).exists()]
    if busy:
        raise Refusal(f"the main checkout {project.root} has an operation in progress ({busy[0]}); "
                      f"{taken} is taken in once it is concluded")
    fetch(project, remote, branch, tracking)
    if common.is_ancestor(project.root, tracking, project.main):
        return taken, "already in"
    before = common.git(project.root, "rev-parse", "HEAD")
    merged = common.run_git(project.root, "merge", "-q", "--ff", "--no-edit", tracking)
    if merged.returncode:
        if common.commit_of(project.root, "MERGE_HEAD") is not None:
            aborted = common.run_git(project.root, "merge", "--abort")
            if aborted.returncode:
                raise Refusal(f"taking {taken} into {project.main} failed and git merge --abort "
                              f"failed: {common.last_line(aborted.stderr, aborted.stdout)}; the "
                              f"main checkout {project.root} holds a half merge")
        raise Refusal(f"taking {taken} into {project.main} failed: "
                      f"{common.last_line(merged.stderr, merged.stdout)}; {project.main} is left "
                      f"at {short(before)}")
    after = common.git(project.root, "rev-parse", "HEAD")
    if after == common.git(project.root, "rev-parse", tracking):
        return taken, "fast-forward"
    return taken, f"merge {short(after)}"


def push_command(project):
    remote, branch = forge_of(project)
    target = project.main if branch == project.main else f"{project.main}:{branch}"
    return f'git -C "{project.root.as_posix()}" push {remote} {target}'


def landing_call():
    return common.script_call(PLUGIN / "scripts" / "land.py")


def contract(project, name, rule):
    return {"grant": "git", "landing": rule, "branch": f"worktree-{name}", "land": landing_call()}


def memory_trees(root, facts):
    return [tree.path for tree in common.worktrees(root)]
