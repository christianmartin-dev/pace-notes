---
name: pace:resume
description: Restore context from handoff and continue work
argument-hint: "[optional: handoff path, e.g., '.pace/HANDOFF-phase10-audit.md']"
allowed-tools: [Read, Glob, Bash]
---
<!-- Source of truth: engine/commands/pace/resume.md. Edits land there, then runtime/scripts/sync-commands --install regenerates the machine tree; machine copies are never hand-edited. -->

<objective>
Restore Pace Notes context after a session break, determine current position, and suggest exactly ONE next action.

**When to use:** Starting a new session on an existing Pace Notes project.

**Handoff lifecycle:** Detects handoffs, presents content, archives after work proceeds.
</objective>

<execution_context>
@engine/workflows/resume-project.md
</execution_context>

<context>
$ARGUMENTS (optional handoff path)

**Project state - load from the CURRENT project, never the launch directory.** Run `pwd`; the project root is the current working directory. Read each of the following from the project root using absolute paths:
- `.pace/STATE.md`
If `.pace/` does not exist in the current working directory, STOP and ask the user for the project root. Never resolve `.pace/` against $HOME or the directory the session was launched from.
</context>

<process>
**Follow workflow: @engine/workflows/resume-project.md**

The workflow implements:
1. Verify .pace/ exists
2. Detect handoff files (use $ARGUMENTS if provided, else find most recent)
3. Load STATE.md
4. Present handoff content if detected
5. Reconcile handoff vs STATE.md
6. Determine exactly ONE next action based on loop position
7. Display resume status with single routing
8. After work proceeds: archive/delete consumed handoff

**Key behavior:** Suggest exactly ONE next action, not multiple options.

**Handoff pattern:** `.pace/HANDOFF-{context}.md` (e.g., `HANDOFF-phase10-audit.md`)
</process>

<success_criteria>
- [ ] Context restored from STATE.md and/or handoff
- [ ] Loop position correctly identified
- [ ] Exactly ONE next action suggested (not multiple options)
- [ ] User can proceed or redirect with context
</success_criteria>
