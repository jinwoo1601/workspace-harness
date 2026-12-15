# The harness guide

This guide is for the person who runs projects on the harness. Each page explains one part of how the work moves and links to where its rule lives. The guide holds no rule of its own. The rules are in three places:

- [The kernel page](../../plugins/harness/kernel/CONSTITUTION.md), ten numbered rules that every project loads. The pages cite them as "kernel rule N".
- The skills under [`plugins/harness/skills/`](../../plugins/harness/skills/), each one a `SKILL.md` that a session runs, such as `/harness:g0-open`.
- The calls under [`plugins/harness/scripts/`](../../plugins/harness/scripts/). Each call is a Python script that does one mechanical job, and `--help` prints its options. The folder also holds the shared modules `common.py`, `hooklib.py` and `project.py`, the version-control seam `vc.py` with its git side `vc_git.py`, and the scripts the plugin's hooks run (see [Hooks and the doctor](hooks.md)).

When a page and its source disagree, the source is right. Where a page cites the harness-refactor design, that design doc is in the harness's source repository, not in the release.

## Pages, in the order a project meets them

1. [Set up a machine](machine.md): the marketplaces, the plugins, pstack and the machine report.
2. [Start a project](new-project.md): `/harness:new-project` for a new folder, the four `CLAUDE.md` sections and the hold-list.
3. [Move an old project](migrate.md): the migration plan, the apply step and its undo archive.
4. [Upgrade the harness](upgrade.md): the marketplace copy, the plugins, then the `kernel` call in each project.
5. [The one path](path.md): G0, explore, design, requirements, small work, G2 as evidence, and the look-list.
6. [The build](build.md): the contract, the builder, the launch, the trail and the landing note.
7. [Landing](landing.md): the landing call and the local, forge and none rules.
8. [The main session](main-session.md): `/harness:main`, a build's lines, the tick and the project's memory.
9. [Reach a work's session](sessions.md): where to type a lock word, answer a prompt or rule on a `BLOCKED` build.
10. [Parallel work](parallel.md): trees, one writer per tree, the landing locks, the heavy-run cap and Unity project slots.
11. [Hooks and the doctor](hooks.md): what each hook guards and what the doctor reports.
12. [Work that is not code](non-development.md): made things, proofs and the look-list.
13. [The domain plugins](domain-plugins.md): Plastic SCM, and Unity's project slot from the base repository.
14. [What only you do](human-acts.md): the acts that wait for your word.
15. [When things stop](stops.md): a blocked build, a stalled session, a refused landing, a broken pstack.
16. [Changing the harness](changing.md): the foundation doc and how the kernel changes.
17. [Auto-mode setup](automode.md): `/auto-mode-setup` and the harness's own `autoMode` lines, which keep the classifier from refusing its routine calls.

## Where each kernel rule is explained

| Kernel rule | Page |
|---|---|
| 1, docs | [The one path](path.md), [The build](build.md) |
| 2, gates | [The one path](path.md) |
| 3, exploring | [The one path](path.md) |
| 4, the build | [The build](build.md) |
| 5, landing | [Landing](landing.md) |
| 6, the human's acts | [What only you do](human-acts.md) |
| 7, parallel work | [Parallel work](parallel.md) |
| 8, the main session and memory | [The main session](main-session.md) |
| 9, conduct | [When things stop](stops.md) |
| 10, amending | [Changing the harness](changing.md) |
