# Changelog

One section per release, newest first, in plain language.

## 2.1.1

2.1.1 fixes two faults: the record migration could give works already closed a false landed record, on a later run or in a fresh clone, and a `System: none` project inside a git clone that the harness did not find.

Who should act. A project still on 2.0.x, not yet migrated, goes straight to 2.1.1 and runs the record migration with it, on the machine where its main session ran; 2.1.0's migration is the one this release fixes. A project already migrated with 2.1.0 need not migrate again: update the plugins and, in a git project, install the pre-commit check again, as [Upgrade the harness](docs/guide/upgrade.md) says. The `harness` plugin moves to 0.6.1; `harness-plastic` stays at 0.2.0, and the other plugins keep their versions. This `harness-plastic` works with `harness` 0.6.1 as it did with 0.6.0.

A second run of the record migration, `migrate_records.py`, no longer gives works closed since the first run a new landed record. 2.1.0 said a second run changes nothing, but that held only until a work closed after the first run, and the next tick could then file that work's follow-ups again or start a landed design's requirements again. Now a work whose trail's G0 row carries an id never gets a record from the migration, and a landing from before ids gets one only when nothing tells that the migration already ran and STATUS has held no record since that landing. Where STATUS has held records since but nothing tells the migration ran, as on a Plastic SCM project migrated with 2.1.0, the run names the landing and writes no record for it.

A first run also no longer takes every landing closed under 2.x for one nobody handled when the 2.x store of handled landings is missing. That store stays on the machine where the main session ran and does not travel with a clone. A landing the 2.x close filed follow-ups or closed items for gets no record. Any other gets one only where this machine holds that store and the landing is newer than the newest handling the store holds. Each other landing is named, with no record written. So run the migration on the machine where the project's main session ran.

To tell whether a project is already migrated, look in its dated notes for an entry headed `# <day> - migrate-records - the work records`, which the migration now writes with its STATUS change. A project migrated with 2.1.0 has no such entry; on git its main branch holds the commit `memory: migrate the work records to ids` instead. A run on a migrated project prints `migrate-records: no change: every work already has its record`, or, where it names landings as above, `migrate-records: no change: no record for the <n> landings named above`.

A project with `System: none` in a folder inside another git repository, such as a workspace clone, is now found at its own folder. Before, the calls took the enclosing repository's root as the project's and refused with `no CLAUDE.md at <clone>/CLAUDE.md`, or, where that clone holds a harness project of its own, wrote to that project and committed to it. The doctor said the folder was not a harness project, and the hooks and guards stayed silent, or ran for the enclosing clone where it is a harness project. A git project nested in another repository, a Plastic SCM workspace inside git, and a `System: none` project outside any repository resolve as before. (GitHub issue #8.)

Some gaps remain. A landing the migration names gets no record: if no close handled it, handle its landing note by hand, as its close would: its follow-ups, its items and, for a design, its next stage. A first run that holds the 2.x store still records a landing newer than the newest handling the store holds, so if another machine's main session closed it later without filing follow-ups or closing items, that record is false. A reused name whose earlier work left a 2.x follow-up is skipped without being named. 2.1.1 does not remove a false landed record 2.1.0's migration already wrote, on a rerun or in a fresh clone. For the project search, the nearest `CLAUDE.md` that states a System wins, so a git project nested inside a `System: none` project is still the git project. A raw `git commit` typed in a `System: none` folder inside a harness git clone commits to that clone with no guard, as in any other folder git owns; the harness's own calls never commit there.

## 2.1.0

2.1.0 gives each work an id and one record, closes every work by one path, gives you one act for each thing you can ask of a work's session, and guards a session's shell and its trail. It changes the form of a project's STATUS, so a project with works in flight runs a one-time migration before anything else.

Run the migration first. In each project, from its main checkout and while no landing runs, after you have updated the plugins and before any other harness call:

```sh
py "<installed plugin folder>/scripts/migrate_records.py"
```

The installed plugin folder is the one the doctor names, such as `~/.claude/plugins/cache/harness-base/harness/0.6.0/`; `--project <main checkout>` runs it from elsewhere. It gives each work STATUS names, each queued work and each landed work the main session has not yet handled a record with an id of its own, takes each item `taken <name>` under that id, and keys the machine's queue and build count by id. It rewrites no trail. It prints `migrate-records: migrated: <n> works, <m> items rekeyed by id`, or `migrate-records: no change: every work already has its record` for a project with nothing to migrate and on a second run. Until it runs, every call that reads STATUS refuses with `<call>: refused: <STATUS path>:<line>: a 2.x started-work line (entry ...): the record migration call, migrate_records.py, gives it a record`, and the doctor at a session's start names the same line and the same call.

A work now has an id, `w` and 6 to 12 letters and digits, given at its G0 and never reused, and one record: its line under `## Current` in STATUS, ``- **`<name>`**: id <id> · stage <stage> · state <state> · kind <kind> · branch <branch> · tree <tree> · trail <trail> · session <session>``, then `parent`, `pr`, `at`, `after`, `model`, `chrome on` and `said` where they apply. Only the harness's calls write it; `write.py --entry` refuses a record's text. The `entry` field is gone. A work's tree folder is now `<name>-<id>`, then `-2` and on for a later place of the same work. A work that reuses a landed work's name now starts at once in a tree of its own, on git and on Plastic SCM alike, so 2.0.7's queue behind a landed tree and Plastic's rename of the landed branch to `<name>-landed-<changeset>` are gone; two records may share a name, but never two live ones. An explore you carry on into design or requirements keeps its id, tree and session, through `lifecycle.py --carry`.

Every work closes by one path, from its record, whatever its stage and however it ended. The close stops the session, removes the tree and keeps the branch, closes the items taken under the work's id (a drop opens them again), files the landing note's follow-ups, starts the next stage, and removes the record last. Each step checks before it acts, so a close that cannot finish, such as on a dirty tree, prints `<work> <id> not closed yet: <why>; the next tick runs its close again`, and the next tick finishes it without doing anything twice. A finished close prints `<work> <id> closed: ...`, a wording the main session now relays. The `report` call, the tick and `revive --drop` all run this close; the tick also closes a forge work once it sees its pull request merged from the branch's head, and, in a project with no version control, a work whose trail ends in its `done in place` row. A locked design with no backlog goes on as the same work, under the same id, at requirements, in a fresh tree with a new session, its items still taken. A locked design with a backlog queues each row as a work of its own, whose record names the design as its `parent`, and a row whose depends-on have not landed carries `after`, naming each by its id, or by its name where no record holds it yet, and waits; 2.0.7's `waits on the start call for <rows>` hold is gone. A design whose doc is missing or not locked, such as a review you accepted as it stands, closes with no next stage. The sweep, on Plastic too, keeps a landed or dropped work's tree for its close, and `sweep.py --retire` refuses it.

A work's session now has one condition, read from one `claude agents --json --all` by the id on its record: working, idle, waiting on a permission prompt, or gone. The main session's `revive` call with `--name <work>` has one act for each thing you may ask (see [When things stop](docs/guide/stops.md#restart-stop-or-drop-a-work)). `--resume` is your "resume": it leaves a working session alone, gives the main session the words to message an idle one, tells you of one waiting on a prompt, and wakes a gone or stopped one under its own id, so it keeps its conversation; a resume that fails is refused and changes nothing. `--fresh` starts a new conversation at any stage, and `--clean` does the same with a session told you asked for a clean one; both now refuse a live session and name `--stop`, where `--fresh` used to stop it unasked. `--adopt <session id>` puts back a session a mistaken restart replaced. `--chrome on` and `--chrome off` set Claude in Chrome on the work's record for its next new session, and `start` and `launch` take `--chrome` for the first. `--stop` stops a session by the harness's one stop, which also ends the child processes it left. `--drop --said "<your words>"` drops a work that has not landed, a queued one included.

A work session in its own tree can no longer lock itself out by moving into the main checkout. In a git project, the git guard now refuses a Bash or PowerShell command whose top-level `cd`, `pushd` or `Set-Location` lands in the main checkout, before the shell moves, and says to read files there with the Read tool. Before, Claude Code's own check then refused every later command, a `cd` back included, and only a fresh session recovered.

A trail row can no longer break its trail. The write guard now denies a Write or Edit that would leave a `trail.md` table with the wrong number of cells, names the line and the count, and asks for a pipe inside a cell as `\|`. A trail that cannot be read still costs only its own work: `state` shows `trail unread: <refusal>` on that work's line, where before it refused for every work.

Designs in nested folders close like any other. A project whose Design docs slot holds a `<domain>/` part, with designs two or three folders down, has its landed designs closed by the tick. `state` now lists an untracked `trail.md` left at any depth below those folders as an orphan.

Some gaps remain. A landed branch is kept by the close, so landed branches pile up on git as on Plastic. A backlog row whose depends-on names itself, a cycle, a dropped work or a work that landed at another stage waits until you drop it with `revive --drop`. A trail row written by a shell command, not by Write or Edit, is not checked. The cd guard does not cover a variable target such as `cd "$VAR"`, a PowerShell `$( ... )` holding a `Set-Location`, or a Plastic SCM project. A work that landed before records and left no report row has no record to close: `sweep.py` removes its tree, and an item it left taken is closed by hand. A tree folder from before ids whose name ends in `-w` and 6 to 12 letters and digits is read under the shorter name until it is gone. Waking a session a usage limit stopped has been proven against the list shapes such a stop leaves, not against a real one.

The `harness` plugin moves to 0.6.0 and `harness-plastic` to 0.2.0; the other plugins keep their versions. The two must be updated together: this `harness-plastic` refuses to land with an older `harness` and names the missing kernel part, `land.work_rows`. To upgrade, follow [Upgrade the harness](docs/guide/upgrade.md): update the marketplace copy and the `harness` and `harness-plastic` plugins, run the record migration above in each project, and in each git project install the pre-commit check again, since its hook records the plugin's version.

## 2.0.7

2.0.7 makes a landed work close itself, whatever its kind, lets a design with no backlog rows start its one piece, and lets you restart, stop or drop any work.

A landed work now closes itself. Before, a work closed only when its session sent the main session its `FINISHED` line or wrote it in its trail, and whether it did depended on its kind; the tick's separate close for an explore whose line never came covered explores only. A design landed under the `local` Landing rule did neither, so its items stayed taken until you closed them by hand.

Now the landing call writes the trail's last row, `FINISHED - <name>; landed by land; note <note>`, itself, unless the trail already ends in one. Both the git `land` call and `harness-plastic`'s do this. On git the row is part of the commit that lands. On Plastic it is checked in on the work's branch before the check. The note is the work's `landing.md`, else its `design.md`, else its trail. The main session's tick reads these rows from the trails on the main branch, a design's as well as a build's or an explore's, and closes the work from them: it closes its items, and its sweep stops its session and removes its tree. The landing call removes the work's STATUS line, as before. A session that also sends its `FINISHED` line is handled as before. The explore-only close is gone, since every explore that lands now leaves the row. On the first tick after you upgrade, a design trail on the main branch that ends in a report row the tick never handled is handled once, and its lines are printed.

A landed design now waits for its pieces. Its row names the backlog rows that were ready when it landed. The main session keeps the design's items, its tree and its watch until each of those rows has a STATUS line, is queued, or has landed. Until then the tick says `<design> landed; waits on the start call for <rows>` once. Only starting or queuing the rows, or their landing, releases it. Closing the design's items by hand frees the items, but its tree and the watch stay. When a design with no backlog rows hands its name to its one piece, closing the design leaves that piece's items alone and no longer calls its STATUS line stale.

That one piece can now start. Before, `start` refused the design's name while the design's tree or branch stood, so the piece waited until some later landing's sweep removed the tree. Now its `start`, sent by the design's own session or by the main session, queues the piece with the line `queued <name>: the landed tree <path> of the name still stands, ...`. The queue counts as the design's start call, so the tick closes the design, its sweep stops the design's session and removes its tree, and the piece then starts in a fresh tree of its own. The sweep keeps the design's tree until then, where before it could remove it first. On Plastic SCM, which cannot delete a landed branch, the piece's start renames that branch to `<name>-landed-<changeset>` with `cm branch rename` and cuts the piece's own branch from the main branch; `start` and `launch` say `the landed branch <branch> set aside as <new name>`. The renamed branch keeps its changesets and history. A branch of the name that has not landed, or has no changesets, still refuses the start. The same holds for any work that reuses a landed work's name: on git its `start` queues behind the landed tree, and on Plastic its `start`, `launch` or migration renames the landed branch and goes on, where both used to refuse. The set-aside has been proven against a stand-in for `cm`, not against real Plastic.

You can now restart, stop or drop a work at any stage, on your word, through the main session's `revive` call with `--name <work>` (see [When things stop](docs/guide/stops.md#restart-stop-or-drop-a-work)). Before, `revive --fresh` restarted only a build, nothing stopped a work's session, and only an explore could be dropped. `--fresh` restarts the session: a build's is replaced by a fresh one picked up from its contract, as before, and any other work's session is stopped and resumed under its own id with the prompt `Restarted at the human's request: wait for their next instruction.`, or started fresh in its tree where that resume fails. `--stop` stops the session and writes a `stop` row in the trail; the work keeps its STATUS line and tree, and the tick does not resume a stopped build until a later row, such as `--fresh`'s, lifts the stop. `--drop --said "<your words>"` drops a work that has not landed, a blocked build included: it stops the session, writes `dropped.md` quoting you, appends the report row `FINISHED - <work>; dropped; note <folder>/dropped.md`, and closes the work, so its STATUS line goes, its items open again and its tree is removed, its branch kept. A forge work whose pull request is closed unmerged can be dropped too. A build stopped at a `BLOCKED` you have not ruled on is refused by `--fresh`; rule on it in its own session first. A work that has never had a session is refused by all three. Where a dropped work's tree holds uncommitted changes, the tree is kept, and the line says `tree not removed: <reason>`.

Some gaps remain. A work that landed before 2.0.7 without leaving such a row, such as a local design or an explore whose line never came, is not closed by the tick: its tree goes at the next sweep, and an item it left taken is closed by hand. A project whose Landing rule is `forge` or `none` closes its works as before. A queued piece starts on the main session's tick, not at once, and if the sweep cannot remove the design's tree it stays queued until the next landing's sweep. A landed tree that the sweep could not remove now waits for the next sweep, where an explore's tree was tried again on every tick. On Plastic, while the sweep's read of the main branch is refused, it keeps a landed tree it would otherwise remove, and names the refusal as the reason.

The `harness` plugin moves to 0.5.7 and `harness-plastic` to 0.1.7; the other plugins keep their versions. The two must be updated together: this `harness-plastic` refuses an older `harness`, and with an older `harness-plastic` this `harness` lands a work on the main branch and then fails before it writes the work's memory, its STATUS line and its dated note; nor is the trail's report row written, so the tick does not close the work. To upgrade, follow [Upgrade the harness](docs/guide/upgrade.md): update the marketplace copy and the `harness` and `harness-plastic` plugins. In each git project, install the pre-commit check again, since its hook records the plugin's version.

## 2.0.6

2.0.6 fixes faults in how work lands on Plastic SCM, how an explore ends, and how a work is started and finished, and lets you name the model a work runs on.

On Plastic SCM, a landing no longer refuses on a `DIS_OP_WARN` line in the merge preview. That line says the merge skips a file whose bytes already match the main branch's, so it is no conflict; the landing now names it and goes on. After the check-in, the landing's proof no longer fails on a file that `cm diff` lists but whose bytes are the same on both sides, such as one a branch changed and then changed back; it names such a file and records the landing. A landing that runs no full check, such as a design's, now takes in the memory changesets the main session checked in while the work was running, as git already did, so it no longer needs a hand merge of the main branch first. A landing that runs the full check still refuses them until the work takes the main branch in, and a landing now refuses before its check when the main checkout is not at the main branch's head, such as after a check-in from another workspace. The kernel's `land` call, which g1-lock runs to land a locked design, now hands a Plastic landing to `harness-plastic`'s call in place of refusing it. Every explore, design and requirements session on Plastic is now told in its first prompt to read the plugin's `cm` page before its first `cm diff` or `cm merge`; before, only builds were, and a `cm diff` could open Plastic's window and leave a session waiting on it.

An explore now ends as a build does. When it lands it sends the main session its `FINISHED` line, when you drop it it sends `FINISHED - <name>; dropped; note <note>`, and at a dead end it sends `BLOCKED`. Before, an explore never reported, so a landed explore kept its tree and its session. A dropped explore's items go back to open and its tree is removed, its branch kept. The main session's tick also closes a landed explore whose line never came: it closes its items, stops its session and removes its tree. A work that reuses an earlier work's name is now closed and reported on its own, where before the earlier work's report could hide it and leave its items taken and its tree standing.

A tree the sweep keeps as not landed while its work is no longer in STATUS, such as one whose landing you accepted by ruling and whose branch then took more commits, can now be removed on your word with `sweep.py --retire <name>`. It stops the tree's sessions and removes the tree, on Plastic its workspace and record too, and keeps the branch whenever the main branch lacks part of it.

You can now start a work on a model other than the project's `Build session`: name it to `/harness:g0-open`, which passes it to the `start` call as `--model "<model> [<effort>]"`. The work's STATUS line keeps the model, so its later sessions, a revived one or its requirements build, run on it too. A piece of a locked design landed under the `local` Landing rule now opens with no hand-written trail: `start --design <design trail>`, which `/harness:g0-open` passes, copies the design's `G1` row into the piece's trail, where before the trail had to be written by hand in the main checkout, which a design session cannot write to. A Held cell in a requirements doc that opens with `no` or `-` and goes on with a note, such as `no (see A10)`, now reads as not held; before, the landing refused it until a verdict named the criterion. A refused item `kind` or `route` in a memory write now names the allowed values.

While a build waits on a lock, the tick now names it as waiting on that lock, with its holder, instead of calling it quiet, and the build contract says such a wait is no dead end. A project whose `Full check` takes its own heavy slots can start that line with `self-capped:`, so the landing runs it without holding a slot of its own (see [Parallel work](docs/guide/parallel.md)).

The `harness` plugin moves to 0.5.6 and `harness-plastic` to 0.1.6; the other plugins keep their versions. The two must be updated together: this `harness` refuses an older `harness-plastic` as out of step, and this `harness-plastic` needs this `harness`. To upgrade, follow [Upgrade the harness](docs/guide/upgrade.md): update the marketplace copy and the `harness` and `harness-plastic` plugins. In each git project, install the pre-commit check again, since its hook records the plugin's version.

## 2.0.5

2.0.5 fixes how the main session's watch treats a build that is live but idle. Before, the watch's `revive` call resumed such a build, whether it was held after a ruling on its `BLOCKED`, waiting on the human, or simply quiet. Resuming a live session started a second session in the same tree, both reported that they were building, and STATUS kept naming the old one. Now the watch never resumes a live session. A build held at its `BLOCKED`, or at a ruling on it, is left alone. A build that is simply quiet gets one line to the main session, which says the build is idle and live, and the main session messages that session to carry on. A ruled `BLOCKED` whose session has ended is still resumed, as before. Where a resume does start a copy of a session, STATUS and the trail now name the copy.

The `harness` plugin moves to 0.5.5; the other plugins keep their versions. To upgrade, follow [Upgrade the harness](docs/guide/upgrade.md): update the marketplace copy and the `harness` plugin. In each git project, install the pre-commit check again, since its hook records the plugin's version.

## 2.0.4

2.0.4 fixes how small work that went back for requirements starts again. A build that finds its small work is not small stops and reports `BLOCKED`, and the work goes back for requirements. Before, once those requirements were locked, the `launch --entry requirements` call refused because the work's first build contract already existed, and the `revive` call would only restart the build under that old contract, whose goal was the item rather than the locked requirements. Now, when the work's trail shows a requirements lock newer than its last launch and its `requirements.md` is locked, the `launch` call replaces the earlier build contract with one whose goal is the locked requirements, records in the trail that the old one was superseded and why, and starts a fresh build session. Without such a lock it refuses as before, and its refusal now says what would let it through. The main session's watch also takes that new launch as the answer to the earlier `BLOCKED`, so it resumes the fresh build instead of waiting on a ruling.

The `harness` plugin moves to 0.5.4; the other plugins keep their versions. To upgrade, follow [Upgrade the harness](docs/guide/upgrade.md): update the marketplace copy and the `harness` plugin. In each git project, install the pre-commit check again, since its hook records the plugin's version.

## 2.0.3

2.0.3 fixes faults in how the harness follows and finishes work, finds Git Bash and sets up a project, and gives a locked design on a forge project a way to land.

In a git project, the `state` call and orient now list a work's trail that a failed start left behind with no STATUS line and no queue entry; before, nothing showed it. A landing now refreshes the project's STATUS entry for the main branch with the new head and the work that last landed, and the main session rewrites any other entry that still names the landed work; before, that entry went stale until someone edited it by hand. On Plastic, builds get a reference page of rules for running `cm` without its windows, and the build contract cites it: no `cm diff` on file content, a preview before every `cm merge --merge`, and a `--keepdestination` recipe for taking the main branch in over a conflict. Before, a content conflict could open Plastic's Mergetool and leave a build waiting on a window no one watched. Also on Plastic, sweep no longer keeps a landed tree only because a live session holds its private `.claude/scheduled_tasks.lock`: it stops that session, then removes the tree.

On Windows, the session-start check now finds Git Bash wherever Git for Windows is installed: beside `git` on the PATH, at the install folder Git for Windows records in the registry, and under Program Files, Program Files (x86) and your own programs folder. When it finds none, its warning names each place it looked. Before, it looked in three places only, and warned on a machine where Git sat elsewhere and `git` was not on the PATH.

A git project set up with `Trees: one checkout` could open no work, because its builds need trees of their own. `/harness:new-project` now offers `one checkout` only to a project with no version control, and scaffold and migrate refuse it on git. They also refuse a Build session not written as a model, or a model and an effort, a form that starting a work refuses. A new `slot` call changes one slot of a project already on the harness and makes scaffold's checks on the result, and at session start the doctor names either fault with the `slot` call as its fix. New-project also warns you when the Full check you give cannot pass on the freshly scaffolded tree.

Setting up a project is quieter. When the `harness-base` marketplace was added from a local clone, new-project offers `<clone root>/<Name>` as the new project's folder, and takes another folder only when you name one. The public repository now ships a `.gitignore`, so projects made inside the clone, `.scratch/` and `__pycache__/` stay out of its `git status`. Scaffold and migrate print only the install steps the project's settings leave uncovered, or `install: none` when the plugins load as a session opens in the project.

On a project whose Landing rule is `forge`, a locked design now lands by a pull request, as a build does. Once the pull request is merged, the main session takes the main branch in, clears the design's STATUS line and opens the design's backlog rows that are ready to start, or the design itself as one piece where it has no rows. Before, such a design had no way to land, and the main session never noticed its merge.

The `harness` plugin moves to 0.5.3 and `harness-plastic` to 0.1.2; the other plugins keep their versions. To upgrade, follow [Upgrade the harness](docs/guide/upgrade.md): update the marketplace copy and the `harness` and `harness-plastic` plugins. In each git project, install the pre-commit check again, since its hook records the plugin's version. If the doctor then names a project's Trees or Build session, change it with the `slot` call.

## 2.0.2

2.0.2 fixes two faults in how the main session keeps a project's memory. When a work lands while the project's STATUS still names one of its items, the main session now clears that mention and closes the item; before, it only reported the line, and the item stayed open. The memory write call now refuses a STATUS key that Git Bash has turned into a Windows path, as it does to `/main` on a Plastic project, and names the key; before, it added a second STATUS line beside the first. The `harness` plugin moves to 0.5.2; the other plugins keep their versions. To upgrade, follow [Upgrade the harness](docs/guide/upgrade.md): update the marketplace copy and the `harness` plugin. In each git project, install the pre-commit check again, since its hook records the plugin's version.

## 2.0.1

2.0.1 fixes the harness on Windows. There the harness now starts Python as `py`, the launcher that the python.org installer puts on the PATH, in place of `python3`, which a python.org install lacks. Before this, on such a machine the harness's hooks failed to start, so its guards and checks did nothing, and the session-start warning's fix, installing Python from python.org, gave no `python3`. macOS and Linux keep `python3`. The `harness` plugin moves to 0.5.1 and `harness-plastic` to 0.1.1; the other plugins keep their versions. To upgrade, follow [Upgrade the harness](docs/guide/upgrade.md): update the marketplace copy and the plugins. On Windows, run the `kernel` call in each project, which adds the `py` allow rules beside the `python3` ones. In each git project, install the pre-commit check again.

## 2.0.0

2.0.0 changes the harness's shape. The harness is now Claude Code plugins from the marketplace `harness-base`: the kernel plugin `harness` and the optional domain plugin `harness-plastic`. A project enables them in its settings. It holds a one-page kernel at `.claude/rules/CONSTITUTION.md` and four sections of facts in its `CLAUDE.md`, and nothing is composed into it. The packs, presets, manifest, bindings, `harness.py`, `hub.py`, upgrade rounds and the wiki are gone. A new machine adds the marketplace and installs the `harness` plugin, plus pstack from its own marketplace for code builds, as the README's install lines show; it needs Python 3 as `python3`, and Git Bash on Windows. A 1.x project moves by `/harness:new-project`, which plans the move with the plugin's `migrate` call, writes an undo archive first and applies the move on your word: [Move an old project](docs/guide/migrate.md) gives the steps and the project's install lines. The plugins keep their own versions; [Upgrade the harness](docs/guide/upgrade.md) gives the order for a later release.

## 1.2.0

1.2.0 is a minor release: `upgrade` carries it on its own and asks the questions it needs, among
them, now, whether to adopt, merge or keep, slot by slot, a binding value a pack has revised. It
also withdraws five packs from the public release; read Removed before you upgrade a project.

### Added

- The operator guide, `guide/`, ships in the release for the first time: an index and nine pages
  for people who have done the setup and now run their own work on the harness, from a worked
  first run through sessions, gates, parallel work, stops, bindings and upgrading to the words
  that start each skill. The README links it.
- `deliverable-path`, a path for work whose product is a made thing, such as a document, a deck
  or a video, rather than a change to a system. A feature on it runs requirements, then an
  outline you approve at its own G1, then a build made from that outline, one review pass, and
  rounds of your reactions until you call G2. The outline lives on after G1, recording each
  revision; the path has no architecture doc, phase plan, product docs or lite form. Its five
  skills are `deliverable-requirements`, `deliverable-outline`, `deliverable-build`,
  `deliverable-review` and `deliverable-iterate`.
- `prototype-path`, for work whose first need is to find out what to build. `g0-open` opens a
  prototype from one question on a `proto-<topic>` branch, from a backlog row or before any
  design. Its requirements doc, in the topic's design folder, holds the question, what will count
  as learned enough and what is out. Each round is built with no plan and no review and ends on
  your direction, until a closing G1 locks the findings as a design doc on a `design-<topic>`
  branch cut from the main branch, carrying the topic's design folder and nothing else. The
  prototype's code never merges: the `proto-` branch stays, unmerged, as the record, and the
  gates refuse it. Its two skills are `prototype-requirements` and `prototype-round`; no preset
  composes it, so a project adds it by name.
- Paths: a pack can declare the path a piece of work takes after its requirements, with its
  stages, the G2 preflight items it runs and its review depth; the feature track declares
  `development`. A backlog row names its path as ``Path: `<path>`.`` before its Full or Lite
  mark: `g1-lock` shows each feature's proposed path beside its mark, a path you change at G0 is
  written into the row, and `validate` fails a row naming a path no composed pack supplies, or a
  Lite row naming any path but `development`. `harness.py doctor --paths` lists the paths your
  packs supply, and `--feature <feature>` or `--name <path>` reads one. `orient` proposes the
  skill for the stage a branch's STATUS line names, and `doctor` warns where that stage does not
  fit its path.
- A workspace hub session, the hub session of the project the `workspace` preset makes, runs
  upgrade rounds across your projects: it finds the projects behind the release, sends each one's
  hub session a `ROUND` request once you agree, and gathers their outcome lines into one report.
  Each project still upgrades in its own hub session, behind its own dry run and your word there,
  and the `upgrade` skill run over several projects applies only those whose hub session is not
  running, save its own.
- The trees contract every project carries ends on a map of eighteen acts in a branch's life,
  each with the one owner that does it, you, the hub session, a branch session or a workspace hub
  session, and what holds it.
- With `trees` filled, a call refused in a branch session, or to one of its agents, is never
  retried another way: the branch reports `BLOCKED` and puts its own stop, with one line for you
  to run with `!` in the hub terminal where the act has one. You answer `Hold`, or
  `Ran it in the hub`, or `Done another way` where there is no line, and the branch reads the
  effect from evidence before it goes on. The hub session relays one line to you pointing at the
  blocked session and logs the refusal, ruling nothing and taking no branch act; an agent reports
  a refused call on a `refused` line of its own.
- `scripts/hub.py scratch-clear` empties a project's `.scratch/`, keeping any directory whose hub
  write has not landed. A gate's close-out runs it in a project without trees, a hub session's
  own handoff runs it on the hub, keeping the new brief, and the hub session runs it on your
  word; a branch tree's `.scratch/` goes with the tree.
- `scripts/hub.py sweep-handoffs` deletes the old briefs piled up under the hub's
  `memory/handoffs/` in one commit, keeping any a branch's STATUS line still cites, and its
  commit message says how to read a removed file back. Your settings ask before it runs, and a
  gate's close-out deletes the brief its own branch cited.
- In a project with pack sources whose `trees` binding names release files, a merge into the main
  branch checks, last under the hub lock, that each pack the branch changed carries a
  version above the main branch's. A tie or a lower version is raised by the part the branch last
  raised, with no ruling; where the branch raised none, nothing merges and the session stops for
  you.
- Light lane: a fix that touches only your product docs is written by the agent your
  `product-docs` binding's *Reconciling agent* slot names, and only after your G2 acceptance of
  the work those pages record, quoted from the record or asked for then.

### Changed

- `upgrade`'s report names two kinds of binding slot per bindings file: on a `slots unfilled:`
  line, the slots still `TODO` in a section you answered only in part, which `doctor` also warns
  of as `UNFILLED`; and on a `slots to revisit:` line, each slot your project has filled whose
  shipped value a pack has revised since your last upgrade. `upgrade` rules on each slot to
  revisit: its stop shows the template's value beside yours and asks you, one slot at a time, to
  adopt it, merge it into yours or keep yours. An agent writes an adopted or merged value into
  your bindings file, and the skills that copy it are recomposed. `vc-git` declares its revised
  slots too, among them the branch procedure, which gains the prototype form and its carry, and
  the catch-up procedure.
- The doctor check that runs as a session starts waits at most 30 seconds for `harness.py doctor`.
  A check still running then gives one warning line in place of its report:
  `warn  DOCTOR  <script>  harness.py doctor timed out after 30 s with no report`.
- A `scripts/hub.py write` that meets the hub lock held now waits up to 60 seconds, not 10, for
  its release before it refuses.
- Each composed skill carries, per binding key it reads, only the slot lines it declares and any
  line your project added that no pack template has, with no interview line; a line you add
  reaches the skills that read its key at your next `upgrade`. `validate` and `doctor` fail a
  composed skill file that names a slot it did not declare, and `doctor --slots` lists the slots
  of whole keys that no composed skill names.
- `new-project` and `add-pack` recompose the project's skills after the binding interview and
  before `validate`, so the skills carry your answers from the start.
- In a project whose `trees` binding is filled, a branch is brought level with the main branch in
  its own tree before its review and again before its gate. A conflict there no longer stops for
  you: the agent that owns the file resolves it, unless it needs a new decision, the review
  covers what the catch-up brought, and the gate shows it to you. `scripts/hub.py level-check`
  reports whether a branch is behind, and every gate reads it. `upgrade` names the `trees`
  binding's *Catch-up procedure* slot to revisit where your line still says a conflict stops.
- A hub session no longer hands off at the context bound: it files what only its context holds
  and carries on, compacting through Claude Code's idle compaction and the `--autocompact` window
  the `session-launch` binding's *Hub session name* slot now offers for the hub's open command,
  which `upgrade` names to revisit where you filled it before. After a compaction it is told to
  re-read state from disk and invoke again any skill in flight. It hands off only on your word,
  and you open its successor. Branch sessions hand off as before.
- A handoff writes its brief into one fixed file of the tree the next session opens in,
  `.scratch/session-brief.md`, cleared first and replaced by the next handoff, and only after its
  records, the dated-note entry and the branch's STATUS line, have landed; the brief points at
  them and carries no rulings. Briefs are no longer written under the hub's `memory/handoffs/`.
  Only the hub session writes the hub's file: a branch session whose next session opens in the
  hub leaves a note instead.
- The write guard refuses a write of that file, or a `HANDOFF` line, unless the `handoff` skill
  ran in the session, and refuses a brief missing `## Objective`, `## Lane`, `## Context` or
  `## Next steps`, or the `read <date>, <branch>@<revision>` stamp that opens `## Context`.
- A fact a brief carries from a handoff, a note or a recon report is stamped with the time and the
  head it was read at, and the session or agent that reads the brief re-verifies it before acting
  on it.
- Every stop to you goes through AskUserQuestion, whose push reaches your phone: the stop-line
  hook blocks, once, a turn that ends on a stop waiting for you with no such question asked since
  your last prompt.
- When a successor's `STARTED` names the session it took over from, the hub session first waits,
  up to 300 seconds, for that session's child processes to end; one still running then stops
  nothing, and you hear one line naming it. The Claude Code CLI reference each project carries
  warns that reviving a session with any flag besides `--bg` and `--resume` starts a copy and
  leaves the session unrevived.
- When `close-tree` removes a tree it tells you one line: the tree removed and the branch kept,
  the branch's `FINISHED` detail, such as its merge commit, what the merge frees and what it
  leaves owed, and anything the hub session holds as waiting on that branch.
- A review's last check no longer runs your verification commands again where a green, full run
  on a clean tree already passed the same commit: it reuses that run's report and records the
  reuse. A moved commit, docs included, or a dirty tree runs them again. `upgrade` lists the
  version-control binding's *Base-revision reads* slot as one to revisit, and you rule on it
  there: adopt or merge the new read of the current commit to turn the reuse on, or keep your
  own, in which case the check runs as before.
- Budgets: a gate fails only a budget it can still trim, the architecture doc's body and STATUS,
  and puts that failure to you before its packet, one question per budget: Waive or Trim. A
  waiver is one line in the session's dated note, never a Deferred entry. A plan file over its
  budget no longer fails a gate: `doctor` warns, and `harness.py budget --plan <path>` shows its
  size while it is planned. STATUS is measured without its open branch entries, each held
  instead to the `board` binding's new *STATUS entry cap*, a warning only.
- The constitution holds only the rules every path shares; the development path's own steps and
  its lite allowance move to a reference its skills read at the start of each stage, so a session
  on another path or in the light lane no longer loads them.
- The `system-design-doc` skill's deliverable form holds the design's intent alone, its parts
  cut from it in the requirements of the path the backlog row names. Words you dictate for the
  whole go in the doc's `## Intent`; words for one part are kept verbatim in a recon file the doc
  cites until that path's requirements quote them.
- A new architecture doc carries a one-line pointer to the as-built charter, kept in the
  `architecture-doc` skill's references, in place of the charter's full text; a doc that already
  carries the text keeps it.

### Fixed

- A session launching its successor first removes the duplicates from PATH. Each launched
  session inherited its launcher's PATH and added to it, so over many handoffs PATH grew until
  `cmd.exe` read nothing past 8191 characters, the List command failed and the launch stopped.
- The hub session never stopped a predecessor revived or respawned after its successor started,
  since either resets a session's start time. Sessions at a tree are now ordered by their first
  start, the earlier of their transcript's first time and that start time.

### Removed

- The packs `art`, `audio`, `narrative`, `playtest` and `ui-ux`, which 1.1.1 shipped, are
  withdrawn from the public release. No pack the release ships requires any of them and no preset
  it ships names them, so a project that composed none of them updates from 1.1.1 by the README's
  usual steps: check out the newer tag in the clone, then `upgrade --dry-run`, then `upgrade`. A
  project that composed any of them cannot move to 1.2.0: with the clone at `v1.2.0`, `upgrade`
  refuses with
  `upgrade: refused — manifest names pack <name>, which is not in the base`, and `doctor` and
  `validate` both fail with that same
  `manifest names pack <name>, which is not in the base` row. Such a project can keep its release
  clone at `v1.1.1`, without checking out `v1.2.0`, and its own composed files keep working as
  they did. 1.2.0 has no command that removes a pack from a project.
- "G2-lite" is retired as a gate name. Your close of light-lane work is G2, its class beside it:
  the `g2-lite` skill heads its question `G2 · light lane · <class>` and records the close as
  `G2 ACCEPTED (light lane · <class>, <date>)`. A close the classes binding delegates is a close
  by class, not a G2. The `g2-lite` skill keeps its name, and `g2-accept` refuses light-lane work,
  pointing to it.
- `harness.py close-class` no longer takes `--brief`: it reads a batch from the branch's STATUS
  block, and a call that still passes `--brief` is refused, which sends the close to your G2.

## 1.1.1

1.1.1 withdraws the Plastic SCM pack, `vc-plastic`, from the public release. Nothing else
changes: every other pack, preset, script and file is as in 1.1.0 apart from the version number.
No shipped pack requires `vc-plastic`, so a project that did not compose it updates from 1.1.0
by the README's usual steps: check out the newer tag in the clone, then `upgrade --dry-run`, then
`upgrade`, and nothing changes for it but the version number recorded in the project's manifest.

### Removed

- The Plastic SCM (Unity Version Control) pack, `vc-plastic`, which shipped in 1.1.0, is
  withdrawn from the public release. `vc-git` is unchanged and remains the version-control pack
  the release ships. A project that composed `vc-plastic` cannot move to 1.1.1: with the clone
  at `v1.1.1`, `upgrade` refuses with
  `upgrade: refused — manifest names pack vc-plastic, which is not in the base`, and `doctor`
  and `validate` both fail with that same
  `manifest names pack vc-plastic, which is not in the base` row. Such a project can keep its
  release clone at `v1.1.0`, without checking out `v1.1.1`: the 1.1.0 release stays published,
  its tag stays where it is, and the project's own composed files keep working as they did.
  1.1.1 has no command that removes a pack from a project.

## 1.1.0

1.1.0 is the harness's first public release. The entries below are what changed since 1.0.0, an
internal release that was never published, so they matter mostly to a reader comparing with that
version. A new user can start from the README.

### Added

- A stop-line hook checks how a turn ends while a skill is running: the session's last line must
  name why it stopped, as `Stop: <kind>`. A turn that ends mid-skill without one is sent back
  once; in plain conversation the hook stays silent.
- A context-bound hook: where the `session-launch` binding sets a *Context bound*, the hook adds a
  reminder after every tool call while the session's context is past it, and the session finishes
  the step in hand and hands off. It is a reminder only and refuses nothing.
- A write guard hook refuses a handoff brief written without the `handoff` skill, a direct edit of
  the main checkout's shared records where branches run in their own trees, and setting or
  editing a locked doc anywhere but on a `design-` branch.
- The rm fence, a hook on Bash calls that name `rm`: `rm` and `rmdir` run without a prompt only
  on targets inside the project, its `.scratch/`, the trees folder or the temp folders. A lone
  delete outside them asks first, one chained with other commands is denied, and a target it
  cannot read asks. A delete handed to a shell, `eval`, `xargs`, `ssh` or another runner counts
  too. Its known gaps are listed in the hooks reference each project carries.
- `harness.py automode` composes the Claude Code auto-mode entries your projects' packs ship,
  fills them from each project's bindings, and prints them with their difference from your
  user-level Claude Code settings; it writes nothing. `--apply`, which you run yourself outside
  Claude Code, replaces only the harness's own entries, and `doctor` warns, without failing, when
  they have drifted. The shipped entries let auto mode make and check in a sign-off's records when
  the ruling is yours, and take the side you ruled for one file in a catch-up merge stopped on a
  conflict.
- `scripts/hub.py write`, for projects whose `trees` binding runs each branch in its own working
  tree: it makes one record in the main checkout's shared state under a lock, commits exactly the
  paths it wrote and checks the commit holds what it wrote. A failure before the commit restores
  the paths it wrote and refuses; a commit that fails the check is kept, and the lock stays held
  for you to clear. `clear` shows and frees the lock, and `lock take` and `lock release` bracket a
  merge. It works on Git and on Plastic SCM, where `hub.py` refuses a non-ASCII main checkout
  before writing anything.
- Every skill step that records to that shared state now does it with one `hub.py write` call,
  and `write` gains `--record` to place a new record file and `--append` to add to a shared notes
  file. A refusal caused by a wrong argument prints a `correct:` line naming the argument to fix,
  and the session corrects it and runs the same record again, at most twice.
- Light lane: the `classes` binding's new *Delegated classes* slot lets a light-lane change close
  and merge without your G2-lite ruling, for the classes you name there. `harness.py close-class`
  resolves each close from its evidence and falls back to your ruling on bindings, settings,
  locked docs, an open review or a missing pre-sign-off check. Each such close is listed for you
  at your next sign-off.
- The `trees` binding gains a *Release files* slot, `none` by default, naming files every branch
  changes because they ship, such as version lines and a changelog. `g0-open` and `tackle-issue`
  set overlaps on those files aside and still show every other overlap.
- Composing a project now writes allow rules into `.claude/settings.json` for the read commands of
  `scripts/harness.py` and `scripts/hub.py` in your release clone and for `hub.py write`, and adds
  the trees folder and the main checkout to the directories Claude Code may reach. A slot it
  cannot read is reported, never refused.
- `handoff` names the session it hands off from and launches the next one; once the new session
  starts, the old one is stopped.
- `doctor` and `validate` warn when a composed skill's copy of your bindings no longer matches
  your bindings files, and the `upgrade` skill names the recompose that brings it back in line.
- Plastic SCM (`vc-plastic`): `clean-read.py`, a read-only status read that leaves out files whose
  bytes are unchanged and recovers a changed file's real name from `cm`'s garbled print of a
  non-ASCII name; `tree-remove.py`, which removes only a listed, clean workspace under the trees
  folder, even past the Windows path-length limit, and reports what it did; and allow rules for
  routine `cm` reads, `cm add` and `cm ci`, with an ask on a real `cm merge`.

### Changed

- The harness starts Python as `py`, never `py -3` or `python3`, so a machine whose `python3` is
  only the Microsoft Store alias still runs every hook. Every hook command, generated allow rule
  and the Git pre-commit shim use `py`; `--install` replaces an old shim. `upgrade` and its dry run
  list each line of your bindings and `CLAUDE.md` that still starts Python as `python3`, editing
  none of them.
- Each sign-off is put to you once. At G0, `g0-open` asks one scope question, with the story,
  track and lane shown as defaults you can change. At G2, `g2-accept` shows the audit, the checks
  only you can make and its side rulings together, and "Accept, but fix X" fixes, re-checks and
  merges without asking again unless the re-check is worse. An early word at G1, G2 or G2-lite
  stands once the checks pass.
- `g0-open` opens a feature only when it names its locked design doc and backlog row, or a locked
  design doc names it; otherwise it stops and offers a design topic. At each G2, `g2-accept` moves
  the feature's architecture and requirements docs to `status: accepted`.
- `phase-pickup` writes one plan per phase through the `architect` agent, never in Claude Code
  plan mode. It compares the plan with its build-plan row by files, scope and split, takes a
  differing plan and says so, and stops for your ruling only on work no row or requirement
  covers, a needed change to the architecture, a validator finding that conflicts with canon or
  changes the plan's scope, or a missing `plan-validator`.
- `plan-validator` checks a plan against the requirements, the architecture doc's decision
  register and the `code-mapper` report instead of sweeping the source itself, and runs its
  narrow check wherever the plan matched its row and declares no hazards. `implement` escalates a
  build loop that failed to the `debugger` and `architect` agents.
- Architecture docs: the template's component and flow sections become one `## Seams` section,
  and `## As-built deltas` entries are a few lines each; docs in the old shape are still read.
  `architecture-doc` puts the contradictions it finds and the phase breakdown to you in one
  question, the last stop before G2.
- Code the harness writes in your project carries no comment or docstring beyond a file's header
  block. Existing ones are removed only inside the definitions a plan edits, and the review's
  conventions angle checks it. `validate` on the harness itself fails any comment or docstring in
  its own code.
- Agents start without the project `CLAUDE.md`: every agent sets `omitClaudeMd: true`, `validate`
  fails one that does not, and briefs carry the project's rules in a `Project rules` field. The
  agent guard also refuses a dispatch made by an agent, and a dispatch to an agent that can
  write or run commands whose prompt names no brief file under `.scratch/`.
- `design-track` is composed into every project, whatever the preset. `doctor` and `validate`
  refuse a `process-docs` *Design docs* slot that is missing, `TODO` or `none`, and `upgrade` asks
  you for it.
- `new-project` (`workspace`) asks about tooling only, leaves content questions to the first
  session, records your answer for each binding slot, and ends at a handoff whose first step is
  `g0-open`. A slot you did not answer is left unfilled, never guessed.
- `doctor`'s size checks on architecture docs and plan files count open features only, and its
  STATUS line-length check reads its cap from the `board` binding: 200 characters while the slot
  is unanswered, no cap under `none`.
- Permissions: core now also allows `date`, `basename`, `dirname`, `od`, `sha256sum`, `seq`,
  `test`, `cygpath`, `realpath`, `sed -n`, `WebSearch` and `claude --background`, asks on in-place
  `sed -n` and the `claude` flags that widen settings, and denies `claude`'s bypass flags. `vc-git`
  allows the routine git writes and asks on `git push` and the forced `switch` form; `git branch`
  is allowed only in its exact listing forms, and its delete and force forms ask.
- `close-tree` stops at a step whose tool call is refused by permission or policy, keeps the tree,
  names the step and the refusal, and retries nothing. `review-pr` stops before it posts.

### Fixed

- `scaffold` and `scaffold --adopt` no longer crash when the release clone is on another drive
  than the project: the clone's absolute path is recorded, which ties that project to its
  machine. A clone on the same drive is still recorded relative, and one that cannot be recorded,
  such as a network path or a drive root, is refused with nothing written.
- `upgrade` repairs a locked copy's stale stored hash, and no longer reports or rewrites a
  `.claude/harness.json` that differs only in line endings. Composing skips Python bytecode in a
  pack, and `upgrade` drops a bytecode file's record, reporting it and leaving the file on disk.
  `add` writes the composed settings over an unmodified `.claude/settings.json`.
- `doctor` names a filled required binding section that lacks a template slot, and `validate`
  names a bindings file it cannot read instead of printing a traceback. A `trees` binding
  answered `- none — <reason>` now reads as absent everywhere, as `validate` reads it.
- Hooks: a deeply nested JSON input gets the hook's malformed-input answer instead of a crash that
  let the call through; a manifest that is not UTF-8 or nests too deeply is reported as invalid
  JSON; the session-start hook finds the release clone from a branch tree as `harness.py` does.
  In a checkout from before the harness the guards stay silent, while a project whose manifest is
  present and a hook script missing fails closed.
- `hub.py status line` finds a STATUS entry by its bare branch name, as the skills say, and the
  Git `tree-remove.py` runs git with `core.longpaths` on.

### Removed

- The core settings template's asks on `rm` and `rmdir`, now the rm fence's job, and the
  `Bash(find:*)` and bare `sed` allow rules.
- The `vc-git` and `vc-plastic` hook for creating a writer's tree is no longer registered while
  writer trees are not in use, and `implement` refuses its parallel-writer path meanwhile.
