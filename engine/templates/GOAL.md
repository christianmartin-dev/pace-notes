# GOAL.md Template

Template for `GOAL.md` (project root) — the Goal Forge work plan, paired with SPEC.md.

**Purpose:** Translate SPEC.md's objectives and done_when contracts into a work plan the Engine can execute headlessly, with explicit boundaries on what needs human approval.

---

## File Template

```markdown
# GOAL: {Project or Feature Name}

**Spec:** @SPEC.md
**Status:** Not started | In progress | Complete
**Updated:** {YYYY-MM-DD}

## Work Plan

| Milestone | Phase | Maps to (DW-N) | Status |
|-----------|-------|-----------------|--------|
| v0.1 | 1. [Phase name] | DW-1, DW-2 | not_started |
| v0.1 | 2. [Phase name] | DW-3 | not_started |

## Progress Scorecard

| done_when | Status | Evidence |
|-----------|--------|----------|
| DW-1 | not_started \| in_progress \| done | [command output / link] |
| DW-2 | not_started \| in_progress \| done | [command output / link] |
| DW-3 | not_started \| in_progress \| done | [command output / link] |

## Approval Boundaries

Work the Engine may do without stopping to ask:
- [Autonomous scope 1]
- [Autonomous scope 2]

Work that requires a checkpoint before proceeding:
- [Epistemic frontier or irreversible action 1]
- [Epistemic frontier or irreversible action 2]
```

---

## Section Specifications

| Section | Purpose |
|---------|---------|
| `Work Plan` | Milestones/phases derived from SPEC.md, each mapped to the DW-N contracts it satisfies |
| `Progress Scorecard` | Live status per done_when contract, backed by evidence (command output, not a claim) |
| `Approval Boundaries` | What the Engine may do unattended vs. what requires a human checkpoint (epistemic frontiers: auth, payments, core architecture) |

---

## Relationship to Other Files

| File | Relationship |
|------|--------------|
| SPEC.md | Source of the objectives and done_when contracts this plan works toward |
| ROADMAP.md | Engine-level milestone/phase tracking once the Forge hands off to the Engine |
| STATE.md | Loop position within the phase this GOAL.md scopes |

---

*GOAL.md is produced by the Goal Forge stage (Phase 2 of Pace Notes) and consumed headlessly by the Engine (Phase 1) at launch — zero setup questions.*
