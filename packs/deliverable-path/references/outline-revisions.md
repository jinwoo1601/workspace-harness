# outline-revisions — the check's definition

The preflight check this pack declares under `provides.preflight-checks`, run by `gate-preflight` item 5 as one of its items. It asserts that a deliverable feature's outline **records its revisions in form**: after G1 the outline lives, each revision a dated entry saying what changed and on whose word, so what the audit can check mechanically is that `## Revisions` opens with the G1 entry, closes with the `Final` entry naming where the deliverable lives, and holds every entry in the one form. Whether a revision was the right one is the human's ruling and is named below as out of scope.

## What it scans

First the brief's `Preflight items:` line, before any directory. With no line reading `Preflight items: <numbers>, picked by path deliverable` — another line, or none — the check does not run: it reports the not-applicable `PASS`, save where the feature's docs directory resolves and holds `outline.md`, where it reports the word-missing `UNVERIFIABLE`. An audit naming no feature, or a feature whose docs directory holds no `outline.md`, carries the not-applicable `PASS`, never `UNVERIFIABLE`.

With that line, the check runs on the feature's docs directory, as the brief gives it by the `process-docs` *Feature docs* slot, at the head under audit: it reads `outline.md` there, its frontmatter and its `## Revisions` section, and nothing else.

## What counts as a hit

Five structural checks, one row per hit:

- **outline.md absent** — under the word, the feature's docs directory holds no `outline.md`.
- **no revisions** — `## Revisions` absent, or holding no entry.
- **entry out of form** — an entry not `- <YYYY-MM-DD> — <what changed> — on <whose word>`.
- **no G1 entry first** — the first entry's text, between its date and its closing `— on <whose word>`, not `G1: the outline approved as the starting point`.
- **no Final entry last** — the last entry's text not opening `Final — the deliverable lives at ` with a location after it.

**Not a hit:** the count of entries; what each entry changed; a location the `Final` entry names outside the docs tree or outside version control; and an earlier `Final` entry that a later entry follows — a G2 declined, its reason recorded after it.

## What it reports

The gate auditor's three words, so the audit needs no translation. The `Preflight items:` line is read first, before any directory. With no line picked by path `deliverable`, the check reports, verbatim, ``PASS — not applicable: the brief carries no `Preflight items:` line picked by path `deliverable`.`` — save where the feature's docs directory resolves and holds `outline.md`, where it reports, verbatim, ``UNVERIFIABLE — the word missing: the feature's docs directory holds `outline.md`, and the brief carries no `Preflight items:` line picked by path `deliverable`.`` With the line:

- `PASS` — naming the files read.
- `FAIL` — one row per hit, `<repo-relative path> — <category>`, with the remediation: `doc-writer` writes the entry from a decision brief quoting the recorded ruling; with no ruling recorded, the G1 entry waits on `deliverable-outline` HARD STOP and the `Final` entry on `deliverable-iterate` FINAL — never an invented ruling.
- `UNVERIFIABLE` — the feature's docs directory not resolved, or `outline.md` whose frontmatter does not parse, saying which part is not resolvable. Never silence, and never `PASS` by default.

## What it does not do

It reads no backlog row and no deliverable file: whether the location the `Final` entry names holds the deliverable is the human's to see at G2. It judges no taste or quality — whether a revision made the deliverable better, or whether the outline's beats are any good. It edits nothing: an entry out of form is reported, never rewritten. And it does not rule: the check reports, the human rules at G2.

## Status

`gate-preflight` item 5 is the runner. Its audit reads the project's manifest and takes each composed pack's definition files from `.claude/references/<pack>/`, so a project composing this pack reaches this file at `.claude/references/deliverable-path/outline-revisions.md`; the audit performs what is written above and reports it in the three words above, beside its own items. Where there is no manifest to read, the audit marks this UNVERIFIABLE and says so rather than passing it.
