import json
import re
import sys
from pathlib import Path

import common
import launch

PLUGIN = Path(__file__).resolve().parents[1]
MARK = "Base directory for this skill: "
MARK_BYTES = MARK.encode("utf-8")
SKILL_DIR = re.compile(re.escape(MARK) + r"([^\r\n]+)")
OPENING = "After this compaction, re-read these before your next act:"


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)


def rule_files(transcript):
    folders, found = set(), []
    try:
        with open(transcript, "rb") as handle:
            for raw in handle:
                if MARK_BYTES not in raw:
                    continue
                try:
                    record = json.loads(raw.decode("utf-8", "replace"))
                except ValueError:
                    continue
                for text in strings(record):
                    for match in SKILL_DIR.finditer(text):
                        folder = match[1].strip()
                        if folder in folders:
                            continue
                        folders.add(folder)
                        skill = Path(folder) / "SKILL.md"
                        if skill.is_file():
                            found.append(skill.as_posix())
    except (OSError, TypeError, ValueError):
        return []
    return found


def build_reads(project, work, place, payload):
    files = rule_files(payload.get("transcript_path"))
    return [("the build contract", (place / launch.contract_rel(work.trail)).as_posix()),
            ("the builder's rule files", ", ".join(files) or "none loaded"),
            ("the trail", (place / work.trail).as_posix())]


def front_reads(project, work, place, payload):
    folder = place / launch.folder_of(work.trail)
    design = folder / "design.md"
    draft = design if design.is_file() else folder / "requirements.md"
    return [("the draft doc", draft.as_posix()), ("its recon folder", (folder / "recon").as_posix()),
            ("the trail", (place / work.trail).as_posix())]


def main_reads(project, work, place, payload):
    return [("STATUS", (project.root / project.status_rel).as_posix()),
            ("the state call", f'{common.script_call(PLUGIN / "scripts" / "state.py")} --project '
                               f'"{project.root.as_posix()}"')]


READS = {"build": build_reads, "front": front_reads, "main": main_reads}


def session_work(works, session, cwd):
    started = [work for work in works if work.started and work.trail]
    found = next((work for work in started if session and work.session == session), None)
    if found is not None:
        return found
    return next((work for work in started if work.tree and common.same_path(work.tree, cwd)), None)


def kind_of(project, work, cwd):
    if work is not None:
        return "build" if launch.is_build(project, work) else "front"
    return "main" if common.same_path(cwd, project.root) else None


def compose(payload):
    if not isinstance(payload, dict) or payload.get("source") != "compact":
        return None
    cwd = payload["cwd"]
    project = common.open_project(cwd, (common.SYSTEM, common.MEMORY))
    works = common.current_works(project.status_text(), str(project.root / project.status_rel))
    work = session_work(works, payload.get("session_id"), cwd)
    kind = kind_of(project, work, cwd)
    if kind is None:
        return None
    place = launch.place_of(project, work) if work is not None else project.root
    reads = READS[kind](project, work, place, payload)
    return "\n".join([OPENING] + [f"- {label}: {value}" for label, value in reads]) + "\n"


def main():
    try:
        text = compose(json.loads(sys.stdin.buffer.read().decode("utf-8")))
        if text:
            sys.stdout.buffer.write(text.encode("utf-8"))
            sys.stdout.flush()
    except BaseException:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
