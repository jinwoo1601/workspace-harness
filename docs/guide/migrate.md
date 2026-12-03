# Move an old project

A project on the 1.x harness holds `.claude/harness.json` and composed files under `.claude/`. `/harness:new-project` moves it to the plugin shape with the `migrate` call. The call has four modes: `plan` shows the move and writes nothing, `tree` cuts the migration tree, `apply` makes the move, and `land` commits it and, under the landing rule `local`, lands it on the main branch.

## Plan first

`migrate.py plan --project <folder>` writes nothing. It shows what the move removes, what it keeps, the value it takes for each slot of the four sections with the place it took that value from, and the slots still to ask. A slot takes its value from an old binding only where the binding maps onto it cleanly. Any other slot is asked, with the old binding's text where one exists.

The skill asks the open slots, then runs the plan again with the answers file. That run shows what the answers add, such as a domain plugin's line fitted around an answer. An answer may name a plugin's file as `<plugin root>/<path>`. On a domain plugin's own line, the plan fills in that plugin's root. On any other line, it fills in the root of the one enabled plugin that holds the path, the harness plugin first where both do. An answer whose `<plugin root>` names no such file is a blocker, since it would reach `CLAUDE.md` as written.

The plan settles three things itself:

- In a git project, Trees is `native`, whatever the old trees binding held, since start and launch make native trees only. An answer that gives a git project any other Trees value is a blocker.
- Design docs and Requirements are each a folder, since a design or a piece of work keeps its trail in its folder. An old value that names a file per topic, the placeholder in the file's own name such as `docs/design/<topic>.md`, becomes that folder, `docs/design/<topic>/`, and the plan's line says so. An old Requirements value `<dir>/<feature>/requirements.md` is taken as its folder, `<dir>/<work>/`. Any other file, such as `docs/DESIGN.md` or `docs/design/<topic>/design.md`, and an old value of `none`, is asked.
- The undo archive's path, which the plan names with `<time>` in place of the time apply writes it.

## What apply changes

`migrate.py apply --project <folder> --answers <file>` runs only when you say so. It first writes the undo archive, then changes the project:

- It removes the composed files whose content still matches what the old harness wrote, the manifest and the old bindings. A file you edited since it was composed stays, and so does anything the old harness did not write or wrote outside `.claude/`.
- In the project's settings it removes the old harness's hooks, the two old inline platform checks, and every permission rule (allow, deny or ask) that names an old script, a file or folder the move removes, or an old path: `.claude/references/`, `core/**`, `packs/**`, `refs/harness/pre-upgrade/`. It also removes each permission rule the harness has retired from its templates. It keeps every other rule and adds the plugins' settings. Each removal is a line of the plan. It never touches the project's local settings file.
- It replaces the old managed block in `CLAUDE.md` with the four sections, and writes the kernel copy. In a git project it adds the line `.claude/rules/CONSTITUTION.md -text` to `.gitattributes`, so that git's line-ending conversion never rewrites the kernel copy on a checkout.
- It moves the old `memory/STATUS.md` to today's form, through the write call. A `## Current` line that already reads as a 2.0 line stays. A line in bold that starts with a key, such as ``- **`release` held** by the human``, becomes ``- **`release`**: held by the human``. A plain bullet straight under any entry line, or under that entry's continuation, becomes the entry's indented continuation. Each row of the old `## Deferred` section becomes an open item in `memory/items/`, named after the row's ID, with the row's text and its indented continuation lines kept in the item, and the section leaves STATUS. The plan names what each line and row becomes. A STATUS that is missing is created empty.

Apply makes no commit. It refuses, with nothing changed, when:

- a git project is on its main branch or has uncommitted changes;
- a Plastic project's workspace is on its main branch or has pending changes. The plan reads the workspace through harness-plastic's side of the version-control seam, so harness-plastic must be beside the harness plugin or in the plugin cache, and `cm` on the PATH;
- its `CLAUDE.md` does not hold exactly one managed block of the old harness;
- a `## Current` line of the old STATUS maps to no line of today's form, such as a plain bullet with no line above it to continue;
- a slot is still unanswered.

This list is not complete, and `migrate.py plan` names every blocker it finds. If the step stops part way, its line names the archive to unpack.

## Undo

The archive is a zip written beside the project folder, outside it, named `<folder>.harness-pre-migrate-<time>.zip`. In a git project the folder is the main checkout, even when apply runs in the migration tree. In a Plastic project it is the main checkout's workspace root, so the archive stays outside the workspace even where the project folder sits below that root. No version control sees the archive, so it never makes the tree unclean. It holds every file the step removed or edited, the old STATUS among them when the step converted it. The step's last line says how to undo the move: unpack the archive over the folder apply ran in, then delete the files the step created, which the line names.

## The route

A git or Plastic project migrates in its own tree. Under the landing rule `local` it lands by the migrate call, with no hand merge and no hand edit of memory. Under `forge` the route ends at a pushed branch and an open pull request for the human to merge. From the main checkout, on its main branch and clean, run each step on your word. Under `forge`, before `tree`, bring the local main branch level with the forge's, so that the tree the check proves is the one the pull request starts from.

```sh
py "<plugin root>/scripts/migrate.py" plan --project "<main checkout>" --answers <file>
py "<plugin root>/scripts/migrate.py" tree --project "<main checkout>" --answers <file>
py "<plugin root>/scripts/migrate.py" plan --project "<main checkout>/.claude/worktrees/harness-migration" --answers <file>
py "<plugin root>/scripts/migrate.py" apply --project "<main checkout>/.claude/worktrees/harness-migration" --answers <file>
py "<plugin root>/scripts/migrate.py" land --project "<main checkout>/.claude/worktrees/harness-migration"
```

The first plan, on the main checkout, shows the main branch as a blocker: the move is applied in the tree instead. A Plastic project runs the same steps, with the tree at `<Trees>/harness-migration` in place of `.claude/worktrees/harness-migration`.

`tree` cuts the tree the way `start` cuts a work's tree, through the version-control seam. In a git project that is `.claude/worktrees/harness-migration` on the branch `worktree-harness-migration`, with `.claude/worktrees/` kept out of git's view. In a Plastic project it is a workspace at `<Trees>/harness-migration` on the branch `<main>/harness-migration`, the folder the Trees answer names. `land` commits the migration in the tree, then follows the project's Landing rule. It commits only what apply changes: `.claude/`, `CLAUDE.md`, `.gitattributes` and the memory folder. Any other change in the tree refuses the landing, named, with nothing committed. It also refuses a tree whose kernel copy apply did not write. The landing rules are:

- **local**: it lands the tree the way the landing call lands any work. On Plastic the tree must already hold the main branch's head, so a main branch moved since `tree` refuses the landing; take it into the tree and run `land` again. It takes the main branch in, runs the Full check on the tree, and moves the main branch to it, so the full check runs on the tree that lands. Then it writes the landing's dated note by the write call. A red check, or a main branch moved during the check by any commit outside memory, refuses the landing and leaves the main branch as it was. Fix the cause and run `land` again.
- **forge**: it runs the Full check on the tree, and a red check refuses. Then it names the two commands that end the route: `git -C "<tree>" push -u origin worktree-harness-migration`, then, run in the tree, `gh pr create --base <main branch> --head worktree-harness-migration --fill`. Run them on your word. The person the Who merges line names merges the pull request on the forge, or the human where that line names the landing call, since no call merges a migration's pull request. If the forge's main branch moves before the merge, the merged tree is no longer the one the check proved: take the forge's main branch into the tree, run `land` again to re-run the check, then push the branch again; the open pull request takes the new head. The route ends there: no call yet brings the merged main branch back into the main checkout or writes the landing's dated note.
- **none**: the migration stays committed on its branch.

In a git project, then install the pre-commit check from the main checkout with `py "<plugin root>/scripts/precommit.py" --install`; the doctor reports it until then. The migrate call never touches `.git/hooks/`. If the 1.x harness installed its own pre-commit shim there (its second line names `.claude/references/vc-git/pre-commit-check.py`), the install replaces it as it replaces any older shim. The old shim checks nothing once the move removes its script. Under `local`, `sweep.py` removes the landed tree like any other.

## Plastic and System none

A Plastic project lands under the landing rule `local` or stays on its branch under `none`; harness-plastic has no forge route, so `land` refuses `forge`. The plan does not block it, so answer `local` or `none` before `tree`.

A project with System none has no version control: apply runs in its folder, and there is nothing to land.

## Install the plugins for the project

Apply ends by naming any install step the merged settings do not cover, each with its case, such as an old declaration of the `harness-base` marketplace with another source. Normally there is none, and it says `install: none`: the settings declare the marketplaces and enable the plugins, which load when a session opens in the project's folder. Claude Code may first ask you to trust the folder. Run a step apply names from the project's folder.

If a session in the project's folder does not load the plugins, run these lines from that folder, adding one `install` line for each domain plugin the project uses:

```sh
claude plugin marketplace add "<path to your clone>" --scope project
claude plugin install harness@harness-base --scope project
```

For a project that builds code, add pstack's two lines from the README with `--scope project`.
