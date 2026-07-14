<purpose>
Turn a raw idea into SPEC.md + GOAL.md through a short collaborative intake - an ambiguity killer, not a questionnaire marathon. Ends by handing off to the closing gates; never writes code itself.
</purpose>

<when_to_use>
- A raw idea needs shape before any Engine work starts (no SPEC.md exists yet)
- An existing SPEC.md has an ambiguous clause bounced back from @forge/workflows/gates.md
- A proposed automation inside a spec needs re-scoping after failing the 4-Condition test
- The session starts at the Pace Notes repo root (required both for /forge's own command discovery and for this workflow's @-references to resolve)
</when_to_use>

<references>
@engine/templates/SPEC.md
@engine/templates/GOAL.md
@forge/references/done-when-format.md
@forge/workflows/gates.md
</references>

<process>

<step name="determine_type" priority="first">
## Determine Type and Rigor

Ask the user to describe the idea in a sentence or two, then name the closest fit:

| Type | Rigor | Signal |
|------|-------|--------|
| Utility | tight | Small tool, script, single-purpose - resists expansion |
| Workflow | standard | Commands, automations, integrations - Claude Code tooling |
| Application | deep | UI, data model, API, deployment - software people use |

> "Sounds like a **{type}** - {one-line reason}. That right?"

Rigor governs pace for the rest of intake, not what gets asked:
- **Tight:** one pass per section, push back on scope creep, converge fast
- **Standard:** one pass, one clarifying round if a boundary is fuzzy
- **Deep:** probe edge cases and adjacent-but-wrong solutions before moving on

Wait for confirmation before proceeding.

Also capture the target project path: where SPEC.md and GOAL.md land, and where @forge/workflows/launch.md later builds the Engine structure.

- If the command arguments name a path, use it.
- Otherwise ask: "Where does this project live? (default: `~/dev/{kebab-case idea name}`, a sibling of this repo, never inside it)" and use the answer, or the default if the user confirms without typing one.

If the resolved path already exists and holds a project that is not this idea (a SPEC.md for something else, an unrelated source tree), surface the collision and confirm intent before recording. A clean or missing path needs no check here; `draft_output` creates it at write time.

Record the resolved path alongside Type and Rigor; `draft_output` writes SPEC.md and GOAL.md there.
</step>

<step name="scope_conversation">
## Core Objectives and Exclusions

Present both sections together - 1-2 at a time, never the whole intake at once. Adopt a coach posture: offer concrete suggestions, don't fire questions.

**Core Objectives:** "What must the system do?" Push toward 3 to 5 numbered, testable objectives. If the user goes broad, constrain: "What's the minimum slice that proves the concept?"

**Exclusions:** "What does this explicitly NOT do?" Anything not in Core Objectives and not in Exclusions is ambiguous - name it and force a decision before moving on. At tight rigor, one exclusion naming the nearest wrong solution is often enough; at deep rigor, enumerate the adjacent systems this could be mistaken for and rule each out.

Wait for response after each round. Circle back only if a boundary is still fuzzy - do not re-ask settled ground.
</step>

<step name="done_when_pass">
## done_when Contracts

Collaboratively draft 3 to 5 done_when checks. Read @forge/references/done-when-format.md for the exact format and status vocabulary before drafting.

Every check needs:
- **Check:** the command, test, or explicit condition
- **Evidence:** the command output, log line, or artifact a reviewer can independently re-run or inspect
- **Passes when:** the exact condition

If a proposed check can't be answered with a command or artifact - only a judgment call - reject it and ask: "How would a machine verify this?" Do not accept "looks right" or "works well" as a check.

If any check implies a recurring loop or scheduled automation, flag it now: @forge/workflows/gates.md's 4-Condition test will run on it at gate_handoff.
</step>

<step name="draft_output">
## Draft SPEC.md and GOAL.md

1. Populate @engine/templates/SPEC.md with the Core Objectives, Exclusions, and done_when contracts (DW-1, DW-2, ...) from the prior steps, plus **Type:** and **Rigor:** header lines carrying the values fixed in `determine_type` (alongside the existing **Status:** and **Created:** lines). Leave the Architecture Satisfaction Gate checklist unchecked, since that's @forge/workflows/gates.md's job.
2. Populate @engine/templates/GOAL.md's Work Plan (milestones/phases mapped to DW-N) and Progress Scorecard (all rows `not_started`); draft Approval Boundaries from anything touching auth, payments, or irreversible actions.
3. Verify every pinned path before writing: each backtick-quoted absolute path in the drafted sections (Core Objectives most often, but any clause headed into SPEC.md counts) must exist on disk, and when the spec names artifacts expected inside it (specific files, a repo, a named module), confirm they are present. On any failure, do not write: name every failing path and what was expected there in one message, and ask. Same register as `done_when_pass`'s rejection rule; never silently drop, rewrite, or substitute a path. Exemption (added 2026-07-11, V1.3 review F9): a backtick-quoted absolute path inside a done_when **Evidence:** clause naming an artifact the Check itself will produce is exempt from the existence check; @forge/references/done-when-format.md defines Evidence as what the Check produces, so demanding it pre-exist would reject valid contracts. Every other pinned path stays checked. A backtick-quoted path with a leading `~/` counts as a pinned path too (V1.3 review i2): expand the `~` to the user home for the check; the SPEC text itself is never rewritten. These paths carry weight downstream: @forge/workflows/launch.md's `source_dirs` rule pins them as `--add-dir` inputs for child sessions, so a dead path here becomes a dead mount in every driven segment.
4. Write both to the target project root captured in `determine_type`, creating the directory if it does not exist. Status: Draft.
5. Present both to the user for review. Apply edits and re-present until approved. Any edit that adds or changes a backtick-quoted absolute path, or any clause naming artifacts expected inside one (a renamed file, module, or repo content), re-runs step 3's verification before re-presenting (added 2026-07-11, V1.3 review F4; artifact clause i2): the guard covers the value that ships, not only the first draft.
</step>

<step name="gate_handoff">
## Hand Off to the Closing Gates

Route the approved draft to @forge/workflows/gates.md for the closing checks. No code before that gate clears - this holds even if the user is in a hurry.

Report the gate result:
- **Cleared:** SPEC.md status → Approved. Ready for Engine handoff - route to @forge/workflows/launch.md.
- **Ambiguity named:** return to `scope_conversation` or `done_when_pass` with the specific clause the gate flagged. Do not guess at a fix - ask.
- **Automation rejected:** return to `done_when_pass`, replace the rejected check with a manual-prompt check, name the failed condition in Exclusions.
</step>

</process>

<output>
- SPEC.md (target project root, captured at intake): Draft until @forge/workflows/gates.md clears it to Approved
- GOAL.md (target project root, captured at intake): paired Work Plan and Progress Scorecard
</output>

<success_criteria>
- [ ] Type, Rigor, and target project path captured before Core Objectives discussion begins
- [ ] Core Objectives and Exclusions both collaboratively drafted, not dictated
- [ ] 3 to 5 done_when checks, every one carrying a Check and an Evidence clause
- [ ] Every external source path named in SPEC.md verified to exist and carry its named artifacts before draft_output wrote
- [ ] SPEC.md and GOAL.md written from the engine templates to the target project root (created if missing), carrying **Type:** and **Rigor:** header lines, Status: Draft
- [ ] Handoff routed through @forge/workflows/gates.md before any Engine work begins
</success_criteria>
