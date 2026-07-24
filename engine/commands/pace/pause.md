---
name: pace:pause
description: Create handoff file and prepare for session break
argument-hint: [reason]
allowed-tools: [Read, Write, Bash, AskUserQuestion]
---
<!-- Source of truth: engine/commands/pace/pause.md. Edits land there, then runtime/scripts/sync-commands --install regenerates the machine tree; machine copies are never hand-edited. -->

<objective>
Create a HANDOFF.md file capturing current context and update STATE.md for session continuity.

**When to use:** Before ending a session, switching context, or when context limit is approaching.
</objective>

<execution_context>
@engine/workflows/pause-work.md
</execution_context>

<context>
$ARGUMENTS

**Project state - load from the CURRENT project, never the launch directory.** Run `pwd`; the project root is the current working directory. Read each of the following from the project root using absolute paths:
- `.pace/STATE.md`
- `.pace/PROJECT.md`
If `.pace/` does not exist in the current working directory, STOP and ask the user for the project root. Never resolve `.pace/` against $HOME or the directory the session was launched from.
</context>

<process>
**Follow the pause-work workflow** from `@engine/workflows/pause-work.md`.

The workflow handles:
1. Detecting current position
2. Gathering session context (ask user if needed)
3. Creating HANDOFF-{date}.md with populated content
4. Updating STATE.md session continuity
5. Optional WIP commit
6. Confirmation display

If `[reason]` argument provided, include it in handoff status.
</process>

<success_criteria>
- [ ] HANDOFF.md created with complete context (no placeholders)
- [ ] STATE.md updated with session continuity
- [ ] Next action is clear and actionable
- [ ] Resume instructions provided
</success_criteria>
