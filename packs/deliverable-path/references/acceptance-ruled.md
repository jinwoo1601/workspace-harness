# acceptance-ruled — the check's definition

The preflight check this pack declares under `provides.preflight-checks`, run by `gate-preflight` item 5 as one of its items. It asserts that **each acceptance check of the requirements doc is ruled**: on the human's G2 call each check is put to the human, `met` or `not met`, and recorded in the outline, so what the audit can check mechanically is that every numbered check of the requirements doc has one line in the outline's `## Acceptance`, in form. Whether the deliverable meets a check is the human's ruling and is named below as out of scope.

## What it scans

First the brief's `Preflight items:` line, before any directory. With no line reading `Preflight items: <numbers>, picked by path deliverable` — another line, or none — the check does not run: it reports the not-applicable `PASS`, save where the feature's docs directory resolves and holds `outline.md`, where it reports the word-missing `UNVERIFIABLE`. An audit naming no feature, or a feature whose docs directory holds no `outline.md`, carries the not-applicable `PASS`, never `UNVERIFIABLE`.

With that line, the check runs on the feature's docs directory, as the brief gives it by the `process-docs` *Feature docs* slot, at the head under audit: it reads the requirements doc there, its frontmatter and the ids of its `## 5. Acceptance checks` section, its `- **C<n>** — ` lines, and `outline.md` there, its frontmatter and its `## Acceptance` section, and nothing else.

## What counts as a hit

Five structural checks, one row per hit:

- **requirements doc absent** — under the word, the feature's docs directory holds no requirements doc.
- **outline.md absent** — under the word, the feature's docs directory holds no `outline.md`.
- **unruled check** — a `C<n>` of the requirements doc with no line in `## Acceptance`.
- **line out of form** — a line not `- C<n> — <met | not met> — on <whose word>`.
- **unknown or repeated check** — a line naming a `C<n>` the requirements doc does not hold, or one `C<n>` on two lines.

**Not a hit:** a check ruled `not met` — the human's ruling, quoted in the `PASS`.

## What it reports

The gate auditor's three words, so the audit needs no translation. The `Preflight items:` line is read first, before any directory. With no line picked by path `deliverable`, the check reports, verbatim, ``PASS — not applicable: the brief carries no `Preflight items:` line picked by path `deliverable`.`` — save where the feature's docs directory resolves and holds `outline.md`, where it reports, verbatim, ``UNVERIFIABLE — the word missing: the feature's docs directory holds `outline.md`, and the brief carries no `Preflight items:` line picked by path `deliverable`.`` With the line:

- `PASS` — naming the files read, and quoting each line ruled `not met`.
- `FAIL` — one row per hit, `<repo-relative path> — <category>`, with the remediation: the human's ruling at `deliverable-iterate` ACCEPTANCE.
- `UNVERIFIABLE` — the feature's docs directory not resolved, a file it reads whose frontmatter does not parse, or a requirements doc whose `## 5. Acceptance checks` holds no `C<n>`, saying which part is not resolvable. Never silence, and never `PASS` by default.

## What it does not do

It reads no backlog row and no deliverable file: whether the deliverable passes a check is the human's to see at G2. It judges no taste or quality — whether a check was well chosen, or whether a ruling was the right one. It edits nothing: an unruled check is reported, never ruled here. And it does not rule: the check reports, the human rules at G2.

## Status

`gate-preflight` item 5 is the runner. Its audit reads the project's manifest and takes each composed pack's definition files from `.claude/references/<pack>/`, so a project composing this pack reaches this file at `.claude/references/deliverable-path/acceptance-ruled.md`; the audit performs what is written above and reports it in the three words above, beside its own items. Where there is no manifest to read, the audit marks this UNVERIFIABLE and says so rather than passing it.
