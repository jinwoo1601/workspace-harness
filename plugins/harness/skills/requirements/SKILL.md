---
name: requirements
description: "Write a work's requirements doc, in which every acceptance criterion names its proof (Run, Agent or Human), and present it for the lock. Use on 'write the requirements', 'acceptance criteria', 'what does done mean', or when work enters at requirements."
allowed-tools: Read(${CLAUDE_PLUGIN_ROOT}/**)
---

# requirements

Facts come from CLAUDE.md's Docs section (the Requirements slot, the work's folder that holds `requirements.md` and `trail.md`, and the Design docs slot, where the locked design and its `recon/` live) and Verification section (the Hold-list and Human check slots). A missing slot is asked for (kernel rule 9); with no human in the session, stop and name it.

1. Read `${CLAUDE_PLUGIN_ROOT}/skills/requirements/template.md` and Write it unchanged as `requirements.md` in the work's folder, never by a shell copy, which a plugin path outside the project makes a permission prompt. It is the one template for every kind of work. Its sources are the locked design's row, or the human's words in the trail.
2. Settle these yourself, from the locked design or the trail and the design's `recon/` where there is one: the why, the scope, the parts list for a made thing, and each criterion. A criterion states what can be observed, never how it is built. Read each source doc by its headings first: list them with Grep (`^#`, with line numbers), then Read only the sections you need, by offset and limit; read a doc whole only where its listing shows it short.
3. Give each criterion its proof by this rule.
   - Run, where a command, test, measurement or render check can show it. Write the command or the measurement out.
   - Agent, where only judgment can show it, judged by an agent that did not make the work.
   - Human, only where the Hold-list covers the criterion. Mark it held, and say how it is run as the Human check slot says.
4. For a made thing, such as a document, a deck, a render or a dataset, the why names its audience and purpose, the parts list holds one line per part, and the criteria judge the whole. Part-level text the human dictated, filed in the design's `recon/`, is quoted verbatim in its part and marked (dictated). For a question to answer by trying, the why holds the question, the criteria say what answers it well enough, and the scope's Out says what it leaves alone.
5. Put to the human only what the sources leave open: a genuine fork, or a call only the human can make, such as a product or taste call. Ask them in as few rounds as their dependencies allow, never criterion by criterion. Append each ruling to the trail as a `requirements` row, the words verbatim in `why` (kernel rule 1). With no human in the session, list each such call as an open question for the lock.
6. Dispatch `doc-writer` once with the settled content and the rulings as its decision record and the copied template to fill. Present the finished doc once, each criterion with its proof and held mark, for the human's lock. The human may move a criterion onto or off the hold there. The lock is `/harness:g1-lock`.
