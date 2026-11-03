---
name: deliverable-outline
description: "Settle a deliverable feature's beats with the human, have doc-writer write its outline, and hold the outline's G1, the human's approval of it as the starting point. Use when a feature on the deliverable path starts its outline stage."
kind: orchestration
agents: [doc-writer]
stops: [the agreement at BEATS before the drafting brief is filed, the G1 ruling at HARD STOP before RECORD writes the first revision entry]
status: active
bindings: [{process-docs: [Feature docs]}, {vc: [System, Main branch, Branch procedure, Check-in procedure]}, {board: [Mechanism]}]
removal-date: null
---

# deliverable-outline

## What this is

A deliverable feature's outline turns its requirements doc into the deliverable's beats, part by part, **without making the deliverable**. It is the second stage of the deliverable path: *after* the requirements doc, *before* the build, which makes the deliverable from this outline. The outline's G1 is this skill's hard stop: the human approves the outline as the starting point, and from then on the outline lives, recording each revision as it is made, up to G2.

## Bindings

- `process-docs` (required) — the *Feature docs* slot: where this feature's directory and its requirements doc sit, and therefore where the outline is written beside it. Absent → stop and say so before any brief is filed.
- `vc` (required) — the *System* the project's version control runs on, the branch procedure (the feature branch this work runs on, never the main branch) and the check-in procedure for the file drafted here.
- `board` (optional) — the *Mechanism* slot, where cross-session state lives beyond `memory/STATUS.md`, and therefore where this feature's row is updated. Absent → `memory/STATUS.md` is the state.
- Agents — `doc-writer` missing → stop after BEATS and say so.

## When it applies — and prerequisites

Read `.claude/references/deliverable-path/deliverable-path.md` first: the deliverable path's steps, each with its enforcer.

Trigger: a feature on the deliverable path begins its outline stage. Before drafting, confirm:

- **The requirements doc exists** in the feature's docs directory, where the `process-docs` binding's *Feature docs* slot puts it. Without it, **stop** — the beats are cut from its parts, and the requirements stage comes first.
- **You are on a feature branch**, created per the `vc` binding's branch procedure. Not on the main branch.
- **This is the outline, not the deliverable.** Nothing of the deliverable is made in this stage, even to "get started"; treat that as a hard line.
- **G1 is the human's call, never the PM's.** The PM settles the beats with the human, holds the bar and puts the outline; it never approves the outline itself.

## Workflow

1. **ORIENT** — confirm the feature, the branch and the state: the branch per the `vc` binding's branch procedure, the cross-session state per the `board` binding's *Mechanism* slot. Nothing is drafted before the feature and its stage are agreed.
2. **GATHER** — read the feature's requirements doc in full: its parts, its acceptance checks, its sources, its limits and its §8 open questions. Cite each; a beat with no part behind it is an assumption.
3. **BEATS** — the first stop: the PM and the human settle each part's beats, part by part in the requirements doc's order, until the content of each is settled. That is the decision record DRAFT's brief carries: `doc-writer` records decisions and never makes one, so nothing left unsettled here is available for it to invent.
4. **DRAFT** — file `.scratch/doc-writer-<feature>-outline-brief.md` from `.claude/references/core/decision-brief.md`: the settled beats as the decision record, the requirements doc as the source, `assets/outline-template.md` as the skeleton and the only template, and the target `outline.md` beside the requirements doc, in the feature's directory per the `process-docs` binding's *Feature docs* slot. Dispatch `doc-writer` through the Agent tool without a `name`.
5. **BAR** — judge the returned draft against `## The quality bar` below. A miss is a second brief to `doc-writer`, never a PM edit; where the miss is a gap in the settled beats rather than in the writing, settle it with the human first, then re-brief.
6. **HARD STOP — the G1 ruling.** Put the outline to the human by `.claude/references/core/gate-packet.md` `## The packet`, and the ruling by `.claude/references/core/ruling-form.md`. The one question: is the outline approved as the starting point? A yes authorizes RECORD and the `build` stage. Silence, enthusiasm or a "looks good" is not a ruling.
7. **RECORD** — file `.scratch/doc-writer-<feature>-outline-g1-brief.md` from `.claude/references/core/decision-brief.md`, the G1 ruling verbatim as its decision record. `doc-writer` writes the outline's first `## Revisions` entry; its `status:` stays `draft`.
8. **FILE** — the outline and its bookkeeping per `## Filing and bookkeeping`.

## The quality bar

Every beat must clear these.

1. **Every part has its beats.** Each part of the requirements doc has its beats in the outline; a part with none is unplanned.
2. **Every beat sits under its part.** Each beat sits under the part it serves; a beat under no part is scope creep.
3. **Content, not tooling.** A beat says what the deliverable holds at that point, never how it is made.
4. **Open questions met.** Each §8 question the outline meets is settled with the human or named in the outline as open.

## After G1

After G1 the outline lives: each revision is recorded in it as it is made, a dated `## Revisions` entry saying what changed and on whose word, written by `doc-writer` from a decision brief — no unlock and no fresh G1.

## Filing and bookkeeping

- **Location:** `outline.md`, beside the requirements doc in the feature's directory, where the `process-docs` binding says feature docs live. New files are added to version control per the `vc` binding's check-in procedure.
- **Frontmatter:** as `assets/outline-template.md` holds it — `type: outline`, `status: draft` until G2, `updated:` an absolute date, `sources:` the requirements doc.
- **Prose and linking convention:** keep each paragraph and list item on one logical line — no hard-wrapped prose. For link and date form, match what the project's existing process docs already do; where there are none, link by relative path and write dates absolute (`YYYY-MM-DD`).
- **Update the cross-session state:** add or update the feature's row where the `board` binding's *Mechanism* slot says — stage `outline`. No board bound → `memory/STATUS.md` is the state. A line there names the path and this stage as `.claude/references/core/path-read.md` `## The STATUS line` says.
- **Check in only when the human asks**, per the `vc` binding's check-in procedure. Concurrent sessions edit the same cross-session state — re-read it before appending.
- **Next:** the `build` stage.
