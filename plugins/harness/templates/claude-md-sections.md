These four sections hold a project's facts for the harness. Copy them into the project's own `CLAUDE.md` and fill every slot. A skill reads a fact only from here; a slot left empty is asked for, never guessed (kernel rule 9).

## Docs

- Design docs: <the folder for one topic, holding its design.md, trail.md, decisions/ and recon/, such as docs/design/<topic>/>
- Requirements: <the folder for one piece of work, holding its requirements.md, trail.md and landing.md, such as docs/features/<work>/>
- Product docs: <where the docs of what was built live, or none>

## Version control

- System: <git, plastic or none>
- Main branch: <its name>
- Landing rule: <local, forge or none>
- Who merges: <the landing call, or the person who presses merge on the forge>

## Verification

- Fast check: <the command run after each change>
- Full check: <the command run on the tree that lands>
- Human check: <how a person runs a check only a person can make, or none>
- Hold-list: <the kinds of criteria that wait for the human's verdict, or none>

## Sessions

- Memory: <where STATUS, the dated notes and the items live>
- Trees: <native, the one value System git takes; one checkout, for a project with no version control that runs one thing at a time in its one checkout; or where the project keeps its own trees>
- Build session: <the model each work session and build session is launched with, then optionally its effort, one of low, medium, high, xhigh or max, such as opus xhigh>
