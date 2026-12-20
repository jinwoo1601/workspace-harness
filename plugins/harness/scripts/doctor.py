import argparse
import dataclasses
import json
import os
import sys
from pathlib import Path

import common
import hooklib
import precommit

ROLE = "harness doctor"
PLUGIN = Path(__file__).resolve().parents[1]
KERNEL = Path("kernel") / "CONSTITUTION.md"
TEMPLATE = Path("templates") / "claude-md-sections.md"
MANIFEST = Path(".claude-plugin") / "plugin.json"
MARKET_MANIFEST = Path(".claude-plugin") / "marketplace.json"
DOMAIN_PREFIX = "harness-"
PLASTIC = "harness-plastic"


@dataclasses.dataclass(frozen=True)
class Context:
    project: hooklib.HarnessProject
    plugin: Path
    home: Path


def finding(what, fix):
    return f"{ROLE}: {what}. Fix: {fix}."


def claude_home():
    configured = os.environ.get("HARNESS_CLAUDE_HOME")
    return Path(configured) if configured else Path.home() / ".claude"


def read_json(path):
    try:
        document = json.loads(Path(path).read_bytes().decode("utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    return document if isinstance(document, dict) else None


def kernel_call(plugin):
    found = sorted((plugin / "scripts").glob("kernel*.py"))
    if found:
        return common.script_call(found[0])
    return "the kernel refresh call (scaffold-and-migrate's kernel)"


def kernel_copy(context):
    copy = context.project.place / hooklib.KERNEL_REL
    shipped = context.plugin / KERNEL
    try:
        wanted = shipped.read_bytes()
    except OSError:
        return []
    held = copy.read_bytes() if copy.is_file() else None
    if held == wanted:
        return []
    if held is not None and held.replace(b"\r\n", b"\n") == wanted:
        return [finding(f"the kernel copy {copy.as_posix()} differs from the plugin's "
                        f"{shipped.as_posix()} only in line endings (git's core.autocrlf "
                        "rewrites it at checkout, so a rewrite does not stick)",
                        f"add the line `{hooklib.KERNEL_REL.as_posix()} -text` to the "
                        "project's .gitattributes, commit it, then check the file out again "
                        f"or run {kernel_call(context.plugin)}")]
    state = "is absent" if held is None else f"differs from the plugin's {shipped.as_posix()}"
    return [finding(f"the kernel copy {copy.as_posix()} {state}", kernel_call(context.plugin))]


def market_of(plugin):
    parents = plugin.resolve().parents
    if len(parents) > 2 and parents[2].name == "cache":
        return parents[1].name
    return None


def plugin_version(folder):
    document = read_json(Path(folder) / MANIFEST)
    found = document.get("version") if document else None
    return found if isinstance(found, str) and found else None


def clone_version(home, market, name):
    known = read_json(home / "plugins" / "known_marketplaces.json") or {}
    entry = known.get(market)
    location = entry.get("installLocation") if isinstance(entry, dict) else None
    if not isinstance(location, str) or not location:
        return None
    listing = read_json(Path(location) / MARKET_MANIFEST) or {}
    plugins = listing.get("plugins")
    for item in plugins if isinstance(plugins, list) else ():
        if not isinstance(item, dict) or item.get("name") != name:
            continue
        source = item.get("source")
        if isinstance(source, str) and source.startswith("./"):
            found = plugin_version(Path(location) / source)
            if found:
                return found
        listed = item.get("version")
        return listed if isinstance(listed, str) and listed else None
    return None


def enabled(home, place):
    merged = {}
    for path in (home / "settings.json", place / ".claude" / "settings.json",
                 place / ".claude" / "settings.local.json"):
        document = read_json(path) or {}
        plugins = document.get("enabledPlugins")
        if isinstance(plugins, dict):
            merged.update(plugins)
    return {key for key, value in merged.items() if value is True and isinstance(key, str)}


def installed_version(home, key, project):
    document = read_json(home / "plugins" / "installed_plugins.json") or {}
    plugins = document.get("plugins")
    entries = plugins.get(key) if isinstance(plugins, dict) else None
    if not isinstance(entries, list):
        return None
    entries = [entry for entry in entries if isinstance(entry, dict)]

    def here(entry):
        folder = entry.get("projectPath")
        return isinstance(folder, str) and folder and any(
            common.same_path(folder, place) for place in (project.place, project.root))
    chosen = next((entry for entry in entries if here(entry)), None) or next(
        (entry for entry in entries if entry.get("scope") == "user"), None)
    found = chosen.get("version") if chosen else None
    return found if isinstance(found, str) and found else None


def behind(name, market, have, holds):
    return finding(f"the {name} plugin is at {have} and its marketplace {market} holds {holds}",
                   f"claude plugin marketplace update {market}, then claude plugin update "
                   f"{name}@{market}, then start a new session")


def versions(context, market, keys):
    found = []
    have, holds = plugin_version(context.plugin), clone_version(context.home, market, "harness")
    if have and holds and have != holds:
        found.append(behind("harness", market, have, holds))
    for key in sorted(keys):
        name, _, domain_market = key.rpartition("@")
        if not name.startswith(DOMAIN_PREFIX) or not domain_market:
            continue
        have = installed_version(context.home, key, context.project)
        holds = clone_version(context.home, domain_market, name)
        if have and holds and have != holds:
            found.append(behind(name, domain_market, have, holds))
    return found


def plugins(context):
    market = market_of(context.plugin)
    keys = enabled(context.home, context.project.place)
    found = versions(context, market, keys) if market is not None else []
    if context.project.system == "plastic" and not any(
            key.rpartition("@")[0] == PLASTIC for key in keys):
        market = market or next((key.rpartition("@")[2] for key in sorted(keys)
                                 if key.rpartition("@")[0] == "harness"), "<marketplace>")
        found.append(finding("System is plastic but the harness-plastic plugin is not enabled",
                             f"claude plugin install {PLASTIC}@{market} --scope project, then "
                             "start a new session"))
    return found


def template_slots(plugin):
    wanted, section = {}, None
    for line in common.read_text(plugin / TEMPLATE).split("\n"):
        if line.startswith("## "):
            section = line[3:].strip()
            wanted[section] = []
            continue
        match = common.SLOT_LINE.fullmatch(line.rstrip())
        if section is not None and match:
            wanted[section].append(match[1].strip())
    return wanted


def unfilled(value):
    value = value.strip()
    return not value or (value.startswith("<") and value.endswith(">"))


def sections(context):
    template = (context.plugin / TEMPLATE).as_posix()
    try:
        wanted = template_slots(context.plugin)
    except common.Refusal:
        return []
    path = context.project.facts.path
    if not path.is_file():
        return [finding(f"there is no CLAUDE.md at {path.as_posix()}, so the four sections are "
                        "missing", f'copy them from "{template}" and fill every slot')]
    try:
        text = common.read_text(path)
        values = common.read_facts(path).values
    except common.Refusal as refusal:
        return [finding(f"CLAUDE.md cannot be read: {refusal}", "save it as UTF-8 text")]
    present = hooklib.section_headers(text)
    found = []
    for section, slots in wanted.items():
        if section not in present:
            found.append(finding(f"the {section} section is missing from {path.as_posix()}",
                                 f'copy its ## {section} section from "{template}" and fill '
                                 "every slot"))
            continue
        for slot in slots:
            if (section, slot) not in values:
                state = "is missing"
            elif unfilled(values[(section, slot)]):
                state = "is empty"
            else:
                continue
            found.append(finding(f"the {section} slot {slot} {state} in {path.as_posix()}",
                                 f"fill it as {template} describes"))
    return found


def slot_rules(context):
    path = context.project.facts.path.as_posix()
    call = common.script_call(context.plugin / "scripts" / "slot.py")
    return [finding(f"{text} in {path}",
                    f'run {call} --slot "{key[0]} / {key[1]}" --value <a value the rule takes>')
            for key, text in common.slot_faults(context.project.facts.values)]


def pre_commit(context):
    if context.project.system != "git":
        return []
    directory = precommit.hooks_dir(context.project.place)
    if directory is None:
        return []
    path = directory / "pre-commit"
    install = f'{common.script_call(context.plugin / "scripts" / "precommit.py")} --install'
    state = precommit.hook_state(path)
    if state == "current":
        return []
    if state == "foreign":
        return [finding(f"{path.as_posix()} is a different pre-commit hook, so the secret "
                        "check does not run", f"join it with the check by hand, or move it "
                        f"aside and run {install}")]
    what = ("is not installed" if state == "missing" else
            "is stale (written by another plugin version or path)")
    return [finding(f"the pre-commit secret check {path.as_posix()} {what}",
                    f"run {install} in this project")]


def records(context):
    value = context.project.facts.values.get(common.MEMORY, "")
    path = context.project.place / value.replace("\\", "/").strip("/") / "STATUS.md"
    if unfilled(value) or not path.is_file():
        return []
    try:
        common.current_works(common.read_text(path), path.as_posix())
    except common.Refusal as refusal:
        return [finding(f"a STATUS line is not a work record or free text: {refusal}",
                        "a record is written only by the harness's calls; give the line back "
                        "its record form, or turn a 2.x started line into a record with the "
                        "record migration call, migrate_records.py")]
    return []


CHECKS = (kernel_copy, plugins, sections, slot_rules, pre_commit, records)


def findings(project, plugin=PLUGIN, home=None):
    context = Context(project, plugin, home or claude_home())
    found = []
    for check in CHECKS:
        try:
            found.extend(check(context))
        except Exception:
            continue
    return found


def hook(payload):
    project = hooklib.harness_project(hooklib.start_folder(payload))
    if project is None:
        return None
    return "\n".join(findings(project)) or None


def by_hand(folder):
    project = hooklib.harness_project(folder)
    if project is None:
        print(f"doctor: {Path(folder).resolve().as_posix()} is not a harness project (no "
              "CLAUDE.md section Docs, Version control, Verification or Sessions, and no "
              ".claude/rules/CONSTITUTION.md)")
        return 1
    found = findings(project)
    print("\n".join(found) if found else "doctor: PASS")
    return 1 if found else 0


def main(argv):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(prog="doctor.py")
    parser.add_argument("--hook", action="store_true")
    parser.add_argument("--project")
    args = parser.parse_args(argv[1:])
    if args.hook:
        return hooklib.run_hook(ROLE, hook, False)
    return by_hand(args.project or os.getcwd())


if __name__ == "__main__":
    sys.exit(main(sys.argv))
