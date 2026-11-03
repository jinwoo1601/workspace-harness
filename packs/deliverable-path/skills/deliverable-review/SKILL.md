---
name: deliverable-review
description: "Review a deliverable's first build once, by one review-angle agent against its requirements and outline, and file the findings in the outline unverified and unfixed. Use when a deliverable feature's first build has passed its gate."
kind: orchestration
agents: [review-angle, doc-writer]
stops: [the agent's report other than DONE at RECEIPT before the collation is filed]
status: active
bindings: [{process-docs: [Feature docs]}, {vc: [System, Main branch, Branch procedure, Check-in procedure, Base-revision reads]}, {board: [Mechanism]}]
removal-date: null
---

# deliverable-review

## What this is

A deliverable feature's review is one pass over its first build, by one `review-angle` agent on the one angle `DLV`, against the requirements doc and the outline. It is the fourth stage of the deliverable path: *after* the first build, *before* the iteration. Its findings are filed in the outline unverified and unfixed: no verifier runs, nothing is fixed, and nothing is ruled here — the human rules each finding at iteration round 1, with the first build in view.

## Bindings

- `process-docs` (required) — the *Feature docs* slot: where this feature's directory, its requirements doc and its outline sit, and therefore where BRIEF names them and where FILE writes. Absent → stop and say so before any brief is filed.
- `vc` (required) — the *System* the project's version control runs on, the *Main branch* the review compares against, the branch procedure (the feature branch this work runs on, never the main branch), the check-in procedure for the outline filed here, and the *Base-revision reads* slot, stated literally under the review brief's `## Scope`.
- `board` (optional) — the *Mechanism* slot, where cross-session state lives beyond `memory/STATUS.md`, and therefore where this feature's row is updated. Absent → `memory/STATUS.md` is the state.
- Agents — `review-angle` or `doc-writer` missing → stop before any dispatch and say so.

## When it applies — and prerequisites

Read `.claude/references/deliverable-path/deliverable-path.md` first: the deliverable path's steps, each with its enforcer.

Trigger: a deliverable feature's first build has passed its gate. Before briefing, confirm:

- **The requirements doc and the outline exist** — `requirements.md` and `outline.md` in the feature's docs directory, where the `process-docs` binding's *Feature docs* slot puts them. Without either, **stop**.
- **This is the first build.** The outline's `## Revisions` holds the G1 entry, `G1: the outline approved as the starting point`, alone, and its `## Review` is empty: no line in that section but the template's guidance comment. Otherwise, **stop** — the review runs once, after the first build.
- **You are on a feature branch**, created per the `vc` binding's branch procedure. Not on the main branch.

## Workflow

1. **ORIENT** — confirm the feature, the branch and the state: the branch per the `vc` binding's branch procedure, the cross-session state per the `board` binding's *Mechanism* slot. Build 1's report, `.scratch/deliverable-build-<feature>-1-report.md`, is filed.
2. **BRIEF** — fill `.claude/references/core/review-brief.md` into `.scratch/review-<feature>-brief.md` (create the folder if absent). Two of its fixed lines take this path's values: `- Agents:` reads `` `review-angle`, one, on the angle `DLV`; no `finding-verifier` ``, and the line under `## Deliverable` reads ``Findings in `review-angle`'s Output form, each with `file:line`; no verdicts.`` The rest: `## Scope` — the revision range from the main branch (*Main branch*) to the working tree, the base revision the main branch, the `vc` binding's *Base-revision reads* slot stated literally, and the repo root; `## Angles` — `DLV`, from `.claude/references/deliverable-path/deliverable-angle.md`, the path's declared review stage, no depth profile; `## Changed files` — build 1's files in scope, by absolute path, each `Added`, its intent the beats it meets; `## Load-bearing invariants` — the entries of `.claude/references/core/prose-invariants.md` as the template says, then the requirements doc's acceptance checks and limits; `## Canon pointers` — the requirements doc, and on the Architecture line `none — the outline stands in`, with `outline.md` by path; `## Hot paths` — `none`; `## Master's changes` — `No catch-up record: MOVED is not dispatched.`; `## Verification command` — `none — no gate runs at this stage`, expected green `n/a`; every other field as the template says.
3. **DISPATCH** — one `review-angle`, through the Agent tool without a `name`, the call prompt the brief's absolute path and the `DLV` entry pasted in full. No fan-out, and no verifier is dispatched.
4. **RECEIPT** — the report's first line must be a status word. Other than `DONE` → stop for the human with the report; nothing is filed. Nothing is faked, and the PM edits nothing.
5. **COLLATE** — write `.scratch/review-<feature>-collation.md`: the run — one angle, `DLV`; no verifier; no dedup — then each finding verbatim, numbered, marked `unruled — round 1`. None is dropped, verified, ruled or fixed.
6. **FILE** — file `.scratch/doc-writer-<feature>-review-brief.md` from `.claude/references/core/decision-brief.md`, the collation as its decision record, and dispatch `doc-writer` through the Agent tool without a `name`. `doc-writer` writes the outline's `## Review`: one line per finding, in the collation's order, `` - <id> — `<file:line>` — <severity> — <one sentence> — round 1: unruled ``, or, with no finding, `- No findings — one pass, <YYYY-MM-DD>`. The outline's `status:` stays `draft`. Then the bookkeeping per `## Filing and bookkeeping`.

## Filing and bookkeeping

- **Update the cross-session state:** add or update the feature's row where the `board` binding's *Mechanism* slot says — stage `review`. No board bound → `memory/STATUS.md` is the state. A line there names the path and this stage as `.claude/references/core/path-read.md` `## The STATUS line` says.
- **Check in only when the human asks**, per the `vc` binding's check-in procedure. Concurrent sessions edit the same cross-session state — re-read it before appending.
- **Next:** the `iteration` stage.
