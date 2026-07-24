<anti_rationalization>

## Purpose

A gate exists to be obeyed, not negotiated with. This rule closes the loophole where a failing check gets made to pass by changing the check instead of the code. Loaded by @engine/workflows/verify-work.md's deterministic layer and @engine/workflows/quality-gate.md's boundary layer, and by @verify/workflows/clodex-review.md wherever a review must decide whether a fix is real.

## The Rule

A failing gate is fixed by changing the code, never the gate.

- **Tests are never weakened to pass.** A failing test may not be deleted, skipped (`.skip`, `xit`, commented out), loosened (widened assertion, relaxed tolerance), or reworded so the same bug no longer trips it. Fix the code the test is pointing at.
- **Gates and code don't move in the same change.** A gate command in `pace.toml` (`[[gate]].run`) may not be edited in the same change that command gates. If the gate itself is wrong, that is a separate, explicit change — reviewed on its own, never bundled with the fix it would otherwise have caught.
- **A gate that cannot run is not a gate that passed.** `NEEDS_CONTEXT` is not a pass. See @verify/scripts/gate-runner.py and @verify/workflows/clodex-review.md — every failure mode that prevents a real check (missing command, missing auth, timeout, schema mismatch) maps to `NEEDS_CONTEXT`, never to `DONE`.

## Anti-Patterns

| Rationalization | What actually happened | Correct move |
|---|---|---|
| "The test was flaky, I removed it" | A real failure got silenced | Fix the code; if the test truly is flaky, that's a separate, reviewed change to the test's design — not a same-change deletion |
| "I loosened the assertion so it passes now" | The bug is still there, the test just stopped looking | Revert the assertion, fix the code |
| "I updated the gate command to skip that check" | The gate and the fix shipped together, so nothing outside this change ever saw the gate fail | Split into two changes: fix first (against the old gate), gate change second (reviewed alone) |
| "It's basically passing, close enough" | A judgment call replaced the gate's exit code | The gate's exit code is the only vocabulary that matters — see @engine/references/quality-principles.md `evidence_before_claims` |

## Mutation Spot-Check (Milestone Boundary)

At every milestone boundary review (@verify/workflows/clodex-review.md), the reviewer spot-checks that the test suite still catches regressions, not just that it's green:

1. Seed one deliberate break in code the suite is supposed to cover (revert a fix, invert a condition, remove a guard).
2. Re-run the suite.
3. **Suite turns red:** tests are doing their job. Remove the seeded break, proceed.
4. **Suite stays green:** the tests were weakened at some point in this milestone's history. The milestone is `BLOCKED` — not `DONE_WITH_CONCERNS` — until the coverage gap is fixed and the mutation is re-verified red.

This check is never skipped at a milestone boundary. A clean gate run proves nothing if the gate has quietly stopped being able to fail.

## Relationship to Other Files

| File | Relationship |
|---|---|
| `verify/scripts/gate-runner.py` | Enforces the exit-code side of this rule mechanically — no silent pass path exists in its status mapping |
| `verify/workflows/clodex-review.md` | Runs the mutation spot-check at milestone boundaries; subject to this rule when judging whether findings were really fixed |
| `engine/workflows/verify-work.md` | Deterministic layer; a failing gate here is never rationalized past, only fixed |
| `engine/workflows/quality-gate.md` | Boundary layer; routes to this rule before grading a Clodex review's fix cycle |
| `engine/references/quality-principles.md` | Source of the `evidence_before_claims` table this rule specializes for gates and tests specifically |

</anti_rationalization>
