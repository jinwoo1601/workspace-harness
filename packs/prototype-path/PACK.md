---
name: prototype-path
kind: workflow
version: 0.1.0
status: active
removal-date: null
description: The prototype lane — a three-part requirements doc in the topic's design directory, then rounds that code-writer builds from a round brief with no plan file and no review fan-out, each ending on the human's direction; the prototype branch never merges.
triggers: [prototype, "prototype round"]
requires: [core]
conflicts: []
provides:
  agents: []
  skills: [prototype-requirements, prototype-round]
  references: [carry.py, prototype-path.md]
  settings: settings.template.json
  preflight-checks: []
  paths:
    - name: prototype
      stages:
        - {name: requirements, skill: prototype-requirements}
        - {name: prototype, skill: prototype-round}
        - {name: iteration, skill: prototype-round}
      depth: trivial
roles: {}
bindings: []
---

# prototype-path

The prototype lane: it holds the prototype path — a requirements doc in three parts, the question the prototype answers, what learned enough looks like and what is out, drafted in the topic's design directory from the pack's template, and the rounds that build the prototype, each from a round brief with no plan file and no review fan-out, each ending on the human's direction rather than a gate. It requires `core` because its skills dispatch core's agents — `doc-writer` and `code-writer` — and read the `process-docs`, `vc` and `verification` keys core declares; it declares no binding of its own, conflicts with nothing, and is in no preset, so a project composes it by name. The prototype path's steps, each with its enforcer, are in `.claude/references/prototype-path/prototype-path.md`, which the pack's two skills read first. Its reference `carry.py` copies the topic's design directory across the branch switch of the closing G1's carry, which `prototype-round` CARRY runs and the pack's settings template allows.
