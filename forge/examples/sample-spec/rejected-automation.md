# Rejected Automation: One-Time Output Migration

**Context:** During `done_when_pass` for csv2json, the user proposed an additional automation: "When the `--schema` flag ships, automatically migrate every existing output file already sitting in `output/` from the old ad-hoc key casing to the schema-declared casing, so nobody has to touch old files by hand."

This is a proposed automation inside the spec, not a done_when contract on the tool's core behavior — so it goes through @forge/workflows/gates.md's 4-Condition viability test before it can appear in SPEC.md as anything other than a manual step.

## 4-Condition Test

| # | Condition | Result |
|---|-----------|--------|
| 1 | Recurrence weekly or better | **FAILS** — this runs exactly once, at ship time, against whatever files exist in `output/` at that moment. There is no second occurrence to schedule against. |
| 2 | An existing deterministic verification gate | Would pass — a before/after diff of key names against the schema is deterministic |
| 3 | A token budget covering retries and re-reads | Would pass — a one-time migration over a bounded file set has a knowable upper bound |
| 4 | Log-visible tooling | Would pass — migration output can log every file touched and every key renamed |

**Verdict: REJECTED.** Condition 1 (Recurrence) fails outright — three passing conditions do not offset one missing condition; all four are required. A one-time migration is not a loop, and the 4-Condition test does not have a "small loop" exception.

## Prescribed Outcome

Default to a manual prompt. The migration becomes a done_when-adjacent manual step, not an automated one:

- **Manual step:** Run `csv2json --migrate-keys output/` once, by hand, after the `--schema` flag ships.
- **Verification:** A human diffs a sample of migrated files against the schema and confirms key names match, then deletes the migration flag from the CLI (it's single-use, not a permanent surface).

## SPEC.md Impact

Recorded in `SPEC.md`'s Exclusions, not as a done_when contract:

> Automated migration of existing `output/` files — rejected by the 4-Condition test (fails Recurrence: a one-time event, not a recurring loop). Migration is a manual, one-time CLI invocation (`--migrate-keys`), not part of this spec's done_when contracts.
