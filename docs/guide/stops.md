# When things stop

Kernel rule 9 lists when a session may stop. A build has two more stops: a criterion on the hold-list, and small work that turns out not to be small. A build session that simply ends is not a stop: the tick revives it. The tick revives build sessions only. A design, requirements or explore session that ends waits for you to pick it up. An explore at a dead end sends `BLOCKED` as a build does, and the main session relays it to you the same way. The harness-refactor design's *Continuity* section says how.

## A blocked build

A build that cannot go on writes up why at the path its contract names and sends `BLOCKED` with that path. Step 4 of `/harness:close-tree` says what the main session does with it, and [The main session](main-session.md#a-builds-lines) explains it. The contract's last term says how the build records your ruling before it goes on.

## A dead or stalled session

The tick's `revive` call resumes or replaces a dead build session without you. It never resumes a live one: it tells you once about one idle for 60 minutes with nothing new, unless its trail ends at a `BLOCKED` or at your ruling on one, and about one working for 4 hours with nothing new, and about any work session waiting on a prompt, as [The main session](main-session.md#the-tick) describes. It can resume a build because a build keeps its state on disk, in its commits and its trail.

A resumed session keeps the options it was launched with, so a build session launched without Remote Control (any launched by a harness that did not pass `--remote-control`) stays without it. `revive.py --fresh --name <work>` replaces that build's session with a fresh one, picked up from its contract and trail, that has it.

## A refused landing

The `land` call refuses on, among other things, a red full check, a main branch that moved during the check, a dirty tree, a conflict, a missing grant in the trail, or a held criterion whose last verdict row is missing or records it as failed. Each refusal names its reason. The contract's "The landing" section gives the refusal to the build to fix in its own tree, so it reaches you only if the fix needs your ruling. A tool call refused by permission or policy is a different case: kernel rule 9 says how a session reports it.

## pstack broken

pstack builds code at the version the harness pins, so a new pstack release changes nothing until you move the pin. If the pinned version itself breaks, the design names bare Claude Code as the fallback for code: the contract names the builder by the work's kind, and nothing else in it changes. No call can yet switch a launched build to bare Claude Code. The `launch` call picks the builder from the work's kind.
