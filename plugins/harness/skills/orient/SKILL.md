---
name: orient
description: "Say where things stand in three lines, from STATUS, the latest dated note and the branch, and name the next step. Use at the start of a session or on 'where are we', 'what's next' or 'status'."
---

# orient

Read STATUS and the newest dated note where the Sessions section's Memory slot puts them (kernel rule 8). In a work's tree, read them at the main checkout, never the tree's copy. Read the current branch with the version control the Version control section's System slot names; with System `none` there is no branch. A missing slot is asked for (kernel rule 9); with no human in the session, stop and name it.

Reply in at most three lines.

1. The branch, or the main checkout, and its STATUS line, or `no STATUS line`. A branch and a STATUS line that disagree are named as a mismatch, never fixed.
2. The stage and what happened last, from STATUS and the dated note.
3. The next step, one of `/harness:g0-open`, `/harness:system-design-doc`, `/harness:requirements` and `/harness:g1-lock`, or, past a requirements lock, the build.

Where System is `git`, also run the `state` call, `py "${CLAUDE_PLUGIN_ROOT}/scripts/state.py"` on Windows or with `python3` in place of `py` elsewhere, and after the three lines give each line it prints that starts `orphan trail `, as printed. A start that died before its STATUS line or queue entry leaves such a trail, and nothing else shows it.
