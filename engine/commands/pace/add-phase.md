---
name: pace:add-phase
description: Add a new phase to current milestone
argument-hint: "[phase-name]"
allowed-tools: [Read, Write, Edit, Bash]
---
<!-- Source of truth: engine/commands/pace/add-phase.md. Edits land there, then runtime/scripts/sync-commands --install regenerates the machine tree; machine copies are never hand-edited. -->

<objective>
Add a new phase to the current milestone's roadmap.

**When to use:** Scope expansion during milestone, adding planned work.
</objective>

<execution_context>
@engine/workflows/roadmap-management.md
</execution_context>

<context>
$ARGUMENTS

**Project state - load from the CURRENT project, never the launch directory.** Run `pwd`; the project root is the current working directory. Read each of the following from the project root using absolute paths:
- `.pace/PROJECT.md`
- `.pace/STATE.md`
- `.pace/ROADMAP.md`
If `.pace/` does not exist in the current working directory, STOP and ask the user for the project root. Never resolve `.pace/` against $HOME or the directory the session was launched from.
</context>

<process>
Follow workflow: @engine/workflows/roadmap-management.md

Execute: **add-phase** operation
</process>

<success_criteria>
- [ ] Phase added to ROADMAP.md
- [ ] Phase directory created
- [ ] STATE.md updated with new phase
</success_criteria>
