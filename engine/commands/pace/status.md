---
name: pace:status
description: "[DEPRECATED] Use /pace:progress instead"
argument-hint:
allowed-tools: [Read]
---
<!-- Source of truth: engine/commands/pace/status.md. Edits land there, then runtime/scripts/sync-commands --install regenerates the machine tree; machine copies are never hand-edited. -->

> **⚠️ DEPRECATED:** This command is deprecated. Use `/pace:progress` instead.
>
> `/pace:progress` provides the same information plus:
> - Visual milestone progress
> - Smarter routing with single next-action suggestion
> - Optional context argument for tailored suggestions

<objective>
Display current loop position (PLAN/APPLY/UNIFY) and phase progress.

**When to use:** Use `/pace:progress` instead for better routing.
</objective>

<execution_context>
</execution_context>

<context>
**Project state - load from the CURRENT project, never the launch directory.** Run `pwd`; the project root is the current working directory. Read each of the following from the project root using absolute paths:
- `.pace/STATE.md`
- `.pace/ROADMAP.md`
If `.pace/` does not exist in the current working directory, STOP and ask the user for the project root. Never resolve `.pace/` against $HOME or the directory the session was launched from.
</context>

<process>

<step name="read_state">
Read STATE.md and extract:
- Current milestone
- Current phase (X of Y)
- Current plan status
- Loop position (PLAN/APPLY/UNIFY)
- Last activity
</step>

<step name="display_status">
Display formatted status:

```
Pace Notes Status
════════════════════════════════════════

Milestone: [name]
Phase: [X of Y] ([phase name])
Plan: [status]

Loop Position:
┌─────────────────────────────────────┐
│  PLAN ──▶ APPLY ──▶ UNIFY          │
│   [✓/○]    [✓/○]    [✓/○]          │
└─────────────────────────────────────┘

Last: [timestamp] — [activity]
Next: [recommended action]

════════════════════════════════════════
```
</step>

<step name="suggest_next">
Based on loop position, suggest next action:
- If PLAN needed: "Run /pace:plan to create plan"
- If PLAN ready: "Approve plan, then run /pace:apply"
- If APPLY complete: "Run /pace:unify to close loop"
- If UNIFY complete: "Loop closed. Ready for next phase."
</step>

</process>

<success_criteria>
- [ ] Loop position displayed clearly
- [ ] Phase progress shown
- [ ] Next action suggested
</success_criteria>
