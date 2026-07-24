# SPEC: csv2json

**Status:** Draft
**Created:** 2026-07-04
**Type:** Utility
**Rigor:** tight

## Core Objectives

1. Convert a CSV file to JSON, preserving the header row as object keys.
2. Accept a `--schema <path>` flag that validates each row against a supplied JSON Schema before conversion.
3. On a schema violation, exit non-zero and report the row and column of the first failure.
4. Support stdin/stdout piping in addition to file arguments, so the tool composes in a shell pipeline.
5. Infer value types during conversion: a cell that parses as a JSON number becomes a number, a cell that is exactly `true` or `false` becomes a boolean, and every other cell (including empty cells) stays a string. Inference runs before schema validation, so schemas validate typed values, not raw strings.

## Exclusions

Explicitly out of scope. Anything not listed in Core Objectives and not listed here is ambiguous — resolve it before gating.

- JSON-to-CSV conversion (reverse direction) — a separate tool, not this one
- Schema inference or generation from the CSV — the schema is always user-supplied, never guessed
- Multi-sheet or workbook formats (e.g., Excel) — plain single-table CSV input only
- A watch-mode daemon or long-running service that re-converts files on change — this is a single-shot CLI invocation only (see `rejected-automation.md` for why a watch-mode proposal was rejected)
- A `--raw-strings` flag or any other way to disable type inference — V1 always infers per Core Objective 5; string-preserving output is a future proposal, not this tool

## done_when Contracts

Machine-checkable completion conditions. Each contract must be verifiable by a command, test, or explicit check — never by judgment.

### DW-1: Basic conversion
**Check:** `csv2json fixtures/basic.csv`
**Evidence:** `diff <(csv2json fixtures/basic.csv) fixtures/basic.json` — output attached to the run log
**Passes when:** stdout is a JSON array of 3 objects whose keys match the CSV header row exactly, values are typed per Core Objective 5 (the fixture encodes this), and the diff exits 0

### DW-2: Schema validation catches violations
**Check:** `csv2json --schema fixtures/price.schema.json fixtures/bad-rows.csv`
**Evidence:** exit code and stderr text captured from the run
**Passes when:** exit code is 1 and stderr matches `row \d+, col "\w+"` naming the first violation

### DW-3: Valid rows pass schema validation
**Check:** `csv2json --schema fixtures/price.schema.json fixtures/good-rows.csv`
**Evidence:** `diff <(csv2json --schema fixtures/price.schema.json fixtures/good-rows.csv) fixtures/good-rows.json`
**Passes when:** exit code is 0 and the diff exits 0 (byte-identical output)

### DW-4: Stdin/stdout piping matches file-argument form
**Check:** `diff <(cat fixtures/basic.csv | csv2json) fixtures/basic.json`
**Evidence:** diff output from the run
**Passes when:** the diff exits 0 — piped input produces the same output as DW-1's file argument

### DW-5: No `--schema` flag means no validation attempted
**Check:** `csv2json fixtures/bad-rows.csv` (same malformed rows as DW-2, flag omitted)
**Evidence:** exit code and stderr captured from the run
**Passes when:** exit code is 0 and stderr is empty — malformed rows convert without complaint when validation wasn't requested

## Architecture Satisfaction Gate

**Test:** Would two engineers reading this spec independently build the same system?

- [x] Core Objectives are unambiguous (no reader-dependent interpretation)
- [x] Exclusions rule out the adjacent-but-wrong solutions
- [x] Every done_when contract is machine-checkable, not a judgment call
- [ ] Gate cleared: pending — independent reviewer sign-off (Plan 02-01 Verification: this is the reviewer's criterion-4 judgment call, not self-certified)

**No code before this gate clears.**
