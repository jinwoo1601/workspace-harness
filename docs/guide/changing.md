# Changing the harness

This page is for changes to the harness itself, not to a project that uses it.

## Read the foundation doc first

[The foundation doc](../foundation.md) explains each of the eleven principles in the [README](../../README.md#the-principles) and what became of the harness's founding principles. No session loads it and no project copies it. It is for anyone changing the plugins. The reasons the kernel is one page are in `adr-0530` and the harness-refactor design's section on what a project holds.

## Changing the kernel

Kernel rule 10 says how the kernel page changes. After a plugin upgrade, run the `kernel` call in each project to refresh that project's copy (step 7 of `/harness:new-project`). The same call removes from the project's `.claude/settings.json` the permission rules the harness has retired from its templates.

## Changing a skill, a call or a template

Each rule lives in one file, so changing a rule means changing that file, and the guide only points to it. When a template drops a permission rule, add the rule to `RETIRED` in `plugins/harness/scripts/project.py`, so the `kernel` call removes it from the projects that already hold it. A change to this repository runs on the one path this guide describes, as any project's work does.
