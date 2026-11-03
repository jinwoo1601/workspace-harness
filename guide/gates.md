# Gates

How to rule each gate knowing what a yes commits and what stays open: what G0, G1, G2 on a feature or on light lane work, and the SETTLE forks put to you, what a yes authorizes, and how to override a default, wait or decline.

A gate is where you rule. Your session gathers the evidence and puts the question; "locked" and "accepted" are your words, never its own. This page shows what each gate puts to you, what a yes lets your session do, and how to change a default, wait or decline. [A first run](a-first-run.md) walks one design topic and one feature through them.

## What every gate puts to you

A gate comes as one message, its question then put to you in a dialog. The message states the issue and asks one question. It shows each default your session has taken, with its option's words, so you can change it in the same answer. A choice your session may not take by default comes as a ruling of its own, never among the defaults. It says what a yes authorizes and what stays open either way. And it lists, word for word, the light lane work your session has closed by class and not yet shown you, or says there is none.

A ruling is a clear word, the word with clear changes to defaults it names, or a clear decline. Any other answer is no ruling, and your session asks again, naming what was unclear. Nothing is read from tone: silence, enthusiasm or a "looks good" is not a ruling.

## G0: opening a topic or a feature

Say "start a design topic", "open a new feature" or "open a prototype"; the `g0-open` skill runs it. G0 asks only whether you agree to the topic, or the backlog feature, and its scope. Shown as defaults:

- for a feature, its user story, "As a ..., I want ..., so that ...", drafted from its backlog row and the locked design;
- for a feature, its track, lite or full, as its backlog row is marked;
- for a feature, its path, as its backlog row names it, `development` where it names none;
- the lane: design for a topic, feature for a feature, prototype for a prototype, whose only scope is the question it answers;
- where `trees` is on, whether it runs alongside each active branch, each stated independent or not ([Parallel work](parallel-work.md)).

A feature comes from a locked design: your session names the design and the feature's row in its backlog. Where it can name neither, it puts no feature scope and offers to open a design topic instead.

You may change any default in the same answer. A story you reword is taken as worded. A change of track to full is taken. A change to lite on a row G1 marked full would amend what G1 ruled, so your session stops with two options: open the feature on the full track now, or re-lock the row as lite at G1 first. Changing the lane to light or lab is a decline: G0 opens neither. Changing it between design and feature changes what is opened, a change of scope, so your session stops. A wait stops the branch with nothing written, and the item stays on its backlog line.

A yes lets your session make the branch, where it is not made yet, and record the scope with each default as you ruled it. Nothing is recorded before your agreement.

## The SETTLE forks

Before a design, or a feature's requirements, is written down, two stops come in the skill that writes it: the `system-design-doc` skill for a design, the `feature-requirement-doc` skill for a feature's requirements.

SETTLE is the first. You and your session work the content out in conversation until it is settled. For a design: what the system tracks and the rules that move it, the decisions it puts to whoever drives it, how it behaves, and what it owns and deliberately leaves undecided; for a document or other deliverable, its audience and purpose, its intent, its form and constraints, its sources and its exclusions, with no part list, since its parts are cut later in the requirements. For requirements: the user story as G0 recorded it, confirmed rather than reopened, then the scope and what is out of it, the observable behaviour, each requirement with its priority and its check, and the acceptance criteria for G2. Nothing is drafted until you agree it: the agent that writes the doc records decisions and never makes one, so anything left unsettled would be invented.

A genuine unknown leaves SETTLE as an open item and comes back at FORKS, the second stop. There your session lays the trade-off out in prose and you rule; it neither forces a choice on you nor picks one quietly. On a design, each ruling is recorded as a decision, keeping the option that lost and why; on requirements, a fork is a question of scope, priority, a deferred non-goal or a requirement's value. What stays unresolved is parked in the doc as open, and the docs after it inherit it.

## G1: locking a design

Say "lock the design" or "ready for G1"; the `g1-lock` skill runs it. First a preflight asks: is every fork ruled, every decision marked locked, every open question listed with an owner, every feature named? It also checks that every changed file lies where your bindings keep design and feature docs, and the status file's budget. You see the answers as found, the changed files and the budget check. A status file over its budget comes to you first, as a question of its own: waive or trim. Anything unruled goes back to the design conversation, not to the gate.

Your session also shows each feature the design breaks into, with its proposed mark: lite only where the locked design fixes every choice down to the file, with the passages that fix them and its numbered acceptance criteria; full otherwise; and, where your project composes a path, the path it takes. Your ruling covers the marks and the paths.

Then it asks for your explicit lock, and says that the lock is also the word to merge: there is no second stop. On your lock it marks the design locked, writes the feature backlog, shows you those edits as a diff, and merges the design branch.

## G2 on a feature

Say "accept the feature" or "ready for G2"; the `g2-accept` skill runs it, once the review cycle is done and its fixes are in, and the project's checks are green at the head you are shown. A preflight audits the feature, each item PASS, FAIL or UNVERIFIABLE with its evidence. A FAIL is fixed and the audit run again, never put to you as acceptable, save a check only you can make, which comes to you with the word, and a status file or architecture doc over its budget, which comes first as its own waive-or-trim question.

The message carries the audit word for word; the checks only you can make, with the statement asked beside the word; and each default your session took for which G2 is the next gate, such as a catch-up, CHANGELOG or fix-versus-defer take.

A yes authorizes the record of your ruling, the product docs, where your `product-docs` binding locates any, the merge and the close-out; it is itself the word to merge, with no second stop. Your session shows you what it wrote after the ruling as a diff, then merges. Answer "accept, but fix X" and it makes the change, checks it in, runs the checks green and audits again; it asks again only on a failure, on an item it could not verify that the audit you ruled on did not carry, or on a change that needs a ruling of its own.

## G2 on light lane work

Light lane work closes at G2 too, its class beside it, as in "G2 · light lane · slim". Say "accept" or "ready for G2" when it is ready to merge; the `g2-lite` skill runs it. An issue whose close your bindings delegate goes straight on to it, with no word from you. The words are the same as for a feature: which skill runs follows the branch's lane, and is never put to you.

The class, slim, prose or trivial, is declared when the work starts, and sets how deep the review goes. First the changeset is measured against your bounds: a prose or trivial changeset that does not fit them is taken as slim. On slim an agent audits the changeset; on prose or trivial your session checks the status file's budget. A status file over its budget comes to you first, as a question of its own: waive or trim. The review runs at that class, or, where one already ran at that depth or deeper, is confirmed rather than repeated. If the review's fixes take a prose or trivial changeset past your bounds, it is measured again before the close and taken as slim: the audit and the review run again at slim.

Then the close is worked out from the class, the size, the review, the audit and any check only you can make. Where your bindings delegate the close it comes to, your session closes and merges the work itself: that is closed by class, not a G2, outright for `delegated`, listed for you at your next stop for `audited`. Otherwise it stops for your ruling on the changeset, with the bounds, the audit and the review in view. If you asked to see the close, it is yours.

Your ruling, or a delegated close, lets your session write the close-out, the CHANGELOG line and the project's records, show you those edits as a diff, and merge, with no second stop. At G1 and here, a conditional word is no ruling: "lock, but fix X" is not a lock, so the change is made as work and the gate put again.

This chart draws how the light lane's close is routed.

```text
Flow: how the light lane's close is routed
you say "accept" or "ready for G2"; or an issue whose close
your bindings delegate goes straight on
  v
the changeset measured against your bounds: prose or
trivial that does not fit them is taken as slim
  v
slim: an agent audits; prose or trivial: the budget checked
  v
the review at that class, run or confirmed; if its fixes take
prose or trivial past your bounds: audit and review again at slim
  v
the close worked out from class, size, review, audit and
any check only you can make
  |
  +-- your bindings delegate it: closed by class, not a G2,
  |   outright for delegated, listed at your next stop
  |   for audited
  +-- otherwise, or you asked to see it: G2, its class beside
  |   it, and it stops for your ruling
  v
close-out, CHANGELOG line, records, shown as a diff,
then merge, with no second stop
```

## The classes binding

The `classes` binding sets the bounds: the most changed lines and files a trivial changeset may have, the paths every file of a prose changeset must match, which take only files no agent or script runs, and the most items one batch may hold. Its last slot names the closes your session makes without your ruling: `delegated`, `audited`, both, or `none`. While it is missing or unfilled, prose and trivial work is taken as slim, no batch passes its cap, and nothing is delegated: every close is yours.

## Working an issue

Say "tackle an issue" or "work the issue backlog". The `tackle-issue` skill works one open issue, or a batch of deferrals you name, end to end in the light lane:

1. It picks the issue you name, or else the oldest that can be worked, skipping any already in flight, assigned to someone else, or labelled blocked, duplicate or waiting on an answer, and says which it picked and which it skipped. With no issue tracker in your bindings, you name the task in conversation.
2. It reads the issue and its thread. An issue too unclear to work without you, out of scope, needing a product decision or with no claim it can reproduce, stops the run: its findings and questions go where the issue lives, or to you, and nothing is changed.
3. It declares the class: yours if you named one, else its own, stated and gone on with; a batch takes its items' highest. Then it cuts the branch.
4. An agent proves the cause with evidence, reading only; no fix is written before. One writer then makes the fix, and the project's checks run on it: the writer's own claim is never the check.
5. A failed check sends the fix back. After the second failed fix it stops and brings both reports to you.
6. It opens the changeset, and never merges it, closes the issue or approves anything.
7. It checks the bounds, then has the changeset reviewed at its class.
8. It reports: the issue, the branch, what changed, what the checks ran and returned, the review's verdict and what was fixed under it, and what you must check before merging.

Where your bindings delegate a close, it then goes straight on to the `g2-lite` skill in the same session; otherwise it stops, and the work waits for your "accept". It works one issue, or one batch, per run. Where `trees` is on, it may also stop for you to rule whether it runs alongside an active branch or waits, and it stops once its branch is cut, the work going on in the branch's own session.

## Defaults, waiting and declining

Between gates your session takes each recommended option and lists it at the next gate with the option's words. It stops instead for an option that would amend a locked doc, merge, publish, delete outside its tree, change your settings or change the scope, and where the options differ in your own time. [The model](the-model.md) has the whole rule.

A clear decline unlocks nothing a yes would.

At G1 and G2, on a feature or on light lane work, you may also give the word early: in the session running the gate, once the gate has started and before its message comes. The words that start the gate are not a word, and a word given in an earlier session counts for nothing. An early word stands where the first preflight passes on every item, and the message is still shown, as information. A failure voids it and the gate is asked again; an item that could not be verified is asked with the gate in full.

Next: [Parallel work](parallel-work.md)

Index: [Guide](README.md)
