# The deliverable path

The constitution's **Paths** paragraph has a path's pack hold its steps. These are the deliverable path's, binding on every piece of work on it, each held by the enforcer `## The enforcers` names.

## The steps

1. Write the requirements doc from this pack's template, where the process-docs binding says: the audience and purpose, the parts and their intent, the acceptance checks the human makes, numbered, the sources, the limits and the open questions.
2. Write the outline: its beats, part by part, settled by the human and the PM, written by `doc-writer` as `outline.md` beside the requirements doc.
3. **G1 — the outline approved as the starting point (human sign-off; hard stop).** The approval is recorded as the outline's first `## Revisions` entry.
4. Build: `code-writer` builds the deliverable from the outline, the outline standing in for the plan. There is no architecture doc and no phase plan, and no intermediate draft is shown to the human.
5. Review: one pass, by one agent, after the first build; its findings are filed in the outline unfixed.
6. Iterate: round 1 shows the human the findings beside the first build; each round is a stop, and each reaction is recorded as a revision and rebuilt. The rounds end on the human's call for G2.
7. **G2 — the deliverable accepted (human sign-off; hard stop).** Item 3 is `SKIPPED BY PATH deliverable`; item 6 runs `budget` without `--feature`, the STATUS budget, the feature's own doc budget skipped by path; item 7 runs; the outline's final `## Revisions` entry names where the deliverable lives; no product docs are written.

The path has no lite form: a deliverable feature's backlog row is marked `**Full.**`.

## The enforcers

| Rule | Enforcer |
|---|---|
| The requirements doc is written first, from this pack's template, where the process-docs binding says. | `g0-open` RECORD opens the requirements doc with its §1 and §2; `deliverable-requirements` SETTLE settles its content with the human before any brief is filed, and FORKS puts each open part, check or limit to the human. |
| The outline's beats are settled by the human and the PM and written by `doc-writer` as `outline.md`. | `deliverable-outline` BEATS, a stop, before its drafting brief is filed. |
| G1 — the outline approved as the starting point (human sign-off; hard stop), recorded as the first `## Revisions` entry. | `deliverable-outline` HARD STOP, the G1 ruling, before its RECORD writes that entry. |
| The build is `code-writer`'s, from the outline; no architecture doc, no phase plan, no intermediate draft shown. | `deliverable-build` requires the G1 entry and briefs `code-writer` on the `none — a path build` route of `.claude/references/core/code-writer-brief.md`. |
| One review pass, one agent, findings filed unfixed. | `deliverable-review` dispatches one `review-angle` and files its findings unverified and unfixed. |
| Each iteration round is a stop; each reaction is a revision, then a rebuild; the rounds end on the human's call for G2. | `deliverable-iterate`'s stop per round. |
| G2 — the deliverable accepted (human sign-off; hard stop); item 3 `SKIPPED BY PATH deliverable`, item 6 running `budget` without `--feature`, the STATUS budget, the feature's own doc budget skipped by path, item 7 running; the outline's final entry names where the deliverable lives; no product docs. | `gate-preflight` item 5's checks `outline-revisions`, `review-filed` and `acceptance-ruled`; `g2-accept` HARD STOP, the G2 ruling, and its RECORD and PRODUCT DOCS clauses keyed on the stages the feature read prints. |
| The path has no lite form. | V30 refuses a `**Lite**` row naming the path. |
