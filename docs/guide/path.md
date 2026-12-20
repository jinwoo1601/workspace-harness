# The one path

Every piece of work takes the same path. Kernel rules 1 to 5 hold its rules, and the harness-refactor design's section 4, *The model*, gives the reasons for its shape. This page follows one piece of work along it.

```text
G0 -> [explore] -> [design -> G1] -> [requirements -> G1] -> build -> land
```

## G0: name the work

You tell the main session what you want. `/harness:g0-open` suggests a stage to start at and whether the work is code, and you settle both. Its step 1 says how it chooses. It hands the work to the `start` call with your words and the items the work takes, in one call. `start` writes the trail's `G0` rows with your words verbatim and its own UTC time, and files and takes the items under the work's id in the same memory commit as the work's record, its STATUS line. The id is minted at this G0, never reused, and carried by the record, the trail's `G0` rows, the items and the machine's queue and build count. Where your words already say where the work enters and its kind, g0-open takes them without asking. On git, that call gives the work its own tree and branch. It always starts the work's background session, in auto permission mode with the model and effort from the project's `Build session` line, or the ones you name for that work, and adds its record, and a project with no version control runs the work in place (see [Parallel work](parallel.md)). Small work that enters at build goes on from `start` to the `launch` call, so its build starts at once.

## Explore

When you cannot yet say what you want, start at explore and try things with Claude Code in the work's tree, round after round. Kernel rule 3 sets what holds there and the three ways it ends.

The explore's first prompt, from `start`, tells it how it ends. It ends with one line, in the same forms a build's contract gives, and that line is also its trail's last row, with phase `report`:

- **You accept it as it stands.** Your words go in its trail as a `G2` row. It writes a landing note, lands as a build does under the project's landing rule, and sends the `FINISHED` line that rule gives, such as `FINISHED - <work>; landed <commit>; note <folder>/landing.md` under the local rule.
- **You drop it.** It writes a note saying why, commits it with its trail on its own branch, and sends `FINISHED - <work>; dropped; note <folder>/landing.md`. Nothing lands. The close of its dropped record returns the items it took to open, stops its session, removes its tree and then the record. The branch stays, with the trail and the note.
- **A dead end.** It writes up why and sends `BLOCKED - <work>; <reason>; write-up <folder>/blocked.md`, which the main session relays to you.

Where a main session was live when the explore started, the prompt names it, and the line goes to it by cross-session messaging. Otherwise the trail's report row is the report. An explore sends no `BUILDING` line, and the tick never resumes or replaces an explore session, nor stops one whose work is neither landed nor dropped. Where an explore lands by the local landing rule, the landing call marks its record landed and writes its `FINISHED` report row, so the tick closes it even when its line never comes (see [The main session](main-session.md#the-tick)).

## Design and its lock

`/harness:system-design-doc` works out the design from your words, with the `researcher` agent looking up outside facts. It asks you only the forks and taste calls your words leave open, has the `doc-writer` agent write the pages once, then shows you the finished doc once. The skill's steps name where each part is filed.

`/harness:g1-lock` locks the design. Its step 3 says what counts as your lock word. A big design becomes backlog rows. Once the design lands, its close queues each row as a work of its own at requirements, and the main session's tick starts each one as its depends-on land and the build cap allows. A design with no rows goes on at requirements as the same work (see [The main session](main-session.md#the-tick)).

## Requirements and their lock

`/harness:requirements` writes the work's `requirements.md` the same way, asking only what its sources leave open. Each acceptance criterion names how it will be proven. Step 3 of that skill gives the three kinds of proof and when each one applies.

`/harness:g1-lock` locks the requirements, and the lock lets the build start. The skill hands the doc to the `launch` call, and [The build](build.md) goes on from there. Once it starts, a build waits for you only at a criterion on the hold-list, or when it stops with `BLOCKED` (see [When things stop](stops.md)).

## Small work

A fix or a maintenance change can skip design and requirements and start at build. Step 1 of `/harness:g0-open` says what its contract and its grant are, and kernel rule 4 allows that grant. A build that finds the work bigger than that stops and asks for requirements.

## G2 is evidence

Kernel rule 2 says when work is accepted. In practice, you look at results after they land, not before.

- **The look-list.** The landing note lists what you might want to look at, such as a page, a render or a screenshot, each with its evidence. Open it whenever you like.
- **The hold-list.** Your project's `Hold-list` line names the only criteria a build waits for. Kernel rule 4 says what the build does at one.

## Where things stand

`/harness:orient` tells you in three lines where the current branch is and what to run next.
