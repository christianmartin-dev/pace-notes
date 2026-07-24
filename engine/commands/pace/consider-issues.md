---
name: pace:consider-issues
description: Review deferred issues with codebase context, triage and route
allowed-tools: [Read, Bash, Grep, Glob, Edit, AskUserQuestion]
---
<!-- Source of truth: engine/commands/pace/consider-issues.md. Edits land there, then runtime/scripts/sync-commands --install regenerates the machine tree; machine copies are never hand-edited. -->

<objective>
Review all open issues from ISSUES.md and phase-scoped UAT files with current codebase context. Identify resolved, urgent, and waiting issues. Prevents issue pile-up.

**When to use:** Periodically or before milestone completion.
</objective>

<execution_context>
@engine/workflows/consider-issues.md
</execution_context>

<context>
**Project state - load from the CURRENT project, never the launch directory.** Run `pwd`; the project root is the current working directory. Read each of the following from the project root using absolute paths:
- `.pace/ISSUES.md` (if exists)
- `.pace/STATE.md`
- `.pace/ROADMAP.md`
If `.pace/` does not exist in the current working directory, STOP and ask the user for the project root. Never resolve `.pace/` against $HOME or the directory the session was launched from.
</context>

<process>
**Follow workflow: @engine/workflows/consider-issues.md**

The workflow implements:
1. Find all issue files (ISSUES.md, phase-scoped UAT files)
2. Parse open issues (ISS-NNN, UAT-NNN format)
3. Analyze each against codebase (resolved? urgent? natural-fit?)
4. Present categorized report
5. Offer actions (close resolved, insert urgent, note for planning)
6. Update files as needed
</process>

<success_criteria>
- [ ] All open issues analyzed against current codebase
- [ ] Each issue categorized (resolved/urgent/natural-fit/can-wait)
- [ ] Clear reasoning provided for each categorization
- [ ] Actions offered based on findings
- [ ] Files updated if user takes action
</success_criteria>
