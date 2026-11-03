---
name: deliverable-iterate
description: "Run a deliverable's iteration rounds with the human, each a stop, recording each reaction as an outline revision and rebuilding, until the human calls G2. Use when a deliverable feature's review is filed or a rebuild has passed its gate."
kind: orchestration
agents: [doc-writer]
stops: [the round's ruling at STOP before RECORD, each unruled acceptance check at ACCEPTANCE before FINAL]
status: active
bindings: [{process-docs: [Feature docs]}, {vc: [System, Main branch, Branch procedure, Check-in procedure]}, {board: [Mechanism]}]
removal-date: null
---

# deliverable-iterate

## What this is

A deliverable feature's iteration is the human's: round by round the deliverable is shown, the human reacts, each reaction is recorded in the outline as a revision and the deliverable is rebuilt from it, until the human calls G2. It is the fifth stage of the deliverable path: *after* the review, *before* G2. Round 1 shows the first build with the review's findings, and the human rules each one `fix` or `leave`; none is fixed before. Each round is a stop.

## Bindings

- `process-docs` (required) — the *Feature docs* slot: where this feature's directory, its requirements doc and its outline sit, and therefore where RECORD and FINAL have `doc-writer` write. Absent → stop and say so before any brief is filed.
- `vc` (required) — the *System* the project's version control runs on, the *Main branch* this work never runs on, the branch procedure (the feature branch this work runs on) and the check-in procedure for the outline revised here.
- `board` (optional) — the *Mechanism* slot, where cross-session state lives beyond `memory/STATUS.md`, and therefore where this feature's row is updated. Absent → `memory/STATUS.md` is the state.
- Agents — `doc-writer` missing → stop before SHOW and say so.

## When it applies — and prerequisites

Read `.claude/references/deliverable-path/deliverable-path.md` first: the deliverable path's steps, each with its enforcer.

Trigger: a deliverable feature's review is filed, a rebuild has passed its gate, or G2 was declined at `g2-accept` HARD STOP. Before the round, confirm:

- **The requirements doc and the outline exist** — `requirements.md` and `outline.md` in the feature's docs directory, where the `process-docs` binding's *Feature docs* slot puts them. Without either, **stop** — the review first.
- **G1 is recorded.** The outline's `## Revisions` opens with the G1 entry, `G1: the outline approved as the starting point`. Without it, **stop** — the review first.
- **The review is filed.** The outline's `## Review` holds the review's finding lines or its `No findings` line. Otherwise, **stop** — the review first.
- **You are on a feature branch**, created per the `vc` binding's branch procedure. Not on the main branch.
- **Every ruling is the human's, never the PM's.** Silence, enthusiasm or a "looks good" is not a ruling.

Round `<r>` is the count of the outline's `## Revisions` entries, so round `<r>` shows build `<r>`: round 1, the G1 entry alone, shows the first build. The count a `Final` entry takes has no build.

## Workflow

1. **ORIENT** — confirm the feature, the branch and the state: the branch per the `vc` binding's branch procedure, the cross-session state per the `board` binding's *Mechanism* slot. Read `<r>`, and confirm build `<r>`'s report, `.scratch/deliverable-build-<feature>-<r>-report.md`, is filed. On resume: where the newest `## Revisions` entry is a reaction — neither the G1 entry nor the `Final` entry — and no `.scratch/deliverable-build-<feature>-<r>-report.md` is filed for the entry count `<r>`, ORIENT goes to REBUILD, whose `<n>` is that count; where the newest entry is the `Final` entry and G2 was declined at `g2-accept` HARD STOP since, ORIENT goes to RECORD with the decline's reason, as the human worded it, as the round's reaction — where the human gave no reason, to STOP, which asks for the reaction — and REBUILD follows; where the newest entry is the `Final` entry otherwise, ORIENT goes to G2.
2. **SHOW** — the deliverable at `deliverables/<feature>/`, build `<r>`, and at round 1 the outline's `## Review` beside it, each finding in plain language.
3. **STOP** — the round's stop, by `.claude/references/core/gate-packet.md` `## The packet` and `.claude/references/core/ruling-form.md`, rules 3 and 4, each ruling through AskUserQuestion. At round 1, first each finding, `fix` or `leave`, in `## Review`'s order. Then the round's ask: a reaction — what changes, the findings ruled `fix` among it — or the G2 call, offered only when nothing is to change. An answer that is not a clear ruling is asked again.
4. **RECORD** — where the round has something to record — at round 1 the finding rulings, and on a reaction its entry — file `.scratch/doc-writer-<feature>-round-<r>-brief.md` from `.claude/references/core/decision-brief.md`, the round's rulings verbatim as its decision record, and dispatch `doc-writer` through the Agent tool without a `name`. At round 1, each `## Review` line's `round 1: unruled` becomes the finding's ruling, the line then reading `` - <id> — `<file:line>` — <severity> — <one sentence> — round 1: <fix | leave> — on <whose word> ``. A reaction is one `## Revisions` entry, `- <YYYY-MM-DD> — <what changed> — on <whose word>`. The outline's `status:` stays `draft`. On a G2 call at round `<r>` over 1, nothing is filed and no `doc-writer` is dispatched: the workflow goes on to ACCEPTANCE.
5. **REBUILD** — on a reaction, run `deliverable-build`, its `<n>` now `<r>`+1; its `Next:` returns here, to ORIENT, for round `<r>`+1.
6. **ACCEPTANCE** — on the G2 call, each acceptance check `C<n>` of the requirements doc with no `## Acceptance` line is put to the human in order, through AskUserQuestion: `met` or `not met`. Any `not met` puts the round's ask again.
7. **FINAL** — file `.scratch/doc-writer-<feature>-acceptance-brief.md` from `.claude/references/core/decision-brief.md`, the acceptance rulings and the G2 call verbatim as its decision record, and dispatch `doc-writer` through the Agent tool without a `name`: one `## Acceptance` line per check ruled at ACCEPTANCE, `- C<n> — <met | not met> — on <whose word>`, the lines already written standing, and the last `## Revisions` entry, `- <YYYY-MM-DD> — Final — the deliverable lives at deliverables/<feature>/ — on <whose word>`, after a declined G2 a new `Final` entry appended as the last.
8. **G2** — run `g2-accept`, unedited.

## Filing and bookkeeping

- **Update the cross-session state:** add or update the feature's row where the `board` binding's *Mechanism* slot says — stage `iteration`. No board bound → `memory/STATUS.md` is the state. A line there names the path and this stage as `.claude/references/core/path-read.md` `## The STATUS line` says.
- **Check in only when the human asks**, per the `vc` binding's check-in procedure. Concurrent sessions edit the same cross-session state — re-read it before appending.
- **Next:** the `build` stage on a reaction, and after a declined G2; `g2-accept` on the G2 call.
