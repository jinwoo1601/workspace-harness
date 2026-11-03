# The prototype path

The constitution's **Paths** paragraph has a path's pack hold its steps. These are the prototype path's, binding on every piece of work on it, each held by the enforcer `## The enforcers` names.

## The steps

1. Open the prototype at G0 by `g0-open`, from a backlog row naming the path or standalone with a topic and the question it answers, on a topic of its own and the prototype branch form, its requirements doc opened with that question.
2. Write the prototype's requirements doc in the topic's design directory, where the process-docs binding says, from the pack's template: the question the prototype answers, what learned enough looks like, and what is out.
3. Build each round with `code-writer`, from a round brief with no plan file; no review fan-out runs on a round.
4. End each round on the human's direction — another round, or the closing G1 — not on a gate. The closing G1 is the prototype's only exit: a finding that the idea is not worth pursuing goes to the closing G1 and locks like any other finding.
5. At the closing G1, carry only the topic's design directory onto a `design-<topic>` branch cut from the main branch in the prototype's own tree, and lock the findings there by `g1-lock`, the requirements doc accepted with them; the prototype branch stays unmerged as the record.
6. The prototype branch never merges and has no G2.

## The enforcers

| Rule | Enforcer |
|---|---|
| A prototype opens at G0 on a topic of its own, its scope the question it answers. | `g0-open` SCOPE, its hard stop, refusing a standalone open with no question and a topic whose directory under *Design docs* the main branch already holds; on its tree path such a topic reads as Declined. |
| A prototype runs on the prototype branch form. | `g0-open` BRANCH, by the `vc` binding's branch form, `proto-<topic>` where it names none. |
| The requirements doc opens with the question G0 agreed. | `g0-open` RECORD, through `doc-writer`, writing `## 1. The question` from the pack's template. |
| The prototype's requirements doc is written in the topic's design directory, from the pack's template. | `prototype-requirements` DRAFT; `prototype-round` Prerequisites, which start no round while the doc or one of its three parts is missing. |
| Each round is built by `code-writer` with no plan file. | `prototype-round` BRIEF, and `code-writer`'s filled value `none — a prototype round`. |
| No review fan-out runs on a round. | `review-cycle`'s lane read, which selects the depth the path declares, trivial, on a prototype branch. |
| Each round ends on the human's direction, not a gate. | `prototype-round` DIRECTION; partial guard: V7, which sees only that `stops:` is non-empty. |
| At the closing G1 only the topic's design directory reaches a `design-<topic>` branch cut from the main branch in the prototype's own tree. | `prototype-round` CARRY, by `carry.py`, which refuses a missing directory, an existing stash or target and a directory outside the root, and the `vc` binding's carry clause, without which CARRY stops before anything is switched. |
| The findings lock on the carry branch, the requirements doc accepted with them. | `g1-lock` HARD STOP, the closing G1, and LOCK, which reads the `carry of` line; the write guard, which admits `status: locked` only on a `design-` branch. |
| The prototype branch never merges and has no G2. | The prototype bullets of `g1-lock`, `g2-accept` and `g2-lite`, which refuse the prototype form; no merge hook stops a hand-typed merge. |
