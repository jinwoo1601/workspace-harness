# Reach a work's session

Most work runs in a session of its own, in the background, in the work's own tree: a design or requirements session that the `start` call opened, or a build session that `launch` or `revive` started. You go to that session, not the main session, for three things:

- **A lock word.** A design or requirements doc that has its own session locks there, by `/harness:g1-lock`. The main session tells you to type the word there and never relays it (see [The main session](main-session.md#begin-with-harnessmain)).
- **A prompt it waits on.** A background session's permission prompt reaches no one until you open it. While the tick runs, it tells you once, as `<work> waits on a prompt in session <id>`; with no build to watch there is no tick, and a design or requirements session's prompt goes unnamed (see [The main session](main-session.md#the-tick)).
- **Your ruling on a `BLOCKED` build.** The main session relays the line and leaves the ruling to you, in the build's own session. The build records your words in its trail and goes on (see [When things stop](stops.md#a-blocked-build)).

## Its name

`start` and `launch` start each session as `claude --bg ... --remote-control <work> -n <work>`, so the session's name is the work's name, and Remote Control is on under that name. A fresh session from `revive` is started the same way, and a resumed one keeps its name. The work's line in STATUS names its session's id, and the `state` call prints that session's state.

## Open it

These are Claude Code's own commands, run from any terminal:

- `claude agents` opens the agent view, which lists the background sessions. `claude agents --json` prints the active sessions, interactive and background, as a list instead, each with its id, name and state.
- `claude attach <work>` opens the session in this terminal. Part of the name works in place of the id; put a name with spaces in quotes. The left arrow returns to the agent view and Ctrl+Z drops back to your shell, and the session keeps running either way.
- `claude logs <work>` prints the session's recent output without opening it.

Where a name matches more than one session, such as a requirements session and the build that took over from it, use the short id that `claude agents` lists. The work's record and the tick's lines give the session's full id; its first 8 characters are the short id these commands take. A session started with Remote Control can also be reached from wherever you use Remote Control, under the work's name.

## A session that has stopped

`claude stop <id>` stops a background session and keeps its conversation, and `claude attach <id>` opens it again. A build session that ends without a report is the tick's to restart. On your word, `revive.py --resume --name <work>` acts by the session's condition: a working one is left alone, an idle one gets the main session's message, one waiting on a permission prompt is yours to answer, and a gone or stopped one is woken under its id. `--fresh` and `--clean` start a new conversation on a stopped session, `--chrome on|off` sets Claude in Chrome for the work's next new session, `--adopt <id>` puts back one a restart replaced, `--stop` stops it and `--drop` drops the work (see [When things stop](stops.md#restart-stop-or-drop-a-work)). Start, restart or stop no work session by hand, so that its record keeps naming the live session and its trail records a stop as yours. A design, requirements or explore session that ends waits for you to open it again, or to wake it by `--resume`.
