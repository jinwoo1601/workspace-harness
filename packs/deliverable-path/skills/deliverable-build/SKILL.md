---
name: deliverable-build
description: "Build a deliverable from its approved outline through code-writer and a verification gate, the outline standing in for the plan. Use when a deliverable feature reaches its build stage or a recorded revision calls for a rebuild."
kind: orchestration
agents: [code-writer, compile-check]
stops: [the writer's report BLOCKED or PARTIAL at RECEIPT before any gate, the gate failing after the second re-dispatch]
status: active
bindings: [verification, {process-docs: [Feature docs]}, {vc: [System, Main branch, Branch procedure, Check-in procedure]}, {board: [Mechanism]}]
removal-date: null
---

# deliverable-build

## What this is

A deliverable feature's build makes the deliverable from its outline: `code-writer` writes it, the outline standing in for the plan, and `compile-check` runs the gate. It is the third stage of the deliverable path: *after* the outline and its G1, *before* the review. There is no architecture doc and no phase plan, and the human is shown nothing here: no intermediate draft goes to the human.

## Bindings

- `verification` (required) — the whole key, quoted into `compile-check`'s brief at GATE: the suite runs at GATE, once per gate, and never in the writer. The writer runs only the `Targeted` slot's command, with the targets of the deliverable's own files, quoted in the brief under Verification command. Where the binding carries a Fallback whose replaced Commands the targeted run covers, the brief takes the routed form of `.claude/references/core/code-writer-brief.md` `## Verification command` instead, a LOOP's targeted command too; every other targeted run is quoted as above. A `Targeted` slot that is missing, carries `TODO` or answers `none` → the brief says `not run — the gate runs the suite`, and the writer runs nothing. `none` is a filled value: the brief says `none bound`, GATE is recorded as `nothing to run`, and nothing loops. Every code-writer brief also quotes the binding's *Shell*, *Working-dir read* and *Path form* lines under Conventions, verbatim; a filled binding lacking one of them → stop and say so, naming the slot, before any brief is filed — except a binding that is a single `none`, whose platform slots are not read: the brief then says the working directory is read by `pwd` and written by the path it prints, never a stop for that reason. Absent → stop and say so before any brief is filed. Whole: passed on at GATE.
- `process-docs` (required) — the *Feature docs* slot: where this feature's directory, its requirements doc and its outline sit, and therefore where BRIEF names them. Absent → stop and say so before any brief is filed.
- `vc` (required) — the *System* the project's version control runs on, the branch procedure (the feature branch this work runs on, never the main branch) and the check-in procedure for the files built here.
- `board` (optional) — the *Mechanism* slot, where cross-session state lives beyond `memory/STATUS.md`, and therefore where this feature's row is updated. Absent → `memory/STATUS.md` is the state.
- Agents — `code-writer` or `compile-check` missing → stop before any dispatch and say so.

## When it applies — and prerequisites

Read `.claude/references/deliverable-path/deliverable-path.md` first: the deliverable path's steps, each with its enforcer.

Trigger: a feature on the deliverable path reaches its build stage, or a revision recorded in its outline calls for a rebuild. Before briefing, confirm:

- **The requirements doc and the outline exist** — `requirements.md` and `outline.md` in the feature's docs directory, where the `process-docs` binding's *Feature docs* slot puts them. Without either, **stop**.
- **G1 is recorded.** The outline's first `## Revisions` entry is `G1: the outline approved as the starting point`. Without it, **stop** — the outline stage comes first.
- **You are on a feature branch**, created per the `vc` binding's branch procedure. Not on the main branch.

## Workflow

1. **ORIENT** — confirm the feature, the branch and the state: the branch per the `vc` binding's branch procedure, the cross-session state per the `board` binding's *Mechanism* slot. `<n>` is the count of the outline's `## Revisions` entries: 1 is the first build.
2. **BRIEF** — fill `.claude/references/core/code-writer-brief.md` into `.scratch/deliverable-build-<feature>-<n>-brief.md` (create the folder if absent): the task, build `<n>` of `<feature>` from its outline; the Plan file `none — a path build`, the outline named by path and its last `## Revisions` entry quoted under the task; the Requirements doc by path, its rows the parts and checks; no Architecture doc line and no `## Plan correction`; in scope the deliverable's files under `deliverables/<feature>/` at the tree's root, by repo-relative path — at build 1, one `create` row per file the beats call for; at a later build, build 1's rows plus one row per file the quoted entry calls for; the criteria each beat met and nothing the beats do not hold, and on a rebuild the quoted entry met; Notes `none`; the rest as the template says.
3. **DISPATCH** — as `implement` DISPATCH: one `code-writer`, through the Agent tool without a `name`, model per the brief, with the brief's absolute path as its entire context.
4. **RECEIPT** — the report's first line must be a status word. `BLOCKED` or `PARTIAL` → stop for the human with the report; no gate runs. Nothing is faked, and the PM edits nothing.
5. **GATE** — file `.scratch/deliverable-build-<feature>-<n>-gate-brief.md` from the common fields of `.claude/references/core/brief-fields.md`, the `verification` binding quoted, and dispatch `compile-check` through the Agent tool without a `name`, naming that brief by its absolute path; each gate of this build re-uses it.
6. **LOOP** — on FAIL, re-dispatch `code-writer` with the same brief plus the gate's parsed `file:line` error list, then gate again. After the second re-dispatch's gate fails, stop for the human with every report; nothing escalates.
7. **FILE** — save the report beside the brief as `deliverable-build-<feature>-<n>-report.md`, then the bookkeeping per `## Filing and bookkeeping`.

## Filing and bookkeeping

- **Update the cross-session state:** add or update the feature's row where the `board` binding's *Mechanism* slot says — stage `build`. No board bound → `memory/STATUS.md` is the state. A line there names the path and this stage as `.claude/references/core/path-read.md` `## The STATUS line` says.
- **Check in only when the human asks**, per the `vc` binding's check-in procedure. Concurrent sessions edit the same cross-session state — re-read it before appending.
- **Next:** the `review` stage after the first build; the `iteration` stage after a rebuild.
