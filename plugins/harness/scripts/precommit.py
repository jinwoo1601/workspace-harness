import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

ROLE = "harness pre-commit"
SELF = Path(__file__).resolve()
PLUGIN = SELF.parents[1]
MARKER = "# harness pre-commit "
OLD_MARKER = "# installed by .claude/references/vc-git/pre-commit-check.py "

DASHES = "-" * 5
PRIVATE_KEY = re.compile(DASHES + "BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY" + DASHES)
KEYWORD = re.compile(r"(?i)password|passwd|secret|token|api[_-]?key|access[_-]?key")
NAME_CHAR = re.compile(r"[A-Za-z0-9_.-]")
NAME_RUN = re.compile(r"[A-Za-z0-9_.-]*")
BOUNDARY = re.compile(r"\b")
ASSIGNED = re.compile(
    r"\b['\"]?\s*[:=]\s*"
    r"(?:(['\"])([^'\"\s]{8,})\1|([A-Za-z0-9+/_.~-]{8,}))")
EXPRESSION = re.compile(r"[A-Za-z_][A-Za-z0-9_]*[(.\[]")
LETTER = re.compile(r"[A-Za-z]")
DIGIT = re.compile(r"[0-9]")
URL = re.compile(r"://[^\s:/@]*:([^\s/@]+)@")
SCHEME_CHAR = re.compile(r"[A-Za-z0-9+.-]")
SCHEME_LETTER = re.compile(r"[A-Za-z]")
PROVIDER = re.compile("|".join((
    "AKIA[0-9A-Z]{16}", "ghp_[A-Za-z0-9]{36}", "github_pat_[A-Za-z0-9_]{20,}",
    "glpat-[A-Za-z0-9_-]{20,}", "xox[abprs]-[A-Za-z0-9-]{10,}", "sk-ant-[A-Za-z0-9_-]{20,}",
    "sk-[A-Za-z0-9]{32,}", "AIza[0-9A-Za-z_-]{35}")))
DIGEST = re.compile(r"(?:sha1|sha224|sha256|sha384|sha512|md5):[0-9a-fA-F]+")
PATH_EXTENSION = re.compile(r"\.[A-Za-z]{1,5}$")
PLACEHOLDER_WORDS = ("example", "placeholder", "changeme", "dummy", "fake", "redacted", "xxxx")
ENV_EXAMPLES = frozenset((".env.example", ".env.sample", ".env.template"))
KEY_FILES = frozenset(("id_rsa", "id_dsa", "id_ecdsa", "id_ed25519"))
HUNK = re.compile(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
NO_PYTHON = (f"{ROLE}: python3 here is not a command or not a working Python 3 (the Windows "
             "Store stub), so the secret check did not run; install Python 3 so python3 runs it "
             "(on Windows, turn off the Store's python3 app alias)")
PYTHON_PROBE = "import sys; sys.exit(0 if sys.version_info[0] == 3 else 1)"
QUOTED_PATH = re.compile(r"[^\s]*[/\\][^\s]*\.[A-Za-z]{1,5}")
LAST = (f"{ROLE}: the commit is refused. Remove each hit above from the staged change and "
        "rotate the credential it held: a value once committed counts as published.")


def is_placeholder(value):
    lowered = value.lower()
    return (value[:1] in "([{$%<@" or "{" in value or "}" in value or len(set(value)) == 1
            or any(word in lowered for word in PLACEHOLDER_WORDS))


def credential_matches(text):
    position = 0
    while True:
        keyword = KEYWORD.search(text, position)
        if keyword is None:
            return
        start = keyword.start()
        while start > position and NAME_CHAR.match(text, start - 1):
            start -= 1
        end = NAME_RUN.match(text, keyword.end()).end()
        opening = BOUNDARY.search(text, start, end)
        assigned = ASSIGNED.match(text, end)
        if (opening is not None and assigned is not None
                and KEYWORD.search(text, opening.start(), end) is not None):
            yield assigned
            position = assigned.end()
        else:
            position = end


def is_path_name(text, end):
    start = end
    while start > 0 and (text[start - 1] in "/\\" or NAME_CHAR.match(text, start - 1)):
        start -= 1
    name = text[start:end]
    return "/" in name or "\\" in name or PATH_EXTENSION.search(name) is not None


def is_literal(match, text):
    quoted, bare = match.group(2), match.group(3)
    value = quoted if bare is None else bare
    if DIGEST.fullmatch(value) or is_path_name(text, match.start()) or is_placeholder(value):
        return False
    if bare is None:
        return QUOTED_PATH.fullmatch(value) is None
    return (EXPRESSION.match(text, match.start(3)) is None
            and LETTER.search(bare) is not None and DIGIT.search(bare) is not None)


def url_matches(text):
    for match in URL.finditer(text):
        start = match.start()
        while start > 0 and SCHEME_CHAR.match(text, start - 1):
            start -= 1
        if SCHEME_LETTER.search(text, start, match.start()):
            yield match


def private_key(text):
    return PRIVATE_KEY.search(text) is not None


def credential_assignment(text):
    return any(is_literal(match, text) for match in credential_matches(text))


def url_credentials(text):
    return any(not is_placeholder(match.group(1)) for match in url_matches(text))


def provider_token(text):
    return PROVIDER.search(text) is not None


CATEGORIES = (("private key", private_key),
              ("credential assignment", credential_assignment),
              ("inline credentials in URL", url_credentials),
              ("provider token", provider_token))


def line_hits(text):
    return [category for category, hits in CATEGORIES if hits(text)]


def is_credential_file(path):
    name = path.rsplit("/", 1)[-1]
    return ((name == ".env" or (name.startswith(".env.") and name not in ENV_EXAMPLES))
            or name.endswith((".pem", ".key")) or name in KEY_FILES)


def added_lines(patch):
    path, number, in_hunk = None, 0, False
    for line in patch.split("\n"):
        hunk = HUNK.match(line)
        if hunk:
            number, in_hunk = int(hunk.group(1)), True
        elif in_hunk and line[:1] in ("+", "-", " ", "\\"):
            if line.startswith("+"):
                if path is not None:
                    yield path, number, line[1:].rstrip("\r")
                number += 1
            elif line.startswith(" "):
                number += 1
        elif line.startswith("+++ "):
            name = line[4:].rstrip("\t")
            if name.startswith("b/"):
                path = name[2:]
            elif name.startswith('"b/'):
                path = name[3:-1]
            else:
                path = None
        else:
            in_hunk = False


def git(*args):
    result = subprocess.run(["git", "-c", "core.quotePath=false", *args],
                            stdin=subprocess.DEVNULL, capture_output=True)
    return result.returncode, result.stdout.decode("utf-8", errors="replace")


def ignored(path):
    return git("check-ignore", "--no-index", "-q", "--", path)[0] == 0


def scan(name_status, patch, is_ignored=ignored):
    added = {}
    for path, number, text in added_lines(patch):
        added.setdefault(path, []).append((number, text))
    ignores = any(path.rsplit("/", 1)[-1] == ".gitignore" and lines
                  for path, lines in added.items())
    rows = []
    for line in name_status.split("\n"):
        status, _tab, path = line.partition("\t")
        if status == "A" and is_credential_file(path) and not (ignores and is_ignored(path)):
            rows.append(f"{path} - credential file")
    for path, lines in added.items():
        for number, text in lines:
            rows.extend(f"{path}:{number} - {category}" for category in line_hits(text))
    return rows


def emit(lines, stream=None):
    stream = stream or sys.stdout
    stream.buffer.write("".join(line + "\n" for line in lines).encode("utf-8"))
    stream.buffer.flush()


def version():
    try:
        found = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_bytes()).get("version")
    except (OSError, ValueError, AttributeError):
        found = None
    return found if isinstance(found, str) and found else "unknown"


def quoted(text):
    return "'" + text.replace("'", "'\\''") + "'"


def shim(check=SELF, plugin_version=None):
    path = Path(check).as_posix()
    gone = (f"{ROLE}: the check at {path} is gone (the plugin moved); rerun python3 "
            "\"<new plugin root>/scripts/precommit.py\" --install")
    return ("#!/bin/sh\n"
            f"{MARKER}{plugin_version or version()}\n"
            f"check={quoted(path)}\n"
            "if [ -f \"$check\" ]; then\n"
            f"  if python3 -c {quoted(PYTHON_PROBE)} >/dev/null 2>&1; then\n"
            "    exec python3 \"$check\"\n"
            "  fi\n"
            f"  echo {quoted(NO_PYTHON)} >&2\n"
            "  exit 0\n"
            "fi\n"
            f"echo {quoted(gone)} >&2\n"
            "exit 0\n").encode("utf-8")


def is_shim(content):
    lines = content.split(b"\n", 2)
    return len(lines) > 1 and lines[1].startswith((MARKER.encode("utf-8"),
                                                   OLD_MARKER.encode("utf-8")))


def hooks_dir(folder=None):
    try:
        result = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-path",
                                 "hooks"], cwd=folder, stdin=subprocess.DEVNULL,
                                capture_output=True)
    except OSError:
        return None
    found = result.stdout.decode("utf-8", errors="replace").strip()
    if result.returncode or not found:
        return None
    return Path(folder or os.getcwd()) / found


def hook_state(path, content=None):
    if not path.is_file():
        return "missing"
    held = path.read_bytes()
    if held == (content or shim()):
        return "current"
    return "stale" if is_shim(held) else "foreign"


def install():
    directory = hooks_dir()
    if directory is None:
        emit([f"{ROLE}: refused: not a git repository here, or git not found; nothing "
              "installed"])
        return 1
    path = directory / "pre-commit"
    state = hook_state(path)
    if state == "current":
        emit([f"already installed: {path.as_posix()}"])
        return 0
    if state == "foreign":
        emit([f"refused: {path.as_posix()} is a different pre-commit hook; join them by hand"])
        return 1
    directory.mkdir(parents=True, exist_ok=True)
    path.write_bytes(shim())
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    emit([f"{'replaced' if state == 'stale' else 'installed'}: {path.as_posix()}"])
    return 0


def check():
    status_code, name_status = git("diff", "--cached", "--name-status")
    patch_code, patch = git("diff", "--cached", "-U0", "--no-color", "--no-ext-diff")
    if status_code or patch_code:
        emit([f"{ROLE}: not checked (git diff --cached failed here)"], sys.stderr)
        return 0
    rows = scan(name_status, patch)
    if rows:
        emit(rows + [LAST])
        return 1
    return 0


def main(argv):
    if argv[1:] == ["--install"]:
        return install()
    if argv[1:]:
        emit([f"usage: python3 \"{SELF.as_posix()}\" [--install]"], sys.stderr)
        return 2
    return check()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
