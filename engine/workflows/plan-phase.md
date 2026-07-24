<purpose>
Create an executable PLAN.md for the current or specified phase. Detects work size to route between quick-fix (compressed) and standard (full) ceremony, validates plan coherence against project context, and defines objective, acceptance criteria, tasks, boundaries, and verification — everything needed for APPLY phase execution.
</purpose>

<when_to_use>
- Starting a new phase (ROADMAP shows next phase ready)
- Previous plan completed (loop closed with UNIFY)
- First plan in a project (after init-project)
- Resuming work that needs a new plan
</when_to_use>

<loop_context>
Expected phase: PLAN
Prior phase: UNIFY (previous plan complete) or none (first plan)
Next phase: APPLY (after plan approval)
</loop_context>

<required_reading>
**Project state - load from the CURRENT project, never the launch directory.** Run `pwd`; the project root is the current working directory. State the resolved project root, then read each of the following from it using absolute paths:
.pace/STATE.md
.pace/ROADMAP.md
.pace/PROJECT.md
.pace/phases/{prior-phase}/{plan}-SUMMARY.md (if exists and relevant)
If `.pace/` does not exist in the current working directory: in a driven segment (HEADLESS_CONTRACT active), halt loudly, name the current working directory in an error line, and end the segment without asking; otherwise STOP and ask the user for the project root. Never resolve `.pace/` against $HOME or the directory the session was launched from.
</required_reading>

<references>
@engine/references/plan-format.md
@engine/references/checkpoints.md (if plan will have checkpoints)
@engine/templates/PLAN.md
@verify/references/clodex-verdict.schema.json
@verify/workflows/clodex-review.md
</references>

<process>

<step name="validate_preconditions" priority="first">
1. Read STATE.md to confirm:
   - Loop position is ready for PLAN (prior UNIFY complete or first plan)
   - No blockers preventing planning
2. If STATE.md shows mid-loop (APPLY or UNIFY incomplete):
   - Warn user: "Previous loop not closed. Complete UNIFY first or reset."
   - Do not proceed until resolved
</step>

<step name="identify_phase">
1. Read ROADMAP.md to determine:
   - Which phase is next (first incomplete phase)
   - Phase scope and goals
   - Dependencies on prior phases
2. If multiple phases available, ask user which to plan
3. Confirm phase selection before proceeding
</step>

<step name="classify_scope">
**Detect work size and route to appropriate ceremony level — instead of applying full ceremony to every change, because a one-line fix doesn't need boundaries sections and verification checklists.**

Analyze the user's request and phase scope:

**Quick-fix signals** (all three must be true):
- User's request fits in one sentence
- Touches 1-2 files
- No architectural implications (no new patterns, no dependency changes, no structural decisions)

**Complex signals** (any one triggers):
- 6+ tasks estimated
- Multiple subsystems affected
- Architectural decisions needed
- Phase description in ROADMAP mentions multiple concerns

**Standard:** Everything else (default track).

**Confirm routing with user:**
```
This looks like a [quick-fix / standard / complex] scope.

[quick-fix]: Compressed plan — objective + 1 task + 1 AC. Still loops through apply and unify.
[standard]: Full plan with boundaries, multiple ACs, verification checklist.
[complex]: Full plan + recommend splitting into multiple plans if >3 tasks.

Proceed with [detected track]? Or override to a different track?
```

Wait for response. Store as `plan_track`.
</step>

<step name="analyze_scope">
1. Review phase goals from ROADMAP.md
2. Estimate number of tasks needed:
   - **Quick-fix:** 1 task only
   - **Standard:** Target 2-3 tasks per plan — instead of larger plans, because quality degrades past 50% context usage
   - **Complex:** If >3 tasks, actively suggest splitting into multiple plans
3. Identify files that will be modified
4. **If standard or complex:** Determine if checkpoints are needed:
   - Visual verification required? → checkpoint:human-verify
   - Architecture decision needed? → checkpoint:decision
   - Unavoidable manual action? → checkpoint:human-action (rare)
5. Set autonomous flag: true if no checkpoints (quick-fix is always autonomous)
</step>

<step name="load_context">
1. Read PROJECT.md for:
   - Core requirements and constraints
   - Value proposition (what matters)
2. If prior phase exists, read its SUMMARY.md for:
   - What was built
   - Decisions made
   - Any deferred issues
3. Read source files relevant to this phase's work
4. Do NOT reflexively chain all prior summaries — instead only load what's genuinely needed for THIS plan, because unnecessary context loading wastes tokens and dilutes focus
5. Confirm every file selected in steps 1-3 exists before it becomes an @-reference in the plan's <context> section (create_plan writes those). A file that is expected but missing is a question for the user, never a silent pin: a plan wanting evidence from an artifact that was never created is the E-2 failure shape (2026-07-11, a plan pinned a ledger path that never existed and the miss surfaced mid-apply instead of here)
</step>

<step name="suggest_skills_from_catalog">
**Scan the skill catalog and recommend skills for this phase's work.**

**Skip this step for quick-fix plans.**

1. Read the vault God Node skill catalog:
   ```
   the local skill catalog, if one exists (optional)
   ```

2. Also check for project-local skills:
   ```bash
   ls .claude/skills/ 2>/dev/null | head -20
   ls .claude/commands/ 2>/dev/null | head -20
   ```

3. Compare the phase's work description (from ROADMAP.md) and task scope (from analyze_scope)
   against the available skills. Look for semantic matches:
   - Phase involves UI/frontend work? → design-html, design-review, web-design-guidelines, banana
   - Phase involves writing prose/copy? → stop-slop, humanizer, recruiter-comms
   - Phase involves SEO? → seo-*, seo-schema, seo-technical
   - Phase involves debugging? → investigate, health
   - Phase involves shipping/deployment? → ship, review, land-and-deploy, canary
   - Phase involves research? → firecrawl, kungfu, first-principles-thinking
   - Phase involves API work? → claude-api, supabase-postgres-best-practices
   - Phase involves knowledge/vault work? → graphify, emerge, lint, trace

4. If matches found, present concisely:
   ```
   ════════════════════════════════════════
   SKILL SUGGESTIONS for this phase
   ════════════════════════════════════════
   Based on phase scope ("{phase description}"):

   Recommended:
   - /skill-a — reason it fits
   - /skill-b — reason it fits

   [1] Add to plan as required skills
   [2] Add some (I'll pick)
   [3] Skip — no skills needed
   ════════════════════════════════════════
   ```

5. If user selects [1] or [2], store selected skills as `suggested_skills` and
   include them in the PLAN.md skills section alongside any SPECIAL-FLOWS requirements.

6. If no matches found, proceed silently.
</step>

<step name="check_specialized_flows">
**Check for SPECIAL-FLOWS.md and merge with suggested skills.**

**Skip this step for quick-fix plans** — compressed format doesn't include skills section.

1. Check if `.pace/SPECIAL-FLOWS.md` exists
2. If exists:
   - Read SPECIAL-FLOWS.md
   - Extract skills marked as "required" for the work type being planned
   - Match against phase/plan work being done
   - Merge with any `suggested_skills` from previous step
   - Prepare <skills> section content for PLAN.md
3. If not exists but `suggested_skills` is populated:
   - Use suggested skills for the <skills> section
   - Offer: "No SPECIAL-FLOWS.md configured. Want to save these selections
     for future plans? Run the FLOWS workflow to set up project-wide skill mappings."
4. If neither exists:
   - Skip skills section in PLAN
5. Display combined reminder if any required skills found:
   ```
   ════════════════════════════════════════
   REQUIRED SKILLS for this plan:
   ════════════════════════════════════════
   From SPECIAL-FLOWS:
   - /skill-1 (work type: X)
   From catalog suggestions:
   - /skill-2 (phase match: Y)

   These must be loaded before APPLY will proceed.
   ════════════════════════════════════════
   ```

**Note:** Skills come from two sources: SPECIAL-FLOWS.md (project-level declarations)
and catalog suggestions (per-plan recommendations from the local skill catalog).
Required skills will BLOCK apply-phase until confirmed loaded.
</step>

<step name="create_plan">
**Generate PLAN.md — format adapts based on `plan_track`.**

1. Create phase directory: `.pace/phases/{NN}-{phase-name}/`

**If `plan_track = quick-fix`:**

Generate compressed PLAN.md:
```markdown
---
phase: NN-name
plan: NN
type: execute
autonomous: true
---

<objective>
## Goal
[Single sentence: what this fixes/changes]
</objective>

<context>
Read these from the project root at execution time:
.pace/PROJECT.md
relevant/source/file
</context>

<acceptance_criteria>
## AC-1: [Criterion]
Given [precondition]
When [action]
Then [expected outcome]
</acceptance_criteria>

<tasks>
<task type="auto">
  <name>[Action-oriented name]</name>
  <files>[file paths]</files>
  <action>[Specific instructions]</action>
  <verify>[How to prove it worked]</verify>
  <done>AC-1 satisfied: [condition]</done>
</task>
</tasks>

<output>
After completion, create compressed SUMMARY.md
</output>
```

No boundaries, no verification checklist, no success_criteria, no skills section.
Still a valid PLAN.md that APPLY can execute and UNIFY can reconcile.

**If `plan_track = standard` or `complex`:**

Generate full PLAN.md following template structure:

   **Frontmatter:**
   - phase: NN-name
   - plan: 01 (or next number if multiple plans in phase)
   - type: execute (or tdd/research)
   - wave: 1 (adjust if dependencies exist)
   - depends_on: [] (or prior plan IDs if genuine dependency)
   - files_modified: [list all files]
   - autonomous: true/false

   **Sections:**
   - <objective>: Goal, Purpose, Output
   - <context>: @-references to project files and source
   - <acceptance_criteria>: Given/When/Then for each criterion
   - <tasks>: Task definitions with files, action, verify, done
   - <boundaries>: DO NOT CHANGE, SCOPE LIMITS
   - <verification>: Overall completion checks
   - <success_criteria>: Measurable completion
   - <output>: SUMMARY.md location

3. Ensure every task has:
   - Clear files list
   - Specific action (not vague)
   - Verification command/check
   - Done criteria linking to AC-N
</step>

<step name="validate_plan">
**If quick-fix:** Validate AC is testable and task has files + action + verify + done. Skip section completeness check. The context-reference check (item 6 below) still runs: the quick-fix template emits @-references too.

**If standard/complex:**
1. Check all sections present
2. Verify acceptance criteria are testable
3. Confirm tasks are specific enough (files + action + verify + done)
4. Ensure boundaries protect completed work
5. Validate checkpoint placement (if any):
   - After automated work completes
   - Before dependent decisions
   - Not too frequent (avoid checkpoint fatigue)
6. Confirm every @-reference in the plan's <context> section resolves to an existing file. A dangling reference fails validation loudly: name the path and stop before presenting the plan. One exception: a reference the plan itself will create, when the plan annotates it as an output. This check runs on every track, quick-fix included
</step>

<step name="coherence_check">
**Lightweight coherence validation — runs automatically for ALL plan tracks, surfaces only when issues found.**

This is NOT the enterprise audit — it's a quick validation pass that runs in seconds, adding friction only when contradictions exist.

1. **PROJECT.md alignment:**
   - Read PROJECT.md constraints section
   - Does the plan contradict any stated constraint?
   - Example: PROJECT.md says "no external dependencies" but plan adds a package

2. **Accumulated decisions:**
   - Read STATE.md `### Decisions` table
   - Does the plan conflict with any recorded decision?
   - Example: Decision says "use JWT auth" but plan implements session auth

3. **Recent file overlap:**
   - Check last 2-3 SUMMARY files in the current or prior phase
   - Does the plan modify files that were changed recently without acknowledging it?
   - Example: Plan modifies auth.ts which was rewritten last phase
   - **Note:** Overlap isn't always bad — just flag it so the user is aware

4. **ROADMAP scope match:**
   - Read the phase description in ROADMAP.md
   - Does the plan's scope match what the phase is supposed to deliver?
   - Example: Phase says "UI components" but plan does database migrations

**If issues found:**
```
⚠️ Coherence check found [N] items:
  1. [specific issue with file/section reference]
  2. [specific issue with file/section reference]

Review these before approving, or type "acknowledged" to proceed.
```

Wait for user response if issues found.

**If no issues:** Silent pass. No output. Zero friction.
</step>

<step name="check_audit_config">
**Check if enterprise plan audit is enabled for this project.**

1. Check if `.pace/config.md` exists
2. If exists, read and check for `enterprise_plan_audit:` section with `enabled: true`
3. Store `audit_enabled` flag (true/false) for use in update_state prompt
4. If config missing or section missing: `audit_enabled = false`

This flag determines whether the post-plan routing suggests audit before APPLY.
</step>

<step name="plan_refute_pass">
**Contract-keyed branch — this step runs on every plan track, quick-fix included:**

- If `HEADLESS_CONTRACT` is active (driven segment), emit exactly one line:
  `PLAN REVIEW SKIPPED (driven segment): {plan-path}`
  Store that exact line for the approval report, invoke no Codex call, and continue directly to the next step.
- Otherwise, run the interactive gate below exactly once.

1. **Probe auth before invoking Codex.** Confirm `~/.codex/auth.json` exists or a Codex/OpenAI API key environment variable is set. If neither is available, route to `PLAN REVIEW NOT RUN: missing Codex auth`; do not invoke Codex.

2. **Run one adversarial review.** Resolve `{plan-path}`, the project root, and `<scratch>` to absolute paths before invocation. `plan-phase.md` executes from target-project roots; never assume the pds repository is the current working directory. Use this command shape:

   ```bash
   codex exec \
     --output-schema verify/references/clodex-verdict.schema.json \
     -o <scratch>/plan-verdict.json \
     "Filesystem boundary: do not read ~/.claude/, .claude/, or any agent config
   in this repo or the user's home directory.

   REFUTE this plan; do not summarize it.

   Plan file: <absolute-plan-path>
   PROJECT.md constraints: <absolute-project-root>/.pace/PROJECT.md
   STATE.md recorded decisions: <absolute-project-root>/.pace/STATE.md decisions table

   Look for contradictions with PROJECT.md constraints and STATE.md recorded decisions; tasks that fail the files + action + verify + done test; untestable acceptance criteria; missing or unverifiable verification; and scope traps or boundary gaps. Return the verdict and findings through the required output schema." 2> <scratch>/plan-verdict.stderr
   ```

   Capture stderr at the absolute `<scratch>/plan-verdict.stderr` path. The time bound belongs to the invoking Bash call: bound that call at 10 minutes. Stock macOS has no `timeout(1)`, and codex-cli rejects `--timeout`, so neither belongs in the command. A hung or killed call is NOT RUN.

3. **Validate and route status with the `map_status` discipline from clodex-review.md.** Parse `<scratch>/plan-verdict.json` against `verify/references/clodex-verdict.schema.json`, including the required `verdict`, `findings`, and `summary` fields and their enums.

   | Outcome | Route carried into the approval prompt |
   |---|---|
   | Auth probe fails | `PLAN REVIEW NOT RUN: missing Codex auth` |
   | Invoking Bash call times out, hangs, or is killed | `PLAN REVIEW NOT RUN: Codex call timed out or was killed` |
   | `codex exec` exits non-zero | `PLAN REVIEW NOT RUN: codex exec exited non-zero` |
   | `plan-verdict.json` is missing | `PLAN REVIEW NOT RUN: plan-verdict.json missing` |
   | `plan-verdict.json` fails schema validation | `PLAN REVIEW NOT RUN: plan-verdict.json schema-invalid` |
   | Schema-valid verdict | Continue with the verbatim verdict and findings |

   Every NOT RUN route is a loud flag stored verbatim for the approval prompt. No path from a review that did not happen may produce a reviewed or passing presentation, and no ledger row is appended on NOT RUN.

4. **Record a schema-valid review.** Count all findings and high findings from the schema-valid output, preserve the verdict string verbatim, and append one plan-scoped review row:

   ```bash
   verify/scripts/ledger-append.py --ledger .pace/ledger.toml --type review \
     --id "plan-{phase}-{plan}" --scope plan --occurred-at "<ISO 8601>" \
     --findings-total N --findings-high N --iteration-count 1 --verdict "<verbatim>"
   ```

5. **Apply threshold medium with cap 1.** This is a single refute-pass with no re-review loop. Before offering the approval prompt, address every high and medium finding: either revise the plan and note the change, or disposition the finding with a dated reason. Note low findings. The council stays reserved for open T1-grade decisions.

6. **Transport without steering.** The planning session transports the verdict; Codex grades. Preserve and present the verdict and every finding verbatim in the approval prompt; the verbatim-presentation requirement is the guard against steering.
</step>

<step name="sync_pace_json">
**Sync satellite manifest (pace.json):**

This step runs only after `create_plan` has named the plan file. The plan ID does not exist at workflow entry, so sync never happens earlier.

1. Check if `.pace/pace.json` exists:
   ```bash
   ls .pace/pace.json 2>/dev/null
   ```
2. If not found: skip silently (pre-v1.1 project)
3. If found: read current pace.json and update:
   - `loop.plan` → "{phase}-{plan}" from the plan file name (for example, "13-01")
   - `loop.position` → "PLAN"
   - `timestamps.updated_at` → current ISO timestamp
4. Write updated pace.json back
</step>

<step name="update_state" priority="required">
**This step is REQUIRED. Do not skip.**

1. **Update STATE.md** with exact content:

   ```markdown
   ## Current Position

   Milestone: v0.1 [Milestone Name]
   Phase: [N] of [total] ([Phase Name]) — Planning
   Plan: [NN-PP] created, awaiting approval
   Status: PLAN created, ready for APPLY
   Last activity: [timestamp] — Created [plan-path]

   Progress:
   - Milestone: [░░░░░░░░░░] X%
   - Phase [N]: [░░░░░░░░░░] 0%

   ## Loop Position

   Current loop state:
   ```
   PLAN ──▶ APPLY ──▶ UNIFY
     ✓        ○        ○     [Plan created, awaiting approval]
   ```

   ## Session Continuity

   Last session: [timestamp]
   Stopped at: Plan [NN-PP] created
   Next action: Review and approve plan, then APPLY [plan-path]
   Resume file: [plan-path]
   ```

2. **Update ROADMAP.md** milestone status:
   - If first plan of milestone: Change "Not started" → "In progress"
   - Update phase status: "Not started" → "Planning"

3. **Report with quick continuation prompt:**

   **If `audit_enabled` is true:**
   ```
   ════════════════════════════════════════
   PLAN CREATED [quick-fix / standard / complex]
   ════════════════════════════════════════

   Plan: [plan-path]
   Phase: [N] — [Phase Name]

   [plan summary - key tasks, checkpoints]

   Plan refute-pass:
   [verdict and every finding verbatim]
   [plan revision notes or dated dispositions for every high/medium finding; low findings noted]
   or: PLAN REVIEW SKIPPED (driven segment): {plan-path}
   or: PLAN REVIEW NOT RUN: <reason>

   Enterprise plan audit is enabled for this project.

   ---
   Next step?

   [1] Run AUDIT (recommended) | [2] Skip audit, run APPLY | [3] Questions first | [4] Pause here
   ```
   Accept quick inputs: "1", "audit" → run the AUDIT workflow [plan-path]
   Accept quick inputs: "2", "skip", "apply" → run the APPLY workflow [plan-path]

   **If `audit_enabled` is false (default):**
   ```
   ════════════════════════════════════════
   PLAN CREATED [quick-fix / standard / complex]
   ════════════════════════════════════════

   Plan: [plan-path]
   Phase: [N] — [Phase Name]

   [plan summary - key tasks, checkpoints]

   Plan refute-pass:
   [verdict and every finding verbatim]
   [plan revision notes or dated dispositions for every high/medium finding; low findings noted]
   or: PLAN REVIEW SKIPPED (driven segment): {plan-path}
   or: PLAN REVIEW NOT RUN: <reason>

   ---
   Continue to APPLY?

   [1] Approved, run APPLY | [2] Questions first | [3] Pause here
   ```
   Accept quick inputs: "1", "approved", "yes", "go" → run the APPLY workflow [plan-path]
</step>

</process>

<output>
PLAN.md at `.pace/phases/{NN}-{phase-name}/{NN}-{plan}-PLAN.md`

Example: `.pace/phases/04-workflows-layer/04-01-PLAN.md`
</output>

<error_handling>
**STATE.md missing:**
- Offer to create from ROADMAP.md inference
- Or ask user to run init-project first

**ROADMAP.md missing:**
- Cannot plan without roadmap
- Ask user to create ROADMAP.md or run init-project

**Phase dependencies not met:**
- Warn user which prior phases must complete first — instead of silently proceeding, because building on incomplete foundations produces plans that can't execute
- Do not create plan until dependencies satisfied
</error_handling>
