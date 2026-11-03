# Skills

Where to find the words that start each skill the release ships, grouped by what you are doing.

Say the words in quotes, or reach the moment a line names, and your session starts the skill. Where a line says "type it yourself", type `/` and the skill's name: the words alone do not start it.

## Sessions

Explained in [Sessions](sessions.md).

- The `orient` skill: says where things stand in three lines and names the next skill. Starts on "where are we", or at a session's start.
- The `handoff` skill: writes a focused handoff a cold session can start from. Starts on "write a handoff", or at a session's end.

## Design

Explained in [A first run](a-first-run.md).

- The `g0-open` skill: opens a design topic, a feature or a prototype at G0, agrees its scope and cuts its branch. Starts on "start a design topic", "open a new feature" or "open a prototype".
- The `system-design-doc` skill: writes a design doc, locked at G1, for a system or a deliverable, or settles a fork as a recorded decision. Starts when a design topic starts, or when a built system needs documenting.
- The `g1-lock` skill: locks a design at G1 on your ruling and breaks it into a feature backlog. Starts on "lock the design" or "ready for G1".

## Features

Explained in [A first run](a-first-run.md).

- The `feature-requirement-doc` skill: writes or revises a feature's requirements doc, its testable contract, after G1. Starts when a feature is picked off the locked design, or when you ask what belongs in requirements.
- The `architecture-doc` skill: writes, revises or reconciles to as built a feature's architecture doc, the seams between its components. Starts after the requirements doc, or to reconcile it before G2.
- The `phase-pickup` skill: plans one implementation phase, then persists and validates its plan. Starts on "pick up phase N", "start the next phase" or "resume the next phase".
- The `implement` skill: builds one phase whose plan is persisted and validated, or recorded unvalidated on your ruling, through a verification gate. Starts on "implement phase N" once that plan is persisted.
- The `g2-accept` skill: takes a feature through G2 on your ruling, then its product docs, merge and close-out. Starts on "accept the feature" or "ready for G2".

## Other paths

Explained in [The model](the-model.md).

- The `deliverable-requirements` skill: writes a deliverable's requirements doc, its audience and purpose, its parts and the checks you make, before its outline. Starts when a feature on the deliverable path starts its requirements.
- The `deliverable-outline` skill: settles a deliverable's beats with you, has its outline written, and holds the outline's G1, your approval of it as the starting point. Starts when a deliverable feature reaches its outline.
- The `deliverable-build` skill: builds the deliverable from its approved outline through a verification gate. Starts once the outline is approved, or when a recorded revision calls for a rebuild.
- The `deliverable-review` skill: reviews the first build once, by one agent, filing its findings in the outline unfixed. Starts when the first build passes its gate.
- The `deliverable-iterate` skill: runs the rounds with you, each a stop, each reaction recorded and rebuilt, until you call G2. Starts when the review is filed or a rebuild passes its gate.
- The `prototype-requirements` skill: writes a prototype's requirements doc in three parts: its question, what learned enough looks like, and what is out. Starts when a prototype opened at G0 needs its requirements.
- The `prototype-round` skill: runs one prototype round, shows it to you, and takes your direction: another round, or the closing G1. Starts on a prototype branch once its requirements are written.

## Reviews

Explained in [A first run](a-first-run.md).

- The `review-cycle` skill: runs a multi-agent, adversarially verified review of a changeset range or a feature branch. Starts when any code review, review pass or simplify pass is due.
- The `review-pr` skill: reviews a pull request already open, posting the verdict as a review on it. Starts on "review PR 42" or "is that PR safe to merge".
- The `docs-review` skill: reviews programming docs against the code they describe, as a findings report, never a rewrite. Type it yourself to review, audit, critique or assess docs, or on "what's wrong with these docs".

## Light lane

Explained in [Gates](gates.md).

- The `g2-lite` skill: closes finished light lane work by its class, then the close-out and merge: at G2 on your ruling, its class beside it, as in "G2 · light lane · slim", or closed by class where your bindings let the PM close it. Starts on "accept" or "ready for G2" when light lane work is ready to merge.
- The `tackle-issue` skill: works one open issue, or a batch of deferrals, end to end in the light lane, fixing only a proven cause; it never merges. Starts on "tackle an issue" or "work the issue backlog".

## Parallel work

Explained in [Parallel work](parallel-work.md).

- The `close-tree` skill: closes a merged branch's tree from the hub, keeping the branch, or stops a handed-off session. Starts when a "FINISHED" line, or a "STARTED" line naming a predecessor, arrives, or on your word for a merged tree; never on "HANDOFF" or "BLOCKED".

## Project and upgrades

Explained in [Upgrading](upgrading.md).

- The `new-project` skill: composes a new project from an interview and a proposed set of packs, making no folder before you agree. Type it yourself on "new project", "start a project" or "set up a project here".
- The `add-pack` skill: grows a project by one pack from the catalog, on your agreement. Type it yourself on "add a pack", "add … to this project" or "compose in …", or when a project needs a lane it lacks.
- The `list-packs` skill: reports a project's packs and local items, or the base catalog outside a project. Type it yourself on "list packs", "what does this project compose" or "what packs are there".
- The `split-project` skill: splits a sub-domain into its own child project, on your ruling. Type it yourself on "split this project", "make … its own project" or "add a sub-domain".
- The `upgrade` skill: brings a project's composed files up to its base's current pack versions, behind a dry run and your stop. Starts on "upgrade this project", after doctor reports a project behind its packs, or when a "ROUND" or "RELEASE" line arrives.
- The `release` skill: cuts and publishes one release behind your word; it never merges. Type it yourself on "cut a release", "ship a release", "publish the release" or "bump the version for a release".

Next: [Guide](README.md)

Index: [Guide](README.md)
