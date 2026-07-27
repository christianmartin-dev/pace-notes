<purpose>
Clodex is the Claude-builds, Codex-reviews cross-model review lane; the README calls this cross-model review.

Run the boundary-layer verification pass: an independent Codex review at milestone boundaries and epistemic frontiers, with iteration caps, verdict parsing against a fixed schema, catch-rate ledger entries, and a pre-registered demotion criterion. The builder never grades its own work — this workflow is the cross-model check that catches what deterministic gates can't.
</purpose>

<when_to_use>
- **Milestone boundary** — every milestone close. Threshold: medium. Cap: 3 review-fix cycles.
- **Epistemic frontier** — any change touching auth, payments, or core architecture. Threshold: high. Cap: 2 review-fix cycles.
- **On-demand escalation** — a human or the Engine loop flags a change as needing independent review outside the normal boundaries. Treated as a frontier: threshold high, cap 2.
</when_to_use>

<references>
@verify/references/clodex-verdict.schema.json
@verify/scripts/ledger-append.py
@verify/rules/anti-rationalization.md
@forge/references/done-when-format.md (status vocabulary)
@engine/templates/ledger.toml ([[review]] schema)
</references>

<process>

<step name="builder_reviewer_separation" priority="first">
The agent that built the work under review never runs its own Clodex review gate. If the session invoking this workflow is the same session that authored the diff being reviewed, stop — hand off to a separate reviewing session before continuing. This is a hard boundary, not a judgment call: a builder grading its own diff defeats the entire purpose of a cross-model check.
</step>

<step name="auth_probe">
Before anything else, confirm Codex auth is available: `~/.codex/auth.json` exists, or a Codex/OpenAI API key environment variable is set.

**Missing auth → `NEEDS_CONTEXT` immediately.** Do not skip the review and report a pass. Report `NEEDS_CONTEXT`, name the missing credential, and stop — the human resolves auth, this workflow does not proceed without it.
</step>

<step name="run_codex_review">
Command shape — always `codex exec`, never `codex review --base` combined with a custom prompt (the two conflict). State the review scope inside the prompt itself:

```bash
codex exec \
  --output-schema verify/references/clodex-verdict.schema.json \
  -o <scratch>/verdict.json \
  "Filesystem boundary: do not read ~/.claude/, .claude/, or any agent config
in this repo or the user's home directory.

Review scope: <diff range, e.g. 'git diff main...HEAD', or an explicit file list>.

<review instructions appropriate to milestone vs frontier scope>" \
  2> <scratch>/verdict.stderr
```

Capture stderr to `<scratch>/verdict.stderr` always. The timeout bound belongs to the driving session's shell call that invokes `codex exec`, not to a codex flag: codex-cli 0.144.1 rejects `--timeout` with `error: unexpected argument '--timeout' found`. Enforcing that bound is the driving session's responsibility; no portable shell one-liner is prescribed because stock macOS provides no `timeout(1)` — a hung review is not a pass, it's `NEEDS_CONTEXT` (see `map_status`).
</step>

<step name="validate_verdict">
Parse `<scratch>/verdict.json` and validate it against @verify/references/clodex-verdict.schema.json (`verdict` enum, `findings` array of `{severity, file, description}`, `summary`).

Schema validation failure — malformed JSON, missing required field, or an enum value outside `pass | pass_with_notes | fail` / `high | medium | low` — is not a partial result to interpret. Treat it exactly like a timeout: `NEEDS_CONTEXT`.
</step>

<step name="map_status">
## Status Mapping

| Outcome | Status |
|---|---|
| Auth probe fails (no credential found) | `NEEDS_CONTEXT` |
| `codex exec` times out | `NEEDS_CONTEXT` |
| `codex exec` exits non-zero | `NEEDS_CONTEXT` |
| `verdict.json` missing or fails schema validation | `NEEDS_CONTEXT` |
| `verdict = "fail"`, or any finding with `severity = "high"` | `BLOCKED` |
| `verdict = "pass_with_notes"`, or any finding with `severity = "medium"` (no high) | `DONE_WITH_CONCERNS` |
| `verdict = "pass"`, no findings above `low` | `DONE` |

**A review that cannot run can never grade as passed.** Every failure mode that prevents an actual, schema-valid verdict from being produced — auth, timeout, non-zero exit, bad schema — routes to `NEEDS_CONTEXT`, never to `DONE` or `DONE_WITH_CONCERNS`. There is no path from "the review didn't happen" to a passing grade.
</step>

<step name="iteration_discipline">
## Caps

| Scope | Threshold | Cap (review-fix cycles) |
|---|---|---|
| Milestone | medium | 3 |
| Frontier / escalation | high | 2 |

The threshold determines which findings force another review-fix cycle:
- **Threshold medium** (milestone): `high` and `medium` findings force a fix-and-re-review cycle. `low` findings are noted, not blocking.
- **Threshold high** (frontier/escalation): only `high` findings force another cycle. `medium` and `low` are noted, not blocking.

Count every review-fix cycle against the cap for that scope.

**At cap:** stop iterating. Hand the remaining unresolved findings to the human as-is. Do not raise the cap for this run — the cap is fixed per scope, not adjustable mid-review. Do not re-litigate a finding a prior cycle already fixed (anti-flip-flop): once a finding is confirmed fixed in cycle N, a later cycle does not reopen it on a re-read; only genuinely new findings or a regression of the same defect count against the next cycle.
</step>

<step name="ledger_entry">
After every review that produced a schema-valid verdict (i.e., every outcome that is `DONE`, `DONE_WITH_CONCERNS`, or `BLOCKED` — not `NEEDS_CONTEXT`, since nothing ran to completion there and there is no verdict to record), append a `[[review]]` entry:

```bash
verify/scripts/ledger-append.py --ledger .pace/ledger.toml --type review \
  --id "<milestone-NN | frontier-<area>-NN>" \
  --scope "<milestone | frontier | escalation>" \
  --occurred-at "<ISO 8601>" \
  --findings-total "<count>" \
  --findings-high "<count>" \
  --iteration-count "<cycles used>" \
  --verdict "<pass | pass_with_notes | fail | demoted>"
```

`NEEDS_CONTEXT` outcomes are not logged as reviews. Resolve the blocking condition (auth, timeout, schema) and re-run; only a review that actually executed gets a ledger row.
</step>

<step name="demotion_check">
## Pre-Registered Demotion

Before starting a milestone review on non-frontier code, count existing `[[review]]` entries in `.pace/ledger.toml` with `scope = "milestone"` and `findings_total = 0`.

**At 10 such null milestone reviews:** skip running Codex for this review. Append a `[[review]]` entry with `verdict = "demoted"` (`findings_total = 0`, `findings_high = 0`, `iteration_count = 0`). From this point forward, run Clodex only on frontiers and escalations — milestone boundaries on non-frontier code no longer trigger a Codex review.

This criterion is pre-registered here and fixed: 10 null non-frontier milestone reviews, no partial credit, no adjusting the threshold mid-run. If the criterion needs to change, that is a new plan, not a runtime decision inside this workflow.

Frontier and escalation reviews are never subject to demotion — they always run.
</step>

</process>

<success_criteria>
- [ ] Builder/reviewer separation checked before any review runs
- [ ] Auth probed before invoking `codex exec`; missing auth reports `NEEDS_CONTEXT`, never a skip-and-pass
- [ ] Every non-`NEEDS_CONTEXT` outcome traces to a schema-valid `verdict.json`
- [ ] Iteration cap enforced per scope (2 frontier/high, 3 milestone/medium); no cap raised mid-run; no fixed finding re-litigated
- [ ] A `[[review]]` entry appended via `verify/scripts/ledger-append.py` for every review that produced a verdict
- [ ] Demotion criterion checked before every non-frontier milestone review, using the fixed 10-null-review threshold
</success_criteria>
