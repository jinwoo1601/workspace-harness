import dataclasses
import json
import os
import re
import sys
from pathlib import Path

import plastic
from plastic import Refusal

PREFIX = "harness-plastic guard: kernel rule 7 - "
GUARDED = frozenset(("Bash", "PowerShell", "Monitor"))
READ_SECONDS = 30
BUDGET_SECONDS = 60
CM_WORD = re.compile(r"(?<![\w.-])c\\*m(?:\\*\.\\*e\\*x\\*e)?(?![\w.-])", re.IGNORECASE)
CM_NAMES = ("cm", "cm.exe")
UNSPELLED = re.compile(r"[\\`]\r?\n|[\"'`^]")
SUBSTITUTION = re.compile(r"\$\([^()]*\)|`[^`]*`")
ANSI_C = re.compile(r"\$'((?:[^'\\]|\\.)*)'", re.DOTALL)
ANSI_ESCAPE = re.compile(r"\\(?:x([0-9A-Fa-f]{1,2})|u([0-9A-Fa-f]{1,4})|U([0-9A-Fa-f]{1,8})"
                         r"|([0-7]{1,3})|c(.)|(.))", re.DOTALL)
ANSI_NAMED = {"a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "n": "\n", "r": "\r",
              "t": "\t", "v": "\v"}
SWITCHES = re.compile(r"(?<![\w.-])((?:\\*[/-]\\*[A-Za-z])+)")
HOLE = re.compile(r"\$\{[^}]*\}|\$\w+|\$.?|%[^%\s]*%|![^!\s]*!|\{[^{}]*\}|\[[^\]]*\]|[*?]")
PIECE = re.compile(r"[^\s/\\]+")
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
CDPATH = re.compile(r"CDPATH(?:\+?=|$)")
BY_GUID = re.compile(r"(?:br:)?brguid:", re.IGNORECASE)
OPERATOR_CHARS = "();<>|&\n"
SEPARATORS = frozenset((";", "&&", "||", "|", "&", "|&", ";;", "\n"))
REDIRECTS = frozenset((">", ">>", "<", "<<", "<<<", ">&", "&>", "&>>", ">|", "<>", "<&"))
PIPES = frozenset(("|", "|&"))
KEYWORDS = frozenset(("{", "}", "!", "if", "then", "else", "elif", "do", "while", "until"))
LAUNCHERS = {
    "builtin": (frozenset(), 0), "command": (frozenset(), 0), "exec": (frozenset(("-a",)), 0),
    "time": (frozenset(), 0), "nohup": (frozenset(), 0),
    "nice": (frozenset(("-n", "--adjustment")), 0),
    "timeout": (frozenset(("-s", "--signal", "-k", "--kill-after")), 1),
    "env": (frozenset(("-u", "--unset", "-C", "--chdir")), 0),
}
HIDDEN_RUNNERS = frozenset(("eval", "source", ".", "xargs"))
SHELL_FLAGS = frozenset(("-c",))
STRING_FLAGS = {
    "sh": SHELL_FLAGS, "bash": SHELL_FLAGS, "zsh": SHELL_FLAGS, "dash": SHELL_FLAGS,
    "ksh": SHELL_FLAGS, "cmd": frozenset(("/c", "/k")),
    "powershell": frozenset(("-c", "-command", "-encodedcommand", "-ec", "-e")),
    "pwsh": frozenset(("-c", "-command", "-encodedcommand", "-ec", "-e")),
    "python": frozenset(("-c",)), "py": frozenset(("-c",)),
    "node": frozenset(("-e", "-p", "--eval", "--print")), "perl": frozenset(("-e", "-E")),
    "ruby": frozenset(("-e",)),
}

STASH, HISTORY, MAIN = "stash", "history", "main"
HOLDS = {
    STASH: "a subagent never touches the shared stash",
    HISTORY: "a subagent never removes or rewrites checked-in history",
    MAIN: "a subagent never touches the main branch",
}
TOP = {"ci": "checkin", "co": "checkout", "br": "branch", "cset": "changeset", "cs": "changeset",
       "unco": "undocheckout", "unc": "undochange", "repo": "repository", "wk": "workspace",
       "rm": "remove", "mv": "move", "sts": "setselector", "lb": "label", "att": "attribute",
       "stash": "shelveset", "shelvefile": "shelve", "rp": "replicate", "mb": "merge",
       "mergebranch": "merge", "stb": "switch", "switchtobranch": "switch", "rv": "revert",
       "synchronize": "sync", "autoci": "checkin", "autocheckin": "checkin"}
LEGACY = {name: verb for verb, names in (
    (("label", "create"), "mklb makelabel mklabel"), (("label", "delete"), "rmlb removelabel"),
    (("label", "rename"), "rnlb renamelabel"),
    (("attribute", "create"), "mkatt makeattribute"),
    (("attribute", "delete"), "rmatt removeattribute"),
    (("attribute", "rename"), "rnatt renameattribute"),
    (("attribute", "set"), "statt setattribute"),
    (("attribute", "unset"),
     "rmattr rmattributereal rmattributerealization removeattributerealization"),
    (("branch", "create"), "mkbr makebranch mkbranch"), (("branch", "delete"), "rmbr removebranch"),
    (("branch", "rename"), "rnbr renamebranch"),
    (("repository", "create"), "mkrep makerepository"),
    (("repository", "delete"), "rmrep removerepository"),
    (("repository", "rename"), "rnrep renamerepository"),
    (("repository", "add"), "addrep addrepository"),
    (("workspace", "create"), "mkwk makeworkspace mkworkspace"),
    (("workspace", "delete"), "rmwk removeworkspace"),
    (("workspace", "rename"), "rnwk renameworkspace"),
    (("workspace", "move"), "cwk changeworkspace chgworkspace"),
) for name in names.split()}
SUB = {"mk": "create", "rm": "delete", "remove": "delete", "mv": "move", "edit": "editcomment"}
GROUPS = frozenset(("shelveset", "changeset", "branch", "repository", "workspace", "label",
                    "attribute"))
LABEL_SUBS = frozenset(("create", "delete", "rename"))
ALWAYS = {
    ("shelve",): (STASH, ""),
    ("shelveset", "create"): (STASH, ""),
    ("shelveset", "apply"): (STASH, ""),
    ("shelveset", "delete"): (STASH, ""),
    ("changeset", "delete"): (HISTORY, ""),
    ("changeset", "move"): (HISTORY, ""),
    ("changeset", "editcomment"): (HISTORY, ""),
    ("branch", "delete"): (HISTORY, ""),
    ("repository", "delete"): (HISTORY, ""),
    ("repository", "rename"): (HISTORY, ""),
    ("setselector",): (MAIN, ": a selector can load the main branch"),
    ("sync",): (MAIN, ": a sync carries every branch, the main branch among them"),
}
STASH_SOURCES = frozenset((("merge",), ("switch",)))
PATH_VERBS = frozenset((("checkin",), ("undo",), ("undocheckout",), ("undochange",), ("revert",)))
CARRIERS = frozenset((("push",), ("pull",), ("replicate",)))
MARKERS = frozenset((("label", "create"), ("attribute", "set"), ("attribute", "unset")))
MAIN_SENSITIVE = PATH_VERBS | CARRIERS | MARKERS | {("switch",), ("merge",), ("branch", "rename")}
BRANCH_SPEC = ("br:", "brguid:")
NOT_A_PLACE = ("lb:", "cs:", "br:", "brguid:")
VALUED = frozenset(("-c", "-commentsfile", "--commentsfile"))
WORKSPACE_OPTIONS = ("--workspace", "-wk")


class Unreadable(Exception):
    pass


@dataclasses.dataclass(frozen=True)
class Segment:
    words: tuple
    targets: tuple
    before: str
    after: str

    @property
    def persists(self):
        return self.before not in PIPES and self.after not in PIPES | {"&"}


@dataclasses.dataclass(frozen=True)
class Call:
    verb: tuple
    operands: tuple
    directory: Path | None

    @property
    def shown(self):
        return "cm " + " ".join(self.verb)

    @property
    def options(self):
        return [word.lower() for word in self.operands if word.startswith("-")]

    def values(self, *names):
        return [value for key, _, value in (word.partition("=") for word in self.operands)
                if key.lower() in names and value]

    @property
    def positionals(self):
        found, skip = [], False
        for word in self.operands:
            if skip:
                skip = False
            elif word.startswith("-"):
                skip = word.lower() in VALUED
            else:
                found.append(word)
        return found

    def spec(self, *kinds):
        return next((word for word in self.positionals if word.lower().startswith(kinds)), None)

    def branch_operands(self):
        if self.verb == ("merge",):
            return self.values("--to", "--destination")
        if self.verb in CARRIERS | MARKERS:
            return [word for word in self.positionals if word.lower().startswith(BRANCH_SPEC)]
        return self.positionals if self.verb in (("switch",), ("branch", "rename")) else []


def command_name(word):
    name = word.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return name[:-len(".exe")] if name.endswith(".exe") else name


def runner_key(name):
    return "python" if re.fullmatch(r"python[\d.]*", name) else name


def to_path(text, base):
    if not text or text.startswith("~"):
        return None
    if os.name == "nt":
        drive = re.match(r"/([A-Za-z])(?=/|$)", text)
        if drive:
            text = drive[1] + ":" + (text[2:] or "/")
        if re.match(r"[A-Za-z]:(?![\\/])", text):
            return None
    path = Path(text)
    if path.is_absolute():
        return path
    return None if base is None else base / path


def folder_of(path):
    if path is None:
        return None
    path = Path(os.path.normpath(path))
    return path if path.is_dir() else path.parent


def tokens(command):
    found, word, quote, index, start = [], None, None, 0, 0
    while index < len(command):
        char = command[index]
        index += 1
        if quote:
            if char == quote:
                quote = None
            elif quote == '"' and char == "\\" and command[index:index + 1] in ('"', "\\"):
                word += command[index]
                index += 1
            else:
                word += char
        elif char in "'\"":
            quote, word = char, word or ""
        elif char == "\\":
            if index == len(command):
                raise Unreadable("its shell words do not parse (it ends in a backslash)")
            word = (word or "") + command[index]
            index += 1
        elif char in OPERATOR_CHARS or char in " \t\r":
            if word is not None and not (char in "<>" and command[start:index - 1].isdigit()):
                found.append((word, False))
            word = None
            if char in OPERATOR_CHARS:
                start = index - 1
                while index < len(command) and command[index] in OPERATOR_CHARS:
                    index += 1
                found.append((command[start:index], True))
            start = index
        else:
            word = (word or "") + char
    if quote:
        raise Unreadable("its shell words do not parse (a quotation is not closed)")
    return found if word is None else found + [(word, False)]


def split(command):
    segments, words, targets, before, target = [], [], [], "", False
    for token, operator in tokens(command):
        if not operator:
            (targets if target else words).append(token)
            target = False
        elif token in SEPARATORS:
            segments.append(Segment(tuple(words), tuple(targets), before, token))
            words, targets, before = [], [], token
        elif token in REDIRECTS:
            target = True
        elif token in ("(", ")"):
            raise Unreadable("it runs part of itself in a subshell")
        else:
            raise Unreadable(f"it holds the operator {token!r}")
    segments.append(Segment(tuple(words), tuple(targets), before, ""))
    return segments


def command_start(words, working):
    index, directory = 0, working
    while index < len(words):
        word = words[index]
        if ASSIGNMENT.match(word) or word in KEYWORDS:
            index += 1
            continue
        name = command_name(word)
        if name not in LAUNCHERS:
            break
        valued, operands = LAUNCHERS[name]
        index += 1
        while index < len(words) and words[index].startswith("-"):
            option, equals, value = words[index].partition("=")
            if option in valued and not equals:
                index += 1
                value = words[index] if index < len(words) else ""
            if name == "env" and option in ("-S", "--split-string"):
                raise Unreadable("env -S runs a string")
            if name == "env" and option in ("-C", "--chdir"):
                directory = to_path(value, working)
            index += 1
        index += operands
    return index, directory


def subcommand(words, owner):
    index = next((place for place, word in enumerate(words) if not word.startswith("-")), len(words))
    if index == len(words):
        return None, words
    bare = next((word for word in words[:index] if "=" not in word), None)
    if bare is not None:
        raise Unreadable(f"the option {bare} before the subcommand of cm {owner} could take the "
                         "word after it as its value")
    return words[index].lower(), words[:index] + words[index + 1:]


def read_verb(words):
    if not words:
        return (), ()
    top, operands = words[0].lower(), list(words[1:])
    while top == "partial":
        top, operands = subcommand(operands, "partial")
        if top is None:
            return (), tuple(operands)
    top = TOP.get(top, top)
    if top in LEGACY:
        return LEGACY[top], tuple(operands)
    if top in GROUPS:
        sub, rest = subcommand(operands, top)
        if sub is not None:
            sub = SUB.get(sub, sub)
            if top == "label" and sub not in LABEL_SUBS:
                return (top, "create"), tuple(operands)
            return (top, sub), tuple(rest)
    return (top,), tuple(operands)


def calls_in(command, cwd):
    if "$(" in command or "`" in command:
        raise Unreadable("it holds a command substitution")
    if "$" in command:
        raise Unreadable("it holds a $ expansion")
    working, found = cwd, []
    for segment in split(command):
        if any(CDPATH.match(word) for word in segment.words):
            raise Unreadable("it sets CDPATH, which changes where cd goes")
        call, placed, working = read_segment(segment, working)
        stray = [word for position, word in enumerate(segment.words) if position not in placed]
        if any(holds_cm(word) for word in stray + list(segment.targets)):
            raise Unreadable("a cm word the guard cannot place in a cm call")
        if call is not None:
            found.append(call)
    return found


def read_segment(segment, working):
    words = segment.words
    index, directory = command_start(words, working)
    if index >= len(words):
        return None, range(0), working
    name = words[index]
    base = command_name(name)
    if base in HIDDEN_RUNNERS:
        raise Unreadable(f"{name} runs words the guard cannot see")
    flags = STRING_FLAGS.get(runner_key(base))
    if flags is not None and (segment.before in PIPES
                              or any(word.lower() in flags for word in words[index + 1:])):
        raise Unreadable(f"{name} is given a string to run")
    if base in ("cd", "pushd", "popd"):
        operands = words[index + 1:]
        if len(operands) > 1 or any(word.startswith(("-", "+")) and word != "-" for word in operands):
            raise Unreadable(f"it holds a {base} with an option or more than one operand")
        if segment.persists:
            target = operands[0] if operands else None
            known = base != "popd" and target not in (None, "-")
            working = to_path(target, working) if known else None
        return None, range(0), working
    if base == "cm":
        verb, operands = read_verb(words[index + 1:])
        return Call(verb, operands, directory), range(index, len(words)), working
    return None, range(0), working


class Project:
    def __init__(self, folders):
        self.folders = folders
        self.main = None
        self.deadline = plastic.Deadline(BUDGET_SECONDS)

    def main_branch(self):
        if self.main is None:
            root = plastic.main_checkout(*self.folders)
            self.main = plastic.branch_key(
                plastic.read_facts(root / "CLAUDE.md").need(plastic.MAIN))
        return self.main

    def branch_at(self, place):
        return plastic.where(place, timeout=self.deadline.timeout(READ_SECONDS)).branch


def refused(kind, what):
    return PREFIX + f"{HOLDS[kind]} ({what})"


def places(call):
    if call.verb == ("branch", "rename") or call.verb in CARRIERS or call.verb[0] == "attribute":
        return []
    if call.verb == ("label", "create"):
        targets = call.positionals[1:]
        paths = [word for word in targets if not word.lower().startswith(NOT_A_PLACE)]
        return [folder_of(to_path(word, call.directory)) for word in paths] or (
            [] if targets else [call.directory])
    found = [call.directory]
    if call.verb in PATH_VERBS:
        found += [folder_of(to_path(word, call.directory)) for word in call.positionals]
        if "-" in call.operands:
            found.append(None)
    return found + [folder_of(to_path(value, call.directory))
                    for value in call.values(*WORKSPACE_OPTIONS)]


def judge(call, project):
    if call.verb in ALWAYS:
        kind, why = ALWAYS[call.verb]
        return refused(kind, call.shown + why)
    shelve = call.spec("sh:")
    if call.verb in STASH_SOURCES and shelve:
        return refused(STASH, f"{call.shown} {shelve}")
    if call.verb == ("merge",) and "--shelve" in call.options:
        return refused(STASH, "cm merge --shelve")
    reach = call.spec("cs:", "lb:")
    if call.verb == ("switch",) and reach:
        return refused(MAIN, f"cm switch {reach}: a switch by changeset or label can "
                             "reach the main branch")
    if call.verb not in MAIN_SENSITIVE or call.verb == ("merge",) and "--merge" not in call.options:
        return None
    if call.verb in CARRIERS and not call.branch_operands():
        return PREFIX + f"cannot tell which branch {call.shown} carries, so it is refused"
    guid = next((word for word in call.branch_operands() if BY_GUID.match(word.strip())), None)
    if guid is not None:
        return refused(MAIN, f"{call.shown} {guid}: a branch named by GUID could be the main branch")
    try:
        main = project.main_branch()
    except Refusal as refusal:
        return PREFIX + f"cannot check {call.shown}: {refusal}"
    for operand in call.branch_operands():
        if plastic.branch_key(operand) == main:
            return refused(MAIN, f"{call.shown} naming {operand}")
    for place in places(call):
        if place is None:
            return PREFIX + f"cannot tell which workspace {call.shown} touches, so it is refused"
        try:
            branch = project.branch_at(place)
        except Refusal as refusal:
            return PREFIX + f"cannot read the workspace {call.shown} touches at {place}: {refusal}"
        if plastic.branch_key(branch) == main:
            return refused(MAIN, f"{call.shown} in {place}, on {branch}")
    return None


def unescaped(match):
    hexadecimal = match[1] or match[2] or match[3]
    if hexadecimal:
        return chr(min(int(hexadecimal, 16), sys.maxunicode))
    if match[4]:
        return chr(int(match[4], 8))
    if match[5]:
        return chr(ord(match[5]) & 31)
    return ANSI_NAMED.get(match[6], match[6])


def ansi_c(match):
    return ANSI_ESCAPE.sub(unescaped, match[1])


def could_spell_cm(piece):
    parts = HOLE.split(piece)
    if len(parts) == 1 or not re.search("[cm]", "".join(parts), re.IGNORECASE):
        return False
    pattern = re.compile(".*".join(map(re.escape, parts)), re.IGNORECASE | re.DOTALL)
    return any(pattern.fullmatch(name) for name in CM_NAMES)


def masked(text):
    while (shorter := SUBSTITUTION.sub("$_", text)) != text:
        text = shorter
    return text


def holds_cm(text):
    decoded = ANSI_C.sub(ansi_c, text)
    plain = UNSPELLED.sub("", decoded)
    pieces = PIECE.findall(UNSPELLED.sub("", masked(decoded)))
    return bool(CM_WORD.search(plain) or CM_WORD.search(SWITCHES.sub(r"\1 ", plain))
                or any(could_spell_cm(piece) for piece in pieces))


def decide(payload):
    if not isinstance(payload, dict):
        raise ValueError("the hook input is not a JSON object")
    tool = payload.get("tool_name")
    if tool not in GUARDED or not payload.get("agent_id"):
        return None
    tool_input = payload.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str) or not holds_cm(command):
        return None
    unreadable = PREFIX + "a subagent's cm command is refused when the guard cannot read it: "
    if tool != "Bash":
        return unreadable + f"it reads only Bash commands, and this {tool} command holds cm"
    cwd = payload.get("cwd")
    working = Path(cwd) if isinstance(cwd, str) and cwd else None
    folders = [os.environ.get("CLAUDE_PROJECT_DIR") or cwd or ".", *([cwd] if cwd else [])]
    project = Project(folders)
    try:
        calls = calls_in(command.replace("\\\n", ""), working)
    except Unreadable as unread:
        return unreadable + str(unread)
    for call in calls:
        reason = judge(call, project)
        if reason is not None:
            return reason
    return None


def main():
    try:
        reason = decide(json.loads(sys.stdin.buffer.read().decode("utf-8")))
    except Exception as error:
        reason = PREFIX + f"the guard failed ({type(error).__name__}: {error}), so the call is refused"
    if reason is not None:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                 "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
