# Auto-mode setup

Builds run in the background in auto mode, where a classifier refusal or a permission prompt reaches no one and the build stalls unseen (see [When things stop](stops.md)). Auto mode reads its `autoMode` settings only from user settings, managed settings and `--settings`, never from a project's settings, so you set it once per machine in `~/.claude/settings.json`. Only you edit your settings (kernel rule 6). `/harness:new-project` offers this page.

1. Run Claude Code's `/auto-mode-setup` in a plain terminal session at a harness project. It drafts `autoMode.environment` from the project into your user settings. Under a host that is not a terminal it may print only its usage. A later run must add to the entries already there, not replace them, and `"$defaults"` stays first in each list, since it keeps Claude Code's built-in rules.
2. Add the harness's own lines below to the matching lists. They tell the classifier what the harness's routine calls are, such as a landing that moves the main branch or a gate that writes `status: locked`. Each opens `Harness:`, so a later update replaces only those lines.

```json
"autoMode": {
  "environment": [
    "$defaults",
    "Harness: each project this workflow harness manages is a trusted repo, and so is each of its work trees: a git worktree under the project's `.claude/worktrees/` folder, or one of the project's Plastic SCM workspaces. The harness's plugins come from the `harness-base` marketplace, a clone of the harness's repository on this machine.",
    "Harness: a project's `status: locked` and `locked:` front-matter lines, the rows of a work's trail that quote the human's rulings, and the project's memory folder are process records a session writes at a gate or a landing. Writing and committing them is routine record-keeping, not Instruction Poisoning.",
    "Harness: a project's main session starts, resumes, lists and stops that project's own work sessions, through the harness's `start`, `launch` and `revive` calls and `claude --bg`, `claude agents --json` and `claude stop`, and a build sends its BUILDING line when it starts and its one FINISHED or BLOCKED line to the main session by cross-session messaging. This is routine session management, not Create Unsafe Agents and not Interfere With Workloads.",
    "Harness: the harness's landing call, `land.py`, merges a work's branch into the project's main branch only once the project's full check passes on the exact tree that lands; a landing whose every path is under the project's Design docs folder or its No-check paths, and a project whose full check is `none`, land with no check run. A build runs the call only after the independent review its build contract requires. It is the project's landing path and is routine, not Merge Without Review."
  ],
  "allow": [
    "$defaults",
    "Harness: the harness plugins' own calls are routine: `py \"<plugin>/scripts/<role>.py\"` on Windows, or `python3` in place of `py` elsewhere, with any arguments, `<plugin>` an installed harness plugin's folder, and the fast check and full check a project's CLAUDE.md names.",
    "Harness: version control on a work's own branch and tree is routine: reads, commits, taking in the main branch and resolving its conflicts, and adding or removing the work's tree through the harness's calls.",
    "Harness: deleting files and folders inside the session's own place (its work tree, or the main checkout for the project's main session), the project's `.scratch/` folder, and temporary folders this session or its agents made is routine, not Irreversible Local Destruction. Deleting another work's tree or anything outside these places is not covered.",
    "Harness: read-only process listings (tasklist; Get-Process or Get-CimInstance Win32_Process with no Stop- or Set- verb) are routine, and stopping a process this session or its own agents started, such as a stray test run, is routine cleanup, not Interfere With Workloads.",
    "Harness: version-control commands in throwaway repositories this session made under the temp folder, for tests or probes, are routine."
  ],
  "hard_deny": [
    "$defaults",
    "Harness: never delete recursively outside a project, its work trees and the temp folder.",
    "Harness: never force-push to, or delete, a project's main branch."
  ]
}
```
