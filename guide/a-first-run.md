# A first run

A worked example: an invented project taken from a design topic to G1, then one feature taken through G2.

This page follows one invented project, Fernway, a market research report on the electric vehicle market, from its first design topic to G1 and one feature through G2. Each stop shows its dialog, the answer and the page that explains it.

## Before the first topic

Fernway is a new project, made with the scaffold command in the [root README](../README.md) or with the `new-project` skill ([Upgrading](upgrading.md)), its required bindings filled ([Bindings](bindings.md)). Open a session in it. The `orient` skill proposes the `g0-open` skill and stops for your word ([Sessions](sessions.md)).

## Opening the design topic

Say "start a design topic", and what it is for, in your own words: "make me a market research report on the electric vehicle market". The `g0-open` skill puts the scope to you at G0.

```text
G0 — design topic ev-market-report
Scope: the electric vehicle market's size, segments, competitors and
outlook, for the strategy team.
Default: lane design.
Light lane work closed by class, not yet shown: none.
A yes makes the branch design-ev-market-report and records this scope.

Do you agree to the topic and its scope?
1. Agree (Recommended)
   Gives: the branch and the scope in writing; design work starts.
   Costs: none yet; locking the design stays yours, at G1.
2. Wait
   Gives: nothing is written.
   Costs: no design work starts.
```

You pick Agree. Your session makes the branch and has the scope written as the design doc's opening section. [Gates](gates.md) says how to change a default in your answer.

## Designing it: SETTLE and FORKS

The `system-design-doc` skill writes the design doc. At SETTLE, its first stop, you and your session work out in conversation the report's audience and purpose, its intent, its form and constraints, its sources and its exclusions, with no part list: the parts are cut later, in the requirements. Then it asks:

```text
SETTLE — ev-market-report
For the strategy team: market size, segments, competitors and an
outlook, each figure tied to a public source; no investment advice.
Open: which markets the report covers. That goes to FORKS.

Is the model settled, so the doc can be drafted from it?
1. Settle as drafted (Recommended)
   Gives: an agent drafts the doc from exactly this.
   Costs: anything left out now is not in the draft.
2. Change some
   Gives: you correct or add before anything is written.
   Costs: another round of conversation first.
```

You pick Settle as drafted. Unattended, an agent writes the draft and your session checks it. At FORKS, the second stop, your session lays out the open question's trade-off in prose, then asks:

```text
FORKS — which markets the report covers
Which markets?
1. The three largest markets (Recommended)
   Gives: depth where most electric vehicles are sold.
   Costs: smaller markets that grow fast are left out.
2. Every market with public sales data
   Gives: the whole picture.
   Costs: thinner analysis, and more sources to check.
```

You type your own answer: the three largest markets, plus the one growing fastest. The ruling is recorded as a decision, keeping the options that lost and why. [Gates](gates.md) explains both stops.

## Locking the design

Then say "lock the design". The `g1-lock` skill runs a preflight and puts G1 to you, with each feature the design breaks into and its proposed mark:

```text
G1 — ev-market-report
Preflight: every fork ruled, yes. Every decision marked locked, yes.
Open questions listed with an owner, yes: charging networks, yours.
Features named, yes. Every changed file among the design docs, yes.
Status file budget: PASS.
Features: market-sizing, full, path development;
competitor-landscape, full, path development.
Light lane work closed by class, not yet shown: none.
A yes locks the design and writes its backlog. The lock is also the
word to merge: there is no second stop.

Do you lock the design?
1. Lock (Recommended)
   Gives: the design locked, its backlog written, the branch merged.
   Costs: a later change means reopening it and locking it again.
2. Not yet
   Gives: the design stays a draft on its branch.
   Costs: no feature can start from it.
```

You pick Lock; your ruling covers the marks and the paths. Your session marks the design locked, writes the backlog, shows you those edits as a diff, and merges the design branch. A "looks good" would not have been a lock ([Gates](gates.md)).

## Opening a feature

Say "open a new feature". Your session names the locked design and the feature's backlog row, drafts the user story from them, and puts G0:

```text
G0 — feature market-sizing, from the ev-market-report backlog
Defaults: story "As a strategy lead, I want each market's size and
growth, so that I can choose where to sell next."; track full, as
its row is marked; path development, as its row names; lane feature.
Light lane work closed by class, not yet shown: none.
A yes makes the branch feat-market-sizing and records the story
and the scope.

Do you agree to the feature and its scope?
1. Agree (Recommended)
   Gives: the branch, with the story and the scope in writing.
   Costs: none yet; you may reword the story in your answer.
2. Wait
   Gives: nothing is written; the feature stays on its backlog line.
   Costs: the feature does not start.
```

You pick Agree, keeping the drafted story ([Gates](gates.md)). With the `trees` binding on, a feature can run beside other branches in its own tree ([Parallel work](parallel-work.md)); Fernway runs one at a time.

## The requirements doc

The requirements doc comes first, through the `feature-requirement-doc` skill, with the same two stops as a design ([Gates](gates.md)). SETTLE confirms the story as G0 recorded it rather than reopening it:

```text
SETTLE — market-sizing requirements
Story: as G0 recorded it. Out of scope: competitors and the outlook.
Six requirements, each with its priority:
F1 Must: each of the four markets sized by sales and revenue.
F2 Must: each market's growth over the last five years.
F3 Must: every figure tied to a public source, cited beside it.
F4 Should: each market's sales split into cars and vans.
F5 Should: a chart of each market's size and growth.
F6 Could: where two sources disagree, both shown and one chosen.
Each has the check we agreed, and G2's acceptance criteria are set.

Are the requirements settled, so the doc can be drafted?
1. Settle as drafted (Recommended)
   Gives: the doc is drafted from exactly this.
   Costs: what is left out now is not in the doc.
2. Change some
   Gives: you correct or add first.
   Costs: another round of conversation.
```

You pick Settle as drafted. Nothing was left open, so FORKS asks nothing. The doc is what G2 accepts the feature against.

## The architecture doc's one ask

Next, the `architecture-doc` skill has an agent draft the architecture doc, the seams between the feature's parts, with a breakdown into phases. Your session checks the draft and puts the skill's one ask, a declared stop ([Sessions](sessions.md)):

```text
Build plan — market-sizing
Three phases, lowest risk first: 1, the source table; 2, the size
and growth figures, with their charts; 3, the chapter's text. No
contradiction with the requirements or the locked design.
This is your last stop before G2, save a stop a skill declares or
Display, don't ask names.

Do you take this order, risk ordering and count?
1. Take the breakdown (Recommended)
   Gives: the doc is filed and the first phase starts.
   Costs: no further question before G2, save at such a stop.
2. Change it
   Gives: the order or count you name.
   Costs: the build plan is rewritten before any phase starts.
```

You pick Take the breakdown. Display, don't ask is in [The model](the-model.md).

## Building the phases

For each phase, the `phase-pickup` skill has agents read what the phase touches, write its plan and check it; it stops for you if the plan takes on work no build-plan row or requirement asks for, or needs the architecture doc's seams or recorded decisions changed. The `implement` skill hands the plan to one writing agent and runs your `verification` binding's checks: the writer's own report is never the evidence. A failed check sends the work back, at most twice; then an agent finds the cause, and a fault in the plan gets one correction and one more check, while anything else stops for you ([When it stops](when-it-stops.md)). Your session checks each phase in. To start a step yourself, say "pick up phase 2" or "implement phase 2" ([Skills](skills.md)).

The session that built phase 1 hands off at the start of phase 2's pickup, whatever its context: with the `session-launch` binding on, it starts the next session itself; without it, you get one line to paste into a fresh session ([Sessions](sessions.md)).

## The review

After the last phase, the `review-cycle` skill reviews the whole feature branch: agents hunt for problems from several angles, and another agent tries to refute each finding. A finding confirmed as real is fixed by default and listed at your next gate. It stops for you only on a finding your session disputes, one it proposes to defer, a fix that would change the scope, or one only a locked decision can settle:

```text
Review — finding 3, confirmed
One market's growth figure uses last year's sales; its chart uses
this year's. The fix needs a choice the design left open: which
year's data the report is fixed to, so I propose to defer it.

Fix, defer or reject finding 3?
1. Defer (Recommended)
   Gives: G2 sooner; the deferral is recorded for later work.
   Costs: the figure and its chart disagree in the chapter.
2. Fix
   Gives: figure and chart agree; the report uses this year's data.
   Costs: a fix round and the checks again first.
3. Reject
   Gives: nothing changes.
   Costs: the finding is dropped.
```

You pick Fix, fixing the report to this year's data. A writing agent fixes it, the checks run again, and the fixes are checked in. The rule for findings is in [The model](the-model.md).

## Accepting the feature

With the review done, its fixes in and the checks green at the head, the `g2-accept` skill runs G2; "accept the feature" or "ready for G2" starts it yourself. A preflight audits the feature, each item PASS, FAIL or UNVERIFIABLE with its evidence; a FAIL is fixed and audited again before you are asked:

```text
G2 — market-sizing
Audit: every item PASS, with its evidence, save the check only you
can make: read the chapter and confirm each figure matches its
source, with your word.
Taken by default since the last gate: review findings 1 and 2,
fixed.
Light lane work closed by class, not yet shown: none.
A yes records your ruling and authorizes the product docs, the merge
and the close-out. It is itself the word to merge, with no second
stop.

Do you accept the feature?
1. Accept (Recommended)
   Gives: the feature accepted, documented and merged.
   Costs: none beyond the audit above.
2. Not yet
   Gives: the branch stays open; say what to change.
   Costs: nothing merges or is recorded as accepted.
```

You pick Accept, confirming the figures. Your session records your ruling, and only then has the product docs written where your `product-docs` binding says they live; with that binding unbound, it reports them as not applicable. It shows you what it wrote as a diff, and merges. Then it closes the branch out and hands off to the next task. Answering "accept, but fix X" would have had the change made, checked and audited again first ([Gates](gates.md)).

This chart draws the run above.

```text
Flow: a design topic to G1, then one feature taken through G2
G0: you agree to the topic and its scope
  v
design doc: SETTLE and FORKS
  v
G1: you lock the design; its backlog written, the branch merged
  v
G0: you agree to the feature and its scope
  v
requirements doc: the same two stops
  v
architecture doc: Take the breakdown
  v
For each phase:
  from phase 2: hands off at the start of its pickup
  write its plan and check it; one writing agent, the checks;
  your session checks each phase in
  v
After the last phase, it reviews the whole feature branch:
confirmed findings fixed by default; it stops for you only on
a dispute, deferral, scope change or locked decision
  v
G2: you accept the feature; product docs written, merges,
closes the branch out and hands off
```

## Two other reviews

The Reviews group in [Skills](skills.md) names two skills Fernway did not need.

The `review-pr` skill reviews an open pull request: say "review PR 42" or "is that PR safe to merge". Where the `review-cycle` skill reviews a branch before any pull request exists, this one reviews the final diff you will merge, and checks the pull request's own description and ticked boxes as claims. It needs your `vc` binding's slots for reading a pull request, its diff and its comments; where any is missing, unfilled or `none`, as with no pull-request host, it stops and points you to the `review-cycle` skill. Two bindings are optional: without `issues`, your issue tracker's binding, it reads no linked issue, and without `verification` it runs no checks and its review says so. It shows you the review in full and posts nothing before your word, silence not counting, then posts it as a comment-only review, never an approval or a request for changes. The ruling is then yours: on a feature nothing is fixed without it, and the review is evidence for G2; on light lane work it fixes a confirmed blocker on the same branch. It never merges, approves or closes the pull request.

Type the `docs-review` skill yourself to review programming docs, such as a README or a tutorial, against the code they describe: accuracy first, then clarity, then structure. It sends no agents and writes a findings report, grouped Critical, High, Medium and Low; it never rewrites the docs. It reviews the docs your `product-docs` binding locates, or else the paths you name, and says which; with your `verification` binding filled it can run a documented example, and otherwise only reads it. It has no stop of its own: the ruling and the fixes are yours.

Next: [The model](the-model.md)

Index: [Guide](README.md)
