<purpose>
Resume Pace Notes work after a session break. Reads STATE.md to restore context, determines current loop position, and routes to exactly ONE next action. Includes handoff lifecycle management.
</purpose>

<when_to_use>
- Starting a new session on an existing Pace Notes project
- Context was cleared (new conversation)
- Handoff from another session
- User asks to "continue" or "resume" Pace Notes work
</when_to_use>

<loop_context>
Determined dynamically by reading STATE.md.
This workflow figures out where we are, not assumes it.
</loop_context>

<philosophy>
**Single next action:** Resume determines state and suggests exactly ONE action.
No multiple options. Prevents decision fatigue. User can redirect if needed.

**Handoff lifecycle:** Handoffs are consumed on resume, then archived or deleted.
</philosophy>

<required_reading>
**Project state - load from the CURRENT project, never the launch directory.** Run `pwd`; the project root is the current working directory. State the resolved project root, then read each of the following from it using absolute paths:
.pace/STATE.md
If `.pace/` does not exist in the current working directory: in a driven segment (HEADLESS_CONTRACT active), halt loudly, name the current working directory in an error line, and end the segment without asking; otherwise STOP and ask the user for the project root. Never resolve `.pace/` against $HOME or the directory the session was launched from.
</required_reading>

<references>
@engine/references/context-management.md
@engine/references/loop-phases.md
</references>

<process>

<step name="verify_pace_exists" priority="first">
1. From the resolved project root stated while loading required reading, check for `.pace/STATE.md` using its absolute path:
   ```bash
   PROJECT_ROOT="$(pwd -P)"
   ls "$PROJECT_ROOT/.pace/STATE.md" 2>/dev/null
   ```
2. If not found in an interactive session:
   - STOP and ask the user for the project root.
   - Re-run the check from the user-provided root; never resolve `.pace/` against $HOME or the launch directory.
   - If the user confirms that root is genuinely uninitialized, offer `/pace:init` (the init-project workflow) as the fallback, then exit the resume workflow.
3. In a driven segment, the required-reading guard has already halted and ended the segment before this step; never ask a question here.
4. If found: proceed with resume.
</step>

<step name="detect_handoffs">
**Check for handoff files:**

1. Search for handoff files:
   ```bash
   ls -t .pace/HANDOFF*.md 2>/dev/null | head -5
   ```

2. If handoff argument provided ($ARGUMENTS):
   - Use specified handoff path
   - Validate it exists

3. If no argument but handoffs found:
   - Use most recent handoff (by modification time)
   - Note: `.pace/HANDOFF-{context}.md` is standard pattern

4. Track handoff for lifecycle:
   - Store path for later archive/delete
   - Will be consumed after resume proceeds
</step>

<step name="load_state">
1. Read `.pace/STATE.md`
2. Extract:
   - Current Position (phase, plan, status)
   - Loop Position (PLAN/APPLY/UNIFY markers)
   - Last activity (what was happening)
   - Session Continuity section:
     - Stopped at
     - Next action
     - Resume file
     - Resume context
</step>

<step name="verify_project_path" priority="before_load_context">
**Project path disambiguation check.** Pace Notes uses relative `.pace/` paths, so cwd determines which project a command resolves against. When multiple Pace Notes projects exist on the machine (e.g., `~/.pace/` and `/path/to/other-project/.pace/`), a wrong cwd can pair a fresh terminal with the wrong project's STATE.md and handoff. This step catches that.

1. If a handoff was detected in `detect_handoffs`:
   - Read its header and extract the `**Project Path:**` field.
   - Compare against current `pwd`.

2. If a stamped path exists and differs from `pwd`:
   - Hard-fail with:
     ```
     Pace Notes resume aborted: project path mismatch.

       Handoff belongs to: {stamped path}
       Current directory:  {pwd}

     cd to the correct project and retry, or pass the handoff path
     explicitly as $ARGUMENTS if you know this is intentional.
     ```
   - Exit without loading state.

3. If the handoff has no `**Project Path:**` field (predates this change):
   - Emit one-line soft warning:
     ```
     Note: handoff has no project path stamp (legacy file). Resume proceeding against {pwd}.
     ```
   - Continue to `load_resume_context`.

4. Also check STATE.md Session Continuity `Project path:` line if present. Same logic: hard-fail on mismatch, soft-warn when absent, otherwise proceed.

5. If the user passed a handoff path via `$ARGUMENTS` that resolves to an absolute path outside cwd's `.pace/`, that is an explicit override; skip the check and proceed.
</step>

<step name="load_resume_context">
1. If handoff detected in previous step:
   - Read handoff file content
   - Present as "HANDOFF CONTEXT DETECTED" section
   - Extract key information (decisions, gaps, next actions)

2. If resume file specified in STATE.md (and no handoff):
   - Read the resume file (PLAN, SUMMARY)

3. Build mental picture of:
   - What was accomplished
   - What's in progress
   - What's next
   - Any decisions or gaps from handoff
</step>

<step name="determine_single_action">
Based on loop position, determine **exactly ONE** next action:

| Loop State | Single Next Action |
|------------|-------------------|
| PLAN ○ (no plan yet) | `/pace:plan` |
| PLAN ✓, APPLY ○ (plan awaiting approval) | `/pace:apply [plan-path]` |
| PLAN ✓, APPLY ✓, UNIFY ○ (executed, not reconciled) | `/pace:unify [plan-path]` |
| All ✓ (loop complete) | `/pace:plan` (next phase) |
| Blocked | "Address blocker: [specific issue]" |

**Do NOT offer multiple options.** Pick the ONE correct action.
</step>

<step name="report_and_route">
Display to user with ONE next action:

```
════════════════════════════════════════
PACE NOTES PROJECT RESUMED
════════════════════════════════════════

Project: [from PROJECT.md]
Phase: [N] of [M] - [Phase Name]
Plan: [NN-PP] - [plan description]

Loop Position:
┌─────────────────────────────────────┐
│  PLAN ──▶ APPLY ──▶ UNIFY          │
│   [✓/○]    [✓/○]    [✓/○]          │
└─────────────────────────────────────┘

Last Session: [timestamp]
Stopped at: [what was happening]

────────────────────────────────────────
▶ NEXT: [single command with path]
  [brief description of what it does]
────────────────────────────────────────

Type "yes" to proceed, or provide context for a different action.
```

**IMPORTANT:** Do NOT show numbered options (1, 2, 3, 4).
Show exactly ONE suggested action with the standard Pace Notes routing format.
</step>

</process>

<step name="handoff_lifecycle">
**After user proceeds with work:**

When user confirms next action (e.g., "yes", "1", "approved"):

1. **Archive handoff** (if one was consumed):
   ```bash
   mkdir -p .pace/handoffs/archive
   mv .pace/HANDOFF-{context}.md .pace/handoffs/archive/
   ```
   - Preserves history while removing from active path
   - Alternative: delete if archive not needed

2. **Clean orphaned handoffs:**
   ```bash
   # Find handoffs older than current phase
   find .pace -maxdepth 1 -name "HANDOFF*.md" -mtime +7 -type f
   ```
   - Move to archive or delete
   - Prevents accumulation of stale handoffs

3. **Update STATE.md:**
   - Clear "Resume file" if it pointed to handoff
   - Handoff context now integrated into session
</step>

</process>

<output>
- Context restored from STATE.md and/or handoff
- Handoff content presented if detected
- User informed of current position
- Exactly ONE next action suggested
- User can proceed or redirect
- Handoff archived after work proceeds
</output>

<error_handling>
**STATE.md corrupted or incomplete:**
- Report what's missing
- Suggest: run project initialization to reinitialize (destructive) or manual repair

**Conflicting information:**
- STATE.md says X, but files suggest Y
- Report discrepancy
- Ask user to clarify actual state

**No resume context:**
- If SESSION CONTINUITY section empty:
- Fall back to loop position
- Suggest based on what files exist

**Stale handoff:**
- If handoff older than STATE.md modifications
- Trust STATE.md, note handoff may be outdated
</error_handling>
