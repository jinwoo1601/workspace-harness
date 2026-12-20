# Build contract - {{name}}

The harness's launch call filled this contract from its fixed text, the launch's arguments and the project's CLAUDE.md. It states outcomes and limits only: how the build plans, splits, reviews and verifies is the builder's, inside the limits that terms 2 and 4 and the landing set, which win over the builder's own process.

{{builder}}

## 1. The goal

{{goal}} The build never edits the goal; where the build shows it wrong, the build stops by term 5. The build and its subagents read the goal and each doc it cites by its headings first: they list them with Grep (`^#`, with line numbers), then Read only the sections the work needs, by offset and limit, and read a doc whole only where its listing shows it short; each subagent's brief says so.

## 2. Done

- Every acceptance criterion proven by the proof it names.
- The project's full check, `{{full_check}}`, green on the tree that lands, proven as the landing below says.
- A verdict from an agent that did not write the code, briefed from the goal and the diff only: one review round, and a re-review only of a fix to a blocking finding.

{{held}}

## 3. The grant

{{grant}} The build runs in the background, where no one answers a permission prompt: the build and every subagent run only commands the project's allow rules already cover, prove behaviour through the project's own tests, and leave unrun any command that would ask; each subagent's brief says so. Never the human's acts: a release, a publish, a consumer round, a push to a remote's main branch where the project reserves it, a delete outside the work's own place, an edit to the human's settings.

## 4. The record

- The trail `{{trail}}`, continued with one row per choice, each row's ts the UTC time as `YYYY-MM-DDTHH:MMZ`, its last row the landing.
- A landing note at `{{note}}`, at most a screen: why, what changed, scope, trade-offs, what it could break, how it was proven, and its follow-ups one per line under the heading `## Follow-ups`, or `- None.` there. Each follow-up line is filed as a backlog item, so each line must name a defect the build found and could not fix in scope, as a concrete fault; trade-offs, ideas, unprobed worries and a reviewer's non-blocking notes stay in the note's prose and file nothing.

## 5. The way out

At a real dead end the build stops, writes up why at `{{write_up}}`, and reports BLOCKED. A duration is not a finish condition. A wait on a lock or a slot is not a dead end: the build runs the waiting command as a background command, so no tool call's time limit ends the wait, and goes on when it ends. The human's ruling on a BLOCKED goes in the trail as a row with phase `ruling`, the words verbatim in its why, before the build goes on.

## The landing

{{landing}}

## The report

{{ending}}
<!-- fragment builder development -->
**The builder** is pstack, started by its skill `pstack:poteto-mode` naming this contract.
<!-- fragment builder not -->
**The builder** is bare Claude Code.
<!-- fragment goal requirements -->
The locked requirements doc `{{doc}}`.
<!-- fragment goal build -->
The items the trail's G0 rows name, each at `{{items}}<slug>.md` in the main checkout. Small work that proves not small goes back for requirements: the build stops and reports BLOCKED saying so.
<!-- fragment held list -->
Criteria on the project's hold-list ({{hold_list}}) wait for the human: at such a criterion the build stops at ready with the evidence laid out, and reports BLOCKED naming the criterion and its evidence. What a person might want to see beyond that goes in the landing note as a look-list.
<!-- fragment held none -->
The project's hold-list is empty, so no criterion waits for the human. What a person might want to see goes in the landing note as a look-list.
<!-- fragment grant git -->
Everything reversible inside the work's own tree and its branch `{{branch}}`: commits, taking in the main branch `{{main}}`, and the landing below. The build and its subagents {{tree_rule}}; each subagent's brief says so.
<!-- fragment grant plastic -->
Everything reversible inside the work's own tree and its branch `{{branch}}`: check-ins on that branch, taking in the main branch `{{main}}` by a merge in the work's own workspace, and the landing below. The build and its subagents {{tree_rule}}; each subagent's brief says so. The build never shelves, never touches the main branch and never rewrites checked-in history, as harness-plastic's guard holds each subagent's `cm` command to: no shelve or shelveset made, applied or deleted, no merge or switch from a shelveset, and no merge to one; no check-in, undo, undo-checkout, undo-change, revert, switch or applied merge run in a workspace on `{{main}}`, and none of those nor a branch rename whose target branch is `{{main}}` or is named by its GUID; no switch by changeset or label, and no selector set; no push, pull or replicate of `{{main}}` or of a branch named by its GUID, none naming no branch, and no sync; no label made on `{{main}}` or on a branch named by its GUID, named as a branch or as a workspace on it, and no attribute set or unset on either; no changeset deleted, moved or re-commented, no branch deleted, and no repository deleted or renamed. The guard also refuses, rather than lets through, a subagent's `cm` command it cannot read plainly, and a check-in, undo, undo-checkout, undo-change, revert, switch, applied merge, branch rename, push, pull, replicate, label made or attribute set or unset when it cannot tell or read the workspace the command touches or cannot read the main branch; when the guard itself fails, it refuses any subagent command that holds `cm`. It does not check a merge's source, so a merge from `{{main}}` into a subagent's own workspace passes it.
<!-- fragment grant none -->
Everything reversible inside the project folder, where the work runs in place with no version control: edits to the work's own files, and the close below.
<!-- fragment landing local -->
The landing rule is local. The build lands by the plugin's landing call, run from the work's tree as a background command: `{{land}}`. It takes the main branch in, runs the full check on that tree, unless every path it adds to the main branch is under the Design docs folder or the No-check paths, and moves the main branch to it, then marks the work's record on STATUS landed with that commit and writes the dated-note entry itself; the record leaves STATUS when the main session's close runs on the line sent; a refusal is the build's to fix and run again. That full check is the proof of Done's full-check line, and of any criterion whose named proof is the full check: before the call the build runs the project's fast check or tests aimed at its change, never the full check. The landing call writes the trail's report row itself, `FINISHED - {{name}}; landed by land; note {{note}}`, as the trail's last row in the tree that lands, unless the trail already ends in it, so the build writes no FINISHED row; in the line sent, how it ended is `landed <commit>`, the commit the landing call prints.
<!-- fragment landing plastic -->
The landing rule is local. The build lands by harness-plastic's landing call, run from the work's tree as a background command: `{{land}}`. The call lands a tree that already holds the main branch's head: before it, the build takes `{{main}}` in by a merge in its own workspace, by the rules and the conflict recipe of harness-plastic's page `{{cm_page}}`, read before the first `cm merge` or `cm diff`: a content conflict in `cm merge --merge`, and `cm diff` on file content, open a GUI tool that hangs the build. The build checks the tree by the project's fast check or tests aimed at its change, never the full check, and checks it in on its branch. The call runs the full check on that tree, the proof of Done's full-check line and of any criterion whose named proof is the full check, merges it into `{{main}}` in the main checkout and checks the merge in; a main branch moved during the check only by check-ins under the memory folder, made from the main checkout so that it stands at the branch's head, is taken in with no re-check. Then it marks the work's record on STATUS landed with that changeset and writes the dated-note entry itself; the record leaves STATUS when the main session's close runs on the line sent; a refusal is the build's to fix and run again. A `FAILED PROOF` line is not a refusal: the merge is already checked in on `{{main}}` and differs from the proven tree, so the build stops and reports BLOCKED naming it. The landing call writes the trail's report row itself, `FINISHED - {{name}}; landed by land; note {{note}}`, as the trail's last row, and checks it in on the work's branch before the full check, unless the trail already ends in it, so the build writes no FINISHED row; in the line sent, how it ended is `landed <changeset>`, the changeset the landing call prints.
<!-- fragment landing none -->
The landing rule is none. Once the work is done the build runs the full check on the project folder through the plugin's run call, `{{run}}`, with the full check as its argument. Once that is green the build writes, by the plugin's write call, `{{write}}`, one `--note <file>` entry whose `## Summary` names the landing note's path, `{{note}}`, and the trail's path, `{{trail}}`; the work's record on STATUS is the lifecycle's, and the main session's close removes it on the line sent. How it ended is `done in place`.
<!-- fragment landing forge -->
The landing rule is forge. The build pushes its own branch `{{branch}}`, never the main branch, opens a pull request by the forge's CLI, and proves the pull request's head: the full check green on the commit that is its head, the trail's report row in it. {{merge}} How it ended is `pr <url>`; the main session's tick puts the pull request on the work's record, and when it sees it merged marks the record landed with it, writes the dated-note entry and closes the record.
<!-- fragment merge call -->
Who merges is the landing call: once that head is the proven tree and current with `{{main}}`, the build merges the pull request by the forge's CLI.
<!-- fragment merge person -->
Who merges is {{who_merges}}: the build merges nothing and reports the pull request.
<!-- fragment ending build -->
The build ends with exactly one of two lines, in plain ASCII:

- {{finished}}, how it ended as the landing above says.
- {{blocked}}.

{{last_row}} {{address}}
<!-- fragment ending explore -->
this explore ends with exactly one line, in plain ASCII, on the human's word or at a dead end. Where the human accepts the work as it stands, their words go in the trail as a row with phase `G2`, verbatim, the landing note at `{{note}}` says why and what changed, and the work lands as a build does, its line {{finished}}, how it ended as this landing says: {{landing}} Where the human carries the work on into design or requirements, it goes on under its id in this tree and session, with no landing and no line: run `{{carry}} --carry {{name}} --stage <design or requirements> --said "<their words, verbatim>"`, then go on as that stage's skill says. Where the human drops the work, its line is `FINISHED - {{name}}; dropped; note {{note}}`, the note saying why it was dropped, kept beside the trail and, under version control, committed with it on the work's own branch; nothing lands. At a dead end its line is {{blocked}}, the write-up saying why. {{last_row}} {{send}}
<!-- fragment finished line -->
`FINISHED - {{name}}; <how it ended>; note {{note}}`
<!-- fragment blocked line -->
`BLOCKED - {{name}}; <one-line reason>; write-up {{write_up}}`
<!-- fragment last_row line -->
Each line is also a trail row with phase `report` and the line as its decision, and that row is the trail's last.
<!-- fragment last_row local -->
Each line other than a landed FINISHED is also a trail row with phase `report` and the line as its decision, and that row is the trail's last; the row of a landed FINISHED is the one the landing call writes.
<!-- fragment send session -->
Send the line to the main session, `{{session}}`, by Claude Code's cross-session messaging.
<!-- fragment send none -->
No main session was live when this session was launched: the trail's report row is the report, and the main session's tick reads it.
<!-- fragment address session -->
{{send}} When the build starts, and when it goes on after a ruling on its BLOCKED, it first sends the main session the line `BUILDING - {{name}}` the same way, so the main session watches it.
<!-- fragment address none -->
{{send}}
