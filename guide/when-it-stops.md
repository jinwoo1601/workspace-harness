# When it stops

How to clear a stop or a refusal, or to tell that it is yours to clear: BLOCKED reports, refused calls and auto mode, the ! commands, doctor's warnings and budgets, and reviving a session.

Most stops are a question your session puts to you; some are a report that something could not be done. This page helps you tell which stops are yours to clear, and how to clear them.

## Is it yours?

A stop that waits on you comes as a question in a dialog, and its message ends on a stop line of a kind that waits: `declared`, `gate`, `irreversible act`, `scope change`, `BLOCKED` or `fork` ([Sessions](sessions.md)). A session ending on `handoff`, `background agents` or `answering the human` is not waiting on you.

Where `trees` and `session-launch` are on, the hub session passes on each `BLOCKED` line from a branch as one line pointing at that branch's session ([Parallel work](parallel-work.md)). The stop itself waits in the branch: answer it there. The hub session never rules it and never answers the branch.

This chart draws each kind of stop line to what you do.

```text
Flow: each kind of stop line to what you do
a message ends on a stop line: Stop: and a kind
  |
  +-- declared, gate, irreversible act, scope change,
  |   BLOCKED or fork
  |     v
  |   waits on you: a question in a dialog; answer it
  |
  +-- handoff, background agents or answering the human
  |     v
  |   not waiting on you
  |
  +-- BLOCKED from a branch, with trees and session-launch on
        v
      the hub session passes on one line pointing at the
      branch's session; answer the stop there
```

## BLOCKED and the other report words

Every agent your session sends reports back opening with one word: `DONE`, the work produced, even where its verdict is negative; `PARTIAL`, the gap named; `BLOCKED`, the reason named; or `NO-BINDING`, a binding it must read is absent. There is no word for failed. Your session reads these words, not you, and does not build on unfinished work: while it works an issue, for example, a `PARTIAL` or `BLOCKED` report stops the run and comes to you with the report.

`NO-BINDING`, or a skill that stops naming a binding it lacks, means a key in your bindings is unanswered: skills and agents stop rather than guess. Answer the key, as [Bindings](bindings.md) shows, and the step can run.

Where `trees` is on, a branch session whose write to the project's records in the hub fails reports `BLOCKED`, with the reason and the line that runs it again, and stops. A lock the failed write left held stays until you clear it, by the line the report gives.

## Refused calls

A call your session or one of its agents makes can be refused: by auto mode's classifier, by one of the harness's guards, or by you at a permission prompt. A refused call is reported, never retried in another form.

Where `trees` is on, the refused branch session puts its own stop to you, and, with `session-launch` on, reports `BLOCKED` to the hub session. The stop names the act, its target and the refusal's words, and gives a one-line command for you to run, or says the act has none: a call that is neither a shell command nor a file write, for example, has no faithful one. Its options:

- `Ran it in the hub`, where it gave a command, or `Done another way`, where it gave none: you did the act yourself. Your session then looks for the effect, in the file or the tree. Where it shows, the work goes on; where not, it says so and puts the same stop again.
- `Hold`: the act stays refused and the turn ends on `Stop: BLOCKED`. A typed answer does the same: it never clears the act for a retry.

A guard whose refusal names the route to take instead is followed, with no stop. For an agent's refused call, your session puts the stop and does not send the agent again for it. The hub session logs each refusal reported to it as `BLOCKED`. Where `trees` is off, a refused call is still reported and never retried another way, but there is no hub to run a command in: these options are the `trees` route.

## The ! commands

The command a refused act gives is one line for you to type after `!` in the hub session, run from the hub's folder: Claude Code runs a line typed after `!` as your own command, not the session's. It holds one command, nothing chained, its paths absolute, so it works alike in Git Bash and PowerShell. A refused file write comes as a copy: your session has already put the file as the write would have left it, and the command copies it into place. Run the line as given, then pick `Ran it in the hub`.

## Auto mode

In auto mode, Claude Code's classifier decides calls that would otherwise prompt you, and may refuse one. After 3 refusals in a row, or 20 in all, auto mode prompts you instead, and a prompt you deny is handled as any refusal.

Until your auto mode settings hold the entries the harness adds for your project, `doctor` warns `AUTOMODE`. Follow the [root README](../README.md), under Getting a release, and again whenever the warning returns, as after an upgrade.

## doctor's warnings

`doctor` checks your project. It runs as each session starts, resumes or clears, and the `orient` skill reports what it found, failures first. A failure is a line naming the problem, and the check ends on `doctor: FAIL`: fix it. A warning is a line beginning `warn`, then a label and a path; it never fails anything. The labels you will meet most:

- `AUTOMODE`: your auto mode settings lack the harness's entries; see above.
- `BEHIND`: your project records an older version of a part it is composed from than your clone holds; upgrade it ([Upgrading](upgrading.md)).
- `DRIFT`: a file the harness composed into your project has been edited or deleted.
- `LOCAL`: a skill or agent file in your project that the harness did not compose.
- `SHADOW`: a skill or agent at your user level has the same name as one of your project's, and can shadow it.
- `UNFILLED`: a binding answers some of its slots and leaves others unfilled.
- `BUDGET`: a file is over its budget; see below.
- `STATUS` and `CHANGELOG`: lines in the status file or the CHANGELOG longer than their cap.
- `DEFERRED`: closed deferrals still in the status file.
- `SCRATCH`: the project's scratch folder is not ignored by git, or an old scratch folder is still there.
- `HUB`: two or more running sessions under the hub session's name, or no hub session name while the command that lists sessions is bound.

## Budgets

Files your sessions and agents read again and again carry a size budget in your bindings: the status file, a feature's architecture doc, a phase plan, a brief. Over its budget, a file draws a `BUDGET` warning, which stops nothing. At G1, at G2 and when light lane work closes, the preflight checks the budgets again, and a status file or architecture doc over its budget is put to you before the gate as its own question: waive it, and the gate goes on with your words noted, or trim it first. A phase plan over its budget is your session's call when it plans the phase: it trims the plan or goes on, and nothing is filed.

## Reviving a session

A session can go dormant, get stuck, or linger as a ghost. Where `trees` and `session-launch` are on, tell the hub session: on your word it revives the session by resuming it, by its full id, from that session's own tree, with no other flag, since any other flag would start a copy instead. On your word it also stops a running session that no handoff has replaced. Without them there is no hub session to do this: resume or close the session yourself.

Next: [Bindings](bindings.md)

Index: [Guide](README.md)
