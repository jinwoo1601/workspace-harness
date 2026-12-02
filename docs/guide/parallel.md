# Parallel work

Several pieces of work can run at once, each with its own branch, tree and background session, and they still land one at a time. Kernel rule 7 holds the rules for working side by side, and kernel rule 5 the rule for landing.

## Trees

A tree is a separate checkout of the project for one piece of work. On git, the `start` call makes it as a git worktree where Claude Code keeps its own, and hands that tree to the session. It makes the tree under `.claude/worktrees/<name>` with the branch `worktree-<name>`, and starts the work's session there, so your main checkout never changes branch.

After each landing, the `report` call, or the tick's `revive` where it handles the landing first, sweeps as the `sweep` call does, naming only a landed tree it could not remove; `sweep.py` runs the same sweep by hand and names every tree. It removes trees that have landed and hold nothing uncommitted. It first stops every such tree's sessions, and on Windows ends the processes each session left running, such as its Bash tool's commands, since those hold the folder. Then it waits once, up to 30 s (`HARNESS_RELEASE_WAIT`), for all the folders to be let go, and keeps any still held with the reason. On git it deletes a removed tree's branch, `worktree-<name>`, once that branch is merged into the main branch, so a later work can reuse the name; a branch the main branch lacks is kept. On git it also clears a folder under `.claude/worktrees/` that git no longer lists, such as one a failed remove left behind, once that folder's `worktree-<name>` branch has landed. A folder that still holds a `.git` file is kept, since `git worktree repair` may restore it. It also clears a subagent's tree whose lock names a process that has ended, once every file its branch changed has the same content in the main branch, even though the branch never merged. A subagent's tree that holds anything the main branch lacks is kept, and so is one whose lock names a process that still runs, even when the tree has no commits of its own. A tree it cannot read is kept, with the reason, and the rest are still swept.

On git, the `start` and `launch` calls make native trees only, so they need the `Trees` line to say `native`. On Plastic SCM they make the tree through harness-plastic: a full workspace at `<Trees>/<name>` on the branch `<main>/<name>`. There the `Trees` line names a folder outside the main checkout, and `native` is refused. The session starts in the tree by the worktree flag, so Claude Code's background isolation stays on (see [The domain plugins](domain-plugins.md)). A project with no version control runs its work in place, with no tree.

## One writer per tree

Inside a build, the builder decides how to split the work, and each of its parallel writers gets a worktree of its own. Kernel rule 7 also limits what a subagent may do with version control. The `harness` plugin's git guard enforces that on git, and harness-plastic's guard on Plastic SCM (see [Hooks and the doctor](hooks.md)).

## The landing locks

Each project has two locks for landing. The `land` call holds the lander lock for the whole landing, its full check included, so landings reach the main branch one at a time. `migrate.py land` and harness-plastic's `land` call hold it too. Landings waiting for it take it in the order they asked: each waiter holds a place in a line, and a waiter whose process has died gives up its place.

The landing lock guards the main checkout's writes, and each call holds it for seconds, or on a forge project for as long as a fetch of the forge's main branch. Every memory write takes it. The `start` and `launch` calls take it to read STATUS, to write the work's line and to clear the trail's copy from the main checkout, and on a forge project to take the forge's main branch in. They never hold it while git makes the tree or the session launches. The `report` call takes it to file follow-ups, and `revive` to write a fresh session's line. The `land` call takes it only to read STATUS before its check, and to move the main branch and write its record after. So a memory write made during a check lands at once, and the landing takes it in with no new check (kernel rule 5's dated note of 2026-11-29). Harness-plastic's `land` call does the same: it takes the landing lock before its check, and to merge, check the merge in and write its record after. `migrate.py land` still holds the landing lock for its whole landing.

A `start` or `launch` call also holds a lock on its work's name for its whole run, so a second call for the same name waits and is then refused, and never removes the first call's tree. That lock never makes calls for different names wait on each other.

The list of lines the `report` call has handled has a lock of its own, so a `BLOCKED` line is relayed without waiting for a landing. A call that finds a lock taken waits and prints who holds it.

## The heavy-run cap

A machine runs at most two heavy commands at once, across all its projects. A heavy command is anything run through the `run` call, and each landing's full check counts as one. A third waits for a free slot and prints who holds the two.
