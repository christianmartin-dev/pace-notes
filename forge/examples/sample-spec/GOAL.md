# GOAL: csv2json

**Spec:** @SPEC.md
**Status:** Not started
**Updated:** 2026-07-04

## Work Plan

| Milestone | Phase | Maps to (DW-N) | Status |
|-----------|-------|-----------------|--------|
| v0.1 | 1. Core conversion + piping | DW-1, DW-4 | not_started |
| v0.1 | 2. Schema validation | DW-2, DW-3, DW-5 | not_started |

## Progress Scorecard

| done_when | Status | Evidence |
|-----------|--------|----------|
| DW-1 | not_started | - |
| DW-2 | not_started | - |
| DW-3 | not_started | - |
| DW-4 | not_started | - |
| DW-5 | not_started | - |

## Approval Boundaries

Work the Engine may do without stopping to ask:
- Choosing the CSV parsing and JSON Schema validation libraries
- Adding or adjusting fixture CSV/JSON/schema files under `fixtures/`
- Internal refactors that don't change the CLI's flags or output format

Work that requires a checkpoint before proceeding:
- Publishing the tool to a public package registry (irreversible, external-facing)
- Changing the CLI's flag names or output shape after any DW contract above is marked DONE (breaks a shipped contract)
