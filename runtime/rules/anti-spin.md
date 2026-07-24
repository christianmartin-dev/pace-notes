<anti_spin>

## Purpose

Wheel-spin is a token-cost failure mode as real as a wrong answer: a session
that keeps producing turns without producing progress. This rule defines the
Anti-Spin Auditor's halt conditions — no-progress, flip-flop, iteration caps,
budget ceiling — each with the deterministic trigger evidence a second
operator reading the same session would count identically. A halt here routes
to a human. It is never resolved by trying again inside the same loop.

## No-Progress Halt

**Trigger:** two consecutive turns in which none of the following changed:

1. **Artifact** — no file was created or modified (`git diff` / `git status`
   for the working tree is empty of new changes since the prior turn).
2. **Gate status** — no gate status transitioned (`@verify/scripts/gate-runner.py`'s
   `STATUS:` line, or `@verify/workflows/clodex-review.md`'s verdict mapping,
   printed a value identical to the previous turn's).
3. **Decision** — no new row was added to STATE.md's Decisions table.

**Evidence:** the diff, the STATUS line, and the Decisions table are each
externally readable — two operators watching the same session halt at the
same turn because all three are recorded artifacts, not a felt sense of
"going in circles."

**On trigger:** halt after the second consecutive futile turn — not a third
attempt. Report what was tried in both turns and hand off to a human.

## Flip-Flop Halt

**Trigger:** the current turn re-applies a change that a prior turn in the
same plan reverted, or reverts a change a prior turn in the same plan
applied. Same file, same hunk, opposite direction, within the same
`PLAN.md`'s task history.

**Evidence:** the plan's commit history / APPLY-LOG entries for this task —
a diff hunk in the current turn that is the exact inverse of a hunk already
committed under this plan.

**On trigger:** halt immediately, before finishing the reapplication. This is
not a two-turn grace period like no-progress — a single detected reversal is
sufficient, because a flip-flop already proves the session is oscillating
between two states instead of converging. Route the finding to a human. Never
attempt a third variation on the same change.

## Iteration Caps

Iteration caps are owned by `@verify/workflows/clodex-review.md` and stated
there once: **2 review-fix cycles at threshold high** (frontier / escalation
scope), **3 review-fix cycles at threshold medium** (milestone scope). This
rule cross-references those numbers — it does not redefine or duplicate them.
Any halt this rule triggers for exceeding an iteration cap uses
`clodex-review.md`'s cap for the scope in question, not a locally restated
number.

## Budget Ceiling

**Trigger:** a single task's estimated spend (ledger `[[segment]].work_tokens`
converted at the active model's rate, or an explicit running estimate the
operator maintains per task attempt) crosses $10.

**On trigger:** abort the task. Convert it to a static entry in
`.pace/ISSUES.md` (see `@engine/templates/ISSUES.md` for the ISS-NNN format)
rather than continuing to spend against it. This is a hard ceiling, not a
soft warning — crossing it ends the autonomous attempt regardless of how
close the task looked to done.

**Epistemic frontiers are banned from autonomous loops entirely** — auth,
payments, and core-architecture changes require human-in-the-loop approval
before any loop (`/goal`, `/loop`, `/schedule`) runs against them, independent
of budget. The budget ceiling caps spend on everything else; the frontier ban
caps autonomy on the highest-consequence surface regardless of spend.

## Relationship to Other Files

| File | Relationship |
|---|---|
| `verify/workflows/clodex-review.md` | Source of truth for iteration caps (2 frontier/high, 3 milestone/medium); this rule cross-references, never restates independently |
| `verify/scripts/gate-runner.py` | Source of the `STATUS:` line the no-progress halt reads for gate-status evidence |
| `engine/templates/ISSUES.md` | Destination format for a budget-ceiling abort's static spec entry |
| `runtime/hooks/governor.py` | Separate hard-stop mechanism (context-window threshold, not turn-progress); the two do not share state |
| `runtime/workflows/reload-protocol.md` | What happens after a governor trip, not an anti-spin halt — anti-spin halts hand off to a human instead of clearing and re-priming |

</anti_spin>
