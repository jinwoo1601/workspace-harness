# cross-project-rounds — the workspace hub session's role

Who holds the role, how a session finds it, the round it runs, the base's hub's part, and where each project's own part lives.

## The role

The workspace hub session is the hub session of the workspace project, the project whose manifest records the `workspace` preset; the base's manifest records none, so the base is never the workspace project. A role, never a session name: that name is a fact of one setup, read from a binding.

Its duties: it finds which projects are behind by reading every project's manifest against the base's pack versions, never a list handed to it; it sends each behind project's hub session one round request carrying the release facts; and it gathers the lines back into one round report to the human. It never runs or rules another project's upgrade, that project's hub session's behind its own DRY RUN and HARD STOP; its own project it upgrades as its hub.

## Finding the workspace hub session

The workspace project is the one whose `.claude/harness.json` records `"preset": "workspace"`: from a project, that project where its own manifest records it, else its root's parent directory where that parent's does — `upgrade --all`'s scope read the other way — never further up; neither → no workspace project, and no round.

Its hub session's name is the workspace project's own `session-launch` Hub session name; it runs when `upgrade` `## A cross-project round`'s hub check, run for the workspace project, finds it, else nothing is sent to it. A project hub session never searches for it: a `ROUND` names its sender in `reply:`.

## The round

A round is due on a `RELEASE` line or the human's word. The workspace hub session runs core's `upgrade` on its own project's root with `--all`: the DRY RUN is the survey, every report shown whole, with the hub check per project. At HARD STOP each project is put with its route: a behind one whose hub session runs, offered for a round request; the workspace project, applied here if behind and picked, this session being its hub; a behind project with no hub session running, or "hub not checked" (the slot named), not reached — the human opens that hub.

Requests go only to projects picked at HARD STOP, after the word: one `ROUND` each by SendMessage to that project's Hub session name, in `upgrade` `## A cross-project round`'s form, `<entries>` by `## The base's hub's part`'s entries rule over that project's `<moves>`, `reply` this session's own Hub session name; a `RELEASE` line's `<entries>` is never copied into a `ROUND`. The turn then ends while lines are out.

A `BLOCKED` is relayed as the act 4 duty reads (`.claude/references/core/trees-contract.md` `## Who does what`): one line to the human pointing at that project's hub session, never ruled or answered, no push. No outcome line is answered.

The round report has one row per project the survey printed, keyed by its `project:` line: upgraded, declined, BLOCKED, not reached, refused (an `upgrade: refused` line), up to date (no ` -> ` in its `packs:` line), or no line yet. It is given when every line is in, or on the human's ask; never one per line.

## The base's hub's part

On the human's word that a release is out or a round due, the base's hub session finds the workspace hub session by `## Finding the workspace hub session` and sends it one `RELEASE` line in `upgrade` `## A cross-project round`'s form: `<base>` the base's directory name, as the workspace project's survey prints it on the base's `project:` line; `<versions>` each pack the base ships as `<pack> <version>`, joined by `, `, as a `packs:` field prints an unmoved pack; `<entries>` by the entries rule below, over each pack the workspace project's `.claude/harness.json` records, moved from the version it records to the base's.

The entries rule, over a set of moves: an entry of the base's `CHANGELOG.md`, under any heading, is named where its line names a `<pack> <version>` with that pack moved, the version above the move's old one and at or below its new one; each by the backticked slug opening its bold lead, in the file's order, joined by `, `, or `none` where no entry is named.

The base's hub session, finding no workspace hub session running, sends nothing; a round with no `RELEASE` line reads the installed base, the workspace project's `base`: moves from the survey's `packs:` lines, entries from its `CHANGELOG.md` by the same rule.

## Where a project reaches it

A project hub session's part — a `ROUND` run through its own DRY RUN and HARD STOP on its own root, one outcome line to `reply` — is core's `upgrade` skill's, `.claude/skills/upgrade/SKILL.md` `## A cross-project round`, so it reaches every project: a project need not compose this pack.
