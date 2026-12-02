Three forms. Start a page from the one it needs, and replace each note in angle brackets as its section is filled. Keep each paragraph and list item on one line, and write dates as `YYYY-MM-DD`.

## 1. Systems form, for `design.md`

```markdown
---
type: system
topic: <topic>
status: draft
locked: <set at G1: the date and the human's word, quoted>
updated: <YYYY-MM-DD>
sources:
  - <the goal this serves and where it is stated, or the human's words at G0>
  - <decisions/adr-NNNN-<slug>.md>
---

# <Topic> design

<One paragraph. What this is, the goal it serves and where that goal is stated, and the one constraint that shapes the rest.>

> **What's decided.** <The skeleton G1 locks, in a sentence or two.> A number is provisional unless a source outside the project sets it.

## The model

<The state it tracks, the rules that move it, and how one step resolves. No class or component names, which are the build's. No acceptance checks, which are the requirements'. Name and order the middle sections to fit the system.>

## The decisions it puts to whoever drives it

<Each choice, what is known when making it, what it costs, and why no option dominates.>

## Dynamics and failure modes

<The behaviour the rules produce. Then the dominant strategy, the degenerate loop or the dead zone, and the rule that stops each.>

## Boundaries

<What it owns, what it takes from other systems, what it hands off, and what it deliberately does not decide.>

## What it delivers

<This model, the behaviour it produces, and the outcome the goal promised.>

## Status and open items

<Each open item and forward dependency, with its owner. Each fork with its decision record.>
```

## 2. Deliverable form, for `design.md` of a made thing

```markdown
---
type: deliverable
topic: <topic>
status: draft
locked: <set at G1: the date and the human's word, quoted>
updated: <YYYY-MM-DD>
sources:
  - <the goal this serves and where it is stated, or the human's words at G0>
  - <each material the deliverable draws on>
---

# <Deliverable> design

<One paragraph. What it is, who receives it and when, and the goal it serves and where that goal is stated.>

> **What's decided.** <The intent G1 locks, in a sentence or two.> A limit set from outside is locked, with its source. A target the project set itself is provisional.

## Audience and purpose

<Who it is for and what it must do for them.>

## Intent

<What the whole must do and say. No entry per part, since the parts list is the requirements'. Intent-level text the human dictated, such as a title, is quoted verbatim and marked (dictated). Part-level text the human dictated goes verbatim into a page in `recon/`, cited under Sources and facts.>

## Form and constraints

<The medium, length and language, and each limit with its source. The look at intent level only; layout is the build's.>

## Sources and facts

<Every fact with its source, a material by name or the human's word with its date. An unsourced fact is dropped.>

## Excluded

<What is left out, and why.>

## What it delivers

<What the reader holds when it goes right, and the outcome the goal promised.>

## Status and open items

<Each open item, with its owner. Each fork with its decision record.>
```

## 3. Decision record, for `decisions/adr-NNNN-<slug>.md`

```markdown
---
id: adr-NNNN
title: <the decision, stated as one, such as X over Y>
status: proposed
date: <YYYY-MM-DD>
topic: <topic>
---

# <Title>

## The fork

<What was open, and why it had to be decided here.>

## Options considered

<Each real option at its best, with what it buys and what it costs.>

## The decision

<The option taken, and what it commits the design to.>

## Why the rejected options lost

<Each rejected option, the case it failed on, and what would make it win.>

## Consequences

<What the decision forces, forbids or hands on, the unwelcome ones included.>

## Status

<Accepted on <date> by the human's words, quoted; until then proposed, and what it waits on.>
```
