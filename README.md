# Harness

## What it is

The harness is a set of Claude Code plugins for one person who runs projects with Claude Code and wants the work built without sitting beside it. You say what the work is and you lock the documents that say what must hold. A builder session then builds, proves and lands the work on its own, and a main session tells you what landed and what is stuck. Every project on the harness carries the same one-page rule set, four short sections of its own facts in its `CLAUDE.md`, and the plugins it enables.

## The one path

All work runs on one path. The stages in brackets are yours to use or skip.

```text
G0 -> [explore] -> [design -> G1] -> [requirements -> G1] -> build -> land
```

- **G0.** You name the work in the main session. The session proposes where it enters and whether it is code, and you confirm. Work from a locked design gets no proposal and enters at requirements (kernel rule 2).
- **Explore.** You iterate with Claude Code in the work's own tree until you know what you want. Nothing runs unattended there. It ends as a build does, with one line to the main session: `FINISHED` when it lands as it stands or when you drop it, `BLOCKED` at a dead end. Under the local landing rule, the landing call writes every landed work's `FINISHED` report row, so the main session's tick closes a landed work whose line never came.
- **Design and requirements.** A session drafts the doc with you. G1 is your lock, and only your word gives it (kernel rule 2). A locked design is broken into pieces of work. A locked requirements doc becomes the build's contract.
- **Build and land.** After you lock the requirements, the build runs without you (kernel rule 4). A builder session starts in the work's own tree, builds the work, proves each acceptance criterion by the proof it names (a run, an independent agent's verdict, or you), gets a verdict on the whole from an agent that did not write it, and has the project's full check run on the tree it lands (under the local rule the landing call runs it), or under the forge rule opens its pull request. It tells the main session `BUILDING` when it starts, so the main session watches it, and at its end it reports one line, `FINISHED` or `BLOCKED`. pstack builds code; bare Claude Code builds everything else.
- **Small work.** A fix or a maintenance change can go straight to build, with no requirements doc. Step 1 of `/harness:g0-open` and kernel rule 4 say what stands in for one.
- **G2 is evidence, not a meeting** (kernel rule 2). The work is accepted when every criterion is proven. A landing waits for you in two cases only: a criterion is on the project's hold-list, a line in its `CLAUDE.md` naming what only you can judge; or the work came from explore with no locked criteria, so your word accepts it. Separately, a project that lands by pull request and names a person in its `Who merges` line leaves the merge to that person (see [Landing](docs/guide/landing.md#the-forge-rule)). Anything else you might want to see goes on a look-list in the landing note, for you to open when you choose.

## Install

A machine needs Claude Code's CLI, Python 3, git for any project that uses it, and Git Bash on Windows. On Windows, install Python 3 from python.org with its `py` launcher: the harness starts Python as `py` there, and never as `python3`, which on Windows is often only the Microsoft Store's stub. On macOS and Linux it starts Python as `python3`, so put `python3` in place of `py` in the commands this README and the guide show. Native Windows is proven. macOS and Linux are not yet proven.

Put a copy of this repository on your machine. It is the `harness-base` marketplace. Then run these lines, with your copy's path in place of the placeholder:

```sh
claude plugin marketplace add "<path to your clone>"
claude plugin install harness@harness-base
claude plugin marketplace add cursor/plugins#4dd1d05818d19792e7cd6e818f1667f95f7e1dbe
claude plugin install pstack@cursor-plugins
```

The third line adds pstack's own marketplace at the commit the harness is pinned to. Next, run `/pstack:setup-pstack` once in any Claude Code session to write pstack's model file. Then check the machine:

```sh
py "<path to your clone>/plugins/harness/scripts/machine.py"
```

That report writes nothing. A line marked `missing` or `mismatch` ends with its fix, a command or a skill, and its last line reads `machine: ready` when nothing is left to fix.

The domain plugin `harness-plastic` is chosen per project. `/harness:new-project` asks whether a project uses it, and a new project's settings enable it.

## Start a project

Open Claude Code and run `/harness:new-project`. It shows the machine report first and then asks for the project's folder:

- For a new, empty folder, it asks the project's facts, whether it uses the domain plugin and whether it builds code. Once you agree to every answer, the `scaffold` call writes the project.
- A folder that already holds files but never ran the harness is not served yet: `scaffold` refuses it.
- For a project on the old 1.x harness, it plans the move with the `migrate` call, shows what goes and what stays, and applies the move only on your word, after writing an undo archive.

The project's settings declare its marketplaces and enable its plugins, so they load when a session opens in its folder. The call prints an install line only for a step those settings do not cover. If a session there does not load the plugins, [the guide's migration page](docs/guide/migrate.md#install-the-plugins-for-the-project) gives the lines to run. Open Claude Code in the project's folder and type `/harness:main`: that makes the session the project's main session, and nothing else does, opening Claude Code included. Begin each main session that way, at the project's main checkout ([The main session](docs/guide/main-session.md#begin-with-harnessmain)). Name your first piece of work to it and the path starts at G0.

## The principles

These are the tests a change to the harness itself must pass, most important first. The [foundation doc](docs/foundation.md) explains each one.

1. Bare Claude Code is the baseline.
2. Standardise the contract, not the builder.
3. Single source of truth.
4. Every rule names its enforcer and its cost; defaults lean light.
5. Skills orchestrate, agents execute.
6. Deterministic where mechanical, intelligent where judgmental.
7. The constitution says what, `CLAUDE.md` says how, plugins say who.
8. A project's facts are stated, never improvised.
9. Composition over variants.
10. Self-sufficient handoffs.
11. Least privilege is structural.

## Read next

- [The guide](docs/guide/README.md) explains each part of the path and points to the rule, skill or call that holds it.
- [Upgrade the harness](docs/guide/upgrade.md) gives a new release's steps in order: the marketplace copy, the plugins, then each project.
- [The kernel page](plugins/harness/kernel/CONSTITUTION.md) is the one page of rules every project loads.
- [The foundation doc](docs/foundation.md) is for anyone changing the harness itself.
- [CHANGELOG.md](CHANGELOG.md) lists each change, newest first.
- The 1.x harness (`core/`, `packs/`, the old scripts in `scripts/` and the reference in `docs/wiki/`) was removed at 2.0.0 and is not part of this release.
