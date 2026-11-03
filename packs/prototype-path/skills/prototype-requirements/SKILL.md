---
name: prototype-requirements
description: "Draft a prototype's requirements doc in three parts — the question, what learned enough looks like, what is out — in its topic's design directory. Use when a prototype opened at G0 needs its requirements before its first round."
kind: orchestration
agents: [doc-writer]
stops: [the agreement at SETTLE before the drafting brief is filed]
status: active
removal-date: null
bindings: [{process-docs: [Design docs, Prototype requirements]}, {vc: [Branch procedure]}]
---

# prototype-requirements

## What this is

A prototype's requirements doc holds three parts: the one question the prototype answers, what the human will see or know once it is answered well enough to lock the findings, and what the prototype does not try to answer or build. The second part is the rounds' brake: it tells the human when to stop iterating and call the closing G1. The doc lives in the topic's design directory, beside the design it may later amend, never in a directory of its own.

## Bindings

- `process-docs` (required) — the *Design docs* slot, the topic's directory the doc lives in, and the *Prototype requirements* slot, the doc's file name there: `requirements.md` where the slot is absent or reads `TODO`. Absent → stop and say so before any brief is filed.
- `vc` (required) — the *Branch procedure* slot, which names the prototype form this work runs on. Absent → stop and say so before any brief is filed.
- Agents — `doc-writer` missing → stop after SETTLE and say so.

## Prerequisites

Read `.claude/references/prototype-path/prototype-path.md` first: the prototype path's steps, each with its enforcer.

Confirm before proceeding:
- The branch is in the prototype form the `vc` binding's *Branch procedure* names, or `proto-<topic>` where it names none (a `<…>` placeholder matches any text) → else stop and say so.
- The doc exists — the *Prototype requirements* file in the topic's directory under *Design docs* — with its `## 1. The question` filled → else stop naming it. It is not filled where its section holds no line but the template's guidance comment.

## Workflow

1. **READ** — read the doc's `## 1. The question` as `g0-open` RECORD wrote it: the one question the prototype answers, as G0 agreed it.
2. **SETTLE** — the stop: the PM and the human work out `## 2. Learned enough` and `## 3. Out`, with `## 1. The question` read back first and never reopened here; the agreement is put to the human as `.claude/references/core/ruling-form.md` states. Nothing is drafted before it.
3. **DRAFT** — file `.scratch/doc-writer-<topic>-prototype-requirements-brief.md` from `.claude/references/core/decision-brief.md`: the settled `## 2. Learned enough` and `## 3. Out` as the decision record, `assets/requirements-template.md` as the skeleton, and the doc by path. Dispatch `doc-writer` through the Agent tool without a `name`.
4. **FILE** — write the branch's `## Current` line as ``- **`<branch>`**: prototype; path prototype; stage prototype - <detail>``, per `.claude/references/core/path-read.md` `## The STATUS line`; the doc is checked in only when the human asks.
