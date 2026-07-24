<purpose>
Turn an approved SPEC.md + GOAL.md into a fully initialized, governor-wired Engine project — zero questions on the approved path. @forge/workflows/gates.md's Cleared outcome routes here; this is the only bridge from Forge output to Engine structure, and it never writes application code.
</purpose>

<when_to_use>
- @forge/workflows/gates.md reports Cleared and hands off a SPEC.md + GOAL.md pair
- A SPEC.md/GOAL.md pair already sits at Approved (or gate-cleared, see `precondition_gate`) status in a project root and no `.pace/` directory exists there yet
</when_to_use>

<references>
@engine/templates/pace.toml
@engine/templates/STATE.md
@engine/templates/PROJECT.md
@engine/templates/ROADMAP.md
@engine/templates/pace-json.md
@forge/references/done-when-format.md
@runtime/hooks/governor.py
@engine/workflows/init-project.md (governor-hook wiring shares one rule with this file: absolute path, resolved from this repo's own location)
</references>

<process>

<step name="precondition_gate" priority="first">
## Precondition Gate

Never ask a question to fill a precondition gap. Every branch below ends in proceed or BLOCKED-with-name.

1. Confirm SPEC.md exists at the source path. Missing → BLOCKED: "SPEC.md not found at {path}." Stop.
2. Confirm GOAL.md exists at the source path. Missing → BLOCKED: "GOAL.md not found at {path}." Stop.
3. Read SPEC.md's `**Status:**` line and its Architecture Satisfaction Gate checklist.
   - Status: Approved → precondition met, continue to item 4 (post-cap fix 2026-07-12, V1.3 review i3: the old "proceed to derive_roadmap" here let successful branches bypass items 4-5 entirely).
   - Status: Draft AND all three of the checklist's substantive items (Core Objectives unambiguous / Exclusions rule out adjacent-but-wrong solutions / every done_when contract machine-checkable) are checked `[x]` → gate-cleared, continue to item 4. The formal `Gate cleared:` sign-off line is allowed to still read pending — that line requires an independent reviewer per @forge/workflows/gates.md, a judgment call this workflow does not make or wait on.
   - Status: Draft AND any of the three substantive items is unchecked → BLOCKED: "SPEC.md Architecture Satisfaction Gate not cleared — item {N} unchecked." Stop.
4. Confirm every done_when contract in SPEC.md carries both a `**Check:**` and an `**Evidence:**` line (@forge/references/done-when-format.md's required fields). Any contract missing either → BLOCKED: "DW-{N} missing {Check|Evidence} clause." Stop.
5. Verify every backtick-quoted absolute path in SPEC.md's Core Objectives exists on disk, and when the spec names artifacts expected inside one (specific files, a repo, a named module), confirm they are present — the same artifact rule as @forge/workflows/forge.md's draft_output step 3 (added 2026-07-11, V1.3 review F4; artifact clause i2). A leading `~/` expands to the user home for this check. Forge intake checks this class at draft time, but a pre-approved or externally supplied SPEC never went through that check, and an intake-verified path or artifact may have died since. Any failure → BLOCKED: "pinned path {path} not found on disk" or "pinned path {path} missing expected artifact {name}." Stop. Done_when Evidence-clause paths naming artifacts the Check produces are exempt, same rule as draft_output. All five items passing → proceed to `derive_roadmap`.
</step>

<step name="derive_roadmap">
## Derive ROADMAP.md

Read GOAL.md's Work Plan table (`Milestone | Phase | Maps to (DW-N) | Status`), top to bottom.

1. **Phase numbering:** assign a global phase number starting at 1, incrementing once per Work Plan row in table order — never reset per milestone.
2. **Phase name:** the row's Phase column text with the leading `N. ` ordinal stripped.
3. **Depends on:** phase 1 → "Nothing (first phase)"; phase N>1 → "Phase {N-1} ({that phase's name})".
4. **Research flag:** "Unlikely" for every phase unless a DW Check line, traced from the phase's Maps to (DW-N) column back to SPEC.md, actually executes or calls into an external API or third-party tool: the command runs it, hits its endpoint, or imports it as the thing under test. Any such Check line resolves the phase to "Likely". A mere textual mention of a third-party name (a package-manifest assertion, a flag value, a string in a message) stays "Unlikely". Judge from the Check line text alone: an invocation of the project's own command stays "Unlikely" even if that command might call third parties internally at runtime; derivation sees only SPEC.md, and what an unbuilt tool will do internally is not derivable from it. A launcher or interpreter prefix is judged by its named target (V1.3 review F12): `npx {own-command}`, `python -m {own-module}`, and `node {own-script}` are self-invocations when the target is the project's own artifact, and a third-party test harness (pytest, jest, go test) running the project's own paths is likewise a self-invocation for this test. The template's `Research: [Likely | Unlikely] ([reason])` field derives both halves from the same trace (V1.3 review i2): an Unlikely phase carries the fixed reason "traced DW Checks self-invoke or only mention third parties"; a Likely phase carries "DW-{N} invokes {tool}", one clause per triggering Check line, plus a Research topics line naming those tools. The sample spec's Checks are all self-invocations of the tool's own command, so the sample resolves Unlikely under this test.
5. **Scope:** one bullet per DW-N in the row's Maps to (DW-N) column, formatted `DW-N: {done_when contract's Name}` (Name = the `### DW-N: {Name}` heading text from SPEC.md).
6. **Plans:** one placeholder plan per phase, `{phase-number zero-padded}-01: {phase name}` (matches @engine/rules/style.md's `NN-NN-PLAN.md` naming), left unchecked.
7. **Milestone grouping:** all rows sharing the first-appearing Milestone column value populate `## Current Milestone` (name + version parsed from that column, e.g. "v0.1" → name "v0.1", version "0.1.0") and get full `## Phase Details` entries. Any row under a later-appearing Milestone value writes a `## Planned Milestone: {name}` stub (phase table only, no Phase Details) per @engine/templates/ROADMAP.md's "After v1.0 Ships" shape — planning for it hasn't started yet, so nothing beyond the stub is derivable.

Write `.pace/ROADMAP.md` from @engine/templates/ROADMAP.md's Initial v1.0 shape, populated per the rules above. `Phases: 0 of {count} complete`, Status "Not started".
</step>

<step name="derive_project_md">
## Derive PROJECT.md

From SPEC.md:
- **What This Is:** SPEC.md's title (`# SPEC: {name}`) followed by a one-paragraph synthesis of the Core Objectives list.
- **Core Value:** the first Core Objective, verbatim.
- **Type** (Current State table): read SPEC.md's `**Type:**` header line first (same mechanism as `precondition_gate` item 3's `**Status:**` read) and persist that value verbatim; @engine/templates/PROJECT.md's Current State table now carries Utility alongside Application/Campaign/Workflow/Other precisely so the intake decision round-trips without translation. **Fallback (added 07-04, F-4: pre-existing SPECs drafted before this line existed):** if SPEC.md has no `**Type:**` line, reconstruct it by reading every done_when Check line. If every one is a single invocation of the project's own command name (optionally with pipes, redirects, flags, or `diff`/`<(...)` composition, same allowance as the `[[gate]]` rule below, and no HTTP route or UI description) → Type: Application (@engine/templates/PROJECT.md's Application row explicitly covers CLI tools). If any Check line drives a scheduled/marketing artifact → Campaign. If Check lines wire data between external systems with no direct CLI/UI surface of their own → Workflow. None of the above → Other. When this fallback fires, PROJECT.md must note (in Current State or a Key Decisions row) that Type was reconstructed from Check lines, not read from a persisted SPEC.md value.
- **Status:** Prototype. **Version:** 0.0.0. **Last Updated:** launch date.
- **Core [Features/Deliverables/Automation Scope]** (label follows the Type derived above; Utility uses the Application label set, "Core Features"): the full Core Objectives list, verbatim, in SPEC order.
- **Out of Scope:** the full Exclusions list, verbatim.
- **Planned (Next):** the Work Plan's Phase column values, in row order.
- **Technical Constraints:** the Exclusions list restated as constraints (each Exclusion is a thing the build must not do) plus any Approval Boundaries "requires a checkpoint" item that names a technical action.
- **Business Constraints:** any Approval Boundaries "requires a checkpoint" item that is not already captured as a Technical Constraint.
- **Success Metrics:** one row per done_when contract — Metric = "DW-N: {Name}", Target = the contract's `**Passes when:**` clause, Current = "Not started", Status = "Not started".

Any PROJECT.md section with no corresponding SPEC.md/GOAL.md content (Target Users, Business Context, Tech Stack/Tools, Key Decisions are the sections most often empty for a fresh Forge handoff) gets the single-line placeholder `- To be defined during the PLAN phase` — the same fallback @engine/workflows/init-project.md's `create_project_md` step uses when a walkthrough answer is missing. The placeholder names the phase, not a command: it freezes into the generated `.pace/PROJECT.md`, a durable artifact the user reads, so a namespaced command there would outlive the session that wrote it. That string is binding — `init-project.md` uses it verbatim in two places and must match byte-for-byte, or the divergence this sentence warns about returns.

Write `.pace/PROJECT.md` from @engine/templates/PROJECT.md's shape, populated per the rules above.
</step>

<step name="derive_state_md">
## Derive STATE.md

- **Project Reference:** Core value = PROJECT.md's Core Value line. Current focus = "Milestone {name} — Phase 1 ({phase 1 name}), not yet planned."
- **Current Position:** Milestone {name} ({version}); Phase 1 of {N} ({phase 1 name}); Plan: None yet; Status: "Ready to plan"; Last activity: launch date — "Project launched from Forge SPEC/GOAL."
- **Loop Position:** PLAN/APPLY/UNIFY diagram at `○ ○ ○` ("Ready for first PLAN"), matching @engine/templates/STATE.md's Complete/Ready state.
- **Accumulated Context:** Decisions, Deferred Issues, Blockers all "None yet."
- **Boundaries (Active):** GOAL.md's Approval Boundaries "may do without stopping" list, condensed to one line each.
- **Session Continuity:** Next action = "Enter the PLAN phase to define {phase-number}-01: {phase 1 name}." Resume context = "SPEC.md + GOAL.md at project root; ROADMAP.md Phase 1 maps to {DW-N list from that phase's Scope}."
  This value names the phase and the work — never a slash command, in either namespace. It is copied verbatim into One Safe Next Action below, and pds-run's `compose_reprime_prompt` injects that field into the next unattended segment alongside a HEADLESS_CONTRACT that forbids invoking the Skill tool for framework commands (skill expansion does not complete in headless sessions). A driven segment cannot run a slash command, so a command string here is wrong wherever it lands.
- **Restartable Handoff** (added 07-03, F-13; canonical format per @engine/templates/STATE.md — bare `**Field:** value` paragraphs, never bullets): Current Goal = "{milestone} — Phase 1 ({phase 1 name})". Last Decision Gate = "None — launched from Forge SPEC/GOAL." Untouched Scope = all phases, none started. Off-limits Areas = the Exclusions list plus GOAL.md's checkpoint-required boundaries, condensed. Uncertainties/Risks = GOAL.md checkpoint items not already listed, else "None recorded at launch." One Safe Next Action = the Session Continuity Next action, verbatim.

Write `.pace/STATE.md` from @engine/templates/STATE.md's shape, populated per the rules above.
</step>

<step name="derive_pace_json">
## Derive pace.json

Populate @engine/templates/pace-json.md's shape:
- `name`: the project name parsed from SPEC.md's title (`# SPEC: {name}`)
- `version`: "0.0.0"
- `milestone.name` / `milestone.version`: the first milestone's name/version derived in `derive_roadmap`; `milestone.status`: "not_started"
- `phase.number`: 0; `phase.name`: "None"; `phase.status`: "not_started" (planning for Phase 1 has not started yet, matching @engine/workflows/init-project.md's `create_pace_json` convention)
- `loop.plan`: null; `loop.position`: "IDLE"
- `timestamps.created_at` / `timestamps.updated_at`: identical, set to this launch's execution timestamp (ISO 8601)
- `satellite.groom`: true

Write `.pace/pace.json`.
</step>

<step name="derive_pace_toml">
## Derive pace.toml and its [[gate]] entries

`[project]` block: identical field values to `derive_pace_json` above (name, version, milestone, phase 0, loop_position "IDLE", both timestamps).

`[governor]` block: the template's defaults verbatim — `threshold = 0.20`, `reprime_budget_tokens = 10000`, `thrash_guard = true`. This workflow does not tune governor config, same rule @engine/workflows/init-project.md's `create_pace_toml` step follows.

`[[gate]]` entries: for every done_when contract in SPEC.md, its `**Check:**` line qualifies as a gate when it is a single runnable shell command rather than prose, whether it invokes the project's own command or an external API or third-party tool the contract depends on (a curl against an endpoint, a third-party CLI), optionally with pipes, redirects, or `diff`/`<(...)` composition. Broadened 2026-07-11 (V1.3 review F3): the Research flag explicitly recognizes external-invocation Checks, and a runnable external Check is as load-bearing as a self-invocation; skipping it would break this step's exact-coverage criterion. For a contract whose Check line qualifies:
- `name` = `dw-{N}-{kebab-case slug of the DW-N heading's Name}`
- `run` = the Check line, verbatim, exactly as written in SPEC.md. TOML string form (encoding only, added 11-02, F-5), a three-way partition on the Check line's quote content where exactly one branch applies: no single quote → a literal string (`'...'`); a single quote but no double quote → a basic string (`"..."`) with backslash and double-quote escaping; both quote types → a multi-line literal (`'''...'''`), unless the line contains a run of three or more consecutive single quotes (which would collide with the multi-line delimiter and produce invalid TOML), in which case a basic string with backslash and double-quote escaping (a basic string represents any content via escaping; V1.3 review F10). The multi-line form trims a leading newline and can carry a trailing space, so in that one form the parsed value is compared for content equality, not byte equality. This rule governs encoding only: whichever branch applies, the parsed `run` value must equal the SPEC.md Check line content exactly (Phase 5 verbatim decision)
- `required` = true — SPEC.md's Architecture Satisfaction Gate already rejected any DW contract that resolves to a judgment call, so every surviving DW with a runnable Check is load-bearing by construction
- `expect_exit` = N when the contract's `**Passes when:**` line names a specific non-zero exit code ("exit code is N"); omitted otherwise (runner default 0). Negative-test contracts (correct behavior = rejecting bad input non-zero) are expressed here, never by weakening the tool

Declare `[[gate]]` blocks in DW-N order. A DW contract whose Check line is not a runnable command (none exist in a gate-cleared SPEC.md, since the Architecture Satisfaction Gate rejects those) is skipped, not converted to a gate.

`source_dirs` (added 07-02, F-9): every backtick-quoted absolute path appearing in SPEC.md's Core Objectives becomes an entry in `[project] source_dirs`, deduplicated, in order of appearance. A leading `~` expands to the user home BEFORE the entry is written (V1.3 review i2): pds-run passes entries verbatim as `--add-dir`, so an unexpanded tilde is a dead mount. The SPEC text itself is never rewritten. These are the pinned read-only external inputs (e.g. an extraction source repo); `runtime/scripts/pds-run` passes each one as `--add-dir` to child sessions so driven segments can actually reach them. No paths found → omit the key.

Write `.pace/pace.toml`.
</step>

<step name="wire_governor_hook">
## Wire the Governor and Ledger-Capture Hooks — Absolute Paths Only

1. Resolve the absolute filesystem paths to this PDS repo's `runtime/hooks/governor.py` and `runtime/hooks/ledger-capture.py` — the same repo that contains this `launch.md` file currently executing. Never write a path relative to the target project; the target project's working directory is not this repo's working directory.
2. Check whether `{target}/.claude/settings.json` already exists.
3. **If missing**, create it (governor entry first, each hook its own array entry):
   ```json
   {
     "model": "sonnet",
     "hooks": {
       "PostToolUse": [
         {
           "matcher": "*",
           "hooks": [
             {
               "type": "command",
               "command": "{absolute path to this repo}/runtime/hooks/governor.py"
             }
           ]
         },
         {
           "matcher": "*",
           "hooks": [
             {
               "type": "command",
               "command": "{absolute path to this repo}/runtime/hooks/ledger-capture.py"
             }
           ]
         }
       ]
     }
   }
   ```
4. **If it exists**, merge in — never overwrite an existing hooks block or another event's config:
   - Governor entry: append a `PostToolUse` hook entry using the same absolute command into the existing `hooks.PostToolUse` array. Also add a top-level `model` key with value `sonnet` only if the existing settings.json has no `model` key at all; if one is already present, never overwrite it.
   - Ledger-capture entry (added 10-03; advisory hook, always exits 0): presence-check first with the same two-token command logic `pds-run`'s `governor_hook_configured` uses — the entry is present when its command's first token equals the absolute ledger-capture.py path, or its first token is a python interpreter and its second token equals that path. If absent, append a new `{"matcher": "*", "hooks": [...]}` object to `hooks.PostToolUse`. Never mutate an existing entry object, another event's config, or an existing `model` key. Re-running this step is a no-op: the presence check finds the entry and appends nothing.
   - Do NOT add `permissions.allow` entries for ledger-capture.py: it runs as a hook and invokes ledger-append.py via its own subprocess, both outside the harness Bash permission gate (item 8's allowlist covers driven children's Bash calls, a different rail — noted so a future editor does not "fix" this).
5. The governor hook is inert on a target whose `.pace/pace.toml` has no `[governor]` block; it reads the block `derive_pace_toml` just wrote and exits 0 silently otherwise. The ledger-capture hook's inert condition is different: it exits 0 silently when the child's cwd has no `.pace/pace.json` (not a PDS loop project), and is otherwise advisory by contract.
6. Rationale: engine segments are executor sessions, and sonnet is the default executor tier; the pin stops child sessions from silently inheriting the user's (expensive) default model. A user who wants a different pin edits the target's settings.json after launch; this plan adds no override plumbing for it.
7. Permission denial (added 07-02, F-6): writing `{target}/.claude/settings.json` installs a hook and may be denied by the harness permission classifier as self-modifying config. Attended runs: raise a dynamic checkpoint — state the exact file and content, get explicit approval, retry the identical write. Headless runs: report `BLOCKED: settings.json write denied — grant Write permission for {target}/.claude/settings.json` and stop. Never skip the hook silently; an unwired governor on a driven target is the unattended-runaway scenario it exists to prevent.
8. Permission allowlist (added 07-03, F-14): `--permission-mode acceptEdits` does not cover Bash, so driven children cannot run gates, tests, or the ledger without explicit allow rules. Derive `permissions.allow` in the same settings.json write, merge-safe (append to an existing allow array, never overwrite):
   - The PDS runner scripts by absolute path, both bare and python3-prefixed: `Bash({PDS}/verify/scripts/gate-runner.py:*)`, `Bash(python3 {PDS}/verify/scripts/gate-runner.py:*)`, and the same pair for `ledger-append.py`.
   - The two-token prefix of each DW Check line's command as `Bash({tok1} {tok2}:*)`, unwrapping a leading `bash -c '...'` to the inner command first; skip shell operators (`!`, pipes, redirects) when they occupy a token slot.
   - Fixed toolchain baseline: `Bash(npm install:*)`, `Bash(npm run:*)`, `Bash(npx:*)`, `Bash(node:*)`, `Bash(git:*)` (git backs the checkpoint commit/stash rail).
   Always write `permissions.deny: ["Bash(npm publish:*)", "Bash(npx npm:*)", "Bash(yarn publish:*)", "Bash(pnpm publish:*)"]` so no Check line can grant the named publish commands directly. Honest scope of this deny (V1.1 milestone review finding): it blocks the named forms only; `Bash(npm run:*)` and `Bash(node:*)` stay in the baseline, so a package script or arbitrary node code could still reach a publish. The deny is a named-command guard backed by the SPEC's Exclusions, not a sandbox. If a target's SPEC treats registry mutation as a hard security boundary, drop `Bash(npm run:*)` from that target's baseline and allowlist the specific scripts its gates need. Never use bypassPermissions.
   Trust prerequisite (07-03 live finding): the harness ignores a project's permissions.allow entries until the workspace is trusted. On a fresh target, either the user accepts the trust dialog interactively once, or (with explicit user approval — this is a user-level config write) set `projects["{target}"].hasTrustDialogAccepted: true` in `~/.claude.json`. Attended: dynamic checkpoint. Headless: BLOCKED naming the missing trust, same shape as the settings-write denial in item 7.
</step>

<step name="copy_spec_and_goal">
## Copy SPEC.md and GOAL.md

Copy the source SPEC.md and GOAL.md into the target project root, unmodified, with one exception:

- If `precondition_gate` matched the "Draft + gate-cleared" branch, flip the copy's `**Status:**` line to `Approved` and rewrite the Gate cleared checklist line to `Gate cleared: yes — {launch date}, by launch.md (Architecture Satisfaction Gate items 1-3 pre-checked at intake; formal independent-reviewer sign-off deferred — @forge/workflows/gates.md)`.
- If the source Status was already Approved, copy both files byte-for-byte.

GOAL.md always copies verbatim — its Status and Progress Scorecard already read "Not started" / "not_started", the correct state for a project that has not been planned yet.

**Source == target (added 07-04, F-3):** now that @forge/workflows/forge.md's `determine_type` step captures the target path directly at intake, the common case is that `draft_output` already wrote SPEC.md/GOAL.md into this exact target root. When source and target are the same path, "copy" is a no-op: the files are already in place, except the in-place `**Status:**` flip (and Gate cleared line rewrite) on the gate-cleared branch above, which still applies. GOAL.md needs no rewrite either way, copy or no-op.
</step>

<step name="init_vcs">
## Initialize VCS (added 07-03, F-12)

If the target is not already a git repository: `git init`, then `git add -A` (a `.gitignore`, if the spec's stack implies one, is Engine phase-1 work — launch does not author it) and an initial commit `chore: launch {project_name} from Forge SPEC/GOAL`. Zero questions. Without this, the governor's commit/stash checkpoint rail silently skips on every Forge-launched target (07-01 F-12). If the target is already a git repository, do nothing.
</step>

<step name="report_completion">
## Report

Print the created tree and the first One Safe Next Action:
```
Launched: {project_name}
Location: {target}/

Created:
  SPEC.md                 (copied{, status flipped to Approved})
  GOAL.md                 (copied)
  .pace/PROJECT.md
  .pace/ROADMAP.md
  .pace/STATE.md
  .pace/pace.json
  .pace/pace.toml         ({N} gate entries from DW Check lines)
  .claude/settings.json   (governor + ledger-capture hooks: {absolute paths})

▶ NEXT: Enter the PLAN phase
  Define {phase-number}-01: {phase 1 name}.
```

State explicitly, in the same report, whether any step above required information not derivable from SPEC.md/GOAL.md content. On the approved path this is always "none" — a step that cannot resolve deterministically from SPEC/GOAL content is a defect in this workflow (it should have stopped at `precondition_gate` with BLOCKED), not a normal outcome to route around with a question.

Prerequisite note (07-02, F-6): unattended launches require the harness to permit writing `{target}/.claude/settings.json` (see `wire_governor_hook` item 7). State in the report whether the write went through directly, via a dynamic checkpoint, or BLOCKED.
</step>

</process>

<output>
- `{target}/SPEC.md`, `{target}/GOAL.md` (copied, Status resolved to Approved)
- `{target}/.pace/{PROJECT.md, ROADMAP.md, STATE.md, pace.json, pace.toml}`
- `{target}/.claude/settings.json` (governor and ledger-capture PostToolUse hooks, absolute paths)
- Report naming the created tree, the first One Safe Next Action, and whether zero questions were asked
</output>

<success_criteria>
- [ ] Zero ask-the-user steps on the approved path — every derivation stated as a deterministic rule, not a prompt
- [ ] Precondition misses report BLOCKED naming the missing piece, never a question
- [ ] ROADMAP.md phases map to DW-N exactly per GOAL.md's Work Plan, numbered globally in row order
- [ ] pace.toml `[[gate]]` entries cover exactly the DW checks whose Check lines are runnable commands, each `required = true`
- [ ] Governor and ledger-capture hooks wired with absolute paths to `runtime/hooks/governor.py` and `runtime/hooks/ledger-capture.py`, resolved from this repo's own location, never a repo-relative command
- [ ] Report names the created tree, the first One Safe Next Action, and states plainly whether any step needed information outside SPEC.md/GOAL.md
</success_criteria>
</output>
