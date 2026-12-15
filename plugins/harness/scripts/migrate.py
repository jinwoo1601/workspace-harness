from __future__ import annotations

import argparse
import contextlib
import dataclasses
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path, PurePosixPath

import common
import kernel
import land
import project
import vc
import write
from common import Refusal

ROLE = "migrate"
START = "<!-- harness:managed:start -->"
END = "<!-- harness:managed:end -->"
CLAUDE_MD = "CLAUDE.md"
CLAUDE_DIR = ".claude"
BINDINGS = ".claude/bindings"
MANIFEST = project.MANIFEST_REL.as_posix()
SETTINGS = project.SETTINGS_REL.as_posix()
LOCAL_SETTINGS = project.LOCAL_SETTINGS_REL.as_posix()
KERNEL = project.KERNEL_REL.as_posix()
PROTECTED = (MANIFEST, SETTINGS, LOCAL_SETTINGS, KERNEL)
ARCHIVE = "{}.harness-pre-migrate-{}.zip"
TREE_NAME = "harness-migration"
ATTRIBUTES = ".gitattributes"
KERNEL_ATTRIBUTE = f"{KERNEL} -text"
PACK_PLUGINS = {"unity": "harness-unity", "vc-plastic": "harness-plastic",
                "playtest": "harness-playtest"}
NO_PLUGIN = "nothing (its skills are the builder's now, or deleted)"
UNLISTED = "nothing (the marketplace does not list the plugin that replaced it)"
OLD_HOOK = re.compile(r"\.claude/(?:references/|harness\.json)")
OLD_SCRIPT = re.compile(r"(?<![\w.-])(?:harness|hub|run_tests)\.py\b")
OLD_PATH = re.compile(r"\.claude/references/|refs/harness/pre-upgrade/"
                      r"|(?<![\w./-])(?:\./)?(?:core|packs)/\*\*")
PLATFORM_CHECK = "harness platform check:"
BOLD_KEYED = re.compile(r"- \*\*`([^`]+)`(.*?)\*\*(.*)")
DEFERRED_ROW = re.compile(r"- \*\*([^*]+)\*\*(.*)")
DEFERRED_FIELDS = re.compile(r"\s*·\s*([A-Z][A-Z-]*)\s*·\s*([^·]+?)\s*·\s*v(\d{4}-\d{2}-\d{2})\s+"
                             r"[—–-]\s+(.+)")
NONE_ROW = re.compile(r"- None\b(?![*-])")
CURRENT = "## Current"
DEFERRED = "## Deferred"
TRAIL_FOLDER = "2.0 keeps a folder per topic or work for its trail"
PERMISSION_LISTS = ("allow", "deny", "ask")
PAST = {"remove": "removed", "add": "added"}
SPAN = re.compile(r"`([^`]+)`")
NONE_HEAD = re.compile(r"none\b")
FIELD = re.compile(r"- ([A-Z][^:`]{0,60}?):\s*(.*)")
COMMAND = re.compile(r"Command \d+[a-z]?")
DASH = " — "
DEVELOPMENT = "development"
UNMAPPED = "no old binding maps to it"
MISSING = object()


@dataclasses.dataclass(frozen=True)
class Field:
    name: str | None
    text: str


@dataclasses.dataclass(frozen=True)
class Binding:
    key: str
    file: str
    fields: tuple

    def field(self, name):
        return next((field for field in self.fields if field.name == name), None)

    @property
    def bare(self):
        return next((field for field in self.fields if field.name is None), None)

    def source(self, name):
        return f"{self.file} {self.key} / {name}"

    @property
    def where(self):
        return f"{self.file} ## {self.key}"


@dataclasses.dataclass(frozen=True)
class Reading:
    value: str | None
    note: str


def read_bindings(path, rel):
    sections = {}
    key = None
    comment = False
    for raw in common.read_text(path).split("\n"):
        line = raw.rstrip()
        if comment or line.lstrip().startswith("<!--"):
            comment = "-->" not in line
            continue
        if line.startswith("#"):
            key = line[3:].strip() if line.startswith("## ") else None
            if key is not None:
                sections.setdefault(key, [])
            continue
        if key is None or not line.strip():
            continue
        fields = sections[key]
        if line.startswith("- "):
            match = FIELD.fullmatch(line)
            fields.append(Field(match[1].strip(), match[2].strip()) if match
                          else Field(None, line[2:].strip()))
        elif line[:1] in (" ", "\t") and fields:
            fields[-1] = Field(fields[-1].name, f"{fields[-1].text} {line.strip()}")
    return {name: Binding(name, rel, tuple(fields)) for name, fields in sections.items()}


def head(text):
    return text.split(DASH, 1)[0].strip()


def path_of(text):
    first = head(text)
    if NONE_HEAD.match(first):
        return "none"
    span = SPAN.match(first)
    if span:
        return span[1].strip()
    return first if first and not re.search(r"\s", first) else None


def requirements_of(text):
    value = path_of(text)
    if value is None or value == "none":
        return value
    folder = value[:-len("requirements.md")] if value.endswith("/requirements.md") else None
    if folder is not None and common.PLACEHOLDER.search(folder.rstrip("/").rsplit("/", 1)[-1]):
        value = folder
    return value.replace("<feature>", "<work>")


def docs_folder(name, read):
    field_rule = one_field(name, read)

    def rule(binding):
        reading = field_rule(binding)
        if reading.value is None:
            return reading
        if reading.value == "none":
            return Reading(None, f"the bindings say none, and {TRAIL_FOLDER}")
        value = reading.value.replace("\\", "/")
        last = value.rstrip("/").rsplit("/", 1)[-1]
        suffix = re.search(r"\.[A-Za-z0-9]+$", last.split(">")[-1])
        if value.endswith("/") or suffix is None:
            return reading
        if not common.PLACEHOLDER.search(last):
            return Reading(None, f"the bindings name the file {value}, and {TRAIL_FOLDER}")
        return Reading(value[:-len(suffix[0])] + "/",
                       f"{reading.note}, its 1.x file {value} made a folder")
    return rule


def system_of(text):
    word = re.match(r"[A-Za-z]+", head(text))
    value = word[0].lower() if word else ""
    return value if value in ("git", "plastic", "none") else None


def none_only(text):
    return "none" if head(text) == "none" else None


def command_of(text):
    span = SPAN.match(head(text))
    return span[1].strip() if span else None


def head_of(text):
    return head(text) or None


def memory_of(text):
    return "memory/" if "memory/STATUS.md" in text else None


def asked(text):
    return Reading(None, f"the bindings say: {text}")


def one_field(name, read):
    def rule(binding):
        field = binding.field(name)
        if field is None:
            return Reading(None, f"no {name} field in {binding.where}")
        value = read(field.text)
        return asked(field.text) if value is None else Reading(value, binding.source(name))
    return rule


def full_check(binding):
    commands = [field for field in binding.fields if field.name and COMMAND.fullmatch(field.name)]
    if commands:
        fallback = binding.field("Fallback")
        if fallback is not None and not NONE_HEAD.match(head(fallback.text)):
            return asked(f"Fallback: {fallback.text}")
        for field in commands:
            spans = SPAN.findall(head(field.text))
            if len(spans) > 1 or any(common.PLACEHOLDER.search(span) for span in spans):
                return asked(f"{field.name}: {field.text}")
        spans = [command_of(field.text) for field in commands]
        failed = next((field for field, span in zip(commands, spans) if span is None), None)
        if failed is not None:
            return asked(f"{failed.name}: {failed.text}")
        return Reading(" && ".join(spans),
                       binding.source(", ".join(field.name for field in commands)))
    bare = binding.bare
    if bare is None:
        return Reading(None, f"no Command field and no bare line in {binding.where}")
    if NONE_HEAD.match(head(bare.text)):
        return Reading("none", binding.source("the bare line"))
    return asked(bare.text)


def trees_of(binding):
    bare = binding.bare
    if bare is not None and NONE_HEAD.match(head(bare.text)):
        return Reading(project.ONE_CHECKOUT, binding.source("the bare line"))
    location = binding.field("Location")
    if location is not None:
        span = SPAN.search(head(location.text))
        return Reading(span[1].strip(), binding.source("Location")) if span \
            else asked(location.text)
    if bare is not None:
        return asked(bare.text)
    return Reading(None, f"no Location field and no bare line in {binding.where}")


SLOT_MAP = {
    common.DESIGN_DOCS: ("process-docs", docs_folder("Design docs", path_of)),
    common.REQUIREMENTS: ("process-docs", docs_folder("Feature docs", requirements_of)),
    ("Docs", "Product docs"): ("product-docs", one_field("Location", path_of)),
    common.SYSTEM: ("vc", one_field("System", system_of)),
    common.MAIN: ("vc", one_field("Main branch", path_of)),
    common.LANDING_RULE: ("vc", one_field("Merge procedure", none_only)),
    common.WHO_MERGES: ("vc", one_field("Merge procedure", none_only)),
    ("Verification", "Fast check"): ("verification", one_field("Targeted", command_of)),
    common.FULL_CHECK: ("verification", full_check),
    ("Verification", "Human check"): ("verification",
                                      one_field("Human-only verification", head_of)),
    common.MEMORY: ("board", one_field("Mechanism", memory_of)),
    common.TREES: ("trees", trees_of),
}


@dataclasses.dataclass(frozen=True)
class Manifest:
    packs: tuple
    ledger: dict
    bindings: dict


def read_manifest(root):
    path = root / project.MANIFEST_REL
    data = project.load_json(path)
    for name in ("files", "bindings"):
        value = data.get(name)
        if not isinstance(value, dict):
            raise Refusal(f"{path}: {name}: not an object")
        bad = next((key for key, item in value.items() if not isinstance(item, str)), None)
        if bad is not None:
            raise Refusal(f"{path}: {name}: {bad!r}: not a string")
    packs = data.get("packs") or {}
    if not isinstance(packs, (dict, list)) or not all(isinstance(name, str) for name in packs):
        raise Refusal(f"{path}: packs: not an object or a list of pack names")
    return Manifest(tuple(packs), data["files"], data["bindings"])


def read_slots(root, manifest, blockers):
    parsed = {}
    readings = {}
    for slot, (key, rule) in SLOT_MAP.items():
        pack = manifest.bindings.get(key)
        if pack is None:
            readings[slot] = Reading(None, f"no {key} binding in {MANIFEST}")
            continue
        rel = f"{BINDINGS}/{pack}.md"
        if rel not in parsed:
            if not (root / rel).is_file():
                parsed[rel] = f"no {rel}"
            else:
                try:
                    parsed[rel] = read_bindings(root / rel, rel)
                except Refusal as refusal:
                    blockers.append(str(refusal))
                    parsed[rel] = str(refusal)
        sections = parsed[rel]
        if isinstance(sections, str):
            readings[slot] = Reading(None, sections)
        elif key not in sections:
            readings[slot] = Reading(None, f"no ## {key} section in {rel}")
        else:
            readings[slot] = rule(sections[key])
    return readings


@dataclasses.dataclass(frozen=True)
class Keep:
    rel: str
    reason: str


def ledger_hash(path):
    try:
        data = path.read_bytes()
    except OSError as error:
        raise Refusal(f"cannot read {path}: {error.strerror or error}") from None
    lf = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return "sha256:" + hashlib.sha256(lf).hexdigest()


def in_bindings(rel):
    return rel == BINDINGS or rel.startswith(BINDINGS + "/")


def ancestors(rel):
    return {parent.as_posix() for parent in PurePosixPath(rel).parents if parent.parts}


def classify(root, ledger):
    composed = {}
    keeps = []
    for rel, recorded in ledger.items():
        pure = PurePosixPath(rel)
        if rel == CLAUDE_MD or rel in PROTECTED or in_bindings(rel):
            continue
        if pure.is_absolute() or ".." in pure.parts or pure.parts[:1] != (CLAUDE_DIR,):
            keeps.append(Keep(rel, "outside .claude/"))
        else:
            composed[rel] = recorded
    wanted = {BINDINGS}.union(*(ancestors(rel) for rel in (*composed, *PROTECTED, BINDINGS)))
    removals = []
    tree = {}
    for folder, dirnames, filenames in os.walk(root / CLAUDE_DIR):
        here = Path(folder).relative_to(root).as_posix()
        descend = []
        for name in sorted(dirnames):
            rel = f"{here}/{name}"
            if rel in wanted or in_bindings(rel):
                descend.append(name)
            else:
                keeps.append(Keep(rel + "/", "not composed by the harness"))
        files = [f"{here}/{name}" for name in sorted(filenames)]
        tree[here] = (files, [f"{here}/{name}" for name in sorted(dirnames)])
        dirnames[:] = descend
        for rel in files:
            if in_bindings(rel) or rel == MANIFEST:
                removals.append(rel)
            elif rel == LOCAL_SETTINGS:
                keeps.append(Keep(rel, "never touched"))
            elif rel in (SETTINGS, KERNEL):
                continue
            elif rel not in composed:
                keeps.append(Keep(rel, "not composed by the harness"))
            elif ledger_hash(root / rel) == composed[rel]:
                removals.append(rel)
            else:
                keeps.append(Keep(rel, "edited since composed"))
    removed = set(removals)
    emptied = set()
    for folder in sorted(tree, key=lambda rel: -rel.count("/")):
        files, subfolders = tree[folder]
        if folder != CLAUDE_DIR and (files or subfolders) and removed.issuperset(files) \
                and emptied.issuperset(subfolders):
            emptied.add(folder)
    folders = sorted(emptied, key=lambda rel: (-rel.count("/"), rel))
    return tuple(removals), tuple(folders), tuple(keeps)


@dataclasses.dataclass(frozen=True)
class Change:
    kind: str
    where: str
    entry: str

    @property
    def line(self):
        return f"settings {self.kind} {self.where}: {self.entry}"

    @property
    def done(self):
        return f"settings {PAST[self.kind]} {self.where}: {self.entry}"


def shown(value):
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def names_removed(text, removed):
    text = text.replace("\\", "/")
    return any(re.search(rf"(?<![\w.-]){re.escape(rel)}(?![\w.-])", text) for rel in removed)


def old_hook(command, removed):
    return bool(OLD_HOOK.search(command.replace("\\", "/"))) or PLATFORM_CHECK in command \
        or names_removed(command, removed)


def old_rule(rule, removed):
    return bool(OLD_SCRIPT.search(rule) or OLD_PATH.search(rule.replace("\\", "/"))) \
        or names_removed(rule, removed)


def strip_hooks(hooks, changes, removed):
    kept = {}
    for event, groups in hooks.items():
        if not isinstance(groups, list):
            kept[event] = groups
            continue
        left_groups = []
        for group in groups:
            entries = group.get("hooks") if isinstance(group, dict) else None
            if not isinstance(entries, list):
                left_groups.append(group)
                continue
            where = f"hooks.{event}" + (f"[{group['matcher']}]" if group.get("matcher") else "")
            left = []
            for hook in entries:
                command = hook.get("command") if isinstance(hook, dict) else None
                if isinstance(command, str) and old_hook(command, removed):
                    condition = f" (if {hook['if']})" if hook.get("if") else ""
                    changes.append(Change("remove", where, command + condition))
                else:
                    left.append(hook)
            if len(left) == len(entries):
                left_groups.append(group)
            elif left:
                left_groups.append(dict(group, hooks=left))
        if left_groups or not groups:
            kept[event] = left_groups
    return kept


def strip_permissions(permissions, changes, removed):
    kept = dict(permissions)
    for name in PERMISSION_LISTS:
        rules = permissions.get(name)
        if not isinstance(rules, list):
            continue
        old = [isinstance(rule, str) and old_rule(rule, removed) for rule in rules]
        changes += [Change("remove", f"permissions.{name}", rule)
                    for rule, gone in zip(rules, old) if gone]
        kept[name] = [rule for rule, gone in zip(rules, old) if not gone]
    return kept


def strip_old(settings, removed):
    changes = []
    stripped = dict(settings)
    if isinstance(settings.get("hooks"), dict):
        stripped["hooks"] = strip_hooks(settings["hooks"], changes, removed)
    if isinstance(settings.get("permissions"), dict):
        stripped["permissions"] = strip_permissions(settings["permissions"], changes, removed)
    return stripped, changes


def additions(before, after, where=""):
    found = []
    for key, value in after.items():
        path = f"{where}.{key}" if where else key
        old = before.get(key, MISSING)
        if isinstance(old, dict) and isinstance(value, dict):
            found += additions(old, value, path)
        elif isinstance(old, list) and isinstance(value, list):
            found += [Change("add", path, shown(item)) for item in value if item not in old]
        elif old is MISSING or old != value:
            found.append(Change("add", path, shown(value)))
    return found


def read_claude_md(root, blockers):
    path = root / CLAUDE_MD
    if not path.is_file():
        blockers.append(f"no {CLAUDE_MD} at {path}")
        return (), None
    try:
        lines = tuple(path.read_bytes().decode("utf-8").split("\n"))
    except UnicodeDecodeError as error:
        blockers.append(f"{path}: not UTF-8 text: {error.reason}")
        return (), None
    starts = [index for index, line in enumerate(lines) if line.strip() == START]
    ends = [index for index, line in enumerate(lines) if line.strip() == END]
    block = (starts[0], ends[0]) if len(starts) == len(ends) == 1 and starts[0] < ends[0] else None
    if block is None:
        blockers.append(f"{path}: needs one {START} line and one {END} line after it; it has "
                        f"{len(starts)} and {len(ends)}" + (", in the wrong order"
                                                            if starts and ends else ""))
    for index, line in enumerate(lines):
        heading = project.HEADING.fullmatch(line.rstrip())
        inside = block is not None and block[0] <= index <= block[1]
        if heading and heading[1].strip() in common.SECTIONS and not inside:
            blockers.append(f"{path}:{index + 1}: the heading ## {heading[1].strip()} is outside "
                            f"the managed block; rename or move it first")
    return lines, block


def vc_project(root, values):
    system = values.get(common.SYSTEM)
    if system is None or system.text not in ("git", "plastic"):
        return None
    facts = common.Facts(root / CLAUDE_MD, {key: value.text for key, value in values.items()})
    common_dir = common.find_root(root)[1] if system.text == "git" else None
    return common.Project(root, facts, system.text, common_dir, vc.side(system.text))


def in_git(root):
    inside = common.run_git(root, "rev-parse", "--is-inside-work-tree")
    return inside.returncode == 0 and inside.stdout.strip() == "true"


def listed(lines):
    more = f" and {len(lines) - 3} more" if len(lines) > 3 else ""
    return ", ".join(lines[:3]) + more


def vc_blockers(root, values):
    system = values.get(common.SYSTEM)
    if system is None or system.text not in ("git", "plastic"):
        return []
    if system.text == "git":
        if shutil.which("git") is None:
            return ["git not found, and System is git"]
        if not in_git(root):
            return []
    try:
        target = vc_project(root, values)
        pending = target.vc.pending(target, root)
        name, on_main = target.vc.branch(target, root) if common.MAIN in values else (None, False)
    except Refusal as refusal:
        return [f"System {system.text}, and its checkout at {root} cannot be read: {refusal}"]
    found = []
    if on_main:
        found.append(f"{root} is on the main branch {name}: migrate on a work branch")
    if pending:
        found.append(f"{root} has uncommitted changes ({listed(pending)}): commit or check them "
                     f"in, or set them aside first")
    return found


def short(line, width=60):
    return line if len(line) <= width else line[:width - 3] + "..."


def current_lines(body, first, rel, notes, blockers):
    result = []
    keys = {}
    last = None
    for offset, line in enumerate(body):
        where = f"{rel}:{first + offset}"
        if not line.startswith("- "):
            result.append(line)
            if not (line[:1] in (" ", "\t") and line.strip()):
                last = None
            continue
        try:
            work = common.parse_work(line)
        except ValueError as error:
            blockers.append(f"{where}: {error}")
            result.append(line)
            last = None
            continue
        keyed = BOLD_KEYED.fullmatch(line) if work is None else None
        if work is not None:
            key, new = work.name, line
            notes.append(f"status {where}: kept, the entry {key}")
        elif keyed is not None:
            key = keyed[1].strip()
            rest = " ".join(part for part in (keyed[2].strip().lstrip(":").strip(),
                                              keyed[3].strip()) if part)
            new = f"- **`{key}`**: {rest}" if rest else f"- **`{key}`**"
            notes.append(f"status {where}: becomes the entry {key}: {new}")
        elif last is not None and not line.startswith("- **"):
            result.append("  " + line)
            notes.append(f"status {where}: becomes a continuation line of the entry {last}")
            continue
        else:
            blockers.append(f"{where}: the {CURRENT} line {short(line)!r} maps to no 2.0 line: "
                            f"no entry above it to continue and no `<key>` to name it by; "
                            f"write it as - **`<key>`**: <text>")
            result.append(line)
            last = None
            continue
        if key in keys:
            blockers.append(f"{where}: the entry {key} is also at line {keys[key]}; a key is one "
                            f"line in {CURRENT}")
        keys[key] = first + offset
        result.append(new)
        last = key
    return result


def item_of(ident, rest, line, rel, today):
    fields = DEFERRED_FIELDS.fullmatch(rest)
    verdict, route, day, title = fields.groups() if fields else (None, None, None, rest)
    route = route.strip() if route else None
    title = title.strip(" \t·—–-") or ident
    if len(title) > write.ITEM_TITLE_MAX:
        title = title[:write.ITEM_TITLE_MAX - 3].rstrip() + "..."
    day = day if day and common.valid_date(day) else today.isoformat()
    slug = re.sub(r"[^a-z0-9]+", "-", ident.lower()).strip("-")
    was = f"; its 1.x verdict was {verdict} and its route {route}" if fields else ""
    return slug, (f"---\nslug: {slug}\nkind: deferral\n"
                  f"route: {route if route in write.ITEM_ROUTES else 'untriaged'}\n"
                  f"status: open\nchecked: {day}\n"
                  f"raised: {day}; the 1.x STATUS {DEFERRED} row {ident}, moved by migrate\n"
                  f"title: {title}\n---\n\n{line}\n\nMoved by `migrate.py` on {today.isoformat()} "
                  f"from the 1.x `{rel}` {DEFERRED} section{was}.\n")


def deferred_items(body, first, rel, notes, blockers, today):
    rows = []
    slugs = {}
    last = None
    for offset, line in enumerate(body):
        where = f"{rel}:{first + offset}"
        if not line.strip():
            continue
        if line[:1] in (" ", "\t") and last is not None:
            last[3].append(line)
            notes.append(f"status {where}: kept in the item {last[1]}, a continuation line of "
                         f"its row")
            continue
        last = None
        if not line.startswith("- "):
            notes.append(f"status {where}: dropped, the {DEFERRED} section's own text")
            continue
        if NONE_ROW.match(line):
            notes.append(f"status {where}: dropped, it names no open row")
            continue
        row = DEFERRED_ROW.fullmatch(line)
        if row is None:
            blockers.append(f"{where}: the {DEFERRED} line {short(line)!r} maps to no item: not "
                            f"- **<ID>** <text>")
            continue
        slug = item_of(row[1].strip(), row[2], line, rel, today)[0]
        if not write.valid_slug(slug):
            blockers.append(f"{where}: the {DEFERRED} row's ID {row[1].strip()!r} makes no item "
                            f"slug")
        elif slug in slugs:
            blockers.append(f"{where}: the item {slug} is also the row at line {slugs[slug]}")
        else:
            slugs[slug] = first + offset
            notes.append(f"status {where}: becomes the open item {slug}")
            last = [where, slug, row, [line]]
            rows.append(last)
    return [(where, item_of(row[1].strip(), row[2], "\n".join(lines), rel, today)[1])
            for where, _, row, lines in rows]


def convert_status(text, rel, today, blockers):
    lines = text.split("\n")
    heads = [index for index, line in enumerate(lines) if line.startswith("## ")]
    first = heads[0] if heads else len(lines)
    out = lines[:first]
    notes = []
    items = []
    changed = False
    if CURRENT not in (lines[index].rstrip() for index in heads):
        out += [CURRENT, ""]
        notes.append(f"status {rel}: no {CURRENT} section; an empty one is added")
        changed = True
    for at, head in enumerate(heads):
        end = heads[at + 1] if at + 1 < len(heads) else len(lines)
        body = lines[head + 1:end]
        if lines[head].rstrip() == CURRENT:
            converted = current_lines(body, head + 2, rel, notes, blockers)
            changed = changed or converted != body
            out += [lines[head], *converted]
        elif lines[head].rstrip() == DEFERRED:
            items += deferred_items(body, head + 2, rel, notes, blockers, today)
            notes.append(f"status {rel}:{head + 1}: the {DEFERRED} section leaves STATUS; its "
                         f"rows are items")
            changed = True
        else:
            out += lines[head:end]
    if not changed:
        notes.append(f"status {rel}: reads as a 2.0 STATUS; kept")
        return text, items, notes
    common.set_updated(out, today)
    return "\n".join(out).rstrip("\n") + "\n", items, notes


@dataclasses.dataclass(frozen=True)
class Memory:
    project: common.Project
    edits: tuple
    changed: tuple
    created: tuple
    notes: tuple


def plan_memory(root, values, name, blockers, today):
    memory, system = values.get(common.MEMORY), values.get(common.SYSTEM)
    if memory is None:
        return None
    facts = common.Facts(root / CLAUDE_MD, {key: value.text for key, value in values.items()})
    target = common.Project(root, facts, system.text if system else "none", None)
    try:
        rel = target.status_rel
    except Refusal as refusal:
        blockers.append(str(refusal))
        return None
    path = root / rel
    shown = rel.as_posix()
    if path.is_file():
        try:
            old = common.read_text(path)
        except Refusal as refusal:
            blockers.append(str(refusal))
            return None
        text, items, notes = convert_status(old, shown, today, blockers)
        edits = [write.Edit("status", (), text, shown)] if text != old else []
    else:
        items, notes = [], [f"status {shown}: absent; an empty 2.0 STATUS is created"]
        edits = [write.Edit("status", (), project.empty_status(name or root.name, today), shown)]
    edits += [write.Edit("item-new", (), text, where) for where, text in items]
    try:
        draft = write.plan(target, edits, today, today)
    except Refusal as refusal:
        blockers.append(f"the memory's write call refuses it: {refusal}")
        return Memory(target, tuple(edits), (), (), tuple(notes))
    changed = draft.changed()
    created = tuple(rel.as_posix() for rel in changed if draft.before[rel] is None)
    kept = tuple(rel.as_posix() for rel in changed if draft.before[rel] is not None)
    return Memory(target, tuple(edits), kept, created, tuple(notes))


def attributes_of(root, values):
    system = values.get(common.SYSTEM)
    if system is None or system.text != "git":
        return None
    path = root / ATTRIBUTES
    data = path.read_bytes() if path.is_file() else b""
    lines = data.decode("utf-8", "replace").replace("\r\n", "\n").split("\n")
    if KERNEL_ATTRIBUTE in (line.strip() for line in lines):
        return None
    newline = b"\r\n" if b"\r\n" in data else b"\n"
    joined = data if not data or data.endswith(b"\n") else data + newline
    return joined + KERNEL_ATTRIBUTE.encode("utf-8") + newline


def archive_home(root, values):
    system = values.get(common.SYSTEM)
    if system is None or system.text not in ("git", "plastic") \
            or system.text == "git" and (shutil.which("git") is None or not in_git(root)):
        return root
    try:
        return Path(vc.side(system.text).home(root))
    except Refusal:
        return root


@dataclasses.dataclass(frozen=True)
class Ask:
    name: str
    note: str


@dataclasses.dataclass(frozen=True)
class Plan:
    root: Path
    answers: Path | None
    packs: tuple
    added_plugins: tuple
    removals: tuple
    folders: tuple
    keeps: tuple
    edits: tuple
    creates: tuple
    settings: dict
    changes: tuple
    claude_lines: tuple
    block: tuple | None
    layout: tuple
    values: dict
    asks: tuple
    development: bool | None
    kernel: str
    blockers: tuple
    home: Path
    memory: Memory | None
    attributes: bytes | None
    installs: tuple

    def archive(self, stamp="<time>"):
        return self.home.parent / ARCHIVE.format(self.home.name, stamp)

    def section_lines(self):
        notes = {ask.name: ask.note for ask in self.asks}
        for line in self.layout:
            name = project.key_text(line.key)
            value = self.values.get(line.key)
            yield (f"section {name} = {value.text} (from {value.source})" if value
                   else f"ask {name} ({notes[name]})")
        yield (f"ask {DEVELOPMENT} ({notes[DEVELOPMENT]})" if self.development is None
               else f"{DEVELOPMENT} = {str(self.development).lower()} (from answers)")

    @property
    def block_line(self):
        return f"lines {self.block[0] + 1}-{self.block[1] + 1}: the managed block"

    def report(self):
        out = [f"pack {pack} -> {plugin or (UNLISTED if pack in PACK_PLUGINS else NO_PLUGIN)}"
               for pack, plugin in self.packs]
        out.append(f"archive {self.archive()}: the undo archive, written outside the project "
                   f"before any change")
        out += [f"plugin {name} (from answers)" for name in self.added_plugins]
        out += [f"remove {rel}" for rel in self.removals]
        out += [f"remove {rel}/" for rel in self.folders]
        out += [f"keep {keep.rel}: {keep.reason}" for keep in self.keeps]
        out += [f"create {rel}: absent now; the undo deletes it" for rel in self.creates]
        out += [change.line for change in self.changes]
        if self.block is not None:
            out.append(f"claude-md remove {self.block_line}")
        out += list(self.memory.notes if self.memory else ())
        out += list(self.section_lines())
        out.append(f"kernel {KERNEL}: {self.kernel}, replaced by the plugin's page")
        if self.attributes is not None:
            out.append(f"gitattributes {ATTRIBUTES}: adds the line {KERNEL_ATTRIBUTE}, so git's "
                       f"core.autocrlf leaves the kernel copy as the plugin wrote it")
        out += [f"blocked: {blocker}" for blocker in self.blockers]
        out.append(f"plan: {len(self.removals) + len(self.folders)} to remove, "
                   f"{len(self.keeps)} kept, {len(self.asks)} to ask")
        return out

    def refusal(self):
        reasons = list(self.blockers)
        if self.asks:
            reasons.append(f"the answers {self.answers or '(none given)'} leave to ask: "
                           f"{', '.join(ask.name for ask in self.asks)}")
        return "; ".join(reasons) + "; nothing was changed" if reasons else None

    def claude_md_bytes(self):
        start, end = self.block
        rendered = project.render_sections(self.layout, self.values).rstrip("\n").split("\n")
        if self.claude_lines[start].endswith("\r"):
            rendered = [line + "\r" for line in rendered]
        lines = [*self.claude_lines[:start], *rendered, *self.claude_lines[end + 1:]]
        return "\n".join(lines).encode("utf-8")


def read_answers(path, blockers):
    try:
        return project.read_answers(path)
    except Refusal as refusal:
        blockers.append(str(refusal))
        return project.read_answers(None)


def plan_of(root, answers_path, marketplace_path):
    if not (root / project.MANIFEST_REL).is_file():
        if not project.missing_sections(root / CLAUDE_MD):
            raise Refusal(f"{root} is already migrated: no {MANIFEST}, and its {CLAUDE_MD} holds "
                          f"the four sections")
        raise Refusal(f"{root} is not an old consumer: no {MANIFEST}")
    manifest = read_manifest(root)
    marketplace = project.find_marketplace(marketplace_path)
    blockers = []
    answers = read_answers(answers_path, blockers)
    shipped = {pack: plugin for pack, plugin in PACK_PLUGINS.items()
               if marketplace.listed(plugin)}
    packs = tuple((pack, shipped.get(pack)) for pack in manifest.packs)
    mapped = [plugin for _, plugin in packs if plugin]
    added = tuple(dict.fromkeys(name for name in answers.plugins or ()
                                if name != "harness" and name not in mapped))
    plugins = []
    for name in (*mapped, *added):
        try:
            plugins.append(marketplace.plugin(name))
        except Refusal as refusal:
            blockers.append(str(refusal))
    layout = tuple(project.layout(plugins))
    readings = read_slots(root, manifest, blockers)
    stated = {slot: project.Value(reading.value, reading.note)
              for slot, reading in readings.items() if reading.value is not None}
    keys = {line.key for line in layout}
    blockers += [f"{answers.path}: slot {project.key_text(slot)!r} is not a line of the sections "
                 f"or of an enabled plugin" for slot in answers.slots if slot not in keys]
    stated.update(answers.slots)
    system = stated.get(common.SYSTEM)
    if system is not None and system.text == "git" and common.TREES not in answers.slots:
        stated[common.TREES] = project.Value(common.NATIVE, f"System git, whose trees are "
                                                            f"native; 1.x: "
                                                            f"{readings[common.TREES].note}")
    by_name = {plugin.name: plugin for plugin in plugins}
    with contextlib.suppress(Refusal):
        by_name.setdefault("harness", marketplace.plugin("harness"))
    values, missing = project.resolve(layout, stated, by_name)
    blockers += [f"{answers.path}: {text}" if key in answers.slots else text
                 for key, text in common.slot_faults({key: common.slot_value(value.text)
                                                      for key, value in values.items()})]
    blockers += [f"slot {name!r}: its {project.ROOT_MARK} names no file of one enabled plugin, "
                 f"so it would reach {CLAUDE_MD} as written; give the path whole"
                 for name in project.unrooted(values)]
    asks = [Ask(project.key_text(line.key),
                readings[line.key].note if line.key in readings
                else UNMAPPED if line.owner == "harness" else f"{line.owner}'s line; {UNMAPPED}")
            for line in missing]
    if answers.development is None:
        asks.append(Ask(DEVELOPMENT, "whether the project does development work; yes enables "
                                     "pstack"))
    removals, folders, keeps = classify(root, manifest.ledger)
    settings_path = root / project.SETTINGS_REL
    before = {}
    if settings_path.is_file():
        try:
            before = project.load_json(settings_path)
        except Refusal as refusal:
            blockers.append(str(refusal))
    stripped, changes = strip_old(before, (*removals, *folders))
    stripped, retired = project.retire(stripped)
    changes += [Change("remove", f"permissions.{name}", rule) for name, rule in retired]
    trees = values.get(common.TREES)
    extra = project.plugin_settings(marketplace, plugins, bool(answers.development),
                                    trees is not None and trees.text == project.ONE_CHECKOUT)
    settings = project.merge(stripped, extra)
    changes += additions(stripped, settings)
    installs = project.install_commands(settings, marketplace, plugins, bool(answers.development))
    claude_lines, block = read_claude_md(root, blockers)
    blockers += vc_blockers(root, values)
    memory = plan_memory(root, values, answers.name, blockers, datetime.date.today())
    state = kernel.state(root)
    attributes = attributes_of(root, values)
    touched = (CLAUDE_MD, SETTINGS) + ((KERNEL,) if state != "current" else ())         + ((ATTRIBUTES,) if attributes is not None else ())
    edits = tuple(rel for rel in touched if (root / rel).is_file())
    creates = tuple(rel for rel in touched if not (root / rel).is_file())
    if memory is not None:
        edits, creates = edits + memory.changed, creates + memory.created
    return Plan(root, answers.path, packs, added, removals, folders, keeps, edits, creates,
                settings, tuple(changes), claude_lines, block, layout, values, tuple(asks),
                answers.development, state, tuple(blockers), archive_home(root, values), memory,
                attributes, tuple(installs))


def write_archive(plan):
    path = plan.archive(datetime.datetime.now().strftime("%Y%m%dT%H%M%S"))
    try:
        with zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED, strict_timestamps=False) as archive:
            for rel in (*plan.removals, *plan.edits):
                archive.write(plan.root / rel, rel)
            if plan.creates:
                archive.comment = ("created by migrate, absent before: "
                                   + ", ".join(plan.creates)).encode("utf-8")
    except FileExistsError:
        raise Refusal(f"{path} already exists; nothing was changed") from None
    except OSError as error:
        with contextlib.suppress(OSError):
            path.unlink()
        raise Refusal(f"cannot write the archive {path}: {error}; nothing was changed") from None
    return path


def apply(plan):
    refusal = plan.refusal()
    if refusal:
        raise Refusal(refusal)
    root = plan.root
    archive = write_archive(plan)
    common.say(ROLE, f"archive {archive}")
    try:
        for rel in plan.removals:
            (root / rel).unlink()
            common.say(ROLE, f"removed {rel}")
        for rel in plan.folders:
            (root / rel).rmdir()
            common.say(ROLE, f"removed {rel}/")
        for keep in plan.keeps:
            common.say(ROLE, f"kept {keep.rel}: {keep.reason}")
        common.write_text(root / SETTINGS, project.dump_json(plan.settings))
        for change in plan.changes:
            common.say(ROLE, change.done)
        (root / CLAUDE_MD).write_bytes(plan.claude_md_bytes())
        common.say(ROLE, f"claude-md replaced {plan.block_line}, with the four sections")
        common.say(ROLE, f"kernel {KERNEL}: {kernel.write_copy(root)}")
        if plan.attributes is not None:
            (root / ATTRIBUTES).write_bytes(plan.attributes)
            common.say(ROLE, f"gitattributes {ATTRIBUTES}: added the line {KERNEL_ATTRIBUTE}")
        if plan.memory is not None and plan.memory.edits:
            _, changed = write.apply(plan.memory.project, list(plan.memory.edits), "",
                                     commit=False)
            common.say(ROLE, f"memory written by the write call: "
                             f"{', '.join(rel.as_posix() for rel in changed)}")
    except (OSError, Refusal) as error:
        raise Refusal(f"stopped part way: {error}; undo: unpack {archive} over {root}") from None
    for rel in plan.creates:
        common.say(ROLE, f"created {rel}: absent before; the undo deletes it")
    for line in project.install_lines(plan.installs, "the project's folder"):
        common.say(ROLE, line)
    then = f", then delete {', '.join(plan.creates)}" if plan.creates else ""
    common.say(ROLE, f"applied; undo: unpack {archive} over {root}{then}")
    return 0


def cut_tree(plan):
    root = plan.root
    system, main = plan.values.get(common.SYSTEM), plan.values.get(common.MAIN)
    if system is None or system.text not in ("git", "plastic") or main is None:
        raise Refusal("tree cuts a migration tree: the plan states no System git or plastic and "
                      "no Main branch")
    if system.text == "git":
        home, common_dir = common.find_root(root)
        if common_dir is None or not common.same_path(home, root):
            raise Refusal(f"{root} is not a git repository's main checkout")
    target = vc_project(root, plan.values)
    side = target.vc
    name, on_main = side.branch(target, root)
    if not on_main:
        raise Refusal(f"the main checkout {root} is on {name or 'a detached HEAD'}, not "
                      f"{main.text}")
    pending = side.pending(target, root)
    if pending:
        raise Refusal(f"{root} has uncommitted changes ({listed(pending)}): commit or check them "
                      f"in, or set them aside first")
    tree, branch = side.place(target, TREE_NAME, ROLE)
    side.vacant(target, tree, branch)
    moved = side.cut(target, TREE_NAME, None, tree, branch)
    if moved:
        common.say(ROLE, moved)
    common.say(ROLE, f"tree {Path(tree).as_posix()} on {branch}, from {main.text}")
    common.say(ROLE, f"next: migrate.py apply --project \"{Path(tree).as_posix()}\" --answers "
                     f"<file>")
    return 0


def landing_note(project, landed, branch, check, today):
    checked = "none; landed with no check run" if check == "none" else f"{check}, green"
    sections = [f"# {today.isoformat()} - migrate - the harness migration landed", "## Summary",
                f"- Landed `{landed}` on `{project.main}` from `{branch}`: the project moved from "
                f"the 1.x harness to the plugin shape by `migrate.py`.\n- Full check: {checked}.",
                "## Changes", "None.", "## Decisions", "None.", "## Open issues", "None."]
    return "\n\n".join(sections) + "\n"


def migration_tree(here):
    git_tree = shutil.which("git") is not None and in_git(here)
    tree = Path(common.git(here, "rev-parse", "--show-toplevel")) if git_tree else Path(here)
    if git_tree:
        root, common_dir = common.find_root(here)
        if common.same_path(tree, root):
            raise Refusal(f"land runs from the migration's tree, not the main checkout {root}; "
                          f"migrate.py tree cuts it")
    if (tree / project.MANIFEST_REL).is_file():
        raise Refusal(f"the tree {tree.as_posix()} still holds {MANIFEST}: run migrate.py apply "
                      f"there first")
    missing = project.missing_sections(tree / CLAUDE_MD)
    if missing:
        raise Refusal(f"{tree / CLAUDE_MD} lacks the sections {', '.join(missing)}: run "
                      f"migrate.py apply there first")
    copy = kernel.state(tree)
    if copy != "current":
        shown = "is absent" if copy == "absent" else "differs from the plugin's page"
        raise Refusal(f"the tree's kernel copy {KERNEL} {shown}: run {common.PYTHON} \"<plugin root>/"
                      f"scripts/kernel.py\" --project \"{tree.as_posix()}\", then land again")
    facts = common.read_facts(tree / CLAUDE_MD)
    system = facts.need(common.SYSTEM)
    if system not in ("git", "plastic") or (system == "git") != git_tree:
        raise Refusal(f"System {system}, and {tree.as_posix()} is "
                      f"{'' if git_tree else 'not '}a git work tree: land lands a git or "
                      f"Plastic project's migration from its tree")
    side = vc.side(system)
    if not git_tree:
        root, common_dir = Path(side.main_checkout(tree)), None
        if common.same_path(tree, root):
            raise Refusal(f"land runs from the migration's tree, not the main checkout {root}; "
                          f"migrate.py tree cuts it")
    target = common.Project(root, facts, system, common_dir, side)
    for slot in (common.MAIN, common.LANDING_RULE, common.FULL_CHECK):
        facts.need(slot)
    target.memory_rel
    branch, on_main = side.branch(target, tree)
    if branch is None:
        raise Refusal(f"the tree {tree.as_posix()} is on a detached HEAD")
    if on_main:
        raise Refusal(f"the tree {tree.as_posix()} is on the main branch {branch}")
    if side.view(target).text(MANIFEST) is None:
        raise Refusal(f"{target.main} holds no {MANIFEST}, so it is no 1.x consumer's main "
                      f"branch; land.py lands work on a migrated project")
    return target, tree, branch


def migration_path(path, memory):
    return path in (CLAUDE_MD, ATTRIBUTES) or path.startswith((CLAUDE_DIR + "/", memory))


def commit_migration(target, tree, branch):
    paths = target.vc.pending_paths(target, tree)
    memory = target.memory_rel.as_posix() + "/"
    outside = [path for path in paths if not migration_path(path, memory)]
    if outside:
        raise Refusal(f"the tree {tree.as_posix()} holds changes migrate does not make "
                      f"({listed(outside)}): only {CLAUDE_DIR}/, {CLAUDE_MD}, {ATTRIBUTES} and "
                      f"{memory} land with the migration; commit or set the rest aside, then run "
                      f"land again")
    if paths:
        try:
            target.vc.commit(target, tree, "harness: migrate to the plugin shape", paths)
        except common.Recorded as recorded:
            common.say(ROLE, f"committed the migration on {branch}, though the call said: "
                             f"{recorded}")
        except Refusal:
            if target.vc.pending_paths(target, tree):
                raise
            common.say(ROLE, f"nothing committed: the changes the first read listed in "
                             f"{tree.as_posix()} ({listed(paths)}) were gone at the commit")
        else:
            head = target.vc.tree_head(target, tree)
            head = head if re.fullmatch(target.vc.CHANGE, head) else f"cs:{head}"
            common.say(ROLE, f"committed {target.vc.short(head)} on {branch}: the migration")
    if target.vc.landed(target, branch):
        raise Refusal(f"{branch} holds nothing to land: run migrate.py apply in "
                      f"{tree.as_posix()} first")


def checked_only(tree, branch, check):
    if check != "none":
        with common.check_slot(check, ROLE, f"migrate land {branch} full check") as (command, env):
            common.say(ROLE, f"full check on {common.git(tree, 'rev-parse', '--short', 'HEAD')}: "
                             f"{check}")
            code = subprocess.run(command, shell=True, cwd=tree, env=env).returncode
        if code:
            raise Refusal(f"full check red (exit {code})")


def land_migration(here):
    target, tree, branch = migration_tree(here)
    rule = target.facts.need(common.LANDING_RULE)
    check = target.facts.need(common.FULL_CHECK)
    if rule not in land.RULES:
        raise Refusal(f"landing rule {rule}: not local, forge or none")
    if not target.git and rule == "forge":
        raise Refusal(f"landing rule forge with System {target.system}: a Plastic migration "
                      f"lands locally, or stays on its branch under none")
    today = datetime.date.today()
    with common.lander_lock(target, ROLE, f"migrate land {branch}"), \
            common.landing_lock(target, ROLE, f"migrate land {branch}"):
        commit_migration(target, tree, branch)
        if rule == "forge":
            checked_only(tree, branch, check)
            who = target.facts.values.get(common.WHO_MERGES) or ""
            who = "the human" if who in ("", "the landing call") else who
            common.say(ROLE, f"landing rule forge: push {branch} and open a pull request into "
                             f"{target.main} for {who} to merge: git -C \"{tree.as_posix()}\" "
                             f"push -u origin {branch}, then, in that tree, gh pr create --base "
                             f"{target.main} --head {branch} --fill")
            return 0
        if rule == "none":
            common.say(ROLE, f"landing rule none: the migration stays committed on {branch}")
            return 0
        target.vc.gate(target, [target.status_rel, target.note_rel(today)])
        landed = target.vc.land_tree(target, tree, branch, check)
        shown = target.vc.short(landed)
        note = write.Edit("note", (), landing_note(target, landed, branch, check, today),
                          "migrate's landing note")
        try:
            write.apply(target, [note], f"memory: the harness migration landed {shown}", today)
        except Refusal as refusal:
            common.say(ROLE, f"landed {shown} on {target.main}, but its note was not written: "
                             f"{refusal}")
            return 1
    outcome = "full check none, no check run" if check == "none" else "full check green"
    common.say(ROLE, f"landed {shown} on {target.main}; {outcome}")
    return 0


def main():
    parser = argparse.ArgumentParser(prog="migrate.py", description="Move an old harness "
                                     "consumer to the plugin shape: plan writes nothing, tree "
                                     "cuts the migration tree, apply migrates after "
                                     "writing an undo archive, land lands the migration.")
    modes = parser.add_subparsers(dest="mode", required=True)
    for mode, text in (("plan", "show what apply would do; write nothing"),
                       ("tree", "cut the migration tree from the main branch"),
                       ("apply", "migrate, after writing the undo archive")):
        sub = modes.add_parser(mode, help=text)
        sub.add_argument("--project", help="the old consumer's folder (default: here)")
        sub.add_argument("--answers", required=mode == "apply",
                         help="a JSON file of answers: slots, plugins, development")
        sub.add_argument("--marketplace", help="the harness-base marketplace folder")
    landing = modes.add_parser("land", help="commit the migration in its tree and land it")
    landing.add_argument("--project", help="the migration's tree (default: here)")
    args = parser.parse_args()
    root = Path(args.project or os.getcwd()).resolve()
    if not root.is_dir():
        raise Refusal(f"{root}: not a folder")
    if args.mode == "land":
        return land_migration(root)
    plan = plan_of(root, args.answers, args.marketplace)
    if args.mode == "tree":
        return cut_tree(plan)
    if args.mode == "apply":
        return apply(plan)
    for line in plan.report():
        common.say(ROLE, line)
    return 0


if __name__ == "__main__":
    sys.exit(common.guarded(ROLE, main))
