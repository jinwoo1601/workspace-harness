# Set up a machine

You set up a machine once. Every project on it then uses the same installed plugins, and moving the machine to a new harness version moves all of its projects together.

## Add the two marketplaces

The harness comes from one marketplace, `harness-base`, which is a copy of this repository on your disk. pstack, the builder for code, comes from its own marketplace, `cursor-plugins`, added at the commit the harness is pinned to. The [README's install lines](../../README.md#install) add both.

The pin is the harness's choice, held in the `PSTACK_PIN` and `PSTACK_SOURCE` values of [`plugins/harness/scripts/project.py`](../../plugins/harness/scripts/project.py). The machine report shows when the installed pstack differs from it. [What only you do](human-acts.md#acts-outside-the-path) says who moves it.

## Install the plugins

Install `harness` and `pstack` for your user, as the README shows. That makes `/harness:new-project` available in any folder. Outside a harness project, the `harness` plugin's hooks print nothing but the platform check (see [Hooks and the doctor](hooks.md)).

The domain plugins are not installed for the whole machine. Each project enables the ones it uses in its own `.claude/settings.json`, which `scaffold` or `migrate` writes, and they load when a session opens in the project's folder. [Move an old project](migrate.md#install-the-plugins-for-the-project) gives the `--scope project` lines for a session that does not load them. [The domain plugins](domain-plugins.md) says what each one adds.

## Set pstack's models once

pstack picks a model for each of its roles from a model file in Claude Code's config folder. Its setup skill, `/pstack:setup-pstack`, writes that file. Run the skill once per machine and choose a budget. A build session's own model and effort come from the project's `Build session` line instead (see [Start a project](new-project.md)), or from the model you name for that work when you open it.

## Set up auto mode

Builds run in the background in auto mode, where a classifier refusal reaches no one. Once per machine, run `/auto-mode-setup` and add the harness's lines, as [Auto-mode setup](automode.md) says, so the classifier knows the harness's routine calls. `/harness:new-project` offers the page; the edit is yours.

## Cap the builds

You can cap how many work sessions run at once on the machine, across all its projects. Set the environment variable `HARNESS_BUILD_CAP` to a whole number of at least 1 in your user settings, `~/.claude/settings.json`:

```json
{ "env": { "HARNESS_BUILD_CAP": "5" } }
```

Absent or empty, there is no cap. Any other value makes `start` and `launch` refuse, naming it. At the cap they queue the work instead of starting it, in one queue for the whole machine, `queue.json` in the slots folder (`~/.harness-slots`, or `HARNESS_SLOTS_DIR`), oldest first. A freed place is owed to the oldest eligible queued work, whatever its project. A work is eligible while its project has a live main session and it is not held over a setting. The calls keep that order themselves: a start queues, even with a place free, while older eligible works are owed the free places. Each project's main session registers itself by running `state` at its main checkout as it is taken up. Its tick's `revive` and each `FINISHED`'s `report` start only that project's own works that `state` marks `launchable`. A project whose main session is gone has its works skipped, not lost: they keep their place in line for when it returns. [The main session](main-session.md#the-build-cap) explains the order, held works and the marks. The setting is yours to make: no call or skill edits your settings.

## Read the machine report

The `machine` call reports the setup and writes nothing:

```sh
py "<path to your clone>/plugins/harness/scripts/machine.py"
```

It prints one line for each of four things: the `harness-base` marketplace, the `cursor-plugins` marketplace, pstack against its pin, and pstack's model file. Each line says `ok`, `missing` or `mismatch`. A line that is not `ok` ends with the command or skill that fixes it. When the `harness-base` marketplace is a local clone, one more `ok new-project folder` line names `<clone>/<Name>`, the folder `/harness:new-project` offers for a new project. The last line is `machine: ready` with exit code 0, or `machine: N to fix` with exit code 1. If Claude Code's CLI is not found or cannot list its plugins, the last line is a `machine: refused:` line naming why, with exit code 1.

`/harness:new-project` shows the same report first. Step 1 of that skill says when it may run a fix.
