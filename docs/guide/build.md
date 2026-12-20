# The build

After the requirements lock, one session builds the work and lands it without asking you. Kernel rule 4 holds the terms it works under. This page shows how a build starts and what it leaves behind.

## The contract

The `launch` call writes the build contract as `contract.md` in the work's folder and, under version control, commits it (on Plastic SCM, checks it in). It fills the fixed text of [`plugins/harness/templates/contract.md`](../../plugins/harness/templates/contract.md) from the work and the project's `CLAUDE.md`, so no session writes it by hand. Its five numbered sections are kernel rule 4's five terms (the goal, done, the grant, the record and the way out), filled in for this one work. Two more sections, "The landing" and "The report", say how it lands and reports. The call refuses to launch a work twice, or a work whose trail holds no grant. The one second launch it takes is a build sent back for requirements (kernel rule 4): once the trail holds a `G1` row locking the work's `requirements.md` after the contract's launch row, `launch --entry requirements` replaces the contract with one whose goal is the locked requirements, writes a trail row saying the earlier contract is superseded and why, and starts a fresh build session. Without such a lock, `revive` restarts the build under the contract it has. The goal term also has the build and its subagents read each doc by its headings first and then only the sections the work needs, so a long locked design is not read whole by every session.

## The builder

The work's kind picks the builder:

- **Code** (kind `development`): pstack, started by its skill `pstack:poteto-mode` with the contract's path. The first prompt tells the build to read that skill's `SKILL.md`, at the path `claude plugin list --json` gives, because background sessions answered `/pstack:poteto-mode` as their first prompt with "Unknown command". The `launch` call refuses a code build if pstack is not enabled or that file is not found.
- **Anything else** (kind `not`): bare Claude Code.

How the builder plans, reviews and verifies is its own business, inside the contract's limits: one review round, and under a landing call that runs the full check, no full check of its own. The harness repeats none of pstack's rules.

## The launch

The `launch` call starts the build as a background Claude Code session in the work's tree, or in the project folder where there is no version control, in auto permission mode, with the model and effort from the project's `Build session` line, unless the work names its own, and with Claude in Chrome where the work was given `--chrome`. It records the launch in the trail and on the work's record, which moves to stage `build` and state `building` in the same tree. From then on the build session owns the tree. Once the build session's first turn has run, a launch called from the work's own requirements session stops that session, as its last step, so it does not sit idle until the landing. When that launch queued at the build cap, its `queued` line names the main session where a named one is live, and the requirements session sends the line there so the main session's tick watches the queue. The queue keeps the requirements session, and the later start of the work, usually by the main session, stops it the same way. A launch that the requirements session did not call, from the main session or by hand, stops no session.

When Claude Code compacts a long session, the re-supply hook lists the files to read again before going on (see [Hooks and the doctor](hooks.md)). The harness-refactor design's section on continuity explains why a build has one session and no handoffs.

## What a build leaves

Two files beside the requirements make up the record that kernel rule 4 asks for:

- **The trail**, `trail.md`, which starts with your words at G0, and at G1 where the work had a requirements lock. The build adds a row for each choice it makes, with its evidence. The last row is the landing.
- **The landing note**, `landing.md`, a one-screen summary. It also holds the look-list and a `## Follow-ups` heading, one line per defect the build found and could not fix, which the main session files as items.

## How a build ends

When a build starts, and when it goes on after your ruling on its `BLOCKED`, it sends the main session `BUILDING - <work>`, which sets up the main session's tick (see [The main session](main-session.md#the-tick)). A build whose contract names no main session sends none; the next main session's start finds it on STATUS. A build ends by sending one line to the main session. The "The report" section of the contract gives both forms:

- `FINISHED`, when the work is done by its landing rule. Under the local rule that means landed.
- `BLOCKED`, with the path of a write-up saying why.

The trail's last row records the same report. Under the local rule the landing call marks a landed build's record landed and writes its `FINISHED` row itself, in the tree that lands, so the main session's tick closes the build even if the message never arrived, and the message is only a speed-up. [When things stop](stops.md) covers `BLOCKED`.

## When a build finds locked text wrong

The contract's goal term says what the build does when it finds its goal wrong, and kernel rule 1 says how a locked doc changes. The harness-refactor design's section on locked text and a contradicting build says which open questions a builder settles itself.
