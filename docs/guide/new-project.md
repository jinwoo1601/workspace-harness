# Start a project

`/harness:new-project` sets up a project in one conversation. The talking is the skill's, and every write is a call's. Its steps are in [`plugins/harness/skills/new-project/SKILL.md`](../../plugins/harness/skills/new-project/SKILL.md).

## What the skill asks

The skill's steps 1 to 4 set the order. You see the [machine report](machine.md#read-the-machine-report) and the offer of the [auto-mode setup](automode.md), name the folder, and answer the project's facts: its name, each slot of the four sections below, its domain plugins and whether it builds code. For a new project the skill offers `<clone>/<Name>` as the folder, where `<clone>` is the folder holding the `harness-base` marketplace your sessions use, found at run time and shown in the machine report's `new-project folder` line. It uses another folder only when you name one, and offers no default when the marketplace is not a local clone. The release's `.gitignore` ignores every top-level entry but its own, so a project made there, and the `.scratch/` and `__pycache__/` folders the calls leave, never show as untracked in the clone. A folder that holds `.claude/harness.json` is an old 1.x project, which the skill moves instead (see [Move an old project](migrate.md)). Step 4 says when the skill may write. Kernel rule 9 says what happens to a fact you leave unanswered, and the `scaffold` call writes nothing until every slot has an answer, `none` where the slot allows it.

## The four sections of `CLAUDE.md`

A project's facts live in four sections of its own `CLAUDE.md`. Skills read them as loaded context, and calls read them by slot name. The slot list and each slot's question are in [`plugins/harness/templates/claude-md-sections.md`](../../plugins/harness/templates/claude-md-sections.md).

- **Docs** says where design docs, requirements docs and product docs live.
- **Version control** names the system (`git`, `plastic` or `none`), the main branch, the landing rule and who merges. [Landing](landing.md) explains the three landing rules.
- **Verification** names the fast check, the full check that runs on the tree that lands, how you run a check only a person can make, and the hold-list. An optional `No-check paths` line, not in the template, names the paths no check reads; a landing wholly under them skips the full check (see [Landing](landing.md)).
- **Sessions** says where the project's memory lives, how its trees are made, and the model and effort each work session and build session starts with, such as `opus xhigh`.

A domain plugin can add or replace lines in these sections. Step 3 of the skill says which of those lines it asks and which it only shows.

## The hold-list

The hold-list is the `Hold-list` line of the Verification section. It names the kinds of acceptance criteria that wait for your verdict, such as a playtest or a check only a headset can make. `none` is a valid answer. The contract's "Done" section then says how the build treats your criteria, and [The one path](path.md#g2-is-evidence) explains the hold-list and the look-list.

## What the scaffold writes

Once you agree, the skill writes the answers to a JSON file and runs the `scaffold` call on the target. The call refuses a folder that holds anything but version-control metadata. It writes:

- `CLAUDE.md`, with the four sections filled in.
- `.claude/settings.json`, with the enabled plugins, the marketplaces they come from, a few permission rules and each domain plugin's settings fragment.
- `.claude/rules/CONSTITUTION.md`, the project's copy of the kernel page.
- A `STATUS.md` in the memory folder, with its headings and no work yet.

Under git it starts the repository on the main branch and makes one first commit. Under Plastic SCM the folder must already be a Plastic workspace. If any step fails, the call removes everything it wrote.

The call refuses a slot value that `start` or `launch` would later refuse, so a new project can open its first work: under git, a Trees value other than `native`, and a Build session value not of the form `<model>` or `<model> <effort>`. It does not run the Full check you gave. A Full check that cannot pass on the scaffolded tree, such as `claude plugin validate .` before the product's manifest exists, refuses every landing but a no-check one until the work builds what it checks, and the skill says so when you answer it.

The call ends by naming any install step the settings it wrote do not cover. Normally there is none, and it says `install: none`: the settings declare the marketplaces and enable the plugins, which load when a session opens in the project's folder. Claude Code may first ask you to trust the folder. If a session there does not load them, run the lines in [Install the plugins for the project](migrate.md#install-the-plugins-for-the-project) from the project's folder. For a project that builds code, the skill then offers pstack's `/pstack:create-verification-skill` once. The harness-refactor design's section on the builder gives the reason: the builder can then drive the real app, not only run a test command.

## Change a slot later

The `slot` call changes one slot's value in a project already on the harness: `slot.py --slot "Sessions / Trees" --value native`, run from the project. It makes the checks the scaffold makes on the changed slot, refuses a git Trees value other than `native` and a Build session not of the form `<model>` or `<model> <effort>`, and commits the change to `CLAUDE.md` on the main branch under the landing lock, so a wrong answer at setup is not fixed by a hand edit. A wrong Trees or Build session already in another slot does not stop it, so the two are fixed one call at a time. It writes the value whole: a domain plugin's line is not fitted around it as setup fits an answer. When Trees moves to or from `one checkout`, the call also adds or removes each enabled domain plugin's in-place settings fragment. It refuses a change of System, Main branch or Memory: each is a move of the repository or the memory with the line, not a slot change. The doctor reports a git Trees value other than `native` and a Build session not of that form, and names this call as the fix.

## Keep the kernel copy current

After a harness upgrade, the `kernel` call refreshes the project's copy of the kernel page, and `kernel.py --check` reports whether the copy matches the installed plugin without writing anything.

The refresh also removes from `.claude/settings.json` each permission rule the harness has retired from its templates, and names each rule it removes. It removes a rule only where the text is exactly the retired rule, in the list the harness retired it from. Every other rule the project holds stays. It rewrites the file only when it removes a rule, and `kernel.py --check` never touches it.
