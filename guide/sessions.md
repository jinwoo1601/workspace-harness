# Sessions

How to keep one session moving from its start to its handoff, and how the next session picks up where it stopped.

You start a session, talk to it in plain words, answer it at its stops, and at some point it hands off to the next. This page follows one session from its first message to its handoff, and shows how the next one picks up where it stopped.

## Starting a session

At a session's start, or when you say "where are we", the `orient` skill reads where things stand: the project's status file, `memory/STATUS.md`, the latest dated session note beside it, and the branch you are on, checked against that branch's line in the status file. It also reports the `doctor` check that ran as the session opened, its failures first.

Then it tells you, in three lines, the branch and its lane, the stage, and the next action, names the skill that fits that action, and stops: you decide. It changes nothing. A branch that does not match its status line is stated, not fixed. A project with no records yet is said to have none, and the `g0-open` skill is proposed.

Where `trees` is on, the status file and the notes are the hub's, whichever tree the session opened in, and the session also states each tree and proposes removing those whose branches have merged: see [Parallel work](parallel-work.md).

## Talking to your session

Ask for what you want in plain words. The words that start each skill are in [Skills](skills.md): say them, or reach the moment a line there names, and your session starts the skill. Between a skill's stops, your session says its next step and takes it, without asking your leave. It stops only where [The model](the-model.md) says, under Display, don't ask.

When it stops for you, it puts the question in a dialog: the issue stated on its own, then each option with what it gives and what it costs, its recommendation first and marked. Pick an option, or type your own answer. At a gate only a clear word counts, as [Gates](gates.md) explains.

## The stop line

When your session stops in the middle of skill work, its message ends on a stop line: `Stop:` and a kind, sometimes followed by a dash and a detail. Six kinds wait on you: `declared`, a stop the running skill declares; `gate`; `irreversible act`; `scope change`; `BLOCKED`; and `fork`. Each of these comes to you as a question in a dialog, and the work waits for your answer. Three kinds do not wait on you: `background agents`, `answering the human` and `handoff`. What to do when a session stops on `BLOCKED` is in [When it stops](when-it-stops.md).

## When a session hands off

A branch session hands off at a phase boundary, or, inside a phase, at the next step boundary once its context passes the bound your bindings set; never below the bound merely because a step ended.

- At a phase boundary: the session that built a phase through the `implement` skill hands off at the start of the next phase's pickup, whatever its context.
- Past the bound: in any skill and any lane, once its context passes the bound, the session finishes the step in hand and hands off, its objective the next step. The boundary it hands off at is its judgment.

It does this itself, without waiting to be asked. You can also ask for one at any time: say "write a handoff".

A hub session never hands off at the bound: past it, it writes down what only its context holds and carries on, and hands off only when you say so.

The bound is the `session-launch` binding's context bound, read with the command by which a session reads its own context. Where either is missing or `none`, handoffs come at phase boundaries only: nothing stops for want of them, and no figure is guessed.

## What a handoff carries

The `handoff` skill writes a brief that a cold session can start from: one task, the minimum state, every path exact. The next session reads the brief, not this conversation. The brief carries:

- the objective: the one task, in a sentence or two;
- the lane, and for light lane work its class;
- the context needed to understand why, and the state that matters: the active branch, the gate or stage, the decisions in play;
- what is done and what is in progress, so nothing is redone;
- the exact paths of the files the task touches;
- the constraints and decisions to respect, and what not to change;
- the next steps, naming the skill to start rather than repeating its steps;
- any open question, so the next session asks you instead of guessing;
- where the next session has a hub session to report to, how to report.

A section with nothing to say is dropped, save the lane, which every brief carries. Beside the brief, the session adds an entry to the day's session note: what it changed, what was ruled and what it left open.

## How the next session starts

Where the `session-launch` binding is on, your session starts the next session itself. Claude Code asks your permission for the launch command first: that prompt is your check, and nothing else is asked before it. Once the new session shows in the list of running sessions, your session tells you in one sentence the objective and the brief, and in one line that the session launched. If you say you will open the next session yourself, nothing is launched.

Otherwise you get one sentence naming the objective and the brief, and one line to paste as the first message of a fresh Claude Code session. Open the session and paste the line as it stands. Where the sentence names another tree, open a plain session in that tree, never one started with `-w`. A launch that fails says so, tells you to check the list of running sessions before you open one there, and gives you the line to paste.

When the next session is launched in the same tree, the old one takes no further step, so two sessions never write in one tree; when you paste the line yourself, give the old session no further work there. It stays open until the hub session stops it, once the new session reports that it started, or until you close it. If your session could not read its own session id, it says so: then no hub session will stop it, and you close it yourself once the next session starts.

This chart draws one session from its start to its handoff.

```text
Flow: a session, from its start to its handoff
a session starts, or you say "where are we"
  v
it reads where things stand; three lines: branch and lane,
stage, next action; then it stops
  v
you ask in plain words; your session starts the skill
  v
between stops it says its next step and takes it;
at a stop, a dialog: pick an option or type your own
  v
a phase boundary, past the bound, or "write a handoff"
  v
it writes a brief a cold session can start from
  |
  +--> session-launch on: after your permission prompt, it
  |    starts the next session itself; the old one, in the
  |    same tree, takes no further step
  +--> otherwise, or you will open it yourself, or the launch
       fails: one line to paste into a fresh session
```

## What needs `session-launch`

Four things on this page need the `session-launch` binding: your session launching the next session; the hub session's name, to which other sessions send their one-line reports; listing and stopping running sessions; and the context bound. Without it, you open each next session yourself from the pasted line and close the old one yourself, no report is sent, and handoffs come at phase boundaries only. [Bindings](bindings.md) says how to fill it.

Next: [Gates](gates.md)

Index: [Guide](README.md)
