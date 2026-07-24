---
name: pace:unify
description: Reconcile plan vs actual and close the loop
argument-hint: "[plan-path]"
allowed-tools: [Read, Write, AskUserQuestion]
---
<!-- Source of truth: engine/commands/pace/unify.md. Edits land there, then runtime/scripts/sync-commands --install regenerates the machine tree; machine copies are never hand-edited. -->

<objective>
Reconcile plan versus actual results, create SUMMARY.md, and close the loop.

**When to use:** After APPLY phase complete. This is MANDATORY - never skip UNIFY.

Creates SUMMARY.md documenting what was built, decisions made, and any deferred issues.
</objective>

<execution_context>
@engine/workflows/unify-phase.md
@engine/templates/SUMMARY.md
</execution_context>

<context>
Plan path: $ARGUMENTS

**Project state - load from the CURRENT project, never the launch directory.** Run `pwd`; the project root is the current working directory. Read each of the following from the project root using absolute paths:
- `.pace/STATE.md`
If `.pace/` does not exist in the current working directory, STOP and ask the user for the project root. Never resolve `.pace/` against $HOME or the directory the session was launched from.
Read the PLAN.md being unified from the project root.
</context>

<process>

<step name="validate_preconditions">
1. Confirm PLAN.md exists at $ARGUMENTS path
2. Confirm APPLY phase was executed (tasks completed)
3. If SUMMARY.md already exists: "Loop already closed. SUMMARY: {path}"
</step>

<step name="reconcile">
Follow workflow: @engine/workflows/unify-phase.md

Compare plan to actual:
- Which tasks completed as planned?
- Any deviations from plan?
- Decisions made during execution?
- Issues discovered but deferred?
</step>

<step name="create_summary">
Create SUMMARY.md in same directory as PLAN.md:
- Document what was built
- Record acceptance criteria results
- Note any deferred issues
- Capture decisions made
- List files created/modified
</step>

<step name="update_state">
Update STATE.md:
- Loop position: PLAN ✓ → APPLY ✓ → UNIFY ✓
- Phase progress if plan completes phase
- Performance metrics (duration)
- Session continuity (next action)
</step>

<step name="report">
Display:
```
Loop Closed
════════════════════════════════════════

Plan: {plan-path}
Summary: {summary-path}

PLAN ──▶ APPLY ──▶ UNIFY
  ✓        ✓        ✓

Next: [phase complete message or next plan]

════════════════════════════════════════
```
</step>

</process>

<success_criteria>
- [ ] SUMMARY.md created
- [ ] STATE.md updated with loop closure
- [ ] User knows next action
</success_criteria>
