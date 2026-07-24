---
name: pace:discuss
description: Explore and articulate phase vision before planning
argument-hint: "<phase-number>"
allowed-tools: [Read, Write, AskUserQuestion]
---
<!-- Source of truth: engine/commands/pace/discuss.md. Edits land there, then runtime/scripts/sync-commands --install regenerates the machine tree; machine copies are never hand-edited. -->

<objective>
Facilitate vision discussion for a specific phase and create context handoff.

**When to use:** Before planning a phase, when goals and approach need exploration.
</objective>

<execution_context>
@engine/workflows/discuss-phase.md
</execution_context>

<context>
Phase number: $ARGUMENTS (required)

**Project state - load from the CURRENT project, never the launch directory.** Run `pwd`; the project root is the current working directory. Read each of the following from the project root using absolute paths:
- `.pace/PROJECT.md`
- `.pace/STATE.md`
- `.pace/ROADMAP.md`
If `.pace/` does not exist in the current working directory, STOP and ask the user for the project root. Never resolve `.pace/` against $HOME or the directory the session was launched from.
</context>

<process>
Follow workflow: @engine/workflows/discuss-phase.md
</process>

<success_criteria>
- [ ] CONTEXT.md created in phase directory
- [ ] Goals and approach articulated
- [ ] Ready for /pace:plan command
</success_criteria>
