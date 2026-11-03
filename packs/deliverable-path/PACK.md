---
name: deliverable-path
kind: workflow
version: 0.2.0
status: active
removal-date: null
description: The deliverable lane — the requirements doc, the living outline and its G1, the build from that outline, one review pass, and the human's iteration up to G2.
triggers: [deliverable, "deliverable path", outline]
requires: [core]
conflicts: []
provides:
  agents: []
  skills: [deliverable-requirements, deliverable-outline, deliverable-build, deliverable-review, deliverable-iterate]
  references: [deliverable-path.md, deliverable-angle.md, outline-revisions.md, review-filed.md, acceptance-ruled.md]
  preflight-checks: [outline-revisions, review-filed, acceptance-ruled]
  paths:
    - name: deliverable
      stages:
        - {name: requirements, skill: deliverable-requirements}
        - {name: outline, skill: deliverable-outline}
        - {name: build, skill: deliverable-build}
        - {name: review, skill: deliverable-review}
        - {name: iteration, skill: deliverable-iterate}
      preflight-items: [1, 2, 4, 5]
roles: {}
bindings: []
---

# deliverable-path

The deliverable lane: it supplies the `deliverable` path for a feature whose product is a made thing — a document, a deck, a video — rather than a change to a system, and the skills that walk it, from a requirements doc written from this pack's own template, through a living outline the human approves at G1 as the starting point, the build from that outline, one review pass and the human's iteration, to G2. It requires `core` alone because its skills dispatch core's agents and read the `process-docs`, `vc`, `verification` and `board` keys core declares; it declares no binding of its own and conflicts with nothing. The deliverable path's steps, each with its enforcer, are in `.claude/references/deliverable-path/deliverable-path.md`, which each of the pack's skills reads first.
