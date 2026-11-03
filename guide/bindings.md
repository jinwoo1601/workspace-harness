# Bindings

How to fit the harness to your project's tools through its bindings: what a binding is, how to read and edit your own, and the interview that fills them.

The harness knows nothing about your project's tools until you tell it. Each answer you give is held in a binding, and every skill and agent reads its bindings rather than guessing.

## What a binding is

A binding is one key, such as `vc` for version control or `verification` for the commands that check your work, with a slot for each thing that key needs to know. The `vc` key, for example, says which version-control system the project uses, how a branch is made, how changes are checked in and merged, and how the working tree is recorded before an upgrade.

The rule is bindings, never improvisation: a skill or agent that needs a binding and finds none stops and says so.

## Required and optional keys

Three keys every project fills: `process-docs`, where design docs, feature docs and phase plans live and how large some of them may grow; `vc`; and `verification`. A pack you add may declare more. `validate` and `doctor` check each required key and fail, naming the key and its file, while the key has no section ("has no section in"), its section is empty or holds `TODO` anywhere ("is still TODO in"), or its file cannot be read ("cannot be read").

Other keys are optional: `validate` does not fail without them, and `doctor` only warns, without failing, where a section of one answers some slots and leaves others at `TODO`. A skill that needs one may stop until it is filled, as the `release` skill does. Two optional keys each switch on whole behaviours:

- `trees`: running branches in their own working trees, several at once, from a hub. Without it, every branch runs in the one checkout, one active branch at a time, its writers one after another. See [Parallel work](parallel-work.md).
- `session-launch`: your session starting the next session itself at a handoff, naming the hub session the others report to, listing and stopping running sessions, and the context bound past which a long session hands off. Without it, you open each session yourself. See [Sessions](sessions.md).

Each of the two is off while its section is missing, empty, holds `TODO` anywhere, or answers `none`, and while off it never stops anything: the skill takes its path for that case. Once you fill one, a missing slot can matter. A filled `trees` section that lacks a slot the step in hand needs stops that step and names the slot, save the slot naming release files, which never stops one. A filled `session-launch` section that lacks such a slot, or answers it `none`, sends that step to its plainer path and names the slot, and never stops it.

## Reading your own

Your bindings live in your project's `.claude/bindings/` folder: one file for each pack that fills keys, named after it, and `core.md` for the harness's own keys. Where a pack fills one of those, that pack's file holds the answer. In each file:

- each key is a `##` heading with its name;
- the line after it is a comment holding the interview's question for that key;
- then one line per slot, as `- Slot: answer`.

A slot that still reads `TODO` is unanswered. When a pack you add takes over a key from `core.md`, the `add-pack` skill tells you the key is re-pointed: the old section no longer counts, and your answer has to live in the new pack's file.

## The interview that fills them

You answer; an agent writes the file. The interview runs:

- when a project is made through the `new-project` skill, for the required keys the scaffold lists;
- when a pack is added through the `add-pack` skill, which agrees the pack and its keys' answers with you before anything is written;
- when part of a project is split off through the `split-project` skill, for the keys the child fills itself;
- after an upgrade, through the `upgrade` skill, where the release added keys or needs where your design docs live or the form your paths are written in.

Every answer is yours. Your session may propose a default; it counts only when you take it. A slot you leave unanswered stays unfilled, never guessed. If you made the project with the scaffold command instead, it prints a `bindings to fill:` line naming each file and key: fill those slots yourself.

## Changing an answer

Edit the slot's line, or tell your session what to change. Then have your session run `validate`. Some skills carry a copy of the bindings sections they read; after you change one, `validate` and `doctor` warn that the copy differs from your bindings and name the fix, an upgrade, which runs behind its dry run as any upgrade does: see [Upgrading](upgrading.md).

Next: [Upgrading](upgrading.md)

Index: [Guide](README.md)
