# Parallel work

How to run several branches at once from a hub session without losing track of any: the hub and branch sessions, their trees, the report lines they send, and closing a tree.

With the `trees` binding on, several branches run at once, each in its own working tree, all from one hub session. This page shows who does what, the lines each session sends, and how a finished tree is closed.

## What it needs

Running branches in their own trees needs the `trees` binding. Without it, every branch runs in the one checkout, one active branch at a time, its writers one after another. The `session-launch` binding adds the rest: your session launching each branch's session, the hub session's name that report lines go to, and the list of running sessions that closing a tree reads. Without it, you open each branch's session yourself from the line your session gives you, no report line is sent, and no tree can be closed: closing one needs to see the sessions at it, so the tree is kept, with one line saying why. [Bindings](bindings.md) says how to fill both.

## The hub and the branches

The hub is your project's main checkout. It stays on the main branch and holds the project's records. The hub session is the one you run there: it orders the work with you, cuts each branch and its tree, launches the branch's session, passes on what branch sessions report, and closes trees once their branches merge. Open it under the hub session name your `session-launch` binding gives, by the command the binding names after it, which carries `--autocompact 250k`: branch sessions send their lines to that name, so a hub session opened under another name receives none. It never rules on a branch's work and never resolves a branch's conflicts.

A branch session works one branch in its own tree. It asks you every ruling on its own work, from its G0 scope to its gate, and keeps its own lines in the project's records current. Within one tree, one writing agent works at a time. Merges into the main branch stay one at a time, each made by the branch's session in the hub, under a lock. Before its review, a branch brings the main branch into its own tree. Its session resolves any conflict through its writers and fixes a red check, at most twice, with no stop; it stops for you where the conflict touches a locked doc, a writer cannot settle it, the check is still red after two fixes, an upgrade goes past what it can do unattended, or a read of the main branch fails. The catch-up is shown to you at the branch's gate. After your ruling, if the main branch moved meanwhile, the branch is brought level again before it merges, with no writer resolving anything. Where that merge is clean, or conflicts only in the release files, and the check stays green, your word stands and the change since is shown to you; a conflict outside the release files, or a check that turns red, sends the work back to catch-up and review and voids your ruling, so you are asked again.

This chart draws what the hub session and each branch session do.

```text
Flow: the hub and the branches
hub session, in the main checkout, on the main branch:
  orders the work with you
  cuts each branch and its tree, launches its session
  passes on what branch sessions report
  closes trees once their branches merge
  never rules on a branch's work or resolves its conflicts
     |                         ^
     | cuts, launches          | report lines
     v                         |
each branch session, one branch in its own tree:
  asks you every ruling, from its G0 scope to its gate
  one writing agent at a time
  merges in the hub, one at a time, under a lock
```

## Starting branches side by side

Ask the hub session to start a design topic or open a feature, or name several items at once; it proposes at most three in a set, and you may name more. For each item it states whether it is independent of each active branch: neither depends on the other, and the files they expect to change do not overlap, save the release files your `trees` binding names, which branches change because they ship and which overlap by their own rule. Where every item is independent there is no ruling: running alongside is shown as a default at the item's G0 ([Gates](gates.md)). Where one is not, you rule which run and which wait; a wait makes nothing.

Then, for each item that runs, it cuts the branch and its tree and launches the branch's session there, or gives you the line to start it yourself. Its part in that branch ends there.

The branch's session puts the G0 scope to you. Declined, or told to wait, it writes nothing and reports that it finished. Once the scope is agreed, it checks again whether its changes overlap another active branch's; an overlap its G0 did not show stops it for you, and it reports BLOCKED.

## Report lines

Branch sessions tell the hub session what happens, one plain line each, in the form `<EVENT> - <branch>; lane: <lane>; <detail>`:

- `STARTED`: a session's first act, naming the skill it starts and, where it took over from a session that handed off, that session's id;
- `HANDOFF`: a session about to launch its successor in its own tree;
- `BLOCKED`: a session stopped on something only you or the hub session can clear, such as a refused call, a failed launch or an overlap of changes;
- `FINISHED`: a branch declined or waiting at G0, nothing written, or merged and closed out, naming the merge commit and what the merge frees or leaves owed, where it names any.

The hub session never answers a report line and never gives a branch work. When a `BLOCKED` line arrives, it tells you in one line which session it is, and rules nothing: go to that session, where the stop is waiting. See [When it stops](when-it-stops.md).

## Handing off in parallel

A branch session hands off as any session does ([Sessions](sessions.md)): it writes the handoff, sends `HANDOFF`, and launches its successor in its own tree. When the successor's `STARTED` names it, the hub session stops the old session through the `close-tree` skill, its conversation kept, or, where it cannot stop it safely, tells you so in one line. No session is ever launched into the hub, where it would be a second writer: when the hub session hands off, you open its successor yourself.

## Closing a tree

The `close-tree` skill runs in the hub session when a `FINISHED` line arrives, or on your word for a merged tree. On a `STARTED` line naming the session it took over from, it only stops that session, as above, and removes nothing. It never runs on `HANDOFF` or `BLOCKED`. In the hub, the `orient` skill states each tree and proposes removing those merged and waiting.

It checks, in order: that the branch is merged; that no session is at the tree, stopping any that is, its conversation kept; that nothing else your project uses still holds the tree; and that the tree has no pending change. Then it waits for a stopped session to release the folder, removes the tree and reads back that it is gone. The branch is kept. The removal rides on the gate ruling that let the branch merge, so it asks you nothing.

Every close tells you one line. A removed tree's line says the tree is gone and the branch kept, repeats what the branch's report said, such as its merge commit, what the merge frees and what it leaves owed, and adds anything the hub session holds as waiting on that branch; it asks you nothing. A close that ends short tells you one line naming what held it, and the tree is kept; once you have cleared that, tell the hub session to close the tree again. A refused step stops the close, and is never tried another way.

Next: [When it stops](when-it-stops.md)

Index: [Guide](README.md)
