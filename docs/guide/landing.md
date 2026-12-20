# Landing

Landing is the work reaching the main branch. Kernel rule 5 is the rule. The project's `Landing rule` line picks one of three ways to land, and the "The landing" section of the build contract, filled from [`plugins/harness/templates/contract.md`](../../plugins/harness/templates/contract.md), tells the build which one it uses.

## The local rule

The build lands itself by running the `land` call from its own tree:

```sh
py "<plugin root>/scripts/land.py"
```

The contract's "The landing" section and `land.py --help` say what the call does. It holds the project's lander lock for the whole landing, so no other landing runs at the same time. It takes the landing lock only for seconds, to read STATUS before its check and to move the main branch and write its memory after, so memory writes go on during its check (see [Parallel work](parallel.md#the-landing-locks)). On success its last line names the landed commit and says the full check was green, or, where the project's `Full check` is `none`, that no check was run. A landing every path of which, as it reaches the main branch, is under the project's `Design docs` folder or its `No-check paths` runs no full check and takes no heavy slot (rule 5's dated notes of 2026-11-30 and 2026-12-01); its last line says so and names the folders and paths it used. A landing touching any other path runs the check, and so does every landing in a project with neither line, unless its `Full check` is `none`. Harness-plastic's `land` call takes the same exception (see [The domain plugins](domain-plugins.md)). A refusal names its reason (see [When a landing is refused](#when-a-landing-is-refused)).

The landing's memory write marks the work's record landed with the landed commit, `state landed · at <commit>`, writes the dated note, and refreshes the main branch's STATUS entry, the one keyed by the main branch's name. That entry opens with `head <commit> · last landed <work>`, the landed commit and the work, and each landing rewrites that opening and keeps the rest of the entry's text as it stands. A project with no such entry gets one. The rest of the entry, and every other entry, stays yours to keep: where an entry's own text still names the landed work, the close's line `<work> still named by STATUS entries <keys>` says so, and the main session rewrites those entries (see [The main session](main-session.md)).

The optional `No-check paths` line of the Verification section names the paths no check reads, separated by commas. An entry ending in `/` is a folder and counts every path below it; any other entry counts that one file. A `<name>` stands for one path segment, as in the `Design docs` line, so `docs/features/<work>/<doc>.md` counts the top-level docs of every work's folder and none of its subfolders. `none`, or no line, names nothing. An entry that starts with `/` or a `<name>`, or holds `..`, is ignored. Name a path only when no check reads it: a landing under it reaches the main branch unchecked, and the next landing's check runs on a tree that holds it.

This call lands a git project. A Plastic SCM project lands with harness-plastic's `land` call, which its build contract names in its place. That call lands a tree that already holds the main branch's head. Like this one, it takes in memory-only check-ins made on the main branch during the check with no new check (on Plastic, those made from the main checkout), and before a landing that runs no full check it takes in those made since the tree's base, as this one's take-in of the main branch does; it marks the work's record landed with the landed changeset and writes the dated note (see [The domain plugins](domain-plugins.md)).

## The forge rule

Under the forge rule, the build opens a pull request instead of landing. The `Who merges` line decides whether the build merges it or leaves it for a person.

`launch` and `start` take the forge's main branch into the local main branch before they cut a tree, as the tick below does, so a pull request merged outside the harness is in the new tree. When that moves the local main branch, their output says so in a line `<remote>/<forge branch> taken into <main branch> (fast-forward)`, or `(merge <commit>)`. With no remote, the tree is cut from the local main branch. A take-in that fails refuses the launch and leaves the main branch as it was.

The main session's tick notices when the pull request is merged. It fetches the forge's main branch and takes it into the local main branch in the main checkout, by a fast-forward or a merge commit. Then it marks the work's record landed, `at` the main branch's head with the pull request the record already carries, writes the dated note on top, and refreshes the main branch's entry as a local landing does, its opening naming the pull request too: `head <commit> · last landed <work> (<url>)`, with the main branch's head once the forge's main branch is taken in. Where another entry still names the work, its `<work> still named by STATUS entries <keys>` line says so. The remote is the main branch's upstream (`branch.<main>.remote`), else `origin`, else the first remote git lists, and the forge's branch is the one the main branch tracks on a remote (`branch.<main>.merge`, with or without `refs/heads/`), else one of the same name. A main branch whose upstream is a local branch (`branch.<main>.remote` set to `.`) tracks no forge branch. With no remote, or when the take-in conflicts, the tick refuses and writes nothing; a conflicted merge is aborted, so the main branch is left as it was. The next tick tries again.

The tick never pushes. Its line ends with the push that brings the forge level, `push it: git -C "<main checkout>" push <remote> <main branch>`, with `<main branch>:<forge branch>` where the two names differ, and the main session runs that command as its own Bash call. The project's permission rules then decide: where they ask before a push to the main branch, the project reserves that branch and the push waits for your word (kernel rule 6). A push not made loses nothing. The memory commits stay on the local main branch, and the next merge's tick takes the forge's main branch in around them.

## The none rule

A project with no version control has no branch to land on. The build proves the project folder with the `run` call and closes the work with one `write` call.

## When a landing is refused

Kernel rule 5 says what refuses a landing and whose a conflict is. [When things stop](stops.md#a-refused-landing) says what the build does next.
