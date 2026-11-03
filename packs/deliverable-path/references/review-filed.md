# review-filed — the check's definition

The preflight check this pack declares under `provides.preflight-checks`, run by `gate-preflight` item 5 as one of its items. It asserts that a deliverable feature's **one review pass is filed and ruled**: the review runs once, after the first build, its findings filed in the outline unruled and each ruled `fix` or `leave` by the human at iteration round 1, so what the audit can check mechanically is that the outline's `## Review` holds that one pass, each finding carrying its round 1 ruling. Whether a finding was ruled well is the human's ruling and is named below as out of scope.

## What it scans

First the brief's `Preflight items:` line, before any directory. With no line reading `Preflight items: <numbers>, picked by path deliverable` — another line, or none — the check does not run: it reports the not-applicable `PASS`, save where the feature's docs directory resolves and holds `outline.md`, where it reports the word-missing `UNVERIFIABLE`. An audit naming no feature, or a feature whose docs directory holds no `outline.md`, carries the not-applicable `PASS`, never `UNVERIFIABLE`.

With that line, the check runs on the feature's docs directory, as the brief gives it by the `process-docs` *Feature docs* slot, at the head under audit: it reads `outline.md` there, its frontmatter and its `## Review` section, and nothing else.

## What counts as a hit

Five structural checks, one row per hit:

- **outline.md absent** — under the word, the feature's docs directory holds no `outline.md`.
- **no review** — `## Review` absent, or holding no line but the template's comment.
- **line out of form** — a line neither ``- <id> — `<file:line>` — <severity> — <one sentence> — round 1: <fix | leave> — on <whose word>`` nor `- No findings — one pass, <YYYY-MM-DD>`.
- **unruled** — a finding line reading `round 1: unruled`.
- **more than one pass** — a `No findings` line beside another line, or one `<id>` on two lines.

**Not a hit:** a finding's severity; a `leave`; and whether a finding ruled `fix` was made — that is the human's to see at iteration.

## What it reports

The gate auditor's three words, so the audit needs no translation. The `Preflight items:` line is read first, before any directory. With no line picked by path `deliverable`, the check reports, verbatim, ``PASS — not applicable: the brief carries no `Preflight items:` line picked by path `deliverable`.`` — save where the feature's docs directory resolves and holds `outline.md`, where it reports, verbatim, ``UNVERIFIABLE — the word missing: the feature's docs directory holds `outline.md`, and the brief carries no `Preflight items:` line picked by path `deliverable`.`` With the line:

- `PASS` — naming the files read.
- `FAIL` — one row per hit, `<repo-relative path> — <category>`, with the remediation: run `deliverable-review`; for **unruled**, the human's ruling at `deliverable-iterate` round 1 STOP.
- `UNVERIFIABLE` — the feature's docs directory not resolved, or `outline.md` whose frontmatter does not parse, saying which part is not resolvable. Never silence, and never `PASS` by default.

## What it does not do

It reads no backlog row and no deliverable file, and it does not check a finding against the deliverable: whether a finding is true is the human's to judge at iteration. It judges no taste or quality — whether a finding mattered, or whether a ruling was the right one. It edits nothing: a line out of form is reported, never rewritten. And it does not rule: the check reports, the human rules at G2.

## Status

`gate-preflight` item 5 is the runner. Its audit reads the project's manifest and takes each composed pack's definition files from `.claude/references/<pack>/`, so a project composing this pack reaches this file at `.claude/references/deliverable-path/review-filed.md`; the audit performs what is written above and reports it in the three words above, beside its own items. Where there is no manifest to read, the audit marks this UNVERIFIABLE and says so rather than passing it.
