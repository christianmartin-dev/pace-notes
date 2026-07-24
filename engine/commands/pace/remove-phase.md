---
name: pace:remove-phase
description: Remove a future (not started) phase
argument-hint: "<phase-number-or-name>"
allowed-tools: [Read, Write, Edit, Bash]
---
<!-- Source of truth: engine/commands/pace/remove-phase.md. Edits land there, then runtime/scripts/sync-commands --install regenerates the machine tree; machine copies are never hand-edited. -->

<objective>
Remove a future phase from the roadmap and clean up its directory.

**When to use:** Scope reduction, removing phases that haven't started.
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

Execute: **remove-phase** operation
</process>

<success_criteria>
- [ ] Phase removed from ROADMAP.md
- [ ] Phase directory cleaned up (if empty)
- [ ] Subsequent phases renumbered
- [ ] STATE.md updated
</success_criteria>
