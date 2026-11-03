# The model

What you need to know to rule: the tiers of documents, the two tracks, the gates, the light and lab lanes, and your session, the PM, with the agents it sends.

You rule at the gates; your session does the rest. This page gives you the parts of the model your rulings rest on.

## Three tiers of documents

- Documents that lock: design docs and requirements docs. They are written before anything is built and do not change once locked, save by unlocking: amended on a design branch and locked again by you at G1.
- The document that lives: a feature's architecture doc. It holds how the feature is built, its build plan and what the build taught, and it is corrected as the build goes, even after G2.
- Product docs: what was actually built. They are written only after a feature is built and accepted, never during design or building.

If building shows that a locked decision was wrong, the work stops. The locked doc is reopened on a design branch, amended and locked again at G1, and only then does the build resume. Nothing locked is patched quietly.

## Two tracks and three gates

Design and building run on separate tracks, and design may run far ahead.

- The design track runs on one branch per design topic. At G0 the branch exists and you agree its scope, before any document or code. The design doc is written, its forks explored and decided. At G1 you lock the design. It is then broken into a backlog of features, each with a name and a one-line scope, and the design branch is merged to the main branch.
- The implementation track runs on one branch per feature: at G0 you agree a feature from a locked design's backlog, and its scope. The requirements doc comes first, then the architecture doc. Then, for each phase, its plan is written, kept beside the architecture doc, and the phase is built and checked; the whole branch is reviewed once, after the last phase. At G2 you accept the feature; only then are its product docs written and its branch merged.

This chart draws both tracks and the three gates, top to bottom.

```text
Flow: the two tracks and the three gates
Design track, one branch per design topic:
  G0: you agree its scope --> design doc written,
  forks explored and decided --> G1: you lock the design
  --> backlog of features --> design branch merged
        |
        | each feature in the backlog
        v
Implementation track, one branch per feature:
  G0: you agree its scope --> requirements doc
  --> architecture doc
  --> for each phase: its plan written, then built and checked
  --> whole branch reviewed once, after the last phase
  --> G2: you accept the feature
  --> product docs written --> branch merged
```

G1 and G2 are hard stops: "locked" and "accepted" are your calls, and your session never makes them for you. What each gate puts to you is in [Gates](gates.md).

A feature whose locked design already fixes every choice down to the file can be marked lite in the design's backlog, under your G1. It has no requirements doc: its acceptance criteria are its backlog row. G2 is unchanged. If the build meets a choice the design did not fix, the feature goes back to the full track.

Each backlog row names the path its feature takes, `development` where it names none: the development path is the implementation track described here. The deliverable path is for a made thing, such as a document or a deck: its requirements, then an outline you approve at its own G1, the build from that outline, one review, and your rounds until you call G2; it has no architecture doc, phase plans or product docs. The prototype path runs on a `proto-<topic>` branch and may open before any design, from the question it answers. It builds in rounds, ends at a closing G1, and never merges its code.

Branches are named `design-<topic>`, `feat-<feature>`, `proto-<topic>`, `light-<topic>` and `lab-<topic>` by default. Nothing is designed or built on the main branch.

## The light lane

Issues and maintenance run in the light lane: no G0 or G1, still reviewed. The lane and the change's class, slim, prose or trivial, are declared when the work starts, and the class sets how deep the review goes. Light lane work that is not an issue starts on a `light-<topic>` branch, or on a branch whose line in the status file names the light lane; say its class as you start it, or it is taken as slim. The work closes at G2, its class beside it, as in "G2 · light lane · slim", on your ruling. Where your project's bindings delegate a class, your session closes and merges work of that class itself: that is a close by class, not a G2. With no class delegated, every close is yours.

Several deferred items that each fit the lane may run as one batch: one branch, one review at the highest class among them, one G2.

## The lab lane

An experiment runs on a `lab-<topic>` branch with no gates. It writes only in the project's scratch area and merges nothing. What it learns enters the project's documents only through a record written on the branch that uses it, under that branch's G1 or G2.

## Your session and its agents

Your session is the PM. It orients, plans with you, starts skills, sends agents through them, weighs review findings with you, and holds every gate.

- A skill is a procedure your session follows, with its stops declared.
- An agent works in its own context, with only the tools its job needs, from a written brief that holds everything it needs, and reports back in a summary that opens with its status: DONE, PARTIAL, BLOCKED or NO-BINDING.
- Agents never send other agents and never start skills. Reviews always run through a skill.
- Writing is sent to agents with a brief. An edit your session makes itself shows its diff at the next gate.

Every act that cannot be undone, such as a merge into the main branch, a delete, a publish or a post outside the project, waits for your word. The one exception is a light lane merge closed by class, in a class your bindings delegate.

## Display, don't ask

Between a skill's stops, your session says its next step and takes it. It stops only at a gate, before an act that cannot be undone, at a change of scope, or at a choice that has no recommended option or whose options would amend a locked doc, change your settings or differ in your own time. Where a choice has a recommended option, it takes it and lists it at the next gate, with the option's words. A review finding confirmed as real is fixed by default and listed there too; a disputed finding, a deferral or a change of scope stops for you.

What to say at each stop is in [Gates](gates.md) and [When it stops](when-it-stops.md).

Next: [Sessions](sessions.md)

Index: [Guide](README.md)
