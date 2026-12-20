"""The one close path of a work, for every stage and every exit, a landing or a drop. It runs from
the work's record, never from a line: each step checks before it acts, a close that fails halfway
runs again at the next tick, and the record goes last."""

from __future__ import annotations

import dataclasses
import datetime
import re
from pathlib import Path, PurePosixPath

import common
import lifecycle
import report
import sessions
import start
import sweep
import write
from common import Refusal

ROLE = "close"
FOLLOW_UPS = "## follow-ups"
NO_FOLLOW_UP = "none"
NOTE = re.compile(r"; note (?P<note>\S.*)$")
UNDELIVERED = re.compile(r"not delivered|undelivered", re.IGNORECASE)
COLUMNS = {"name": lambda cell: cell == "name", "kind": lambda cell: cell == "kind",
           "depends": lambda cell: cell.startswith("depends")}
NO_DEPENDS = ("none", "-", "")
QUEUED_BY = "queued at the close of {name} ({ident}), a row of its backlog"
CARRIED_BY = "its design landed and goes on at requirements under its id"


@dataclasses.dataclass(frozen=True)
class Row:
    name: str
    kind: str
    depends: tuple


def bare(cell):
    return cell.strip().strip("`").strip()


def is_backlog(cells):
    lowered = [cell.lower() for cell in cells]
    return all(any(test(cell) for cell in lowered) for test in COLUMNS.values())


def backlog(text, source):
    lines = text.split("\n")
    start_at = next((index for index, line in enumerate(lines) if line.strip() == "## Backlog"),
                    None)
    if start_at is None:
        return []
    end = next((index for index in range(start_at + 1, len(lines))
                if lines[index].startswith("## ")), len(lines))
    kept = "\n".join(line if start_at < index < end else "" for index, line in enumerate(lines))
    header, rows = common.read_table(kept, source, is_backlog)
    if header is None:
        return []
    column = {key: next(cell for cell in header if test(cell.lower()))
              for key, test in COLUMNS.items()}
    return [Row(bare(cells[column["name"]]), bare(cells[column["kind"]]),
                tuple(name for name in map(bare, cells[column["depends"]].split(","))
                      if name.lower() not in NO_DEPENDS))
            for _, cells in rows]


def requirements_trail(project, name):
    slot = project.facts.need(common.REQUIREMENTS)
    folder = slot.replace("<work>", name) if "<work>" in slot else f"{slot.rstrip('/')}/{name}"
    return f"{folder.rstrip('/')}/{common.TRAIL}"


def landed_test(project, view):
    found = {}

    def is_landed(name):
        if name not in found:
            # An unreadable trail is its own work's refusal; to the others it has not landed.
            try:
                row = report.last_row(view, requirements_trail(project, name))
            except Refusal:
                row = None
            found[name] = row is not None and row.phase == "report" \
                and report.decision_line(row).startswith("FINISHED - ")
        return found[name]
    return is_landed


def follow_ups(text):
    lines = (text or "").split("\n")
    heading = next((index for index, line in enumerate(lines)
                    if line.strip().lower() == FOLLOW_UPS), None)
    if heading is None:
        return []
    found = []
    for line in lines[heading + 1:]:
        if line.startswith("#"):
            break
        item = line[2:].strip() if line.startswith("- ") else ""
        if item and item.rstrip(".").lower() != NO_FOLLOW_UP:
            found.append(item)
    return found


def taken(project, ident):
    return sorted(path.stem for path in (project.memory / "items").glob("*.md")
                  if common.front_matter(common.read_text(path)).get("status") == f"taken {ident}")


def names(text, slug):
    return re.search(rf"(?<![a-z0-9/.-]){re.escape(slug)}(?![a-z0-9/-])", text) is not None


@dataclasses.dataclass(frozen=True)
class Landing:
    view: object
    row: common.TrailRow | None
    note: str | None


def landing_of(project, work):
    # A landed work's trail and note are read as they reached the main branch; a dropped one's
    # stay on its branch, so only its fixed note path is named.
    folder = PurePosixPath(work.trail).parent
    if work.state == "dropped":
        return Landing(None, None, (folder / "dropped.md").as_posix())
    view = report.main_view(project)
    text = view.text(work.trail)
    rows = lifecycle.rows(view.where(work.trail), work.id, text) if text is not None else []
    reports = [row for row in rows if row.phase == "report"]
    row = reports[-1] if reports else None
    match = NOTE.search(report.decision_line(row)) if row is not None else None
    default = (folder / "landing.md").as_posix()
    note = match["note"] if match else default if view.text(default) is not None else None
    return Landing(view, row, note)


def item_text(slug, work, note, number, text, today):
    title = text[:write.ITEM_TITLE_MAX].strip()
    return (f"---\nslug: {slug}\nkind: deferral\nroute: untriaged\nstatus: open\n"
            f"checked: {today}\nraised: {today}; {work.name} landing note\ntitle: {title}\n---\n\n"
            f"{text}\n\nFrom {note} of {work.name} ({work.id}), follow-up {number}.\n")


def follow_up_edits(project, work, note, texts):
    # Each follow-up names the work's id and its number, so a close run again files none twice
    # and a later work of a reused name files its own under the next free slugs.
    folder = project.memory / "items"
    stems = {path.stem: common.read_text(path)
             for path in folder.glob(f"{work.name}-follow-up-*.md")}
    # One id lands from each of its stages' notes, so the note is part of the mark.
    mark = re.compile(rf"From {re.escape(str(note))} of {re.escape(work.name)} \({work.id}\), "
                      rf"follow-up (\d+)\.")
    filed = {int(match[1]) for text in stems.values() for match in mark.finditer(text)}
    today = datetime.date.today().isoformat()
    used, number, edits = set(stems), 0, []
    for index, text in enumerate(texts, 1):
        if index in filed:
            continue
        number += 1
        while f"{work.name}-follow-up-{number}" in used:
            number += 1
        slug = f"{work.name}-follow-up-{number}"
        used.add(slug)
        edits.append(write.Edit("item-new", (), item_text(slug, work, note, index, text, today),
                                f"follow-up {index} of {note}"))
    return edits


def note_entry(title, summary, changes):
    today = datetime.date.today().isoformat()
    sections = [f"# {today} - close - {title}", "## Summary", "\n".join(summary), "## Changes",
                "\n".join(changes) or "None.", "## Decisions", "None.", "## Open issues", "None."]
    return "\n\n".join(sections) + "\n"


def landed_how(project, work):
    return f"landed {work.at}" if project.vc else "done in place"


def memory_edits(project, work, going_on):
    # Steps 3 and 4: the taken items closed into the dated note, and the follow-ups filed.
    landing = landing_of(project, work)
    slugs = [] if going_on else taken(project, work.id)
    if work.state == "dropped":
        kept = f"its branch `{work.branch}` is kept with the trail" if work.branch \
            else "the trail and the note stay in the project folder"
        # A queued work had no session, so no drop note was written for it.
        summary = [f"- `{work.name}` ({work.id}) dropped on the human's word: nothing landed, and "
                   f"{kept}."] + ([f"- Note: `{landing.note}`."] if work.session else []) \
            + [f"- Trail: `{work.trail}`."]
        changes = [f"- Reopened item `{slug}`." for slug in slugs]
        return [write.Edit("note", (), note_entry(f"{work.name} dropped", summary, changes),
                           f"the drop's note entry for {work.name}"),
                *(write.Edit("open-item", (slug,)) for slug in slugs)], \
            [f"items {', '.join(slugs)} open again" if slugs else "no items taken"]
    texts = follow_ups(landing.view.text(landing.note)) if landing.note else []
    why = landing.row.why.split(";") if landing.row is not None else []
    said = texts + [clause for clause in why if UNDELIVERED.search(clause)]
    reopen = [slug for slug in slugs if any(names(text, slug) for text in said)]
    done = [slug for slug in slugs if slug not in reopen]
    edits, parts = [], []
    if slugs:
        summary = [f"- `{work.name}` ({work.id}) {landed_how(project, work)}: {len(done)} of its "
                   f"taken items closed as done, {len(reopen)} reopened."]
        changes = [f"- Reopened item `{slug}`: the landing note's follow-ups or the trail's "
                   f"report row name it as not delivered." for slug in reopen]
        edits.append(write.Edit("note", (), note_entry(f"{work.name} items", summary, changes),
                                f"the close's note entry for {work.name}"))
        edits += [write.Edit("close-taken", (slug, "done")) for slug in done]
        edits += [write.Edit("open-item", (slug,)) for slug in reopen]
        parts += [f"closed {', '.join(done)}"] if done else []
        parts += [f"reopened as not delivered {', '.join(reopen)}"] if reopen else []
    filed = follow_up_edits(project, work, landing.note, texts)
    edits += filed
    parts.append(f"follow-ups {len(filed)} filed")
    return edits, parts


def stop_session(project, work):
    # Step 1, by whatever stop is current: the session the record names, if it still runs.
    if not work.session:
        return None
    entries = sessions.listing()
    if entries is None:
        raise Refusal(f"the session list is unavailable, so session {work.session} may still run")
    if not sessions.of(entries, work.session).live:
        return None
    if not sessions.stop(work.session, project.root):
        raise Refusal(f"session {work.session} could not be stopped")
    return f"session {work.session} stopped"


def remove_place(project, work):
    # Step 2: the tree goes, its branch kept; a tree already gone is no step left.
    if not project.vc or not work.tree:
        return None
    tree = next((tree for tree in project.vc.trees(project)
                 if common.same_path(tree.path, Path(work.tree))), None)
    if tree is None:
        return None
    entries = sessions.listing()
    if entries is None:
        raise Refusal("the session list is unavailable, so the tree's sessions may still run")
    reason, = sweep.removals(project, [tree], entries, retired=True, keep_branch=True)
    if reason is not None:
        raise Refusal(f"tree {tree.path.as_posix()} not removed: {reason}")
    return f"tree removed, branch {work.branch} kept"


def next_step(project, work):
    # Step 5 is owed only by a landed design whose doc is locked: rows to queue, or none to go on.
    if work.state != "landed" or work.stage != "design":
        return None, []
    view = report.main_view(project)
    rel = (PurePosixPath(work.trail).parent / "design.md").as_posix()
    text = view.text(rel)
    if text is None or common.front_matter(text).get("status") != "locked":
        return None, []
    rows = backlog(text, view.where(rel))
    if rows:
        return "rows", rows
    # A stage of its name started by hand, as before this close, is already its next stage.
    return (None, []) if lifecycle.live(project, work.name) else ("on", [])


def open_trail(path, lock, decision, why, evidence):
    text = common.read_text(path) if path.is_file() else None
    if text is not None and any(row.phase == "G0" and row.decision.strip() == decision
                                for row in common.trail_rows(path, text)):
        return
    if text is None:
        common.write_text(path, start.TRAIL_TOP)
    if lock not in map(str.strip, common.read_text(path).split("\n")):
        common.append_line(path, lock)
    common.append_row(path, "G0", decision, why, evidence, "open")


def go_on(project, work, role):
    # A locked design with no backlog goes on as the same work, in a fresh place of its own.
    lock, _ = start.design_lock(project, work.trail)
    trail = requirements_trail(project, work.name)
    open_trail(project.root / trail, lock, lifecycle.g0_decision(work.id, "requirements",
                                                                 work.kind),
               CARRIED_BY, work.trail)
    # The next stage cuts a place of its own, so the landing's change and pull request stay behind.
    moved = dataclasses.replace(work, stage="requirements", trail=trail, at=None, pr=None)
    options = start.session_options(project, work.model, work.chrome)
    prompt = start.first_prompt("requirements", work.name, trail, project.vc is not None,
                                project.vc.SESSION_RULE if project.vc else None)
    if not project.vc:
        session = start.launch(project, work.name, prompt, None, options)
        opened = lifecycle.move(moved, "next", state="open", session=session)
        start.record(project, opened, session, "carry on")
        common.note_session(project, opened, session, role)
        return f"goes on at requirements under {work.id}, session {session}"
    tree, branch = project.vc.place(project, lifecycle.next_place(work), role)
    with common.name_lock(project, work.name, role, f"{role} {work.name} goes on"):
        with common.landing_lock(project, role, f"{role} {work.name} goes on"):
            if lifecycle.live(project, work.name):
                raise Refusal(f"a live record of {work.name} appeared, so it is its next stage")
            project.vc.vacant(project, tree, branch)
            project.vc.gate(project, [project.status_rel])
        try:
            project.vc.cut(project, work.name, PurePosixPath(trail), tree, branch)
            session = start.launch(project, work.name, prompt, tree, options)
            opened = lifecycle.move(moved, "next", state="open", branch=branch,
                                    tree=tree.as_posix(), session=session)
            start.record(project, opened, session, "carry on")
        except BaseException:
            project.vc.drop(project, tree, branch)
            raise
        with common.landing_lock(project, role, f"{role} {work.name} goes on"):
            project.vc.clear_copy(project, PurePosixPath(trail))
    common.note_session(project, opened, session, role)
    return f"goes on at requirements under {work.id} in {tree.as_posix()}, session {session}"


def queued_id(path, work):
    # A row queued by a close whose record write failed keeps the id its trail already names.
    if not path.is_file():
        return None
    why = QUEUED_BY.format(name=work.name, ident=work.id)
    found = [lifecycle.G0_ID.findall(row.decision) for row in common.trail_rows(path)
             if row.phase == "G0" and row.why.strip() == why]
    return found[-1][0] if found and found[-1] else None


def queue_rows(project, work, rows, role):
    view = report.main_view(project)
    is_landed = landed_test(project, view)
    lock, _ = start.design_lock(project, work.trail)
    with common.landing_lock(project, role, f"{role} {work.name} rows"):
        held = {}
        for other in lifecycle.records(project):
            held.setdefault(other.name, []).append(other)
        pending = [row for row in rows if row.name not in held and not is_landed(row.name)]
        if not pending:
            return "no backlog row left to queue"
        ids, unread = {}, []
        for row in pending:
            # A row set aside gets no id, so a row waiting on it waits on its name.
            odd = [name for name in (row.name, *row.depends) if common.SLUG.fullmatch(name) is None]
            if odd:
                unread.append(f"{row.name}: {', '.join(odd)} is not a work's name")
                continue
            try:
                found = queued_id(project.root / requirements_trail(project, row.name), work)
            except Refusal as refusal:
                unread.append(f"{row.name}: {refusal}")
                continue
            ids[row.name] = found if found and not lifecycle.by_id(project, found) else \
                lifecycle.mint(project, also=ids.values())

        def waits_on(name):
            # A depends-on with a record waits on its id; one with none yet, on its name.
            if name in ids:
                return ids[name]
            found = held.get(name, [])
            if any(other.state == "landed" for other in found) or not found and is_landed(name):
                return None
            mine = next((other for other in found if other.live), found[0] if found else None)
            return mine.id if mine is not None else name
        queued, lines = [], []
        for row in pending:
            if row.name not in ids:
                continue
            after = list(dict.fromkeys(filter(None, map(waits_on, row.depends))))
            trail = requirements_trail(project, row.name)
            open_trail(project.root / trail, lock,
                       lifecycle.g0_decision(ids[row.name], "requirements", row.kind),
                       QUEUED_BY.format(name=work.name, ident=work.id),
                       (PurePosixPath(work.trail).parent / "design.md").as_posix())
            queued.append(common.Work(row.name, id=ids[row.name], stage="requirements",
                                      state="queued", kind=row.kind, trail=trail,
                                      parent=work.id, after=",".join(after) or None))
            lines.append(f"queued {row.name} {ids[row.name]}"
                         + (f" after {', '.join(row.depends)}" if after else ""))
        if queued:
            lifecycle.put(project, queued, f"memory: queue the rows of {work.name}")
    if unread:
        # The design's record waits until every row is queued, so no row is lost.
        raise Refusal(f"backlog rows not queued: {'; '.join(unread)}")
    return "; ".join(lines)


def released(project, work):
    # A landing frees every queued work that waited on its id, or on its name before it had one.
    found = []
    for other in lifecycle.records(project):
        waits = other.after.split(",") if other.after else []
        rest = [wait for wait in waits if wait not in (work.id, work.name)]
        if rest != waits:
            found.append(dataclasses.replace(other, after=",".join(rest) or None))
    return found


def work_lock(project, work, role):
    # One close or landing check of a work at a time, whichever call runs it.
    path = project.common_dir / f"harness-close-{work.id}.lock" if project.git \
        else common.slots_dir() / f"close-{project.root_hash}-{work.id}.lock"
    return common.hold([path], role, f"the lock on the work {work.id}", f"{role} {work.name}")


def close(project, work, role):
    with work_lock(project, work, role):
        return closed(project, work, role)


def closed(project, work, role):
    work = lifecycle.by_id(project, work.id)
    if work is None or work.state not in lifecycle.TERMINAL:
        return False
    said = [stop_session(project, work), remove_place(project, work)]
    kind, rows = next_step(project, work)
    if kind is not None:
        # Steps 3 and 4 come before a next stage; under the lock each checks against the record.
        with common.landing_lock(project, role, f"{role} {work.name} items"):
            work = lifecycle.by_id(project, work.id)
            if work is None or work.state not in lifecycle.TERMINAL:
                return False
            edits, parts = memory_edits(project, work, kind == "on")
            if edits:
                write.apply(project, edits, f"memory: {work.name} items and follow-ups")
        said += parts
        said.append(go_on(project, work, role) if kind == "on"
                    else queue_rows(project, work, rows, role))
    if kind != "on":
        with common.landing_lock(project, role, f"{role} {work.name}"):
            # A close run beside this one may have removed the record while this one waited.
            work = lifecycle.by_id(project, work.id)
            if work is None or work.state not in lifecycle.TERMINAL:
                return False
            edits, parts = memory_edits(project, work, False) if kind is None else ([], [])
            others = released(project, work) if work.state == "landed" else []
            lifecycle.put(project, others, f"memory: close {work.name}",
                          [*edits, lifecycle.removal(work)])
        said += parts + ["record removed"]
    common.say(role, f"{work.name} {work.id} closed: {'; '.join(part for part in said if part)}")
    still = still_named(project, work.name) if kind != "on" else None
    if still is not None:
        common.say(role, still)
    return True


def still_named(project, name):
    status, source = project.status_text(), str(project.root / project.status_rel)
    keys = write.status_keys(status, name, source)
    return f"{name} still named by STATUS entries {', '.join(keys)}" if keys else None


def drop(project, work, said):
    # The human's drop word, recorded with the head it was dropped at, before the close runs.
    if work.state == "dropped":
        return work
    found = project.vc.head(project, work.branch) if project.vc and work.branch else None
    dropped = lifecycle.move(work, "drop", state="dropped", at=found[0] if found else "none",
                             said=said)
    with common.landing_lock(project, ROLE, f"drop {work.name}"):
        lifecycle.put(project, [dropped], f"memory: drop {work.name}")
    return dropped


def forge_line(project, work, own):
    reports = [row for row in own if row.phase == "report"]
    line = report.parse(report.decision_line(reports[-1]), project) if reports else None
    return line if line is not None and line.rule == "forge" \
        and line.fields["name"] == work.name else None


def pull_request_of(project, work, own):
    line = forge_line(project, work, own)
    return work.pr or (line.fields["url"] if line is not None else None)


def done_in_place(project, work, own):
    line = report.parse(report.decision_line(own[-1]), project) \
        if own and own[-1].phase == "report" else None
    return line is not None and line.rule == "none" and line.fields["name"] == work.name


def waits_on_tick(project, work, own):
    # A move no call marks: the tick sees a dropped row, the forge's merge, a done-in-place row.
    if dropped_row(project, work, own) is not None:
        return True
    if project.facts.need(common.LANDING_RULE) == "forge":
        return pull_request_of(project, work, own) is not None
    return not project.vc and done_in_place(project, work, own)


def merged_note(work, url, note, today):
    summary = [f"- Pull request {url} merged.", f"- Note: `{note}`.", f"- Trail: `{work.trail}`."]
    sections = [f"# {today.isoformat()} - close - {work.name} merged", "## Summary",
                "\n".join(summary), "## Changes", "None.", "## Decisions", "None.",
                "## Open issues", "None."]
    return "\n\n".join(sections) + "\n"


def carry_pr(project, work, url, role):
    # A work whose pull request is open carries it on its record.
    if work.pr == url:
        return work
    work = lifecycle.move(work, "pr", pr=url)
    with common.landing_lock(project, role, f"{role} {work.name} pull request"):
        lifecycle.put(project, [work], f"memory: {work.name} pull request {url}")
    return work


def forge_landing(project, work, own, role):
    url = pull_request_of(project, work, own)
    if url is None:
        return
    work = carry_pr(project, work, url, role)
    fields = report.pull_request(url, "state,headRefOid")
    if fields is None or fields.get("state") != "MERGED":
        return
    # What merged must be what the work reported: its branch's head, the report row on it.
    head = common.commit_of(project.root, f"refs/heads/{work.branch}") if work.branch else None
    if head is not None and fields.get("headRefOid") != head:
        common.say(role, f"{work.name} pull request {url} merged at "
                         f"{str(fields.get('headRefOid'))[:7]}, not at the head {head[:7]} of "
                         f"its branch {work.branch}; the tick takes it in once they agree")
        return
    line = forge_line(project, work, own)
    note = line.fields["note"] if line is not None \
        else (PurePosixPath(work.trail).parent / "landing.md").as_posix()
    today = datetime.date.today()
    with common.landing_lock(project, role, f"{role} {work.name} merged"):
        if not callable(getattr(project.vc, "take_forge_main", None)):
            raise Refusal(f"Landing rule forge with System {project.system}: only git takes a "
                          f"forge's main in")
        project.vc.gate(project, [])
        taken_in, how = project.vc.take_forge_main(project)
        head = project.vc.short(common.git(project.root, "rev-parse",
                                           f"refs/heads/{project.main}"))
        edits = [write.Edit("landed", (head, work.name, url)),
                 write.Edit("note", (), merged_note(work, url, note, today),
                            "the merge's note entry")]
        lifecycle.put(project, [lifecycle.move(work, "land", state="landed", at=head)],
                      f"memory: {work.name} merged", edits, today)
    common.say(role, f"{work.name} pull request {url} merged; {taken_in} taken into "
                     f"{project.main} ({how}); push it: {project.vc.push_command(project)}")


def in_place_landing(project, work, own, role):
    if not done_in_place(project, work, own):
        return
    with common.landing_lock(project, role, f"{role} {work.name} done in place"):
        lifecycle.put(project, [lifecycle.move(work, "land", state="landed", at="none")],
                      f"memory: {work.name} done in place")


def dropped_row(project, work, own):
    line = report.parse(report.decision_line(own[-1]), project) \
        if own and own[-1].phase == "report" else None
    return own[-1] if line is not None and line.rule == "dropped" \
        and line.fields["name"] == work.name else None


def landing_check(project, work, role):
    # The facts a record moves on that no call marks: the human's drop written in the work's
    # own trail, a forge's merge, a done-in-place report row.
    place = lifecycle.place_of(project, work)
    if place is None or not work.trail or not (place / work.trail).is_file():
        own = []
    else:
        own = lifecycle.rows(place / work.trail, work.id)
    row = dropped_row(project, work, own)
    if row is not None:
        drop(project, work, row.why.strip() or "the trail's dropped report row")
    elif project.facts.need(common.LANDING_RULE) == "forge":
        forge_landing(project, work, own, role)
    elif not project.vc:
        in_place_landing(project, work, own, role)


def queue_ready(project, role):
    # A queued backlog row that waits on nothing gets its place in the machine queue.
    ready = [work for work in lifecycle.records(project) if work.state == "queued"
             and work.parent and not work.after and work.stage == "requirements"
             and (project.root / work.trail).is_file()]
    if not ready:
        return
    with common.build_lock(role, f"{role} queue"):
        for work in ready:
            queue = common.project_queue(project)
            if any(entry.key == common.build_key(project, work.id) for entry in queue):
                continue
            common.put(queue, project, work, "start",
                       {"entry": "requirements", "kind": work.kind, "trail": work.trail,
                        "model": work.model, "chrome": common.CHROME_ON if work.chrome else None})


def close_all(project, role, names=None):
    # The tick's pass: each landing only the tick sees, then the close of every landed or
    # dropped record, then the queue places of the rows that wait on nothing.
    refused, closed = set(), []

    def chosen():
        return [work for work in lifecycle.records(project) if names is None or work.name in names]
    for work in chosen():
        if work.live and work.state != "queued":
            try:
                with work_lock(project, work, role):
                    current = lifecycle.by_id(project, work.id)
                    if current is not None and current.live:
                        landing_check(project, current, role)
            except Refusal as refusal:
                common.say(role, f"{work.name} refused: {refusal}")
                refused.add(work.id)
    for work in chosen():
        if work.state not in lifecycle.TERMINAL:
            continue
        try:
            if close(project, work, role):
                closed.append(work)
        except Refusal as refusal:
            common.say(role, f"{work.name} {work.id} not closed yet: {refusal}; the next tick runs "
                             f"its close again")
            refused.add(work.id)
    try:
        queue_ready(project, role)
    except Refusal as refusal:
        common.say(role, f"refused: {refusal}")
        refused.add(None)
    return closed, refused
