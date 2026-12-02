import json
import os
import re
import sys
from pathlib import Path

import hooklib

ROLE = "harness report filer"
AGENTS = frozenset(("doc-writer", "researcher"))
NAMESPACE = "harness"
HANDBACK = "SubagentHandback"
REPORTS_REL = Path(".scratch") / "reports"
UNSAFE = re.compile(r"[^A-Za-z0-9._-]")


def agent_name(agent_type):
    if not isinstance(agent_type, str):
        return None
    namespace, _, name = agent_type.rpartition(":")
    return name if name in AGENTS and namespace in ("", NAMESPACE) else None


def assistant_blocks(path):
    if not isinstance(path, str) or not path:
        return
    try:
        handle = open(path, "rb")
    except OSError:
        return
    with handle:
        for raw in handle:
            try:
                entry = json.loads(raw.decode("utf-8", "replace"))
            except (ValueError, RecursionError):
                continue
            if not isinstance(entry, dict) or entry.get("type") != "assistant":
                continue
            message = entry.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            if isinstance(content, str):
                yield {"type": "text", "text": content}
            elif isinstance(content, list):
                yield from (block for block in content if isinstance(block, dict))


def filled(value):
    return value if isinstance(value, str) and value.strip() else None


def report_of(payload):
    handed, text = None, None
    for block in assistant_blocks(payload.get("agent_transcript_path")):
        tool_input = block.get("input")
        if block.get("type") == "tool_use" and block.get("name") == HANDBACK \
                and isinstance(tool_input, dict) and filled(tool_input.get("message")):
            handed = tool_input["message"]
        elif block.get("type") == "text" and filled(block.get("text")):
            text = block["text"]
    return handed or filled(payload.get("last_assistant_message")) or text


def project_folder(payload):
    cwd = payload.get("cwd")
    return os.environ.get("CLAUDE_PROJECT_DIR") or (cwd if isinstance(cwd, str) and cwd else None)


def file_report(folder, stem, message):
    directory = Path(folder) / REPORTS_REL
    directory.mkdir(parents=True, exist_ok=True)
    content, number = message.encode("utf-8"), 1
    while True:
        suffix = "-report.md" if number == 1 else f"-report-{number}.md"
        try:
            with open(directory / (stem + suffix), "xb") as handle:
                handle.write(content)
            return
        except FileExistsError:
            number += 1


def decide(payload):
    agent = agent_name(payload.get("agent_type"))
    folder = project_folder(payload)
    if agent is None or folder is None or hooklib.harness_project(folder) is None:
        return None
    message = report_of(payload)
    if message is None:
        return None
    ident = payload.get("agent_id")
    ident = UNSAFE.sub("_", ident) if isinstance(ident, str) and ident else "unknown"
    file_report(folder, f"{agent}-{ident}", message)
    return None


def main():
    return hooklib.run_hook(ROLE, decide, False)


if __name__ == "__main__":
    sys.exit(main())
