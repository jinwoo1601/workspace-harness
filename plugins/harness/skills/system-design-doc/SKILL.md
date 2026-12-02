---
name: system-design-doc
description: "Write a design doc for a new system, a made thing's intent or a cross-cutting change, with its decision records and recon. Use on 'design this', 'write the design', 'design doc', or to record a ruled fork as a decision record (ADR)."
allowed-tools: Read(${CLAUDE_PLUGIN_ROOT}/**)
---

# system-design-doc

The Design docs slot of CLAUDE.md's Docs section names the topic's folder, which holds `design.md`, `trail.md`, `decisions/` and `recon/`. A missing slot is asked for (kernel rule 9); with no human in the session, stop and name it.

1. Pick the form in `${CLAUDE_PLUGIN_ROOT}/skills/system-design-doc/template.md`. The deliverable form is for a made thing whose design is its content and audience, such as a document, a deck or a dataset. The systems form is for a mechanism or a cross-cutting change. One form per doc, so a design with both is two topics.
2. For a fact from outside the project, dispatch `researcher` with numbered questions. File its answers in `recon/` as a dated page and cite that page.
3. Settle the content yourself from the human's words in the trail, the recon and the project's files. Put to the human only what those sources leave open: a genuine fork, laid out with its options and their costs, or a taste call. Ask them in as few rounds as their dependencies allow, never section by section. Append each ruling to the trail as a `design` row, the words verbatim in `why` (kernel rule 1). Each ruled fork becomes a decision record in the template's third form, at `decisions/adr-NNNN-<slug>.md`, its number one past the highest in any topic's `decisions/`.
4. Start each page from its form's skeleton, written by the Write tool from the template you Read, never by a shell copy, then dispatch `doc-writer` once with the settled content and the rulings as its decision record and the pages to fill. Check the draft against the template's notes. A gap goes back to step 3, never to doc-writer.
5. Present the finished doc once for the lock. This skill never locks. The lock is `/harness:g1-lock`.
