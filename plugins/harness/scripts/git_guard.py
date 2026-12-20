from __future__ import annotations

import dataclasses
import json
import os
import re
import shlex
import shutil
import sys
import tempfile
from pathlib import Path

import common
import hooklib

ROLE = "harness git guard"
PREFIX = "harness git guard: kernel rule 7 - "
GUARDED = frozenset(("Bash", "PowerShell", "Monitor"))
DEFAULT_MAINS = ("main", "master")
GIT_WORD = re.compile(r"(?<![\w.-])git(?:\.exe)?(?![\w.-])", re.IGNORECASE)
ANSI_C = re.compile(r"\$'((?:[^'\\]|\\.)*)'", re.DOTALL)
ANSI_ESCAPE = re.compile(r"\\(?:x([0-9A-Fa-f]{1,2})|u([0-9A-Fa-f]{1,4})|U([0-9A-Fa-f]{1,8})"
                         r"|([0-7]{1,3})|c(.)|(.))", re.DOTALL)
ANSI_NAMED = {"a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "n": "\n", "r": "\r",
              "t": "\t", "v": "\v"}
HEREDOC = re.compile(r"(?<!<)<<(-?)[ \t]*(['\"]?)([A-Za-z_][\w-]*)\2")
HOLE = ""
ESCAPED = {" ": "", '"': "", "'": "", "\\": ""}
ESCAPED.update({character: chr(0xE010 + offset) for offset, character in enumerate("$`;&|<>()")})
BRACES = {"{": "\ue006", ",": "\ue007", "}": "\ue008"}
OPEN, COMMA, CLOSE = BRACES.values()
HIDDEN, PHANTOM, QUOTED_EMPTY, HIDDEN_DOT = "\ue009", "\ue00a", "\ue00b", "\ue00c"
HIDES = {",": HIDDEN, ".": HIDDEN_DOT}
RESTORED = str.maketrans({HIDDEN: ",", PHANTOM: "", QUOTED_EMPTY: "", HIDDEN_DOT: ".", **{
    mark: character for character, mark in (*ESCAPED.items(), *BRACES.items())}})
MARKS = re.compile("[\ue000-\ue01f]")
SEQUENCE = re.compile(r"(?:([+-]?[0-9]{1,18})\.\.([+-]?[0-9]{1,18})|([A-Za-z])\.\.([A-Za-z]))"
                      r"(?:\.\.([+-]?[0-9]{1,18}))?")
PADDED = re.compile(r"-?0[0-9]")
EXPANSION_LIMIT = 4096
BRACE_GROUPS = 64
BRACED_LENGTH = 8192
PUNCTUATION = "();<>|&\n"
REDIRECTS = frozenset(("<", ">", ">>", "<<", "<<<", ">&", "<&", "&>", "&>>", ">|", "<>"))
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\+?=")
KEYWORDS = frozenset(("if", "then", "else", "elif", "while", "until", "do", "!", "{", "}"))
WRAPPERS = {
    "command": frozenset(), "exec": frozenset(("-a",)), "time": frozenset(),
    "nohup": frozenset(), "nice": frozenset(("-n", "--adjustment")),
    "timeout": frozenset(("-s", "--signal", "-k", "--kill-after")),
    "env": frozenset(("-u", "--unset", "-C", "--chdir")),
    "xargs": frozenset(("-a", "-d", "-E", "-I", "-L", "-n", "-P", "-s")),
}
CHDIR = frozenset(("cd", "pushd", "chdir", "set-location", "sl", "push-location"))
CHDIR_WORD = re.compile(r"(?<![\w.-])(?:" + "|".join(CHDIR) + r")(?![\w.-])", re.IGNORECASE)
RUNNERS = {
    "bash": ("-c",), "sh": ("-c",), "zsh": ("-c",), "dash": ("-c",), "ksh": ("-c",),
    "powershell": ("-c", "-command", "-encodedcommand", "-ec", "-e"),
    "pwsh": ("-c", "-command", "-encodedcommand", "-ec", "-e"),
    "python": ("-c",), "python3": ("-c",), "py": ("-c",), "cmd": ("/c", "/k"),
    "eval": None, "invoke-expression": None, "iex": None,
}
GLOBAL_VALUED = frozenset(("-C", "-c", "--git-dir", "--work-tree", "--namespace",
                           "--super-prefix", "--config-env", "--attr-source", "--shallow-file"))
GLOBAL_SET = re.compile(r"GIT_CONFIG\w*|GIT_SSH\w*|GIT_EXEC_PATH", re.IGNORECASE)
BARE = "\ue005"
SPREADS = {True: "$*?[{", False: "$,{"}
STARTS = " \t\n;&|()"
SPLITS = re.compile(r"\$(?:@|\{[^}]*[@!])")
GIT_DIR_SET = "GIT_DIR="
SUBSHELL = "()"
GROUPED = frozenset(("function", "coproc", None))
TIMED = frozenset(("time", "-p", "--"))
PUSH_VALUED = frozenset(("-o", "--push-option", "--repo", "--receive-pack", "--exec"))
PUSH_REWRITES = frozenset(("--force", "--force-with-lease", "--force-if-includes", "--mirror",
                           "--delete", "--prune"))
PUSH_ALL = frozenset(("--all", "--branches"))
PUSH_SHORTS = "fd"
SPELLED = ("commit", "add")
CONFIG_GLOBALS = frozenset(("-c", "--config-env"))
HARMLESS_GLOBALS = frozenset(("-p", "--paginate", "-P", "--no-pager", "--no-optional-locks",
                              "--no-advice"))
HEAD_REF = "ref: refs/heads/"

STASH = PREFIX + ("a subagent never touches the shared stash (git stash {form}); commit in "
                  "your own tree instead; git stash list and git stash show stay allowed.")
ON_MAIN = PREFIX + ("a subagent never changes the main branch (git {verb} on {branch} in "
                    "{where}); work on your own branch in your own tree.")
MOVE_MAIN = PREFIX + ("a subagent never moves or deletes the main branch (git {verb} {flags}"
                      "naming {branch}).")
PUSH_MAIN = PREFIX + "a subagent never pushes to the main branch (git push {what})."
REWRITE = PREFIX + ("a subagent never forces a push or rewrites pushed history (git push "
                    "{word}); push without it.")
DENY_PUSH = ("harness git guard: git push {word} can rewrite or delete pushed history or carry "
             "every branch, and the permission rules cannot spell every form of it; the call is "
             "refused. Push the branch without it, or leave the push to the human.")
DENY_SPELLED = ("harness git guard: the `git -C * {word} *` allow also matches git {shown}, which "
                "is a git {form}, not a plain git -C <path> {word}, and can discard work or change "
                "what git runs; the call is refused.")
ASK_SPELLED = ("harness git guard: the `git -C * {word} *` allow also matches git {shown}, which "
               "is not a plain git -C <path> {word}; confirm it.")
DENY_GLOBAL = ("harness git guard: git {shown} carries {word} before its verb, which sets git "
               "configuration for the call and so can make git run any command; the call is "
               "refused. Run it without {word}.")
ASK_GLOBAL = ("harness git guard: git {shown} carries {word} before its verb, which can change "
              "what git runs, and the permission rules' wildcards cannot tell it from a plain "
              "call; confirm it.")
ASK_EXPANDS = ("harness git guard: git {shown} has {word} where git reads its options and verb, "
               "and the shell can expand it into options the permission rules cannot see; "
               "confirm it.")
ASK_BRACES = (f"harness git guard: a brace expansion in this call is larger than the guard "
              f"reads (more than {EXPANSION_LIMIT} words, {BRACE_GROUPS} groups in a word or "
              f"{BRACED_LENGTH} characters in a word); confirm it.")
ASK_MARKS = ("harness git guard: the call holds characters from U+E000 to U+E01F, which the guard "
             "uses as its own marks while it reads; confirm it.")
STRAY = ("harness git guard: this command moves the shell into the main checkout ({path}). This "
         "session works in its own tree ({tree}), and Claude Code refuses every later command run "
         "from the main checkout, a cd back included, so the session could not recover; the call "
         "is refused. Read a file there with the Read tool, and run commands from this tree.")
NOT_CHECKED = "harness git guard: not checked ({why}); the call takes the normal permission flow"
GIT_MISSING = "harness git guard: git not found; not checked"
MARKED = re.compile(HOLE + r"(\d+)" + HOLE)
REBASE_VALUED = frozenset(("--onto", "-s", "--strategy", "-X", "--strategy-option", "-x",
                           "--exec"))
CREATES = {"checkout": "bB", "switch": "cC"}


class Unreadable(Exception):
    pass


class Unsure(Exception):
    pass


@dataclasses.dataclass(frozen=True)
class Invocation:
    verb: str
    operands: tuple
    where: str | None
    branch: str | None = None
    head: tuple = ()
    preset: tuple = ()
    expanded: str | None = None


@dataclasses.dataclass(frozen=True)
class Reading:
    invocations: tuple
    unread: tuple
    moves: tuple = ()


def to_path(text, base):
    if not text or HOLE in text or "$" in text or "`" in text or "%" in text:
        return None
    if text == "~" or text.startswith(("~/", "~\\")):
        text = os.path.expanduser(text)
    if os.name == "nt" and text[:1] == "/":
        parts = text.split("/", 2)
        if parts[1] == "tmp":
            text = tempfile.gettempdir() + text[len("/tmp"):]
        elif len(parts[1]) == 1 and parts[1].isalpha():
            text = parts[1].upper() + ":/" + (parts[2] if len(parts) > 2 else "")
        else:
            return None
    if os.path.isabs(text) and (os.name != "nt" or os.path.splitdrive(text)[0]):
        return os.path.normpath(text)
    if base is None or text[:1] in "/\\" or (len(text) > 1 and text[1] == ":"):
        return None
    return os.path.normpath(os.path.join(base, text))


def drop_heredocs(command):
    kept, pending = [], []
    for line in command.split("\n"):
        if pending:
            strip_tabs, word = pending[0]
            if (line.lstrip("\t") if strip_tabs else line).rstrip("\r") == word:
                pending.pop(0)
            continue
        kept.append(line)
        pending = [(bool(match[1]), match[3]) for match in HEREDOC.finditer(line)]
    return "\n".join(kept)


def closing(text, position, bash):
    depth, quote = 1, None
    while position < len(text):
        character = text[position]
        if bash and character == "\\" and quote != "'":
            position += 2
            continue
        if quote is not None:
            if character == quote:
                quote = None
        elif character in "'\"":
            quote = character
        elif character == "(":
            depth += 1
        elif character == ")":
            depth -= 1
            if depth == 0:
                return position
        position += 1
    return None


def unescaped(match):
    number = match[1] or match[2] or match[3]
    if number:
        return chr(min(int(number, 16), sys.maxunicode))
    if match[4]:
        return chr(int(match[4], 8))
    if match[5]:
        return chr(ord(match[5]) & 31)
    return ANSI_NAMED.get(match[6], match[6])


def hole(out, bodies, body, bare):
    out.append(f"{BARE if bare else ''}{HOLE}{len(bodies)}{HOLE}{PHANTOM if ',' in body else ''}")
    bodies.append(body)


def lift(command, bash):
    out, bodies, quote, index, braces, opened = [], [], None, 0, 0, -1
    while index < len(command):
        character = command[index]
        if quote == "'":
            quote = None if character == "'" else quote
        elif not bash and character == "`":
            following = command[index + 1:index + 2]
            if following in ESCAPED:
                out.append(ESCAPED[following])
            elif following and following not in PUNCTUATION:
                out.append(following)
            else:
                out.append(command[index:index + 2])
            index += 2
            continue
        elif bash and character == "\\":
            following = command[index + 1:index + 2]
            escapable = '"\\$`' if quote == '"' else ESCAPED
            if following and following in escapable:
                out.append(ESCAPED[following])
            elif quote is None and following and following not in PUNCTUATION:
                out.append(HIDDEN_DOT if following == "." else following)
            else:
                out.append(command[index:index + 2].replace(".", HIDDEN_DOT))
            index += 2
            continue
        elif bash and quote is None and character == "$" and command[index + 1:index + 2] == '"':
            index += 1
            continue
        elif bash and quote is None and character == "$" and command[index + 1:index + 2] == "'":
            match = ANSI_C.match(command, index)
            if match is None:
                raise Unreadable("an unclosed quote")
            text = ANSI_ESCAPE.sub(unescaped, match[1])
            if MARKS.search(text):
                raise Unsure(ASK_MARKS)
            text = text.replace("'", ESCAPED["'"]).translate(str.maketrans(HIDES))
            out.append("'" + (text or QUOTED_EMPTY) + "'")
            index = match.end()
            continue
        elif character in "'\"":
            quote = character if quote is None else (None if quote == character else quote)
        elif character == "$" and command[index + 1:index + 2] == "(":
            end = closing(command, index + 2, bash)
            if end is None:
                raise Unreadable("an unclosed substitution")
            hole(out, bodies, command[index + 2:end], quote is None)
            index = end + 1
            continue
        elif bash and quote is None and character in "<>" and command[index + 1:index + 2] == "(":
            end = closing(command, index + 2, bash)
            if end is None:
                raise Unreadable("an unclosed process substitution")
            hole(out, bodies, command[index + 2:end], False)
            index = end + 1
            continue
        elif not bash and quote is None and command.startswith("<#", index):
            end = command.find("#>", index + 2)
            if end < 0:
                raise Unreadable("an unclosed comment")
            index = end + 2
            continue
        elif quote is None and not braces and character == "#" and (not out or out[-1] in STARTS):
            end = command.find("\n", index)
            index = len(command) if end < 0 else end
            continue
        elif bash and character == "`":
            end = command.find("`", index + 1)
            if end < 0:
                raise Unreadable("an unclosed backtick")
            hole(out, bodies, command[index + 1:end], quote is None)
            index = end + 1
            continue
        active = bash and quote is None and not braces and character in BRACES
        if quote is None and character == "{" and (braces or out[-1:] == ["$"]):
            braces += 1
            active = False
        elif quote is None and character == "}" and braces:
            braces -= 1
        if quote is None and (character in SPREADS[bash] or (
                not bash and character == "@" and (not out or out[-1] in STARTS))) or (
                bash and quote == '"' and SPLITS.match(command, index)):
            out.append(BARE)
        if character in "'\"" and quote == character:
            opened = len(out)
        elif bash and character in "'\"" and quote is None and opened == len(out) - 1:
            out.append(QUOTED_EMPTY)
        if bash and character in HIDES and (quote is not None or braces):
            character = HIDES[character]
        out.append(BRACES[character] if active else character)
        index += 1
    return "".join(out), bodies


class Word(str):
    def __new__(cls, raw):
        word = super().__new__(cls, raw.replace(BARE, "").translate(RESTORED))
        word.expands = BARE in raw
        return word


OPENS = Word(BARE + "(")


def gobble(text, index, satisfy):
    level, ready = 0, satisfy != CLOSE
    while index < len(text):
        character = text[index]
        if character == satisfy and not level and ready:
            if not (satisfy == OPEN and text[index + 1:index + 2] == CLOSE
                    and not text[:index].strip(BARE)):
                return index
        elif character == OPEN:
            level += 1
        elif character == CLOSE and level:
            level -= 1
        elif satisfy == CLOSE and not level and (character == COMMA or (
                text.startswith("..", index) and text[index + 2:index + 3] != CLOSE)):
            ready = True
        index += 1
    return None


def sequence(body):
    match = SEQUENCE.fullmatch(body)
    if match is None:
        return None
    low, high, first, last, step = match.groups()
    start, end = (int(low), int(high)) if low else (ord(first), ord(last))
    step = (abs(int(step or 1)) or 1) * (1 if end >= start else -1)
    if abs(end - start) // abs(step) >= EXPANSION_LIMIT:
        raise Unsure(ASK_BRACES)
    values = range(start, end + (1 if step > 0 else -1), step)
    if not low:
        return [chr(value) for value in values]
    width = max(len(low), len(high)) if PADDED.match(low) or PADDED.match(high) else 0
    return [str(value).zfill(width) for value in values]


def braced(text):
    start, end = gobble(text, 0, OPEN), None
    while start is not None and end is None:
        end = gobble(text, start + 1, CLOSE)
        start = start if end is not None else gobble(text, start + 1, OPEN)
    if start is None:
        return [text]
    amble, rest = text[start + 1:end], text[end + 1:]
    if COMMA in amble or HIDDEN in amble or PHANTOM in amble:
        cuts = [-1]
        while (cut := gobble(amble, cuts[-1] + 1, COMMA)) is not None:
            cuts.append(cut)
        tack = [word for left, right in zip(cuts, cuts[1:] + [len(amble)])
                for word in braced(amble[left + 1:right])]
        if len(tack) > EXPANSION_LIMIT:
            raise Unsure(ASK_BRACES)
    else:
        tack = sequence(amble)
        if tack is None and not rest:
            return [text]
        tack = tack or [OPEN + amble + CLOSE]
    rests = braced(rest)
    if len(tack) * len(rests) > EXPANSION_LIMIT:
        raise Unsure(ASK_BRACES)
    return [text[:start] + word + after for word in tack for after in rests]


def expansions(word):
    if OPEN not in word:
        return [word]
    if word.count(OPEN) > BRACE_GROUPS or len(word) > BRACED_LENGTH:
        raise Unsure(ASK_BRACES)
    pieces = braced(word)
    return pieces if pieces == [word] else [piece for piece in pieces if piece.strip(BARE)]


def tokens(text):
    lexer = shlex.shlex(text, posix=True, punctuation_chars=PUNCTUATION)
    lexer.whitespace_split = True
    lexer.escape = ""
    lexer.commenters = ""
    lexer.whitespace = lexer.whitespace.replace("\n", "")
    found, made = [], 0
    try:
        for word in lexer:
            pieces = expansions(word)
            made += len(pieces) if len(pieces) > 1 else 0
            if made > EXPANSION_LIMIT:
                raise Unsure(ASK_BRACES)
            found.extend(map(Word, pieces))
        return found
    except ValueError:
        raise Unreadable("an unclosed quote") from None


def lead(words):
    return next((word for word in words if word not in KEYWORDS and word not in TIMED), None)


def segments(words, bash):
    found, current, skip = [], [], False
    for word in words:
        if skip:
            skip = False
        elif word in REDIRECTS:
            if current and (current[-1].isdigit() or (not bash and current[-1] == "*")):
                current.pop()
            skip = True
        elif (word in ("{", "}") and not (bash and current and (
                word == "}" or lead(current) not in GROUPED))) or (
                word and all(c in PUNCTUATION for c in word)):
            if not bash and current and word[0] == "(":
                current.append(OPENS)
            found.append(current)
            current = []
            if bash:
                found.extend(c for c in word if c in SUBSHELL)
        else:
            current.append(word)
    found.append(current)
    return [segment for segment in found if segment]


def command_name(word):
    name = word.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return name[:-len(".exe")] if name.endswith(".exe") else name


def command_start(words, working):
    index, assigned = 0, []
    while index < len(words):
        word, name = words[index], command_name(words[index])
        if ASSIGNMENT.match(word) or word in KEYWORDS:
            assigned.append(word)
            index += 1
            continue
        if name not in WRAPPERS:
            break
        valued = WRAPPERS[name]
        index += 1
        while index < len(words) and (words[index].startswith("-")
                                      or (name == "env" and ASSIGNMENT.match(words[index]))):
            assigned.append(words[index])
            option, _, value = words[index].partition("=")
            if words[index] in valued:
                value = words[index + 1] if index + 1 < len(words) else ""
                index += 1
            if name == "env" and option in ("-C", "--chdir"):
                working = to_path(value, working)
            index += 1
        if name == "timeout":
            index += 1
    repository = next((word[len(GIT_DIR_SET):] for word in reversed(assigned)
                       if word.startswith(GIT_DIR_SET)), None)
    preset = tuple(word for word in assigned if ASSIGNMENT.match(word))
    return index, working, repository, preset


def chdir_target(words):
    for index, word in enumerate(words):
        if word.lower() in ("-path", "-literalpath"):
            word = words[index + 1] if index + 1 < len(words) else None
            return None if word is OPENS else word
        if not word.startswith("-"):
            return None if word is OPENS else word
    return None


def git_invocation(arguments, working, repository, preset=()):
    where, index = working, 0
    while index < len(arguments) and arguments[index].startswith("-"):
        option, value = arguments[index], None
        if option.startswith("--") and "=" in option:
            option, value = option.split("=", 1)
            index += 1
        elif option in GLOBAL_VALUED:
            if index + 1 >= len(arguments):
                return None
            value = arguments[index + 1]
            index += 2
        else:
            index += 1
        if option == "-C":
            where = to_path(value, where)
        elif option == "--git-dir":
            repository = value
    if index >= len(arguments):
        if arguments[-1:] and arguments[-1] is OPENS:
            return Invocation("(", (), where, head=tuple(arguments[:-1]), preset=preset,
                              expanded="(")
        return None
    if repository is not None:
        where = to_path(repository, where)
    verb = arguments[index]
    computed = getattr(verb, "expands", False) or "$" in verb or HOLE in verb
    return Invocation(verb, tuple(word for word in arguments[index + 1:] if word is not OPENS),
                      where, head=tuple(arguments[:index]), preset=preset,
                      expanded=next((word for word in arguments[:index]
                                     if getattr(word, "expands", False)),
                                    verb if computed else None))


def read(command, bash, working, branches=None):
    if MARKS.search(command):
        raise Unsure(ASK_MARKS)
    if bash:
        command = command.replace("\\\r\n", "").replace("\\\n", "")
    else:
        command = command.replace("`\r\n", " ").replace("`\n", " ")
    branches = {} if branches is None else branches
    text, bodies = lift(drop_heredocs(command), bash)
    found, unread, moves, pending = [], [], [], list(range(len(bodies)))

    def substitutions(indices, folder):
        for index in indices:
            pending.remove(index)
            try:
                inner = read(bodies[index], bash, folder, branches)
            except Unreadable as why:
                inner = Reading((), (str(why),))
            found.extend(inner.invocations)
            unread.extend(f"{why} inside a command substitution" for why in inner.unread)

    scopes = []
    for words in segments(tokens(text), bash):
        if words == "(":
            scopes.append(working)
            continue
        if words == ")":
            working = scopes.pop() if scopes else working
            continue
        substitutions(list(dict.fromkeys(int(index) for word in words
                                         for index in MARKED.findall(word))), working)
        start, place, repository, preset = command_start(words, working)
        if start >= len(words):
            continue
        name, arguments = command_name(words[start]), words[start + 1:]
        if name in CHDIR:
            target = chdir_target(arguments)
            working = to_path(target, working) if target not in (None, "-") else None
            if not scopes:
                moves.append(working)
        elif name in RUNNERS:
            flags = RUNNERS[name]
            if (flags is None or any(word.lower() in flags for word in arguments)) \
                    and any(GIT_WORD.search(word) for word in arguments):
                unread.append(f"a string runner, {name}")
        elif name == "git":
            invocation = git_invocation(arguments, place, repository, preset)
            if invocation is not None:
                found.append(on_branch(invocation, branches))
    substitutions(list(pending), None)
    return Reading(tuple(found), tuple(unread), tuple(moves))


def git_dir(path):
    path = Path(path)
    if (path / "HEAD").is_file():
        return path
    for folder in (path, *path.parents):
        dot_git = folder / ".git"
        if dot_git.is_dir():
            return dot_git
        if dot_git.is_file():
            try:
                pointer = dot_git.read_text(encoding="utf-8").strip()
            except (OSError, ValueError):
                return None
            if not pointer.startswith("gitdir:"):
                return None
            return folder / pointer[len("gitdir:"):].strip()
    return None


def branch_at(path):
    gitdir = git_dir(path)
    if gitdir is None:
        return None
    try:
        head = (gitdir / "HEAD").read_text(encoding="utf-8").strip()
    except (OSError, ValueError):
        return None
    return head[len(HEAD_REF):] if head.startswith(HEAD_REF) else None


def moved_to(invocation):
    verb, operands = invocation.verb, invocation.operands
    if verb == "rebase":
        names = plain(operands, REBASE_VALUED)
        return branch_name(names[1]) if len(names) > 1 else None
    if verb not in CREATES or "--" in operands:
        return None
    names = plain(operands)
    if "--detach" in operands or (verb == "switch" and "-d" in operands):
        return "HEAD"
    if any(short_cluster(word, CREATES[verb]) for word in operands) or {
            "--orphan", "--create", "--force-create"} & set(operands):
        return branch_name(names[0]) if names else None
    if len(names) != 1 or (verb == "checkout" and invocation.where is not None
                           and os.path.exists(os.path.join(invocation.where, names[0]))):
        return None
    return branch_name(names[0])


def on_branch(invocation, branches):
    target, key = moved_to(invocation), None
    if invocation.where is not None and (branches or target is not None):
        gitdir = git_dir(invocation.where)
        key = os.path.normcase(os.path.normpath(str(gitdir))) if gitdir is not None else None
    if key in branches:
        invocation = dataclasses.replace(invocation, branch=branches[key])
    if key is not None and target is not None:
        branches[key] = target
    return invocation


def current_branch(invocation):
    if invocation.where is None:
        raise Unreadable(f"git {invocation.verb} runs in a folder the guard cannot name")
    return invocation.branch if invocation.branch is not None else branch_at(invocation.where)


def short_cluster(word, letters):
    return word[:1] == "-" and word[1:2] not in ("", "-") and any(c in word[1:] for c in letters)


def plain(words, valued=frozenset()):
    found, skip = [], False
    for word in words:
        if skip:
            skip = False
        elif word in valued:
            skip = True
        elif not word.startswith("-"):
            found.append(word)
    return found


def branch_name(ref):
    ref = ref.lstrip("+")
    return ref[len("refs/heads/"):] if ref.startswith("refs/heads/") else ref


def stash_rule(invocation, mains):
    if invocation.operands[:1] in (("list",), ("show",)):
        return None
    return STASH.format(form=invocation.operands[0] if invocation.operands else "push")


def main_rule(invocation, mains):
    branch = current_branch(invocation)
    if branch in mains:
        return ON_MAIN.format(verb=invocation.verb, branch=branch, where=invocation.where)
    return None


def rebase_rule(invocation, mains):
    names = plain(invocation.operands, REBASE_VALUED)
    if len(names) < 2:
        return main_rule(invocation, mains)
    branch = branch_name(names[1])
    if branch in mains:
        return ON_MAIN.format(verb="rebase", branch=branch,
                              where=invocation.where or "the folder it runs in")
    return None


def moved_names(invocation):
    flags = [word for word in invocation.operands if word.startswith("-")]
    names = [branch_name(word) for word in plain(invocation.operands)]
    longs = {word.split("=", 1)[0] for word in flags if word.startswith("--")}
    if invocation.verb in ("checkout", "switch"):
        letter = "B" if invocation.verb == "checkout" else "C"
        creates = any(short_cluster(word, letter) for word in flags) or "--force-create" in longs
        return names[:1] if creates else []
    if any(short_cluster(word, "dD") for word in flags) or "--delete" in longs:
        return names
    if any(short_cluster(word, "mM") for word in flags) or "--move" in longs:
        return names + ([current_branch(invocation)] if len(names) == 1 else [])
    if any(short_cluster(word, "cC") for word in flags) or "--copy" in longs:
        return names[-1:]
    if any(short_cluster(word, "f") for word in flags) or "--force" in longs:
        return names[:1]
    return []


def move_rule(invocation, mains):
    hit = next((name for name in moved_names(invocation) if name in mains), None)
    if hit is None:
        return None
    flags = " ".join(word for word in invocation.operands if word.startswith("-"))
    return MOVE_MAIN.format(verb=invocation.verb, flags=flags + " " if flags else "", branch=hit)


def update_ref_rule(invocation, mains):
    names = plain(invocation.operands, frozenset(("-m",)))
    if names and names[0].startswith("refs/heads/") and branch_name(names[0]) in mains:
        return MOVE_MAIN.format(verb="update-ref", flags="", branch=branch_name(names[0]))
    return None


def long_option(word, names):
    name = word.split("=", 1)[0]
    return len(name) > 2 and name.startswith("--") and any(full.startswith(name) for full in names)


def push_flags(word):
    return word[:1] == "-" and word[1:2] not in ("", "-") and any(
        letter in PUSH_SHORTS for letter in word[1:].split("o", 1)[0])


def push_every(operands):
    return next((word for word in push_options(operands) if long_option(word, PUSH_ALL)), None)


def push_options(operands):
    found, skip = [], False
    for word in operands:
        if skip:
            skip = False
        elif word.startswith("-"):
            found.append(word)
            skip = word in PUSH_VALUED
    return found


def push_rewrite(operands):
    flag = next((word for word in push_options(operands)
                 if long_option(word, PUSH_REWRITES) or push_flags(word)), None)
    return flag or next((spec for spec in plain(operands, PUSH_VALUED)[1:]
                         if spec.startswith(("+", ":"))), None)


def push_rule(invocation, mains):
    every = push_every(invocation.operands)
    if every is not None:
        return PUSH_MAIN.format(what=f"{every}, every branch")
    rewrite = push_rewrite(invocation.operands)
    if rewrite is not None:
        return REWRITE.format(word=rewrite)
    words = plain(invocation.operands, PUSH_VALUED)
    for spec in words[1:]:
        destination = branch_name(spec.split(":", 1)[-1])
        if destination == "HEAD":
            destination = current_branch(invocation)
        if destination in mains:
            return PUSH_MAIN.format(what=" ".join(words))
    if len(words) < 2 and current_branch(invocation) in mains:
        return PUSH_MAIN.format(what=" ".join(words + ["from the main branch"]))
    return None


RULES = {
    "stash": stash_rule,
    "commit": main_rule, "merge": main_rule, "pull": main_rule, "rebase": rebase_rule,
    "reset": main_rule, "cherry-pick": main_rule, "revert": main_rule, "am": main_rule,
    "branch": move_rule, "checkout": move_rule, "switch": move_rule,
    "update-ref": update_ref_rule,
    "push": push_rule,
}


def global_word(invocation):
    words, located = iter(invocation.head), False
    for word in words:
        if word == "-C" and not located:
            located = True
            next(words, None)
        elif word not in HARMLESS_GLOBALS:
            return word
    return next((word for word in invocation.preset
                 if GLOBAL_SET.fullmatch(word.split("=", 1)[0].rstrip("+"))), None)


def refused_form(invocation):
    verb, operands = invocation.verb, invocation.operands
    if verb in ("config", "clean"):
        return verb
    if verb in ("remote", "submodule") and operands[:1] == ("add",):
        return f"{verb} add"
    if verb == "reset" and "--hard" in operands:
        return "reset --hard"
    return None


def config_word(invocation):
    head = invocation.head[2:] if invocation.head[:1] == ("-C",) else invocation.head
    return next((word for word in head
                 if word in CONFIG_GLOBALS or word.startswith("--config-env=")), None)


def spelled_word(invocation, shown):
    if invocation.head[:1] != ("-C",) or invocation.verb in SPELLED:
        return None
    pieces = {piece for word in shown[1:] for piece in word.split()}
    return next((word for word in SPELLED if word in pieces), None)


def finding(invocation):
    if invocation.verb == "push":
        word = push_every(invocation.operands) or push_rewrite(invocation.operands)
        if word is not None:
            return "deny", DENY_PUSH.format(word=word)
    shown = (*invocation.head, invocation.verb, *invocation.operands)
    text = MARKED.sub("$(...)", " ".join(shown))
    config = config_word(invocation)
    if config is not None:
        return "deny", DENY_GLOBAL.format(shown=text, word=MARKED.sub("$(...)", config))
    spelled = spelled_word(invocation, shown)
    form = refused_form(invocation) if spelled is not None else None
    if form is not None:
        return "deny", DENY_SPELLED.format(word=spelled, shown=" ".join(shown), form=form)
    word = global_word(invocation)
    if word is not None:
        return "ask", ASK_GLOBAL.format(shown=text, word=MARKED.sub("$(...)", word))
    if invocation.expanded is not None:
        return "ask", ASK_EXPANDS.format(shown=text,
                                         word=MARKED.sub("$(...)", invocation.expanded))
    if spelled is None:
        return None
    return "ask", ASK_SPELLED.format(word=spelled, shown=" ".join(shown))


def strongest(reading):
    found = [each for each in map(finding, reading.invocations) if each is not None]
    return next((each for each in found if each[0] == "deny"), next(iter(found), None))


def same_path(one, other):
    return os.path.normcase(os.path.realpath(one)) == os.path.normcase(os.path.realpath(other))


def stray(command, tool, start):
    try:
        moves = read(command, tool != "PowerShell", to_path(start, None)).moves
    except (Unsure, Unreadable):
        return None
    targets = [move for move in moves if move is not None and os.path.isdir(move)]
    project = hooklib.harness_project(start) if targets else None
    if project is None or project.system != "git" or project.common_dir is None \
            or same_path(project.place, project.root):
        return None
    for target in targets:
        found = git_dir(target)
        if found is not None and same_path(found, project.common_dir):
            return hooklib.deny(STRAY.format(path=target, tree=project.place))
    return None


def main_thread(command, tool, start):
    try:
        found = strongest(read(command, tool != "PowerShell", to_path(start, None)))
    except Unsure as why:
        found = "ask", str(why)
    except Unreadable:
        return None
    if found is None:
        return None
    project = hooklib.harness_project(start)
    if project is None or project.system != "git":
        return None
    return hooklib.decision(*found)


def mains_of(project):
    named = project.facts.values.get(common.MAIN)
    return (named,) if named else DEFAULT_MAINS


def refuses(text):
    return text is not None and json.loads(text).get("hookSpecificOutput", {}).get(
        "permissionDecision") == "deny"


def decide(payload):
    tool = payload.get("tool_name")
    if tool not in GUARDED:
        return None
    tool_input = payload.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str):
        return None
    start = hooklib.start_folder(payload)
    found = git_decision(payload, tool, command, start) if GIT_WORD.search(command) else None
    if refuses(found) or tool == "Monitor" or not CHDIR_WORD.search(command):
        return found
    return stray(command, tool, start) or found


def git_decision(payload, tool, command, start):
    if not payload.get("agent_id"):
        return main_thread(command, tool, start)
    project = hooklib.harness_project(start)
    if project is None or project.system != "git":
        return None
    if shutil.which("git") is None:
        return json.dumps({"systemMessage": GIT_MISSING})
    try:
        reading = read(command, tool != "PowerShell", to_path(start, None))
    except Unsure as why:
        return hooklib.ask(str(why))
    except Unreadable as why:
        reading = Reading((), (str(why),))
    mains, unread = mains_of(project), list(reading.unread)
    for invocation in reading.invocations:
        rule = RULES.get(invocation.verb)
        try:
            reason = rule(invocation, mains) if rule else None
        except Unreadable as why:
            unread.append(str(why))
            continue
        if reason is not None:
            return hooklib.deny(reason)
    found = strongest(reading)
    if found is not None:
        return hooklib.decision(*found)
    if unread:
        return json.dumps({"systemMessage": NOT_CHECKED.format(why=", ".join(unread))})
    return None


def main():
    return hooklib.run_hook(ROLE, decide, True)


if __name__ == "__main__":
    sys.exit(main())
