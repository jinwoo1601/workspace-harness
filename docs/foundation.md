---
type: foundation
updated: 2026-11-29
sources:
  - "CLAUDE.md, section Principles"
  - "docs/design/harness-refactor/design.md, section 2 (the founding principles table) and section 4 (the Principles paragraph)"
  - docs/design/harness-composition/design.md
---

# Foundation

This doc is for harness authors, the people and sessions who change the harness itself. It explains each line of the principles list, which the [README](../README.md#the-principles) gives and the harness repository's `CLAUDE.md` holds, and records what became of the founding ten principles, P1 to P10. No session loads it. `CLAUDE.md` names it but does not import it, and it sits outside `.claude/` and outside the plugin. The list's home is that `CLAUDE.md`, which the release does not ship and the README repeats word for word, most important first, and the order is the PM's for the human to change (§4 of the harness-refactor design, *Principles*). The design docs this page cites, the harness-refactor design (cited below as design.md) and the founding `harness-composition` design, are in the harness's source repository, not in the release. Where this doc and that list differ, the list wins.

## The eleven principles

Each entry gives the line as written, where it came from, and what it means for a change to the harness. The origins are the ones design.md §4 states. Lines 1, 3 and 5 are the three maxims of 2026-11-26. Line 2 is the founding design's requirement carried forward. Lines 4 and 6 to 11 are the founding principles P8, P4, P1, P5, P3, P10 and P6.

### 1. Bare Claude Code is the baseline.

**Origin.** A maxim of the human's ruling of 2026-11-26.

**Meaning.** The harness must add structure to bare Claude Code, the baseline for every decision. A harness feature that adds no value over bare Claude Code does not belong. Nor does one that adds negligible value at a cost in speed and tokens. This line comes first because the harness became its own largest project, and most of its self-correction topics repaired build ceremony, composition, hub mechanics or permission workarounds, the parts the refactor deletes (design.md §2, *The pattern*).

**Test.** What does bare Claude Code already do here, and what does this change add over it, at what cost in speed and tokens?

### 2. Standardise the contract, not the builder.

**Origin.** The founding design's requirement, "standardize the contract, not the bundle" (the `harness-composition` design), carried forward with the builder in place of the bundle on the human's word of 2026-11-28 ("add Standardise the contract, not the builder").

**Meaning.** The harness fixes what a build is handed and what it must prove. It does not fix how the builder works. Inside a build the builder's own rules govern (design.md §2, P2's row). A change that tells the builder how to plan, review or delegate standardises the builder, and does not belong.

**Test.** Does this change say what the work must deliver, or how the builder must deliver it?

### 3. Single source of truth.

**Origin.** A maxim of the human's ruling of 2026-11-26.

**Meaning.** Each fact is stated in one place, and every other place points to it. A second copy drifts, and then a reader cannot tell which one holds. This doc follows the rule itself. It explains the list but does not hold it, and it restates none of the kernel's rules.

**Test.** Where else is this stated, and which copy wins when the two differ?

### 4. Every rule names its enforcer and its cost; defaults lean light.

**Origin.** Founding principle P8, "Ceremony is budgeted. Every ritual has a named enforcer and a named cost… Defaults lean light".

**Meaning.** A rule says what enforces it and what it costs, and a default is the light choice. P8 broke in the old harness. Its register of rules and enforcers held 98 rules, 68 of them prose, and no leanness effort shrank the tree (design.md §2). The target restores it by deletion, with each of the kernel's rules naming its enforcer and no register beside them.

**Test.** What enforces this rule, what does it cost to run, and is the light option the default?

### 5. Skills orchestrate, agents execute.

**Origin.** A maxim of the human's ruling of 2026-11-26. Its words are older. The founding design's direction of 2026-09-10 ends "skills orchestrate, agents execute", and P2 says the same at more length.

**Meaning.** A skill is a procedure the main session follows, and an agent is a subagent it dispatches. The skill holds the judgment calls and the gates, and the agent does one bounded piece of work and reports back. This is the front half's rule. Inside a build the builder's own rules govern, and the old guards that hardened this rule (no nesting, no named call) never fired (design.md §2, P2's row).

**Test.** Is a skill doing work an agent should do, or is an agent deciding what a skill should decide?

### 6. Deterministic where mechanical, intelligent where judgmental.

**Origin.** Founding principle P4, in its founding words.

**Meaning.** A step with one right answer belongs to a script, and a step that takes judgment belongs to the model. The old harness over-applied it and grew 27,516 lines of scripts by command (design.md §2). The target keeps a script only where a breach is silent or irreversible.

**Test.** Is this script guarding a breach that would be silent or irreversible, or does it mechanise a step the model handles well?

### 7. The constitution says what, `CLAUDE.md` says how, plugins say who.

**Origin.** Founding principle P1, "constitution = what, CLAUDE.md = how, packs = who", with plugins in place of packs.

**Meaning.** The kernel states the workflow. A project's `CLAUDE.md` binds it to that project's tooling. The plugins supply the skills and agents that do the work. In the old harness the "how" moved out of `CLAUDE.md` into about 130 binding slots pasted into skills (design.md §2). The target restores the split literally.

**Test.** Does this change put a project fact in a plugin, or a workflow rule in a project's `CLAUDE.md`?

### 8. A project's facts are stated, never improvised.

**Origin.** Founding principle P5, "Bindings, never improvisation."

**Meaning.** A skill works from facts its project has written down, such as the test command or the branch scheme, and never guesses one. The old harness paid for this in composition, with binding blocks at 39% of composed skill bytes (design.md §2). The target keeps the facts as a short "how" section set in the project's `CLAUDE.md`, read as loaded context.

**Test.** Where does the project state the fact this change relies on, and what happens when it is missing?

### 9. Composition over variants.

**Origin.** Founding principle P3, "composition over variants; 'The manifest is the source of truth'".

**Meaning.** A project is built by enabling the pieces it needs, not by choosing one of several fixed variants. The old harness held to this but grew a composer, a ledger and a validator to do it (design.md §2). The target keeps it natively, so a project's enabled plugins are its manifest.

**Test.** Does this change add a variant to choose between, or an optional plugin a project enables?

### 10. Self-sufficient handoffs.

**Origin.** Founding principle P10, in its founding words.

**Meaning.** Work passed from one session or agent to another carries everything the receiver needs to act with no conversation history. The old harness paid for it with a handoff after every phase step, and the hub note of 2026-11-25 holds 69 entries for one day, 27 of them handoffs (design.md §2). The target keeps it in one place, where the build contract is the one handoff.

**Test.** Could the receiver act on this handoff alone, and is it the one handoff the work needs?

### 11. Least privilege is structural.

**Origin.** Founding principle P6, in its founding words.

**Meaning.** What an agent may do is fixed by the tools and paths it is given, not by prose asking it to hold back. It held in the old harness. The target keeps it for the harness's two agents (design.md §2).

**Test.** Is this limit enforced by what the agent is given, or only by what it is told?

## The founding ten

The founding design of 2026-09-10, `harness-composition`, set ten principles. The table is design.md §2's, whose fate column is that design's reading of its history recon and stands as its claim. The last column names the line of the list above that carries each one, as design.md §4 maps them.

| Principle | Founding words | What became of it | In the target | In the list |
|---|---|---|---|---|
| P1 | constitution = what, CLAUDE.md = how, packs = who | Held in name. The "how" moved out of CLAUDE.md into about 130 binding slots pasted into skills. | Restored literally. The kernel says what, the project's CLAUDE.md says how, plugins say who. | Line 7 |
| P2 | "Skills orchestrate on the main thread; agents execute in isolation; agents never orchestrate." | Held, and hardened into guards (no nesting, no named call) that never fired. | Kept as the front half's rule. Inside a build the builder's own rules govern. | Not mapped by §4. Line 5 carries its words as a 2026-11-26 maxim. |
| P3 | composition over variants; "The manifest is the source of truth" | Held. It grew a composer, a ledger and a validator. | Kept natively. A project's enabled plugins are its manifest. | Line 9 |
| P4 | "Deterministic where mechanical, intelligent where judgmental." | Held, then over-applied, with 27,516 lines of scripts by command. | Kept. A script only where a breach is silent or irreversible. | Line 6 |
| P5 | "Bindings, never improvisation." | Held. The cost was composition, with binding blocks at 39% of composed skill bytes. | Kept as a short "how" section set in CLAUDE.md, read as loaded context. | Line 8 |
| P6 | least privilege is structural | Held. | Kept for the harness's two agents. | Line 11 |
| P7 | copy-fork with honest upgrades | Held. The cost was upgrade rounds across consumers, two never reached. | Replaced by plugins. Only the kernel is copied. | Does not survive |
| P8 | "Ceremony is budgeted. Every ritual has a named enforcer and a named cost… Defaults lean light" | Broken. The register held 98 rules, 68 of them prose, and no leanness effort shrank the tree. | Restored by deletion. The kernel's rules each name their enforcer, and there is no register. | Line 4 |
| P9 | preserve over delete | Held to a fault. "No skill, agent or pack has ever been deleted outright." | Reversed for this refactor by the human's order ("willing to start again from a barebone harness"). | Does not survive |
| P10 | self-sufficient handoffs | Held. The cost was a handoff after every phase step, with 69 entries in the hub note of 2026-11-25, 27 of them handoffs. | Kept in one place. The build contract is the one handoff. | Line 10 |

### The two that do not survive

**P7, copy-fork with honest upgrades.** Each project held a copy of the harness, and upgrades went out in rounds across the consumers. The cost was those rounds, with two consumers never reached. Plugins replace the copies, so a project takes the harness by enabling it and only the kernel is copied.

**P9, preserve over delete.** The old harness kept everything it ever built. By its history no skill, agent or pack was ever deleted outright, and no leanness effort shrank the tree. The human reversed the principle for this refactor with the order "willing to start again from a barebone harness", so deletion is now the expected way to make the harness smaller.
