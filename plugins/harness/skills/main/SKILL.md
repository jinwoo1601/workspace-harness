---
name: main
description: "Take up a project's main session: check this is the main checkout, say where things stand, keep the builds watched, and route the human's words and the builds' lines to the skills that handle them. The human types /harness:main at the start of each main session."
disable-model-invocation: true
allowed-tools: Read(${CLAUDE_PLUGIN_ROOT}/**), Bash(py "${CLAUDE_PLUGIN_ROOT}/scripts/state.py":*), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/state.py":*), Bash(py "${CLAUDE_PLUGIN_ROOT}/scripts/revive.py":*), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/revive.py":*), Bash(py "${CLAUDE_PLUGIN_ROOT}/scripts/write.py":*), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/write.py":*)
---

# main

This session becomes the project's main session (kernel rule 8). There is one per project, at its main checkout, and only the human's invocation starts it. It takes the human's word, starts and watches the work, and tells the human what landed and what is stuck. The steps belong to four skills, named here and never restated: `/harness:orient`, `/harness:close-tree`, `/harness:g0-open` and `/harness:g1-lock`. Facts come from CLAUDE.md. A missing slot is asked for (kernel rule 9).

The calls are the scripts in `${CLAUDE_PLUGIN_ROOT}/scripts/`, named by role. Look for them with Glob, never a shell listing. Run each as `py "${CLAUDE_PLUGIN_ROOT}/scripts/<role>.py" <arguments>` on Windows, or with `python3` in place of `py` elsewhere, in exactly that form, and read its last line when it ends. Run `write` in the foreground: the landing lock it waits on is held for seconds at a time. Run `state` in the foreground where System is `git`, and as a background command elsewhere: on Plastic SCM a capped start holds the build lock that `state` waits on while it makes a workspace. Run every other call as a background command. Where a call is not there, stop and name it with its role, such as `missing call: state, the state call`. Never do its step by hand.

## Taking it up

1. Run `state` as `--where`. Unless its last line starts `state: at the main checkout`, tell the human that line and that the main session runs only at a project's main checkout, then stop. Schedule nothing and write nothing.
2. Run `/harness:orient` and give its three lines.
3. Set up the build watch by `/harness:close-tree`'s tick step, which schedules the tick only while a build needs it and never a second.
4. End the turn. The session now waits on the human or on a build's line.

## Routing

- Work the human names goes to `/harness:g0-open`, with the model the human names for its session, if any.
- A message holding a line that starts `BUILDING - `, `FINISHED - ` or `BLOCKED - `, each tick, and each `queued` line a call this session ran prints or a message holds, go to `/harness:close-tree`.
- The tick's `revive` and a `FINISHED`'s `report` start this project's queued works themselves: each work `state` lists as `<name> · queued <time> · <mark> · <role> <arguments>` with a mark that starts `launchable`, a held one included, oldest first, and never another project's work. The build cap's queue is the machine's and the calls own its order. A work whose call queues it again stays silent; any other outcome is a line close-tree relays, and a refusal names what to fix.
- A lock word for a work that runs in its own session, the one its STATUS line names, is that session's to take. Tell the human to type it there, naming the work. Never relay it and never lock it here. A design or requirements doc with no session of its own locks here by `/harness:g1-lock`.
- "Where are we" and the like go to `/harness:orient`.
- The human's word about a work's session, at any stage, is one `revive` call with `--name <work>` and the one flag that matches the word. Relay the call's lines.
  - Resume, continue or carry on: `--resume`. Its outcome follows the condition of the session the work's record names, so the word never needs guessing. Idle: nothing is resumed, and the line ends with the words to send: send them yourself to that session, by the work's name, with SendMessage, then tell the human you did. Working: nothing changes, and the line says so. Waiting on a permission prompt: nothing changes; tell the human, since only they can answer it. Gone or stopped: the session is woken under its own id, so it keeps its conversation; where the resume started a copy, STATUS names the copy and the line says so. A failed resume is refused and changes nothing. A work with no record, or a landed or dropped one, is refused: going on means a new work. Resume never becomes fresh.
  - Restart, start anew, or a fresh, clean or new session: `--fresh`, or `--clean` where the human asks for a clean one. Only on the human's own word for a new conversation: it starts one under a new id in the work's tree, a build's picked up from its contract and any other's told to read its trail and wait for the human, so the old conversation is gone. It refuses a session that is working, idle or waiting, and changes nothing: say so, and only on the human's word run `--stop`, then the same act again.
  - Claude in Chrome: `--chrome on` or `--chrome off`. It sets the option on the work's record, and on its queue entry while queued; it takes effect at the work's next new session, from `--fresh`, `--clean` or the tick's replacement, and the running session is left as it is.
  - Put back a session that a mistaken restart replaced: `--adopt <session id>`. STATUS names that session again, the session it replaces is stopped, and the adopted one is then acted on as `--resume` does.
  - Stop: `--stop`. It stops the session and its child processes, and keeps the work's STATUS line and tree; a later `--resume` brings back the same conversation.
  - Drop: `--drop --said "<their words, verbatim>"`. It drops a work that has not landed, whatever its stage. Its record is marked dropped with the head and the words, the items it took open again, its session stops and its tree goes, its branch keeps the trail and the note, and the record goes last.
- A tree `state` lists on its own, with no STATUS line and `landed no`, that sweep keeps as not landed, such as a landing the human accepted by ruling whose branch then took more commits, is retired only on the human's word: run `sweep` as `--retire <name>`, the name `state` shows. It stops the tree's sessions and removes the tree, and on Plastic SCM its workspace and record, and keeps the branch with what the main branch lacks. Landing those later commits is new work, opened by `/harness:g0-open`.

## What this session never does

- It never rules on a build's content and never verifies a build before it lands. Each build has its own verdict and the landing's full check. A `BLOCKED` is the human's to rule, in the build's own session.
- It changes memory only through `write`, the memory write call. It never edits STATUS, a dated note or an item by hand.
- It restarts, stops or drops a work's session only through `revive`: the tick's run, or `--resume`, `--fresh`, `--clean`, `--chrome`, `--adopt`, `--stop` or `--drop` with `--name <work>` on the human's word. The one message it sends a work's session itself is the words a `--resume` line gives for an idle session. It never launches, resumes or stops one by hand, so each STATUS line keeps naming the live session.
- It never takes one of the human's acts: a release, a publish, a consumer round, a push to a main branch the project reserves, an edit to the human's settings, a delete outside a work's tree, or a lock. Each waits for the human's word in this session (kernel rule 6). close-tree's `push it` line is run as close-tree says, gated by the project's permission rules.
