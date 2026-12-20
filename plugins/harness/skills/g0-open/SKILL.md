---
name: g0-open
description: "Open a piece of work the human names. Propose where it enters (explore, design, requirements or build) and its kind, and hand it, with the human's words and its items, to the start call. Use when the human names work, or on 'start', 'open', 'new feature', 'let's do' or 'fix'."
allowed-tools: Read(${CLAUDE_PLUGIN_ROOT}/**), Bash(py "${CLAUDE_PLUGIN_ROOT}/scripts/start.py":*), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/start.py":*)
---

# g0-open

The human's naming is G0 (kernel rule 2). Facts come from CLAUDE.md's Docs section (the Design docs and Requirements slots) and Sessions section (the Memory slot). A missing slot is asked for (kernel rule 9); with no human in the session, stop and name it.

1. Settle from the work's shape where it enters and its kind. Where the human's words already say both, take them. Where they leave either unclear, propose it and let the human confirm or change it.
   - Explore, where the human cannot yet say what they want (kernel rule 3).
   - Design, for a new system, a made thing's intent or a cross-cutting change.
   - Requirements, where what is wanted is clear and done needs criteria.
   - Build, for small work such as a fix or a maintenance change. Its items' text is the contract and this G0 the grant (kernel rule 4). One piece carries several named items where the human says so.
   - The kind is development, where the product is code and pstack builds it, or not, where bare Claude Code builds it. Work that is both is split, or is development where code is the deliverable.
   - Work from a locked design gets no proposal. It enters at requirements under the design's G1 (kernel rule 2), with the kind its backlog row names. The design's close queues its rows itself and carries a design with no rows on as the same work, so this opens only a row the human names by hand. Its trail is made by start from `--design`, never by hand.
2. Hand the work to `start`, the start call, the script `${CLAUDE_PLUGIN_ROOT}/scripts/start.py`. Look for it with Glob, never a shell listing. Run it as `py "${CLAUDE_PLUGIN_ROOT}/scripts/start.py" <arguments>` on Windows, or with `python3` in place of `py` elsewhere, in exactly that form, as a background command, and read its last line for the outcome when it ends: it waits up to half a minute on the session it starts. Its arguments:
   - `--name`, `--entry` and `--kind`, and `--trail`: `trail.md` in the work's folder, the Design docs slot's folder for work entering at design and the Requirements slot's otherwise.
   - `--said "<words>"` once per message in which the human named or confirmed the work, the words verbatim. Each becomes a `G0` row with the call's own UTC time.
   - `--design <design trail>` for work from a locked design: the design's `trail.md`, relative to the project root. start copies the design's `G1` row into the work's trail, ahead of its `G0` rows.
   - `--item <slug>` for each item the work takes, and `--item-new <file>` for words that are no item yet: write the item first, in the form of the files in the Memory slot's `items/` folder, to a file outside that folder.
   - `--model "<model> <effort>"` only where the human names a model for the work's session, in the Build session slot's form: the model alone, or the model and an effort, such as `--model "claude-fable-5-2 high"`. The work's record on STATUS keeps it, so its build launch and revive's fresh sessions run on it too. Without it the session runs on the slot's.
   - `--chrome` only where the human asks for Claude in Chrome in the work's session. The work's record on STATUS keeps it, so its build launch and revive's new sessions start with it too.

   start mints the work's id, writes the trail's rows carrying it, makes the work's tree and session, and files and takes the items under the id with the work's record, its STATUS line, in one memory commit; a build entry goes on to the build launch. Where its last line reports `queued` and names the main session in backticks, as ``the main session `<name>` starts it``, send `<name>` the line, verbatim, by Claude Code's cross-session messaging, since only the main session's tick starts a queued work. Where the call is not there, stop and name it: `missing call: start, the start call`. Never do its step by hand.
