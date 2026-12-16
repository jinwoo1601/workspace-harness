# When things stop

Kernel rule 9 lists when a session may stop. A build has two more stops: a criterion on the hold-list, and small work that turns out not to be small. A build session that simply ends is not a stop: the tick revives it. The tick revives build sessions only. A design, requirements or explore session that ends waits for you to pick it up. An explore at a dead end sends `BLOCKED` as a build does, and the main session relays it to you the same way. The harness-refactor design's *Continuity* section says how.

## A blocked build

A build that cannot go on writes up why at the path its contract names and sends `BLOCKED` with that path. Step 4 of `/harness:close-tree` says what the main session does with it, and [The main session](main-session.md#a-builds-lines) explains it. The contract's last term says how the build records your ruling before it goes on.

## A dead or stalled session

The tick's `revive` call resumes or replaces a dead build session without you. It never resumes a live one: it tells you once about one idle for 60 minutes with nothing new, unless its trail ends at a `BLOCKED` or at your ruling on one, and about one working for 4 hours with nothing new, and about any work session waiting on a prompt, as [The main session](main-session.md#the-tick) describes. It can resume a build because a build keeps its state on disk, in its commits and its trail.

A resumed session keeps the options it was launched with, so a build session launched without Remote Control (any launched by a harness that did not pass `--remote-control`) stays without it. `revive.py --fresh --name <work>` replaces that build's session with a fresh one, picked up from its contract and trail, that has it.

## Restart, stop or drop a work

On your word, the main session restarts, stops or drops a work's session, at any stage, with one `revive` call and `--name <work>`. Each works on git and on Plastic SCM alike, and each writes its row in the work's trail and commits it on the work's branch.

- `--fresh` restarts the session. A build's session is stopped and replaced by a fresh one, picked up from its contract and trail, with Remote Control. Any other work's session, an explore's, a design's or a requirements', is stopped if it runs, then resumed under its own id, so STATUS keeps naming it. Its prompt is `Restarted at the human's request: wait for their next instruction.`, never the builder's pickup. Where that resume fails, a fresh session starts in the work's tree. Its prompt names the work, its entry and its trail, and tells it to read the trail and wait for you. An explore's prompt also says again how an explore ends. A work that has landed or reported keeps its session; for a build, an unruled `BLOCKED` counts as reported.
- `--stop` stops the session and writes a `stop` row in the trail. The work keeps its STATUS line and its tree. The tick does not resume a stopped build, and a stopped build does not keep the watch, until a later row of its trail lifts the stop: `--fresh`'s, a ruling, or the build's own. A build stopped at a `BLOCKED` you have not ruled on is refused by `--fresh`, as a reported build is; rule on it in its own session first.
- `--drop --said "<your words>"` drops a work that has not landed, whatever its entry, a blocked build included. It stops the session and writes `dropped.md` beside the trail, quoting your words. It appends the report row `FINISHED - <work>; dropped; note <folder>/dropped.md` and commits both on the work's branch. Then it closes the work as the `report` call closes a dropped line (see [The main session](main-session.md#a-builds-lines)). The STATUS line goes, the items the work took open again, and its tree is removed. Its branch stays, with the trail and the note. A work that has landed or reported `FINISHED` is refused. The exception is a forge work whose pull request the forge CLI shows as closed unmerged: it is dropped. One whose pull request is open or merged is refused.

## A refused landing

The `land` call refuses on, among other things, a red full check, a main branch that moved during the check, a dirty tree, a conflict, a missing grant in the trail, or a held criterion whose last verdict row is missing or records it as failed. Each refusal names its reason. The contract's "The landing" section gives the refusal to the build to fix in its own tree, so it reaches you only if the fix needs your ruling. A tool call refused by permission or policy is a different case: kernel rule 9 says how a session reports it.

## pstack broken

pstack builds code at the version the harness pins, so a new pstack release changes nothing until you move the pin. If the pinned version itself breaks, the design names bare Claude Code as the fallback for code: the contract names the builder by the work's kind, and nothing else in it changes. No call can yet switch a launched build to bare Claude Code. The `launch` call picks the builder from the work's kind.
