from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import common
import project
import scaffold
from common import Refusal

ROLE = "slot"
CLAUDE_MD = Path("CLAUDE.md")
MOVES = {common.SYSTEM: "a change of version control is a move of the project",
         common.MAIN: "a new main branch needs the repository's branch renamed with it",
         common.MEMORY: "a new memory folder needs STATUS, the dated notes and the items moved "
                        "with it"}


def checked_value(key, raw):
    value = common.slot_value(raw)
    if not value or "\n" in raw or "\r" in raw:
        raise Refusal(f"value {raw!r}: not a one-line slot value; nothing was changed")
    if project.ROOT_MARK in value:
        raise Refusal(f"value {raw!r}: its {project.ROOT_MARK} is not filled here; give the "
                      f"path whole; nothing was changed")
    if key in MOVES:
        raise Refusal(f"slot {project.key_text(key)}: {MOVES[key]}, not a slot change; nothing "
                      f"was changed")
    return value


def replaced(data, key, value):
    lines = data.decode("utf-8").split("\n")
    section = None
    for at, line in enumerate(lines):
        if line.startswith("#"):
            section = line[3:].strip() if line.startswith("## ") else None
            continue
        match = common.SLOT_LINE.fullmatch(line.rstrip())
        if section == key[0] and match and match[1].strip() == key[1]:
            lines[at] = f"- {match[1]}: {value}" + ("\r" if line.endswith("\r") else "")
            return "\n".join(lines).encode("utf-8")
    raise Refusal(f"no line {project.key_text(key)} in {CLAUDE_MD}")


def domain_names(settings):
    enabled = settings.get("enabledPlugins")
    if not isinstance(enabled, dict):
        return []
    return [key.rpartition("@")[0] for key, on in enabled.items()
            if on and key.endswith(f"@{project.MARKETPLACE}")
            and key != f"harness@{project.MARKETPLACE}"]


def settings_after(root, old, new, marketplace_path):
    was, now = old == project.ONE_CHECKOUT, new == project.ONE_CHECKOUT
    path = root / project.SETTINGS_REL
    if was == now or not path.is_file():
        return None
    settings = project.load_json(path)
    names = domain_names(settings)
    if not names:
        return None
    marketplace = project.find_marketplace(marketplace_path)
    fragments = [marketplace.plugin(name).in_place() for name in names
                 if marketplace.listed(name)]
    after = settings
    for fragment in filter(None, fragments):
        after = project.merge(after, fragment) if now else project.unmerge(after, fragment)
    return None if after == settings else project.dump_json(after).encode("utf-8")


def change(root, key, value, marketplace_path):
    facts = common.read_facts(root / CLAUDE_MD)
    if key not in facts.values:
        raise Refusal(f"no line {project.key_text(key)} in {facts.path}; nothing was changed")
    old = facts.values[key]
    if old == value:
        return old, {}
    after = {**facts.values, key: value}
    before = [text for _, text in common.slot_faults(facts.values)]
    scaffold.check_facts(root, after, fresh=False, before=before)
    files = {CLAUDE_MD: replaced((root / CLAUDE_MD).read_bytes(), key, value)}
    if key == common.TREES:
        settings = settings_after(root, old, value, marketplace_path)
        if settings is not None:
            files[project.SETTINGS_REL] = settings
    return old, files


def write(place, files, message):
    side = place.vc
    rels = list(files)
    if side is not None:
        side.gate(place, rels)
    before = {rel: (place.root / rel).read_bytes() for rel in rels}
    try:
        for rel, data in files.items():
            (place.root / rel).write_bytes(data)
        return side.record(place, rels, message) if side is not None else None
    except common.Recorded:
        raise
    except BaseException:
        for rel, data in before.items():
            (place.root / rel).write_bytes(data)
        if side is not None:
            side.unstage(place, place.root, rels)
        raise


def main():
    arguments = argparse.ArgumentParser(prog="slot.py", description="Change one slot's value in "
                                        "a project already on the harness, with the checks "
                                        "scaffold makes, and commit the change.")
    arguments.add_argument("--slot", required=True, help='the slot, as "<Section> / <Name>"')
    arguments.add_argument("--value", required=True, help="its new value")
    arguments.add_argument("--project", help="the project folder (default: here)")
    arguments.add_argument("--marketplace", help="the harness-base marketplace's folder "
                           "(default: found beside the plugin or in Claude Code's config)")
    args = arguments.parse_args()
    key = project.key_of(args.slot, "--slot")
    value = checked_value(key, args.value)
    place = common.open_project(Path(args.project or os.getcwd()), (common.SYSTEM,),
                                (common.MAIN,))
    shown = (place.root / CLAUDE_MD).as_posix()
    with common.landing_lock(place, ROLE, f"slot {project.key_text(key)}"):
        old, files = change(place.root, key, value, args.marketplace)
        committed = write(place, files, f"harness: slot {project.key_text(key)} is {value}") \
            if files else None
    if not files:
        common.say(ROLE, f"{project.key_text(key)} is already {value} in {shown}; nothing was "
                         f"changed")
        return 0
    common.say(ROLE, f"{project.key_text(key)}: {old} -> {value} in {shown}")
    for rel in files:
        if rel != CLAUDE_MD:
            common.say(ROLE, f"wrote {(place.root / rel).as_posix()}: the in-place settings "
                             f"follow Trees")
    if committed:
        common.say(ROLE, f"committed {committed} on {place.main}")
    return 0


if __name__ == "__main__":
    sys.exit(common.guarded(ROLE, main))
