# Upgrade the harness

A machine's harness plugins come from the `harness-base` marketplace, a copy of the harness on your disk (see [Set up a machine](machine.md)). An upgrade moves three things, in this order: that copy, then the installed plugins, then each project's copy of the kernel. Each step reads what the one before it left, so take them in order.

## 1. Update the marketplace copy

Run `git pull` in the copy, then have Claude Code read the marketplace again:

```sh
claude plugin marketplace update harness-base
```

That second command updates a marketplace from its source; for a copy added by its path, as the README's install lines add it, the `git pull` is what moves the copy.

**Left undone.** At a session's start in a harness project, the release check (see [Hooks and the doctor](hooks.md)) says `harness release check: <tag> is out; this marketplace clone holds <tag>.`, or `no release` in place of the second tag, and names the two update commands. It counts only tags of the form `v<major>.<minor>.<patch>` on the copy's git remote, and asks that remote at most once a day. It says nothing when the copy is not a git checkout of its own, when it has no remote, when the remote does not answer within a few seconds, or when the copy is a shallow clone whose head is not a release tag. The doctor does not report this step: it compares the installed plugins with the copy, and both are still the old version.

## 2. Update the plugins

Update `harness`, then each domain plugin the project uses, such as `harness-plastic`:

```sh
claude plugin update harness@harness-base
claude plugin update harness-plastic@harness-base
```

Run them from the project's folder when the plugins are installed for the project, as the fallback lines in [Install the plugins for the project](migrate.md#install-the-plugins-for-the-project) install them with `--scope project`. `claude plugin update` finds the scope itself, and `--scope` names it when you want to say which. An update applies from the next session, so start a new one.

**Left undone.** At a session's start the doctor says `harness doctor: the harness plugin is at <old> and its marketplace harness-base holds <new>.` and gives the update as its fix, ending with "then start a new session". It says the same of each `harness-` domain plugin your settings enable. It compares the plugins' version numbers, so it is silent when the copy changed but the plugin's version did not.

## 3. Refresh each project

In each project, run the `kernel` call from the project's folder (or pass `--project <folder>`):

```sh
py "<path to your clone>/plugins/harness/scripts/kernel.py"
```

It rewrites the project's kernel copy, `.claude/rules/CONSTITUTION.md`, from the plugin's page, and removes from the project's `.claude/settings.json` each permission rule the harness has retired from its templates, naming each one it removes. On Windows it also adds, beside each allow rule that runs a script as `python3 "<folder>/scripts/<role>.py"`, the same rule with `py`, naming each one it adds, since the harness starts Python as `py` there. It adds them only when run on Windows, so each Windows user of a shared project runs it once too. `kernel.py --check` writes nothing and exits 1 when the copy is absent or differs.

In a git project, install the pre-commit check again too. The installed hook records the plugin's version and the path of the check it runs, so an update leaves it stale. Install it from the installed plugin's folder, which Claude Code keeps in its config folder, such as `~/.claude/plugins/cache/harness-base/harness/<version>/`; the doctor's line names it in full:

```sh
py "<installed plugin folder>/scripts/precommit.py" --install
```

Installed from the copy instead, the hook names the copy's path, and the doctor at a session's start, which runs from the installed plugin, still calls it stale.

A project upgraded from 2.0.x runs the record migration once, with `harness` 0.6.1 or later, so a project still on 2.0.x goes straight to 2.1.1 and skips 2.1.0's, which could write false landed records on a later run or in a fresh clone. A project already migrated with 2.1.0 does not run it again; it skips the migration and takes the steps above. The migration runs after the plugin update and before any other harness call, from the project's main checkout, on the machine where its main session ran, while no landing runs. A project with nothing to migrate gets `migrate-records: no change: every work already has its record`:

```sh
py "<installed plugin folder>/scripts/migrate_records.py"
```

It gives each 2.x STATUS started line, each queued work and each landed work the main session has not yet handled a record with an id of its own, takes each item `taken <name>` under the id, and rekeys the machine's queue and build count by id. It infers each work's stage and state once: a work with a build contract beside its trail is a build, and a forge work whose trail ends in its pull request's report row carries that pull request. It rewrites no trail, refuses while a landing is under way, and a later run changes nothing, even after works have closed: a work whose trail's G0 row carries an id never gets a record from it, and a landing from before ids gets one only on a project not yet migrated. Even then it gets one only where nothing shows it handled and this machine holds the 2.x store of the landings the main session handled, a store that stays on the machine and does not travel with a clone, and only if the landing is newer than the newest handling that store holds. A landing the 2.x close filed follow-ups for, or closed items for, gets none. So run the migration on the machine where the project's main session ran. Until it runs, the harness's calls refuse the old lines and name it, and so does the doctor.

To tell whether a project is already migrated, look in its dated notes for an entry headed `# <day> - migrate-records - the work records`, which the migration writes with its STATUS change. A project migrated with `harness` 0.6.0 has no such entry; on git its main branch holds the commit `memory: migrate the work records to ids` instead. A run on a migrated project prints `migrate-records: no change: every work already has its record`, or `migrate-records: no change: no record for the <n> landings named above` when it names landings as below. Where the run cannot tell whether a close handled a landing from before ids, it writes no record for it and prints `migrate-records: <work>: landed at <change> before ids, but <why>, so whether a close handled it cannot be told: no record; if none did, handle its landing note by hand`. The why is `STATUS has held records since`, as on a Plastic SCM project migrated with 0.6.0; `this machine holds no 2.x store of the landings its main session handled`, as in a fresh clone; or `it is older than the newest landing this machine's 2.x store holds as handled`, as for a work closed on another machine.

**Left undone.** The doctor says the kernel copy differs from the plugin's page, with the `kernel` call as its fix. It says so only when the release changed the kernel page. Nothing reports a retired permission rule still in the project's settings. In a git project the doctor also says the pre-commit secret check is stale, with the install line as its fix.

## Check it

Start a new session in each project: the doctor runs at its start and prints nothing when all is well. To run it by hand, from the project's folder, use the installed plugin's folder, as for the pre-commit check:

```sh
py "<installed plugin folder>/scripts/doctor.py"
```

It prints `doctor: PASS` when nothing is left. Otherwise each line names a gap and its fix, including a `CLAUDE.md` section or slot that the new release asks for and the project does not hold yet. Run from the copy instead, it compares no plugin versions and calls a pre-commit check installed from the plugin's folder stale. The machine report, `machine.py` (see [Set up a machine](machine.md#read-the-machine-report)), shows when a release has moved pstack's pin. Moving pstack to it is yours (see [What only you do](human-acts.md#acts-outside-the-path)).
