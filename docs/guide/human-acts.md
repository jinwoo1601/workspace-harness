# What only you do

The harness runs the work between your words. This page gathers the places where it waits for you.

## Your words on the path

Your words at G0 and G1, your verdict on a held criterion, and your ruling on a blocked build are described where they happen, in [The one path](path.md) and [When things stop](stops.md). Kernel rule 2 holds the gates, and step 3 of `/harness:g1-lock` says what counts as a lock word.

## Acts outside the path

Kernel rule 6 lists the acts no session or build takes without your word, a release among them. More come from `/harness:new-project`, for example:

- Setup writes nothing before you agree to every answer, and a migration's apply step runs only on your word (its step 4). An install step the call prints because the project's settings do not cover it also runs only on your word (step 5); a new project's settings cover them all, so normally there is none.
- A session runs a fix from the [machine report](machine.md#read-the-machine-report) only on your yes in that session (step 1 of `/harness:new-project`).
- Moving pstack's pin is yours (the same step).

pstack has its own list of acts it never takes alone, such as a deploy. The harness-refactor design places that list inside kernel rule 6's, in its section on the human's acts.
