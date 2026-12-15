# cm without a GUI

Plastic's `cm` opens a GUI tool on a few commands, and an unattended session then waits on a window no one sees. These rules keep a build or a landing headless. They were first recorded in a Plastic project's own reference page before the harness's 2.0 migration removed it, and came back here after a build sat on the Mergetool on 2026-12-03.

## Rules

- Never run `cm diff` on file content: it opens the GUI difftool and hangs. To compare a file's content, write each side with `cm cat "<path>#cs:N" --file=<temp file>` and run `diff` on the temp files. For the list of changed files, use `cm status` or `cm diff cs:A cs:B --format="{status} {path}{newline}"`.
- `cm merge <source> --merge` on a content conflict opens the GUI merge tool and hangs, with or without `--nointeractiveresolution`. Preview every merge first with `cm merge <source> --machinereadable`; a line starting `FILE_CONFLICT` is a content conflict. Conflicts whose hunks do not overlap merge on their own with no GUI; only overlapping hunks reach it.
- `cm undo -r .` undoes the pending merge a hung or failed `cm merge --merge` leaves.
- `cm merge <source> --merge --keepdestination` resolves a content conflict headlessly: it keeps the destination's side of each conflicted file and drops the source's.

## Taking the main branch into a work's tree

A build takes the main branch in by a merge in its own workspace, before the landing call:

1. Preview: `cm merge br:/main --machinereadable` in the tree.
2. With no `FILE_CONFLICT` line, merge: `cm merge br:/main --merge`, then check in.
3. On any `FILE_CONFLICT` line, merge with `cm merge br:/main --merge --keepdestination`. Then, for each conflicted file, write the three-way result by hand: the tree's side plus the main branch's hunks, read with `cm cat`.
4. Verify each conflicted file by two diffs of temp files: the merged file against the main branch's side shows only the tree's hunks, and the merged file against the tree's side shows only the main branch's hunks.
5. Check in, then run the fast check or tests aimed at the change.

The landing call holds to the same rule in the main checkout: it previews the merge there and, on any `FILE_CONFLICT`, refuses the landing naming the conflicted paths before any `cm merge --merge` runs. That conflict is the later lander's, resolved in its own tree as above. A `DIS_OP_WARN` line is no conflict: Plastic warns that it discards an operation whose result the destination already holds, such as a file both sides end byte-identical, and the landing call names the line and lands.
