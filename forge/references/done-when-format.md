<done_when_format>

## Purpose

done_when contracts are SPEC.md's only unit of completion. This reference defines the contract format — Check plus Evidence clause — and the status vocabulary GOAL.md's Progress Scorecard reports against. @forge/workflows/forge.md drafts these; @forge/workflows/gates.md verifies every one is machine-checkable before Approved.

## Format

Every contract carries three fields. None are optional.

```markdown
### DW-N: [Name]
**Check:** [command, test, or explicit condition that proves this]
**Evidence:** [the command output, log line, artifact path, or diff a reviewer can independently re-run or inspect]
**Passes when:** [exact condition]
```

**Check** is what you run. **Evidence** is what it produces — the thing a reviewer looks at without re-doing your work. A Check without an Evidence clause is a promise, not a contract.

## Status Vocabulary

Same four statuses the Engine uses at the APPLY gate (see `engine/references/quality-principles.md`) — Forge and Engine share vocabulary so nothing needs translating at handoff.

| Status | Meaning |
|--------|---------|
| `DONE` | Check ran clean, Evidence attached, condition met exactly |
| `DONE_WITH_CONCERNS` | Check passed, but Evidence surfaces a non-blocking caveat — documented, not hidden |
| `NEEDS_CONTEXT` | Check can't run yet — missing command, target, or credential; a stop-and-ask signal, not a failure |
| `BLOCKED` | Check ran and failed, or a structural impediment prevents running it at all |

GOAL.md's Progress Scorecard reports one of these four per DW-N, with the Evidence column holding the actual output or link — never a restated claim.

## Evidence Clause: Good vs Bad

```markdown
<!-- BAD -->
**Evidence:** Tests pass.

<!-- GOOD -->
**Evidence:** `npm test -- schema.spec.ts` exits 0, 12/12 passing (output attached in DW-2 row).
```

```markdown
<!-- BAD -->
**Check:** The CLI handles malformed input well.
**Evidence:** Tried it, looked fine.

<!-- GOOD -->
**Check:** `csv2json --schema bad-rows.schema.json malformed.csv` exits non-zero and prints the row/column of the first schema violation.
**Evidence:** Exit code 1; stderr: `row 4, col "price": expected number, got "n/a"`.
```

The bad versions read like status updates. The good versions read like something a second person could rerun tomorrow and get the same answer.

## Anti-Patterns

**Evidence that restates the Check:**
```markdown
**Check:** Output validates against the target schema.
**Evidence:** It validates.
```
Why bad: names no artifact. A reviewer has nothing to inspect except your word.

**Judgment-call Check:**
```markdown
**Check:** The error messages are clear and helpful.
```
Why bad: "clear and helpful" has no exit code. Rewrite as a command that inspects the actual message content, or drop it — @forge/workflows/gates.md rejects this at the Architecture Satisfaction gate.

**Evidence that requires trusting memory:**
```markdown
**Evidence:** I ran it earlier and it worked.
```
Why bad: stale. Evidence is fresh output from the Check, not a recollection of a prior run.

## Relationship to Other Files

| File | Relationship |
|------|--------------|
| `engine/templates/SPEC.md` | Defines the DW-N section this format fills in |
| `engine/templates/GOAL.md` | Progress Scorecard reports status + Evidence per DW-N |
| `forge/workflows/gates.md` | Rejects any DW-N missing a Check, an Evidence clause, or that resolves to a judgment call |
| `engine/references/quality-principles.md` | Source of the DONE / DONE_WITH_CONCERNS / NEEDS_CONTEXT / BLOCKED vocabulary, reused here unchanged |

</done_when_format>
