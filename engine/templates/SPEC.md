# SPEC.md Template

Template for `SPEC.md` (project root) — the Goal Forge completion contract, produced before any code is written.

**Purpose:** Kill spec ambiguity before execution. Core Objectives, Exclusions, and machine-checkable done_when contracts give GOAL.md's Work Plan something concrete to build against. No code before the Architecture Satisfaction gate clears.

---

## File Template

```markdown
# SPEC: {Project or Feature Name}

**Status:** Draft | Gated | Approved
**Created:** {YYYY-MM-DD}
**Type:** Utility | Workflow | Application
**Rigor:** tight | standard | deep

## Core Objectives

1. [Objective 1 — what the system must do]
2. [Objective 2]
3. [Objective 3]

## Exclusions

Explicitly out of scope. Anything not listed in Core Objectives and not listed here is ambiguous — resolve it before gating.

- [Excluded capability 1, with why]
- [Excluded capability 2, with why]

## done_when Contracts

Machine-checkable completion conditions. Each contract carries a **Check:**, an **Evidence:**, and a **Passes when:** line. Each contract must be verifiable by a command, test, or explicit check — never by judgment.

### DW-1: [Name]
**Check:** `[command or test that proves this]`
**Evidence:** [the command output, log line, or artifact a reviewer can independently re-run or inspect]
**Passes when:** [exact condition]

### DW-2: [Name]
**Check:** `[command or test that proves this]`
**Evidence:** [the command output, log line, or artifact a reviewer can independently re-run or inspect]
**Passes when:** [exact condition]

### DW-3: [Name]
**Check:** `[command or test that proves this]`
**Evidence:** [the command output, log line, or artifact a reviewer can independently re-run or inspect]
**Passes when:** [exact condition]

## Architecture Satisfaction Gate

**Test:** Would two engineers reading this spec independently build the same system?

- [ ] Core Objectives are unambiguous (no reader-dependent interpretation)
- [ ] Exclusions rule out the adjacent-but-wrong solutions
- [ ] Every done_when contract is machine-checkable, not a judgment call
- [ ] Gate cleared: [yes/no] — [date, by whom]

**No code before this gate clears.**
```

---

## Section Specifications

| Section | Purpose |
|---------|---------|
| `Core Objectives` | What the system must do — 3 to 5, numbered, testable |
| `Exclusions` | What it explicitly does not do — closes the ambiguity gap Core Objectives leaves open |
| `done_when Contracts` | 3 to 5 machine-checkable completion conditions (DW-N), each carrying Check, Evidence, and Passes-when |
| `Architecture Satisfaction Gate` | The two-engineer test; blocks code generation until cleared |

---

## Relationship to Other Files

| File | Relationship |
|------|--------------|
| GOAL.md | Work Plan and Progress Scorecard derived from this file's objectives and done_when contracts |
| PLAN.md | Phase plans trace individual tasks back to a DW-N contract |
| SUMMARY.md | Reports done_when contract results at UNIFY |

---

*SPEC.md is produced by the Goal Forge stage (Phase 2 of Pace Notes). This template defines its shape so the Engine (Phase 1) can consume a Forge handoff without re-asking.*
