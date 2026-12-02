---
name: g1-lock
description: "Lock a design or a requirements doc on the human's word, quoted into its trail and front matter, then break a design into backlog rows or hand locked requirements to the build launch. Use on 'lock it', 'lock the design', 'lock the requirements' or 'ready for G1'."
allowed-tools: Read(${CLAUDE_PLUGIN_ROOT}/**), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/land.py":*), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/launch.py":*)
---

# g1-lock

This skill's stop is G1's enforcer (kernel rule 2). Facts come from CLAUDE.md's Docs section (the Design docs and Requirements slots), Verification section (the Hold-list slot) and Version control section (the System slot). A missing slot is asked for (kernel rule 9); with no human in the session, stop and name it.

1. Check the doc is ready. A design has every fork ruled, each in a decision record. A requirements doc has a proof on every criterion, a Human proof only where the Hold-list covers it, and no open question that is a product or taste call.
2. For a design more than one contract's worth, propose backlog rows. Each row is a piece the human would lock and land separately, never a build phase, and has a name, a one-line scope, a kind and its depends-on. Write them as the design doc's `## Backlog` table. A design that fits one contract has no rows and goes to one requirements doc.
3. Ask for the lock. Only the human's explicit lock word in this session locks, given before the ask or after it. Approval of the content, silence or "looks good" does not.
4. On the word, set the doc's front matter to `status: locked`, and its `locked` field to the date and the word, quoted verbatim. Append a `G1` row to the trail in the doc's folder, its `ts` the word's UTC time and the word verbatim in `why`. Commit the work's folder on its branch, unless System is `none`.
5. Hand the locked doc on through the plugin's calls, the scripts in `${CLAUDE_PLUGIN_ROOT}/scripts/` named by role. Look for them with Glob, never a shell listing. Run each as `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/<role>.py" <arguments>`, in exactly that form, as a background command, and read its last line for the outcome when it ends: a landing runs the full check, which can outlast a foreground command.
   - A requirements doc goes to `launch`, the build launch call, with the work's name, `--entry requirements`, its kind and its trail: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/launch.py" --name <name> --entry requirements --kind <kind> --trail <trail>`. launch fills and commits the build contract and starts the build session. Once its last line reports `launched`, end your turn: this session writes nothing more in the tree, and the build session owns it from then on. When the build session's first turn ran, launch then stops this session; when its last line names a problem with that turn instead, tell the human that line. When its last line reports `queued`, tell the human that line; where it names the main session in backticks, as ``the main session `<name>` starts it``, also send `<name>` the line, verbatim, by Claude Code's cross-session messaging, since only the main session's tick starts a queued work. Then end your turn: the main session starts the work when a place frees, and that start stops this session.
   - A design lands by `land`, the landing call. Then each row whose depends-on rows have all landed, or the one piece of a design with no rows, opens by `/harness:g0-open` at requirements. The other rows wait for the main session to open them as their depends-on land.

   Where a call is not there, stop and name it with its role, such as `missing call: launch, the build launch call`. Never do its step by hand.
