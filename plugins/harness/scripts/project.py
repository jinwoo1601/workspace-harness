from __future__ import annotations

import dataclasses
import json
import os
import re
from pathlib import Path

import common
from common import Refusal

PLUGIN = Path(__file__).resolve().parents[1]
KERNEL_PAGE = PLUGIN / "kernel" / "CONSTITUTION.md"
SECTIONS_TEMPLATE = PLUGIN / "templates" / "claude-md-sections.md"
PERMISSIONS = PLUGIN / "templates" / "permissions.json"
MARKETPLACE = "harness-base"
MARKETPLACE_FILE = Path(".claude-plugin") / "marketplace.json"
KERNEL_REL = Path(".claude") / "rules" / "CONSTITUTION.md"
SETTINGS_REL = Path(".claude") / "settings.json"
LOCAL_SETTINGS_REL = Path(".claude") / "settings.local.json"
MANIFEST_REL = Path(".claude") / "harness.json"
ONE_CHECKOUT = "one checkout"
ROOT_MARK = "<plugin root>"
CALL_MARK = f'python3 "{ROOT_MARK}'
CALL_RULE = re.compile(r'Bash\(python3 ("[^"]+/scripts/\w+\.py":\*)\)')
ROOT_PATH = re.compile(re.escape(ROOT_MARK) + r"((?:/[^\s\"'`/]+)*)")
DOMAIN_LINES = Path("templates") / "claude-md-lines.md"
DOMAIN_SETTINGS = Path("templates") / "settings.json"
IN_PLACE_SETTINGS = Path("templates") / "settings-in-place.json"
HEADING = re.compile(r"## (.+)")
ANSWER_KEYS = ("name", "slots", "plugins", "development")
PSTACK_PIN = "0.15.36"
PSTACK_MARKETPLACE = "cursor-plugins"
PSTACK_ID = f"pstack@{PSTACK_MARKETPLACE}"
PSTACK_SOURCE = {"source": "github", "repo": "cursor/plugins",
                 "ref": "4dd1d05818d19792e7cd6e818f1667f95f7e1dbe"}
RETIRED = {"ask": ("Bash(git -C * -c *)", "Bash(git -C * --config-env*)",
                   "Bash(git -C * config *)", "Bash(git -C * remote add *)",
                   "Bash(git -C * submodule add *)")}


def key_text(key):
    return f"{key[0]} / {key[1]}"


def key_of(text, source):
    section, sep, name = text.partition(" / ")
    if not sep or section not in common.SECTIONS or not name.strip():
        raise Refusal(f"{source}: slot {text!r}: not '<section> / <name>', the section one of "
                      f"{', '.join(common.SECTIONS)}")
    return section, name.strip()


def has_placeholder(form):
    return bool(common.PLACEHOLDER.search(form.replace(ROOT_MARK, "")))


@dataclasses.dataclass(frozen=True)
class Line:
    section: str
    name: str
    form: str
    owner: str

    @property
    def key(self):
        return self.section, self.name

    @property
    def fixed(self):
        return not has_placeholder(self.form)


def read_lines(path, owner):
    lines = []
    section = None
    for number, raw in enumerate(common.read_text(path).split("\n"), 1):
        heading = HEADING.fullmatch(raw.rstrip())
        if heading:
            section = heading[1].strip()
            if section not in common.SECTIONS:
                raise Refusal(f"{path}:{number}: section {section!r} is not one of "
                              f"{', '.join(common.SECTIONS)}")
            continue
        match = common.SLOT_LINE.fullmatch(raw.rstrip())
        if section is not None and match:
            lines.append(Line(section, match[1].strip(), match[2].strip(), owner))
    if not lines:
        raise Refusal(f"{path}: no slot lines under the four sections")
    return tuple(lines)


def template_lines():
    return read_lines(SECTIONS_TEMPLATE, "harness")


def load_json(path):
    text = common.read_text(path)
    try:
        value = json.loads(text)
    except ValueError as error:
        line = getattr(error, "lineno", None)
        raise Refusal(f"{path}{f':{line}' if line else ''}: not JSON: {error}") from None
    if not isinstance(value, dict):
        raise Refusal(f"{path}: not a JSON object")
    return value


def config_dir():
    configured = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(configured) if configured else Path.home() / ".claude"


def known_marketplaces():
    path = config_dir() / "plugins" / "known_marketplaces.json"
    if not path.is_file():
        return {}
    try:
        return load_json(path)
    except Refusal:
        return {}


@dataclasses.dataclass(frozen=True)
class Plugin:
    name: str
    folder: Path
    fill: Path
    version: str
    rank: int = 0

    def filled(self, value):
        if isinstance(value, str):
            return value.replace(CALL_MARK, f'{common.PYTHON} "{ROOT_MARK}').replace(
                ROOT_MARK, self.fill.as_posix())
        if isinstance(value, list):
            return [self.filled(part) for part in value]
        if isinstance(value, dict):
            return {key: self.filled(part) for key, part in value.items()}
        return value

    def lines(self):
        path = self.folder / DOMAIN_LINES
        return read_lines(path, self.name) if path.is_file() else ()

    def fragments(self, one_checkout):
        names = [DOMAIN_SETTINGS] + ([IN_PLACE_SETTINGS] if one_checkout else [])
        return [self.filled(load_json(self.folder / name)) for name in names
                if (self.folder / name).is_file()]

    def in_place(self):
        path = self.folder / IN_PLACE_SETTINGS
        return self.filled(load_json(path)) if path.is_file() else None


@dataclasses.dataclass(frozen=True)
class Marketplace:
    root: Path
    source: dict
    entries: dict

    def listed(self, name):
        return name in self.entries

    def plugin(self, name):
        if name not in self.entries:
            raise Refusal(f"plugin {name}: not listed by the {MARKETPLACE} marketplace at "
                          f"{self.root / MARKETPLACE_FILE}")
        folder = (self.root / self.entries[name]).resolve()
        manifest = load_json(folder / ".claude-plugin" / "plugin.json")
        version = str(manifest.get("version") or "")
        cached = PLUGIN.parent.name == "harness" and PLUGIN.parents[1].name == MARKETPLACE
        fill = PLUGIN if name == "harness" else (PLUGIN.parents[1] / name / version if cached
                                                 else folder)
        return Plugin(name, folder, fill, version, list(self.entries).index(name))

    @property
    def domain_names(self):
        return [name for name in self.entries if name != "harness"]


def read_marketplace(root, source):
    path = root / MARKETPLACE_FILE
    data = load_json(path)
    if data.get("name") != MARKETPLACE:
        raise Refusal(f"{path}: the marketplace is {data.get('name')!r}, not {MARKETPLACE}")
    entries = {}
    for entry in data.get("plugins") or []:
        if isinstance(entry, dict) and isinstance(entry.get("name"), str) \
                and isinstance(entry.get("source"), str):
            entries[entry["name"]] = entry["source"]
    if "harness" not in entries:
        raise Refusal(f"{path}: lists no harness plugin")
    return Marketplace(root.resolve(), source, entries)


def enabled_domains(settings):
    enabled = settings.get("enabledPlugins")
    if not isinstance(enabled, dict):
        return []
    return [key.rpartition("@")[0] for key, on in enabled.items()
            if on and key.endswith(f"@{MARKETPLACE}") and key != f"harness@{MARKETPLACE}"]


def find_marketplace(explicit=None):
    known = known_marketplaces().get(MARKETPLACE)
    known_source = known.get("source") if isinstance(known, dict) else None
    candidates = []
    if explicit:
        candidates.append(Path(explicit))
    candidates.append(PLUGIN.parents[1])
    if isinstance(known, dict) and known.get("installLocation"):
        candidates.append(Path(known["installLocation"]))
    for root in candidates:
        if (root / MARKETPLACE_FILE).is_file():
            local = {"source": "directory", "path": str(root.resolve())}
            same = isinstance(known, dict) and known.get("installLocation") and \
                common.same_path(known["installLocation"], root)
            return read_marketplace(root, known_source if same and known_source else local)
    raise Refusal(f"the {MARKETPLACE} marketplace is not found: not beside the plugin at "
                  f"{PLUGIN.parents[1]} and not known in {config_dir() / 'plugins'}")


def layout(plugins):
    lines = list(template_lines())
    for plugin in sorted(plugins, key=lambda plugin: plugin.rank):
        for line in plugin.lines():
            index = next((at for at, old in enumerate(lines) if old.key == line.key), None)
            if index is None:
                last = max(at for at, old in enumerate(lines) if old.section == line.section) \
                    if any(old.section == line.section for old in lines) else len(lines) - 1
                lines.insert(last + 1, line)
            else:
                lines[index] = line
    return lines


@dataclasses.dataclass(frozen=True)
class Value:
    text: str
    source: str


def fitted(line, value, owner):
    if owner is None or line.owner == "harness":
        return value
    tails = [span.split(ROOT_MARK)[-1] for span in re.findall(r"`([^`]*)`", line.form)
             if ROOT_MARK in span]
    if ROOT_MARK in value.text or any(tail.strip() and tail in value.text for tail in tails):
        return Value(owner.filled(value.text), value.source)
    prose = re.sub(r"`[^`]*`", "", line.form)
    holes = [hole for hole in common.PLACEHOLDER.findall(prose) if hole != ROOT_MARK]
    if len(holes) != 1 or holes[0] == line.form.strip():
        return value
    return Value(owner.filled(line.form.replace(holes[0], value.text, 1)), value.source)


def rooted(value, plugins, owner):
    def fill(match):
        rest = match[1].lstrip("/")
        holders = [plugin for plugin in plugins if rest and (plugin.folder / rest).exists()]
        chosen = owner if owner in holders or not rest else \
            holders[0] if len(holders) == 1 else None
        return chosen.fill.as_posix() + match[1] if chosen is not None else match[0]
    if ROOT_MARK not in value.text:
        return value
    return Value(ROOT_PATH.sub(fill, value.text), value.source)


def unrooted(values):
    return [key_text(key) for key, value in values.items() if ROOT_MARK in value.text]


def resolve(lines, stated, plugins_by_name):
    values = {}
    missing = []
    plugins = list(dict.fromkeys(plugins_by_name.values()))
    for line in lines:
        if line.key in stated:
            owner = plugins_by_name.get(line.owner)
            values[line.key] = rooted(fitted(line, stated[line.key], owner), plugins, owner)
        elif line.fixed:
            owner = plugins_by_name.get(line.owner)
            text = owner.filled(line.form) if owner is not None else line.form
            values[line.key] = Value(text, f"{line.owner}'s lines")
        else:
            missing.append(line)
    return values, missing


def render_sections(lines, values):
    parts = []
    for section in common.SECTIONS:
        parts += [f"## {section}", ""]
        parts += [f"- {line.name}: {values[line.key].text}" for line in lines
                  if line.section == section]
        parts.append("")
    return "\n".join(parts)


def headings_of(text):
    return [match[1].strip() for match in map(HEADING.fullmatch, text.split("\n")) if match]


def missing_sections(path):
    present = set(headings_of(common.read_text(path))) if path.is_file() else set()
    return [section for section in common.SECTIONS if section not in present]


@dataclasses.dataclass(frozen=True)
class Answers:
    path: Path
    name: str | None
    slots: dict
    plugins: tuple | None
    development: bool | None


def read_answers(path):
    if path is None:
        return Answers(None, None, {}, None, None)
    path = Path(path)
    data = load_json(path)
    unknown = sorted(set(data) - set(ANSWER_KEYS))
    if unknown:
        raise Refusal(f"{path}: unknown keys {', '.join(unknown)}; the keys are "
                      f"{', '.join(ANSWER_KEYS)}")
    name = data.get("name")
    if name is not None and (not isinstance(name, str) or not name.strip()):
        raise Refusal(f"{path}: name: not a non-empty string")
    raw = data.get("slots") or {}
    if not isinstance(raw, dict):
        raise Refusal(f"{path}: slots: not an object")
    slots = {}
    for text, value in raw.items():
        if not isinstance(value, str) or not value.strip() or "\n" in value:
            raise Refusal(f"{path}: slot {text!r}: not a one-line non-empty string")
        if common.PLACEHOLDER.fullmatch(value.strip()):
            raise Refusal(f"{path}: slot {text!r}: a placeholder, not a value")
        slots[key_of(text, path)] = Value(value.strip(), "answers")
    plugins = data.get("plugins")
    if plugins is not None and (not isinstance(plugins, list)
                                or not all(isinstance(name, str) for name in plugins)):
        raise Refusal(f"{path}: plugins: not a list of plugin names")
    development = data.get("development")
    if development is not None and not isinstance(development, bool):
        raise Refusal(f"{path}: development: not true or false")
    return Answers(path, name, slots, tuple(plugins) if plugins is not None else None, development)


def merge(base, extra):
    if isinstance(base, dict) and isinstance(extra, dict):
        merged = dict(base)
        for key, value in extra.items():
            merged[key] = merge(merged[key], value) if key in merged else value
        return merged
    if isinstance(base, list) and isinstance(extra, list):
        return base + [value for value in extra if value not in base]
    return extra


def unmerge(base, extra):
    if isinstance(base, dict) and isinstance(extra, dict):
        kept = dict(base)
        for key, value in extra.items():
            if key in kept:
                rest = unmerge(kept[key], value)
                if rest is None or rest == {} and isinstance(value, dict):
                    del kept[key]
                else:
                    kept[key] = rest
        return kept
    if isinstance(base, list) and isinstance(extra, list):
        return [value for value in base if value not in extra]
    return None if base == extra else base


def retire(settings):
    permissions = settings.get("permissions")
    if not isinstance(permissions, dict):
        return settings, []
    kept = dict(permissions)
    removed = []
    for name, rules in RETIRED.items():
        if isinstance(permissions.get(name), list):
            removed += [(name, rule) for rule in permissions[name] if rule in rules]
            kept[name] = [rule for rule in permissions[name] if rule not in rules]
    return dict(settings, permissions=kept), removed


def twin_calls(settings):
    permissions = settings.get("permissions")
    allow = permissions.get("allow") if isinstance(permissions, dict) else None
    if common.PYTHON == "python3" or not isinstance(allow, list):
        return settings, []
    calls = [CALL_RULE.fullmatch(rule) for rule in allow if isinstance(rule, str)]
    twins = dict.fromkeys(f"Bash({common.PYTHON} {match[1]})" for match in calls if match)
    added = [rule for rule in twins if rule not in allow]
    return dict(settings, permissions=dict(permissions, allow=allow + added)), added


def plugin_settings(marketplace, plugins, development, one_checkout):
    harness = marketplace.plugin("harness")
    known = {MARKETPLACE: {"source": marketplace.source}}
    enabled = {f"harness@{MARKETPLACE}": True}
    for plugin in plugins:
        enabled[f"{plugin.name}@{MARKETPLACE}"] = True
    if development:
        known[PSTACK_MARKETPLACE] = {"source": dict(PSTACK_SOURCE)}
        enabled[PSTACK_ID] = True
    settings = {"extraKnownMarketplaces": known, "enabledPlugins": enabled}
    settings = merge(settings, harness.filled(load_json(PERMISSIONS)))
    for plugin in plugins:
        for fragment in plugin.fragments(one_checkout):
            settings = merge(settings, fragment)
    return settings


def dump_json(value):
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def empty_status(title, today):
    return f"# STATUS - {title}\n\nupdated: {today.isoformat()}\n\n## Current\n"


def quoted(text):
    return f'"{text}"' if not text or any(char.isspace() for char in text) else text


def marketplace_argument(source):
    kind = source.get("source")
    ref = f"#{source['ref']}" if source.get("ref") else ""
    if kind == "directory" and source.get("path"):
        return f'"{Path(source["path"]).as_posix()}"'
    if kind == "github" and source.get("repo"):
        return quoted(f"{source['repo']}{ref}")
    if kind == "git" and source.get("url"):
        return quoted(f"{source['url']}{ref}")
    if kind == "url" and source.get("url"):
        return quoted(str(source["url"]))
    raise Refusal(f"marketplace source {json.dumps(source)}: not a directory, github, git or url "
                  f"source")


def setting(settings, table, name):
    entries = settings.get(table) if isinstance(settings, dict) else None
    return entries.get(name) if isinstance(entries, dict) else None


def install_commands(settings, marketplace, plugins, development):
    scope = "--scope project"
    sources = {MARKETPLACE: marketplace.source}
    if development:
        sources[PSTACK_MARKETPLACE] = PSTACK_SOURCE
    steps = []
    for name, source in sources.items():
        declared = setting(settings, "extraKnownMarketplaces", name)
        if not isinstance(declared, dict) or declared.get("source") != source:
            steps.append((f"claude plugin marketplace add {marketplace_argument(source)} {scope}",
                          f"its settings do not declare the {name} marketplace with this source"))
    ids = [f"harness@{MARKETPLACE}"] + [f"{plugin.name}@{MARKETPLACE}" for plugin in plugins]
    ids += [PSTACK_ID] if development else []
    steps += [(f"claude plugin install {ident} {scope}", f"its settings do not enable {ident}")
              for ident in ids if setting(settings, "enabledPlugins", ident) is not True]
    return steps


def install_lines(steps, place):
    if not steps:
        return [f"install: none; {SETTINGS_REL.as_posix()} declares each marketplace and enables "
                f"each plugin, so the plugins load when a session opens in {place}"]
    return [f"install from {place} ({case}): {command}" for command, case in steps]
