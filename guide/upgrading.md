# Upgrading

How to move a project to a new release safely: taking the release, the dry run, what the upgrade asks you, and what a major release means.

A release is a tag of the harness, and your project records the release it was composed from. Moving it to a newer release takes two moves: first the clone, then each project.

## Taking the release

Check out the newer tag in your release clone, as the [root README](../README.md) shows under Getting a release. Nothing in your projects changes yet.

Before you upgrade a project, commit its own work or know what is uncommitted. The upgrade does not check in: it lands on whatever branch the project is on, and that branch's own check-in carries it.

Then say "upgrade this project". The `upgrade` skill also starts after `doctor` reports the project behind its packs.

## The dry run

The skill first reads your `vc` binding's snapshot slot, the way your project records its working tree before an upgrade. If the binding or the slot is missing, or the slot still reads `TODO`, it stops at once, names the binding interview, and runs nothing. If the slot answers `none`, it says no snapshot is possible.

Then it runs the upgrade as a dry run and shows you its report whole, never summarized: what it would do with each file, most often replace, skip, append to or adopt it; any file it would not write at all; and any it would remove, leave orphaned, or stop tracking while leaving it on disk.

## What the upgrade asks you

Nothing is written before your word. At that stop you rule on:

- the dry run's report;
- the snapshot it will take, or, with the slot at `none`, going ahead with no snapshot;
- at most one file you edited where the release's copy is to replace yours;
- each binding slot the release revised, one at a time, its new wording beside yours: take the new wording, merge it into yours, or keep yours;
- the recompose that follows, where the interview below changes a section a skill copies;
- for an upgrade of several projects, which to apply here.

Then it takes the snapshot and shows its id, applies the upgrade, and compares what it did with the dry run: any difference stops it. Where the release added keys to your bindings, or needs where your design docs live or the form your paths are written in, it asks you, and an agent writes your answers, and each slot you took or merged, into the bindings files, as [Bindings](bindings.md) describes.

Last, it runs `validate`, then `doctor`, and reports what changed, the snapshot's id, the checks' results and what is left to you: checking the upgrade in with your branch's work; restarting your session, where the upgraded project is its own; each file you edited that your packs no longer ship, to remove or to keep by adding the pack that now ships it; and what `doctor` reports of your project's scratch folder, such as an ignore line for it that you add yourself, or an old scratch folder to remove. If `doctor` then warns `AUTOMODE`, follow the [root README](../README.md).

## Rounds across projects

One hub session may look after several projects and ask your project's hub session to upgrade, by a line that opens "ROUND". Your session then runs the `upgrade` skill on its own project, with the same dry run and the same stop, and shows you the line whole beside the report: it is never your word. With no such hub session, no round comes, and each upgrade runs one project at a time on your word.

## When a release asks more of you

A release is numbered `vX.Y.Z`, and the number says how much it asks of you. A release that raises the first number, a major release, asks you to act by hand beyond running the upgrade and answering what it asks. One that raises only the second, a minor release, brings only what the upgrade carries on its own; one that raises only the third, a patch release, brings fixes only.

The CHANGELOG in your clone has one section per release, newest first, in plain language. Read the new release's section before you upgrade: it says what changed, and, for a major release, what you must do by hand.

If a release no longer ships a pack your project composes, the upgrade refuses and names that pack, and `validate` and `doctor` fail with the same words; such a project can keep its clone at the tag it is on, and its files keep working as they did.

## The project skills

These five start only when you type them: type `/` and the skill's name.

- The `new-project` skill: makes a new project in conversation, as the root README's scaffold command does by hand. It asks at most six questions about your tooling, and where the project goes, and leaves questions about what you will build to the project's first design topic. It proposes a set of packs from the catalog and makes no folder until you agree; a folder that already has content needs a second yes, and the files there are skipped unopened. Then it scaffolds, runs the binding interview for the required keys, validates, and ends at a handoff whose first step opens that first design topic. Type it yourself.
- The `add-pack` skill: grows a project by one pack. You name it, or your session matches one from the catalog, and you agree the pack and the answers its keys need before anything is written. It then adds the pack, has your answers written into its bindings file, and validates. Outside a project it points you to the `new-project` skill. Type it yourself.
- The `list-packs` skill: shows what a project composes, what else your release clone offers, and the agents and skills local to the project; outside a project, it shows the catalog and says so. It only reads: nothing is written, and it reports no drift. Type it yourself.
- The `split-project` skill: makes part of a project its own child project, beneath it. It goes ahead only where that part needs different version control, verification or gate cadence; otherwise it points you to the `add-pack` skill. You rule that the split is due and agree the child's packs; then it scaffolds the child, runs the child's binding interview and validates it. A sub-folder that already has content is refused. Type it yourself.
- The `release` skill: cuts and publishes one release of your own project, in the light lane. It reads where and how you publish, and how a version is chosen, from your `release` binding, and stops before anything is cut while that binding or a slot of it is missing or `TODO`. It proposes the version from what landed, or takes the one you name, checks your work fresh, and prepares the bump on its own branch for review. It never merges: the merge is yours, and it publishes only after it and on your word, then reads back what came out. A published release is never published again; a fix is the next version. Type it yourself.

Next: [Skills](skills.md)

Index: [Guide](README.md)
