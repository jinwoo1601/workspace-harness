import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import common
import doctor
import hooklib

ROLE = "harness release check"
PLUGIN = Path(__file__).resolve().parents[1]
RELEASE_TAG = re.compile(r"v(\d+)\.(\d+)\.(\d+)")
REMOTE_SECONDS = 5
GIT_SECONDS = 5
CACHE_NAME = "release-check.json"
PEELED = "^{}"


def release_key(tag):
    match = RELEASE_TAG.fullmatch(tag) if isinstance(tag, str) else None
    return tuple(int(group) for group in match.groups()) if match else None


def newest(tags):
    found = [tag for tag in tags if release_key(tag) is not None]
    return max(found, key=release_key) if found else None


def git_out(clone, *args, timeout=GIT_SECONDS, env=None):
    limit = float(os.environ.get("HARNESS_GIT_SECONDS") or timeout)
    with tempfile.TemporaryFile() as out:
        result = subprocess.run(["git", "-C", str(clone), *args], stdin=subprocess.DEVNULL,
                                stdout=out, stderr=subprocess.DEVNULL, timeout=limit, env=env)
        out.seek(0)
        text = out.read().decode("utf-8", "replace")
    return text.splitlines() if result.returncode == 0 else None


def clone_of(plugin, home):
    market = doctor.market_of(plugin)
    if market is None:
        return None, None
    known = doctor.read_json(home / "plugins" / "known_marketplaces.json") or {}
    entry = known.get(market)
    location = entry.get("installLocation") if isinstance(entry, dict) else None
    if not isinstance(location, str) or not location or not Path(location).is_dir():
        return market, None
    return market, Path(location)


def remote_of(clone):
    names = git_out(clone, "remote")
    if not names:
        return None
    return "origin" if "origin" in names else names[0]


def remote_tags(clone, remote):
    env = {key: value for key, value in os.environ.items() if key.upper() != "MSYS_NO_PATHCONV"}
    env.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    try:
        lines = git_out(clone, "-c", "credential.interactive=false", "ls-remote", "--tags",
                        remote, timeout=REMOTE_SECONDS, env=env)
    except (OSError, subprocess.SubprocessError):
        return None
    if lines is None:
        return None
    found = {}
    for line in lines:
        commit, _, ref = line.partition("\t")
        if not ref.startswith("refs/tags/"):
            continue
        tag = ref[len("refs/tags/"):]
        peeled = tag.endswith(PEELED)
        tag = tag[:-len(PEELED)] if peeled else tag
        if release_key(tag) is not None and (peeled or tag not in found):
            found[tag] = commit
    return found


def cache_key(clone):
    return os.path.normcase(os.path.realpath(clone))


def cached(clone, remote, today):
    path = common.slots_dir() / CACHE_NAME
    document = doctor.read_json(path) or {}
    key = cache_key(clone)
    record = document.get(key)
    if isinstance(record, dict) and record.get("day") == today and "tags" in record and (
            record.get("tags") is None or isinstance(record.get("tags"), dict) and all(
                isinstance(value, str) for value in record["tags"].values())):
        return record.get("tags")
    found = remote_tags(clone, remote)
    document[key] = {"day": today, "tags": found}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        spare = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        spare.write_bytes(json.dumps(document, indent=1).encode("utf-8") + b"\n")
        os.replace(spare, path)
    except OSError:
        pass
    return found


def warning(plugin, home, today):
    market, clone = clone_of(plugin, home)
    if clone is None:
        return None
    found = git_out(clone, "rev-parse", "--show-toplevel", "--is-shallow-repository", "HEAD")
    if not found or len(found) != 3 or not common.same_path(found[0], clone):
        return None
    shallow, head = found[1] == "true", found[2]
    remote = remote_of(clone)
    if remote is None:
        return None
    tags = cached(clone, remote, today) or {}
    if shallow:
        held = [tag for tag, commit in tags.items() if commit == head]
        if not held:
            return None
    else:
        held = git_out(clone, "tag", "--merged", "HEAD")
    current = newest(held) if held is not None else None
    out = newest(tags)
    key = release_key(out)
    if key is None or current is not None and key <= release_key(current):
        return None
    return (f"{ROLE}: {out} is out; this marketplace clone holds {current or 'no release'}. "
            f"Update: claude plugin marketplace update {market}, then claude plugin update "
            f"harness@{market}.")


def decide(payload):
    if hooklib.harness_project(hooklib.start_folder(payload)) is None:
        return None
    return warning(PLUGIN, doctor.claude_home(), datetime.date.today().isoformat())


def main():
    return hooklib.run_hook(ROLE, decide, False)


if __name__ == "__main__":
    sys.exit(main())
