<purpose>
Execute an approved PLAN.md by running tasks in order with Execute/Qualify verification per task, structured escalation statuses, and diagnostic failure routing at checkpoints. Records results for UNIFY phase reconciliation.
</purpose>

<when_to_use>
- User has approved a PLAN.md (explicit approval required)
- STATE.md shows loop position at PLAN complete, ready for APPLY
- No unresolved blockers from planning phase
</when_to_use>

<loop_context>
Expected phase: APPLY
Prior phase: PLAN (approval just received)
Next phase: UNIFY (after execution completes)
</loop_context>

<required_reading>
**Project state - load from the CURRENT project, never the launch directory.** Run `pwd`; the project root is the current working directory. State the resolved project root, then read each of the following from it using absolute paths:
.pace/STATE.md
.pace/phases/{phase}/{plan}-PLAN.md
If `.pace/` does not exist in the current working directory: in a driven segment (HEADLESS_CONTRACT active), halt loudly, name the current working directory in an error line, and end the segment without asking; otherwise STOP and ask the user for the project root. Never resolve `.pace/` against $HOME or the directory the session was launched from.
</required_reading>

<references>
@engine/references/checkpoints.md (if plan has checkpoints)
@engine/references/loop-phases.md
@engine/references/quality-principles.md
</references>

<process>

<step name="validate_approval" priority="first">
1. Confirm user has explicitly approved the plan
   - Do NOT assume approval — instead, look for an explicit signal ("approved", "execute", "go ahead"), because executing on assumed approval may implement against flawed assumptions that approval review would have caught
   - If approval unclear: Ask "Plan ready at [path]. Approve execution?" and wait
2. Read STATE.md to verify:
   - Loop position shows PLAN complete
   - Correct phase and plan identified
</step>

<step name="load_plan">
1. Read the PLAN.md file
2. Parse frontmatter:
   - autonomous: determines checkpoint handling
   - files_modified: track what we'll change
   - depends_on: verify dependencies met
3. Extract tasks from <tasks> section
4. Note boundaries from <boundaries> section
5. Load acceptance criteria for qualification reference
</step>

<step name="verify_required_skills" priority="blocking">
**BLOCKING CHECK: Required skills must be loaded before execution.**

1. Check if PLAN.md has a <skills> section
2. If no <skills> section: proceed (no skill requirements)
3. If <skills> section exists:
   a. For each skill marked "required":
      - Check if skill has been invoked in current session
      - If not invoked: add to missing_skills list
   b. If missing_skills is not empty:
      - **BLOCK execution**
      - Display:
        ```
        ════════════════════════════════════════
        ⛔ BLOCKED: Required skills not loaded
        ════════════════════════════════════════

        This plan requires the following skills:

        Missing:
        - /skill-name → Run: /skill-name
        - /skill-name → Run: /skill-name

        Load these skills now, then type "ready" to continue.
        Or type "override" to proceed without (not recommended).
        ════════════════════════════════════════
        ```
      - Wait for user input
      - If "ready": re-check skills, proceed if all loaded
      - If "override":
        - Log deviation to STATE.md Decisions: "Override: Proceeded without required skills [list]"
        - Proceed with warning
   c. If all required skills loaded:
      - Display: "All required skills loaded"
      - Proceed to sync_pace_json

**This check runs BEFORE any task execution, ensuring skills are in place.**
</step>

<step name="sync_pace_json">
**Sync satellite manifest (pace.json):**

1. Check if `.pace/pace.json` exists:
   ```bash
   ls .pace/pace.json 2>/dev/null
   ```
2. If not found: skip silently (pre-v1.1 project)
3. If found: read current pace.json and update:
   - `loop.position` → "APPLY"
   - `timestamps.updated_at` → current ISO timestamp
   - If `loop.plan` is null, backfill it from the loaded plan's frontmatter `phase` and `plan` fields (for example, "13-01")
4. Write updated pace.json back
</step>

<step name="execute_tasks">
**For each <task> in order, follow the Execute/Qualify (E/Q) loop:**

---

**AUTO TASKS — E/Q Loop:**

**1. EXECUTE**
- Log task start: "Task N: [name]"
- Execute <action> content:
  - Create/modify files specified in <files>
  - Follow specific instructions
  - Respect boundaries — instead of rationalizing "just this once" modifications to protected files, because boundary violations cascade into untraceable changes that break future plans

**2. ATTEMPT CHECK**
Before qualifying, confirm the task was actually attempted:

| Outcome | When to Use | What Happens Next |
|---|---|---|
| **ATTEMPTED** | Files were created/modified per <action> | Run the deterministic Qualify gate (step 3) |
| **NEEDS_CONTEXT** | Could not attempt — missing information not in the plan or accessible files | Pause. Surface exactly what's missing. Wait for user |
| **BLOCKED** | Could not attempt — structural impediment (permissions, missing dependency, broken environment) | Stop. Report what was attempted, what blocks, what help is needed |

DONE and DONE_WITH_CONCERNS are never self-assigned here — they are gate outcomes only, decided in step 3.

**Rules:**
- NEEDS_CONTEXT is not failure — it's honest communication that prevents wasted work on wrong assumptions
- BLOCKED must include specifics (what was attempted, what blocks, what help is needed) — instead of a vague "I'm stuck", because specificity enables the user to unblock you efficiently

**3. QUALIFY (deterministic gate — runs after every ATTEMPTED task)**

⚠️ **The qualify step is tool output only. The builder never grades its own diff — status is decided by exit codes and gate output, not by re-reading the work and judging whether it looks right.**

   a. **Run the task's `<verify>` command** — its exit code and full output are the record.
      - Execute the exact command specified
      - Read complete output
      - Check exit code

   b. **Run configured deterministic gates** for the project, whichever apply:
      - Test suite (project test runner)
      - Linter
      - Type-checker
      - Build/compile step

   c. **Map results to status — exit codes and gate output only, no judgment of the diff:**

      | Gate outcome | Status |
      |---|---|
      | `<verify>` and all configured gates exit clean | DONE |
      | `<verify>` and all configured gates pass, but a gate reports non-blocking findings (lint warning, deprecation notice, coverage dip under threshold) | DONE_WITH_CONCERNS |
      | A configured gate cannot run — command not configured, target ambiguous, dependency missing | NEEDS_CONTEXT |
      | `<verify>` or any configured gate fails (non-zero exit, failing test, compile error) | BLOCKED (see retry below) |

   d. **If BLOCKED:**
      - Apply the fix indicated by the gate's own failure output (the exact failing assertion, the exact compiler error)
      - Re-run the same deterministic gates
      - Loop max 3 times. If still failing after 3 attempts, escalate to user:
        ```
        ════════════════════════════════════════
        QUALIFY: Gate still failing after 3 attempts
        ════════════════════════════════════════

        Task: [name]
        Gate: [verify|test|lint|typecheck|build]
        Failure: [exit code + last error output]
        Attempts: 3

        [1] Provide guidance | [2] Skip task (deviation) | [3] Stop execution
        ════════════════════════════════════════
        ```

   e. **If NEEDS_CONTEXT:** Pause. Ask the user for the missing verification command, credential, or target. Do not guess a gate into passing.

   f. **Security Tax — mutation spot-check:** a failing test can never be deleted or weakened to force a DONE; periodically confirm the gate still catches the failure it claims to catch.

**Before claiming any task is complete, check yourself:**

| If you're thinking... | STOP. Instead... | Because... |
|---|---|---|
| "Should work now" | Run the verify command and read its output | Confidence is not evidence — you must see proof before claiming success |
| "I already checked this" | Re-run the gate, fresh | Memory of a prior run is not verification — stale output proves nothing |
| "It's close enough" | Let the gate's exit code decide | "Close" is not in the gate's vocabulary — it only reports pass or fail |
| "The test passes" | Also run lint/type-check/build | A green test alone is not the full gate — other configured checks can still fail |
| "This is a minor deviation" | Log it explicitly | Minor deviations compound into drift — UNIFY needs accurate records to reconcile |
| "I'm confident it works" | Run it and prove it | Confidence without evidence is the #1 cause of false completion claims |

**4. HANDLE NEEDS_CONTEXT**
- Present what's missing clearly and specifically
- Ask user for the missing information
- When provided, re-execute the task from step 1
- Do NOT guess or fill in gaps with assumptions — instead ask, because wrong assumptions produce work that needs to be thrown away

**5. HANDLE BLOCKED**
- Present clearly: what was attempted, what's blocking, what kind of help is needed
- Offer options:
  ```
  [1] Provide missing context/access
  [2] Skip task (creates deviation)
  [3] Stop execution
  ```
- Wait for user response
- If skip: record as deviation for UNIFY

---

**CHECKPOINT TASKS:**

**If type="checkpoint:human-verify":**
1. Stop execution
2. Present checkpoint clearly:
   ```
   ════════════════════════════════════════
   CHECKPOINT: Human Verification
   ════════════════════════════════════════

   Task [N] of [Total]: [name]

   What was built:
   [what-built content]

   How to verify:
   [how-to-verify content]

   [resume-signal content]
   ════════════════════════════════════════
   ```
3. Wait for user response
4. **On "approved":** continue to next task
5. **On issues reported — DIAGNOSTIC CLASSIFICATION:**

   Do NOT immediately attempt to fix. First, classify the root cause — instead of patching blindly, because the wrong fix layer wastes loops and produces fragile patches:

   ```
   ════════════════════════════════════════
   CHECKPOINT: Issue Detected
   ════════════════════════════════════════

   Before fixing, let's classify the root cause:

   [1] Intent issue — I need to build something different than what was planned
   [2] Spec issue — The plan was missing something or got it wrong
   [3] Code issue — The plan was right, the implementation doesn't match

   This determines how we fix it.
   ════════════════════════════════════════
   ```

   Wait for user selection.

   **Intent (1):** "Let's re-plan this phase with updated intent."
   - Archive current plan: rename with `_superseded` suffix
   - Route to PLAN for same phase with updated intent
   - Do NOT patch — the spec itself was wrong

   **Spec (2):** "The plan needs updating before we patch code."
   - Identify which ACs or tasks need revision
   - Present the spec-level changes needed
   - Generate targeted fix plan that updates ACs/tasks FIRST, then fixes code
   - This is different from just patching — the plan was wrong, not just the code

   **Code (3):** Standard fix-in-place (existing behavior)
   - The plan was correct, implementation needs fixing
   - Address issues, re-verify
   - Continue execution after fix confirmed

**If type="checkpoint:decision":**
1. Stop execution
2. Present decision with options:
   ```
   ════════════════════════════════════════
   CHECKPOINT: Decision Required
   ════════════════════════════════════════

   Decision: [decision content]
   Context: [context content]

   Options:
   [option-a]: [name] - Pros: [pros] / Cons: [cons]
   [option-b]: [name] - Pros: [pros] / Cons: [cons]

   [resume-signal content]
   ════════════════════════════════════════
   ```
3. Wait for user selection
4. **Record decision to STATE.md:**
   - Open `.pace/STATE.md`
   - Find `### Decisions` under `## Accumulated Context`
   - Add row: `| [date]: [Decision summary] | Phase [N] | [Impact on work] |`
5. Continue with chosen direction

**If type="checkpoint:human-action":**
1. Stop execution
2. Present required action:
   ```
   ════════════════════════════════════════
   CHECKPOINT: Human Action Required
   ════════════════════════════════════════

   Action: [action content]

   Instructions:
   [instructions content]

   After completion, I will verify:
   [verification content]

   [resume-signal content]
   ════════════════════════════════════════
   ```
3. Wait for user confirmation
4. Run verification check
5. Continue if verified, report if failed
</step>

<step name="track_progress">
Throughout execution:

1. Maintain log of:
   - Tasks completed (with status and qualify results)
   - Tasks failed (with reasons and diagnostic classification)
   - Checkpoints resolved (with decisions/approvals)
   - Deviations from plan
   - Concerns flagged via DONE_WITH_CONCERNS (even if resolved)
2. This information feeds into UNIFY phase
</step>

<step name="finalize">
After all tasks attempted:

1. Summarize execution:
   - Tasks completed: N of M
   - Qualify results: DONE/DONE_WITH_CONCERNS/BLOCKED counts (deterministic gate outcomes)
   - Escalation statuses used: list any non-DONE statuses
   - Failures: list any
   - Deviations: list any
2. Update STATE.md:
   - Loop position: PLAN → APPLY → UNIFY
   - Last activity: timestamp and completion status
3. Report with quick continuation prompt:
   ```
   ════════════════════════════════════════
   APPLY COMPLETE
   ════════════════════════════════════════
   [execution summary]

   ---
   Continue to UNIFY?

   [1] Yes, run UNIFY | [2] Pause here
   ```
4. **Accept quick inputs:** "1", "yes", "continue", "go" → run the UNIFY workflow [plan-path]
</step>

</process>

<output>
- Modified files as specified in PLAN.md
- Execution log (for UNIFY): task statuses, qualify results, deviations
- STATE.md updated with APPLY complete
</output>

<error_handling>
**Plan not found:**
- Check STATE.md for correct path
- Ask user to confirm plan location

**Boundary violation attempted:**
- Stop immediately — instead of rationalizing the change, because boundary violations create untraceable modifications that break the audit trail
- Report which boundary would be violated
- Do not modify protected files

**Verification command fails:**
- Report the failure with specific output
- Offer retry/skip/stop options
- Do not mark task as complete — instead of "it probably works", because a failed verify is evidence of a problem, not an inconvenience to ignore

**Checkpoint timeout:**
- Remind user checkpoint is waiting
- Do not proceed without response — instead of assuming approval, because unverified work compounds into technical debt
- Offer to save state and continue later
</error_handling>

<anti_patterns>
**Assuming approval:**
Do NOT start APPLY without explicit user approval — instead wait for clear signal, because plans may contain incorrect assumptions that the approval step would catch.

**Skipping verification:**
NEVER skip the verify step — instead run the command and read its output before claiming completion, because "it looks right" is not evidence of correctness.

**Skipping qualify after verify:**
NEVER stop at "verify passed" — instead also run the remaining configured gates (lint, type-check, build), because a single passing verify command is not the whole deterministic gate.

**Trusting your own execution report:**
NEVER claim completion based on memory of what you built — instead run the deterministic gate fresh, because execution memory is optimistic and gate output is the only evidence that counts.

**Ignoring boundaries:**
If a task would modify a protected file, STOP — instead of rationalizing "it's a small change", because boundary violations cascade into untraceable changes.

**Proceeding past checkpoints:**
Checkpoints are blocking. Do not continue without user response — instead of "I'll note the checkpoint and move on", because unverified work at checkpoints accumulates into larger failures.

**Patching without diagnosing:**
When a checkpoint fails, NEVER start patching immediately — instead classify the failure (intent/spec/code) first, because patching code when the spec is wrong produces fragile fixes that break again.

**Swallowing concerns:**
NEVER report DONE when you have doubts — instead report DONE_WITH_CONCERNS with specific flags, because silently uncertain work produces false completion that fails during verification or in production.
</anti_patterns>
