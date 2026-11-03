---
name: prototype-round
description: "Run one prototype round — a round brief to code-writer with no plan file, the prototype shown to the human, then the human's direction. Use on a prototype branch once its requirements doc holds its three parts."
kind: orchestration
agents: [code-writer]
stops: [the direction at DIRECTION after each round]
status: active
removal-date: null
bindings: [{process-docs: [Design docs, Prototype requirements]}, {vc: [Main branch, Branch procedure, Check-in procedure, Base-revision reads]}, verification, {trees: [Hub]}]
---

# prototype-round

## What this is

**One round, one writer, no review, one direction.** A prototype is built in rounds: each round's brief goes to `code-writer` with no plan file, the prototype's requirements doc and the human's last direction standing in for one; the human is shown what the round built; and the round ends on the human's direction — another round, or the closing G1. A prototype's code is thrown away, so no review fan-out runs on a round and no gate judges it. At the closing G1, CARRY takes only the topic's design directory onto a `design-<topic>` branch cut from the main branch in this tree, where `g1-lock` locks the findings; the prototype branch stays unmerged.

## Bindings

- `process-docs` (required) — the *Design docs* slot, the topic's directory, and the *Prototype requirements* slot, the requirements doc's file name there: `requirements.md` where the slot is absent or reads `TODO`. BRIEF names that doc by path; CARRY carries the topic's directory. Absent → stop and say so before any brief is filed.
- `vc` (required) — the *Branch procedure* slot, which names the prototype form this work runs on and the carry clause CARRY cuts by; the *Main branch*, which the carry branch is cut from; the *Check-in procedure*, by which CARRY checks in; and the *Base-revision reads* slot's working-tree read, by which CARRY finds nothing pending before the cut. Absent → stop and say so before any brief is filed. No carry clause, or the *Main branch* reading `TODO` → CARRY stops naming the slot, nothing switched.
- `verification` (required) — the whole key, quoted into each round's brief under Verification command as `.claude/references/core/code-writer-brief.md` says. Absent → stop and say so before any brief is filed. Whole: passed on at BRIEF.
- `trees` (optional) — the Hub path, which CARRY's `scripts/hub.py write` takes as `--root`. Absent → CARRY writes the branch's line in this checkout, as its step says.
- Agents — `code-writer` missing → stop before BRIEF and say so.

## Prerequisites

Read `.claude/references/prototype-path/prototype-path.md` first: the prototype path's steps, each with its enforcer.

Confirm before proceeding:
- The branch is in the prototype form the `vc` binding's *Branch procedure* names, or `proto-<topic>` where it names none (a `<…>` placeholder matches any text) → else stop and say so.
- The prototype's requirements doc exists — the *Prototype requirements* file in the topic's directory under *Design docs* — and its `## 1. The question`, `## 2. Learned enough` and `## 3. Out` each hold text → else stop naming the doc or the empty part; no round starts. A part is empty where its section holds no line but the template's guidance comment.

## Workflow

1. **BRIEF** — fill `.claude/references/core/code-writer-brief.md` into `.scratch/code-writer-<topic>-round-<n>-brief.md` (create the folder if absent), `<n>` one past the highest round brief filed, on that template's field list: Plan file `none — a prototype round`, the prototype's requirements doc by path and the human's last direction, none on the first round, quoted under the task standing in for the plan; the round's files in scope, none of them under the topic's directory; the acceptance criteria from the direction; the Verification command as the template says.
2. **BUILD** — dispatch one `code-writer` through the Agent tool without a `name`, naming the brief by its absolute path; read its report's first line at return.
3. **SHOW** — show the human the prototype: what the round built, how to run or see it, the verification result, and any `BLOCKED` or `PARTIAL` with its report. No review runs.
4. **DIRECTION** — the stop, put to the human through AskUserQuestion as `.claude/references/core/ruling-form.md` states; it is not a gate. The human rules another round, with its direction, or the closing G1. The closing G1 is the prototype's only exit: a finding that the idea is not worth pursuing goes to the closing G1 and locks like any other finding. Another round → the branch's `## Current` line moves to `stage iteration`, the direction its detail, then BRIEF. The closing G1 → CARRY.
5. **CARRY** — on the closing G1, in this tree, `<prototype-branch>` this branch's name and `<topic-dir>` the topic's directory under *Design docs*, relative to this tree's root. First the carry clause, the `vc` binding's *Branch procedure* text naming `carry of <prototype-branch>` before any `TODO (` the slot holds: where the slot names it only inside its `TODO (…)` text, or not at all, or the *Main branch* slot reads `TODO`, stop naming the slot at fault — nothing is checked in or switched. Then, in this order: check in, per the check-in procedure, what the *Base-revision reads* slot's working-tree read shows pending, and read it again — anything still pending → stop, nothing switched; from this tree's root, `py .claude/references/prototype-path/carry.py save <topic-dir>`, which copies the directory to `.scratch/carry/<topic>`; the carry clause's cut and switch, `<main-branch>` the *Main branch* slot's branch; `py .claude/references/prototype-path/carry.py restore <topic-dir>`, run by the `carry.py` the carry branch holds, which it has only where the main branch composes this pack; check in `<topic-dir>` alone on the carry branch per the check-in procedure; then the line ``- **`design-<topic>`**: design; carry of <prototype-branch> - next `system-design-doc` writes the findings, then `g1-lock` locks them`` replaces the prototype branch's in `memory/STATUS.md` `## Current` — where `trees` is filled, the line written to `.scratch/prototype-round-<topic>-carry/entry.md` and the commit message to `message.md` beside it, then one run of the base's `scripts/hub.py write --root <Hub path> --message <message file>`, with `--main <main-branch>` where the main branch is not the script's default, `--remove-entry Current <prototype-branch>` then `--entry Current design-<topic> <file>`, `<file>` the entry file, as `.claude/references/core/trees-contract.md` `## The hub operation` says; otherwise written in this checkout, the prototype branch's line removed where it is there, and checked in per the check-in procedure. A `carry.py` line opening `refused:` or `failed:`, a `carry.py` that does not run, or a failed cut → stop, naming the step, quoting the line and naming the branch the tree is on and the stash, kept; nothing after it is run. A refused check-in or hub write is not that stop: it goes as the check-in procedure and that contract section say, BLOCKED where `trees` is filled, the stash kept. Where the stash is there when CARRY runs again: the tree on the prototype branch → the human removes the stash and CARRY runs from the top, the directory being still on that branch; the tree on `design-<topic>` → CARRY runs on from `restore` where `<topic-dir>` is absent, else from the check-in on the carry branch, never `save` or the cut again, a partial `<topic-dir>` that a `failed:` `restore` left removed by the human first. Then this skill ends, naming the next skills: `system-design-doc`, which writes the findings as the design doc in `<topic-dir>`, then `g1-lock`.
