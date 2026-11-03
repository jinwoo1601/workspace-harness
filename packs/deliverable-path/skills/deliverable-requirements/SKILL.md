---
name: deliverable-requirements
description: "Author or revise a deliverable feature's requirements doc — audience and purpose, parts, the human's acceptance checks — before its outline. Use when a feature on the deliverable path starts its requirements stage."
kind: orchestration
agents: [doc-writer]
stops: [the agreement at SETTLE before the drafting brief is filed, the call on each open fork and limit]
status: active
bindings: [{process-docs: [Design docs, Feature docs]}, {vc: [System, Main branch, Branch procedure, Check-in procedure]}, {board: [Mechanism]}]
removal-date: null
---

# deliverable-requirements

## What this is

A deliverable feature's requirements doc turns one slice of **G1-locked design** into a precise, scoped contract for a single made thing — a document, a deck, a video — **without deciding how to make it**. It is the first stage of the deliverable path: *after* G0 opens the feature, *before* the outline, which settles the deliverable's beats part by part.

The anchor idea, and the test of every line:

> **The requirements doc is the G2 acceptance checklist, written in advance.**

G2 is *the deliverable accepted* — the human's sign-off. If at G2 the human cannot walk the doc's acceptance checks, looking at or doing each against the built deliverable, the doc failed its one job.

## Bindings

- `process-docs` (required) — where feature docs live and what they are called, and therefore where this feature's directory and its requirements doc sit, and the *Design docs* slot, where the backlog and the locked design docs a feature comes off lie. Absent → stop and say so before any brief is filed.
- `vc` (required) — the *System* the project's version control runs on, the branch procedure (the feature branch this work runs on, never the main branch) and the check-in procedure for the file drafted here.
- `board` (optional) — the *Mechanism* slot, where cross-session state lives beyond `memory/STATUS.md`, and therefore where this feature's row is updated. Absent → `memory/STATUS.md` is the state.
- Agents — `doc-writer` missing → stop after SETTLE and say so.

## When it applies — and prerequisites

Read `.claude/references/deliverable-path/deliverable-path.md` first: the deliverable path's steps, each with its enforcer.

Trigger: a feature whose backlog row names the `deliverable` path begins its requirements stage. Before drafting, confirm:

- **The parent design is locked (G1).** Requirements derive from locked design; they never invent it. If the parent design is not locked, **stop** — that is a design problem, not a requirements one.
- **You are on a feature branch**, created per the `vc` binding's branch procedure. Not on the main branch.
- **This is docs, not the deliverable.** The requirements doc — and the outline after it — are written before anything is built. Do **not** draft, sketch or make any part of the deliverable in this stage, even to "get started"; treat that as a hard line.
- **The human owns the scope and the calls.** The PM gathers, settles, surfaces tradeoffs and holds the bar; it never invents a requirement the locked design does not support, and it does not cross G2.

## Where the feature comes from

A feature comes off the backlog the design work produces when a locked design is broken into features — one feature name and one line of scope each, its row naming the path as ``Path: `deliverable`. **Full.**`` — and where a project keeps no such list, off the locked design docs themselves. Step one is to pin down, **with the human**:

1. **Which feature** — its name (kebab-case) and its one-line scope.
2. **Its parent design** — the specific design doc(s) and decision record(s) it derives from. These become the doc's `sources:` and the spine of every part and check.
3. **Its user story** — the story or stories the feature serves, as `g0-open` recorded them in the doc's §1: read them back and confirm them verbatim with the human. Only where §1 is empty is the story pinned down here, each *As a \<user\>, I want \<capability\>, so that \<value\>.*, captured verbatim.

Read those parents **fully** before drafting. A requirement with no parent in locked design is either scope creep or a sign the design is not actually locked — surface it, do not paper over it.

## Workflow

1. **ORIENT** — confirm the feature, the branch and that the parent design is locked: the branch per the `vc` binding's branch procedure, the cross-session state per the `board` binding's *Mechanism* slot. Nothing is drafted before the feature and its one-line scope are agreed.
2. **GATHER** — read the feature's requirements doc as `g0-open` began it — its §1 and §2, as `g0-open` recorded them — and the locked design doc(s) and decision record(s) the feature derives from, in full, plus every source the deliverable draws on. Cite each; an uncited parent is an assumption.
3. **SETTLE** — the first hard stop: the PM and the human work the feature out in conversation until its content is settled — opening with the user story as G0 recorded it, confirmed, not re-settled; §1 is settled here only where it is empty — then the audience and the purpose, each part and its intent, each acceptance check and what passes it, the sources and the limits. The parts are cut here from the locked design's intent, not copied from the design doc: text the human dictates for a part is quoted verbatim in it, marked (dictated), words dictated at the design's SETTLE read from the recon file the design doc's `## Sources and facts` cites, in the topic's recon where the *Design docs* slot puts it; intent-level dictated text stays in the design doc. That settled content is §§1–7 of `assets/requirements-template.md`, and it is the decision record the next step's brief carries: `doc-writer` records decisions and never makes one, so nothing left unsettled here is available for it to invent. A genuine unknown rather than a settled answer leaves this step open and surfaces at FORKS for the human's ruling; §8 is the one section this step does not settle.
4. **DRAFT** — file `.scratch/doc-writer-<feature>-requirements-brief.md` from `.claude/references/core/decision-brief.md`: the settled content and its open items as the decision record, the parents and their citations, `assets/requirements-template.md` as the skeleton and the only template, and the target directory and file name per the `process-docs` binding's *Feature docs* slot. Dispatch `doc-writer` through the Agent tool without a `name`.
5. **BAR** — judge the returned draft against `## The quality bar` below. A miss is a second brief to `doc-writer`, never a PM edit; where the miss is a gap in the settled content rather than in the writing, the fix is upstream — settle it with the human first, then re-brief.
6. **FORKS** — the second hard stop: where a part, a check or a limit is genuinely open, lay the tradeoff out in prose and let the human rule. Do not force a picker, do not silently pick. What stays unresolved is parked in `## 8. Open questions`, and the outline inherits it.
7. **FILE** — the doc and its bookkeeping per `## Filing and bookkeeping`.

## The quality bar

Every part and check must clear these.

1. **Each check observable.** Each acceptance check is a thing the human looks at or does with the built deliverable, and what passes it. A "feel" target is allowed *only* once cashed out into an observable proxy, with the feel kept alongside as the rationale.
2. **What and why, never how.** No tool, no file format, no build method — a good requirement survives the deliverable being made a wholly different way. Genuine limits (a length, a running time, a due date) are allowed: they bound the deliverable, they do not choose how it is made.
3. **Traced upward.** Each part and each check traces to a user story in §1 and cites the source it rests on. A part with no story or no source behind it is scope creep.
4. **Limits as sharp as parts.** State what the deliverable does *not* hold, what it must not exceed, and what is left to a later feature.
5. **Honest about unknowns.** What is not resolved is parked in §8, where the outline inherits a known unknown rather than meeting it mid-build.

**Smell tests:** cannot look at it or do it → rewrite the check as something observable. Names a tool or a method → it is how, not what; cut it. A "feel" word with no proxy → unfinished. No limits → unscoped. No upward citation → unparented, or the design is not actually locked.

## Filing and bookkeeping

- **Location:** where the `process-docs` binding says feature docs live, kebab-case, one directory per feature; the outline is written beside it at the next stage. New files are added to version control per the `vc` binding's check-in procedure.
- **Frontmatter:** as `assets/requirements-template.md` holds it — `type: requirements`, `status: draft` until G2, `updated:` an absolute date, `sources:` the locked design doc(s) and decision record(s).
- **Prose and linking convention:** keep each paragraph and list item on one logical line — no hard-wrapped prose. For link and date form, match what the project's existing process docs already do; where there are none, link by relative path and write dates absolute (`YYYY-MM-DD`).
- **Update the cross-session state:** add or update the feature's row where the `board` binding's *Mechanism* slot says — stage `requirements`. No board bound → `memory/STATUS.md` is the state. A line there names the path and this stage as `.claude/references/core/path-read.md` `## The STATUS line` says.
- **Check in only when the human asks**, per the `vc` binding's check-in procedure. Concurrent sessions edit the same cross-session state — re-read it before appending.
- **Next:** the `outline` stage.
