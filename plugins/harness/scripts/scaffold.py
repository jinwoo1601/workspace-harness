from __future__ import annotations

import argparse
import dataclasses
import datetime
import os
import re
import shutil
import stat
import sys
from pathlib import Path, PurePosixPath

import common
import kernel
import project
from common import Refusal

ROLE = "scaffold"
METADATA = (".git", ".plastic")


@dataclasses.dataclass(frozen=True)
class Plan:
    target: Path
    name: str
    system: str
    main: str
    files: tuple
    installs: tuple


def check_target(target):
    if target.exists() and not target.is_dir():
        raise Refusal(f"target {target}: not a folder")
    if (target / project.MANIFEST_REL).is_file():
        raise Refusal(f"target {target} holds {project.MANIFEST_REL.as_posix()}: an old consumer; "
                      f"move it to the new shape with migrate.py")
    held = sorted(entry.name for entry in target.iterdir()
                  if entry.name not in METADATA) if target.is_dir() else []
    if held:
        raise Refusal(f"target {target} holds {', '.join(held)}: scaffold writes only into a "
                      f"folder holding nothing but version-control metadata")


def domain_plugins(marketplace, names):
    plugins = []
    for name in dict.fromkeys(names):
        if name not in marketplace.domain_names:
            raise Refusal(f"plugin {name}: not a domain plugin the {project.MARKETPLACE} "
                          f"marketplace lists ({', '.join(marketplace.domain_names) or 'none'})")
        plugins.append(marketplace.plugin(name))
    return plugins


def memory_rel(value):
    rel = PurePosixPath(value.replace("\\", "/").rstrip("/"))
    if rel.is_absolute() or ".." in rel.parts or re.match(r"[A-Za-z]:", value) or not rel.parts:
        raise Refusal(f"slot Sessions / Memory {value!r}: not a relative folder inside the target")
    return rel


def check_git(target, main, fresh):
    if shutil.which("git") is None:
        raise Refusal("System git, but git is not found")
    if common.run_git(Path.cwd(), "check-ref-format", "--branch", main).returncode:
        raise Refusal(f"slot Version control / Main branch {main!r}: not a valid git branch name")
    if not fresh or not (target / ".git").exists():
        return
    if common.commit_of(target, "HEAD"):
        raise Refusal(f"target {target}: its git repository already has commits; scaffold makes "
                      f"only a first commit")
    branch = common.current_branch(target)
    if branch != main:
        raise Refusal(f"target {target}: its git repository is on {branch}, not the Main branch "
                      f"{main}")


def check_facts(target, facts, fresh=True, before=()):
    system = facts[common.SYSTEM]
    if system not in common.SYSTEMS:
        raise Refusal(f"slot Version control / System {system!r}: not one of "
                      f"{', '.join(common.SYSTEMS)}")
    if system == "git":
        check_git(target, facts[common.MAIN], fresh)
    if system == "plastic" and not (target / ".plastic").is_dir():
        raise Refusal(f"System plastic, but {target} is not a Plastic workspace (no .plastic "
                      f"folder); making one needs a server the human runs")
    faults = [text for _, text in common.slot_faults(facts) if text not in before]
    if faults:
        raise Refusal("; ".join(faults))
    return memory_rel(facts.get(common.MEMORY, ""))


def plan(target, answers, marketplace):
    check_target(target)
    plugins = domain_plugins(marketplace, answers.plugins or ())
    lines = project.layout(plugins)
    by_name = {plugin.name: plugin for plugin in plugins}
    by_name["harness"] = marketplace.plugin("harness")
    values, missing = project.resolve(lines, answers.slots, by_name)
    lacking = [key for key in ("name", "plugins", "development")
               if getattr(answers, key) is None]
    lacking += [project.key_text(line.key) for line in missing]
    if lacking:
        raise Refusal(f"the answers in {answers.path} lack {', '.join(lacking)}; nothing was "
                      f"written")
    unrooted = project.unrooted(values)
    if unrooted:
        raise Refusal(f"the answers in {answers.path}: {', '.join(unrooted)}: its "
                      f"{project.ROOT_MARK} names no file of one enabled plugin; give the path "
                      f"whole; nothing was written")
    known = {line.key for line in lines}
    unknown = [project.key_text(key) for key in answers.slots if key not in known]
    if unknown:
        raise Refusal(f"the answers in {answers.path} name slots the sections do not hold: "
                      f"{', '.join(unknown)}")
    facts = {key: common.slot_value(value.text) for key, value in values.items()}
    memory = check_facts(target, facts)
    system, main = facts[common.SYSTEM], facts[common.MAIN]
    one_checkout = facts[common.TREES] == project.ONE_CHECKOUT
    settings = project.plugin_settings(marketplace, plugins, answers.development, one_checkout)
    status = project.empty_status(answers.name, datetime.date.today())
    files = ((Path("CLAUDE.md"), f"# {answers.name}\n\n{project.render_sections(lines, values)}"),
             (project.SETTINGS_REL, project.dump_json(settings)),
             (project.KERNEL_REL, None),
             (Path(*memory.parts) / "STATUS.md", status))
    installs = project.install_commands(settings, marketplace, plugins, answers.development)
    return Plan(target, answers.name, system, main, files, tuple(installs))


def first_missing(path):
    top = None
    for folder in (path, *path.parents):
        if folder.exists():
            break
        top = folder
    return top


def remove(path):
    def retry(function, target, _error):
        os.chmod(target, stat.S_IWRITE)
        function(target)
    if path.is_dir() and not path.is_symlink():
        if sys.version_info >= (3, 12):
            shutil.rmtree(path, onexc=retry)
        else:
            shutil.rmtree(path, onerror=retry)
    elif path.exists() or path.is_symlink():
        os.chmod(path, stat.S_IWRITE)
        path.unlink()


def undo(target, made, before, index_before):
    if made is not None:
        remove(made)
        return
    for entry in target.iterdir():
        if entry.name not in before:
            remove(entry)
    index = target / ".git" / "index"
    if ".git" in before and (target / ".git").is_dir():
        if index_before is None:
            index.unlink(missing_ok=True)
        else:
            index.write_bytes(index_before)


def write(plan):
    target = plan.target
    made = first_missing(target)
    before = set() if made is not None else {entry.name for entry in target.iterdir()}
    index = target / ".git" / "index"
    index_before = index.read_bytes() if index.is_file() else None
    written = []
    try:
        target.mkdir(parents=True, exist_ok=True)
        for rel, text in plan.files:
            if text is None:
                kernel.write_copy(target)
            else:
                common.write_text(target / rel, text)
            written.append(rel)
        if plan.system != "git":
            return written, None
        if not (target / ".git").exists():
            common.git(target, "init", "-q", "-b", plan.main)
        common.git(target, "add", "--", *(rel.as_posix() for rel in written))
        common.git(target, "commit", "-q", "-m", f"{plan.name}: the harness scaffold")
        return written, common.git(target, "rev-parse", "--short", "HEAD")
    except (OSError, ValueError, Refusal) as error:
        undo(target, made, before, index_before)
        raise Refusal(f"{error}; everything scaffold wrote was removed and {target} is as it "
                      f"was") from None


def main():
    arguments = argparse.ArgumentParser(prog="scaffold.py", description="Write a new project "
                                        "from the agreed answers.")
    arguments.add_argument("--target", required=True, help="the new project's folder")
    arguments.add_argument("--answers", required=True, help="the answers JSON file")
    arguments.add_argument("--marketplace", help="the harness-base marketplace's folder "
                           "(default: found beside the plugin or in Claude Code's config)")
    args = arguments.parse_args()
    target = Path(os.path.abspath(args.target))
    answers = project.read_answers(args.answers)
    built = plan(target, answers, project.find_marketplace(args.marketplace))
    written, commit = write(built)
    for rel in written:
        common.say(ROLE, f"wrote {(target / rel).as_posix()}")
    if commit:
        common.say(ROLE, f"committed {commit} on {built.main}: the first commit, "
                         f"{len(written)} files")
    for line in project.install_lines(built.installs, target.as_posix()):
        common.say(ROLE, line)
    return 0


if __name__ == "__main__":
    sys.exit(common.guarded(ROLE, main))
