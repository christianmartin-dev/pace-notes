---
name: pace:help
description: Show available Pace Notes commands and usage guide
---
<!-- Alias of ~/.claude/commands/paul/help.md under the pace namespace. Twin-copy discipline: edit the engine/commands/pace/ copy, then reinstall to ~/.claude/commands/pace/. -->

<objective>
Display the complete Pace Notes command reference.

Output ONLY the reference content below. Do NOT add:

- Project-specific analysis
- Git status or file context
- Next-step suggestions
- Any commentary beyond the reference
</objective>

<reference>
# Pace Notes Command Reference

**Pace Notes** is a structured AI-assisted development framework for Claude Code built around the Plan-Apply-Unify loop.

## The Loop

Every unit of work follows this cycle:

```
┌─────────────────────────────────────┐
│  PLAN ──▶ APPLY ──▶ UNIFY          │
│                                     │
│  Define    Execute    Reconcile     │
│  work      tasks      & close       │
└─────────────────────────────────────┘
```

**Never skip UNIFY.** Every plan needs a summary.

## Quick Start

1. `/pace:init` - Initialize Pace Notes in your project
2. `/pace:plan` - Create a plan for your work
3. `/pace:apply` - Execute the approved plan
4. `/pace:unify` - Close the loop with summary

## Commands Overview

| Category | Commands |
|----------|----------|
| Core Loop | init, plan, apply, unify, help, status |
| Session | pause, resume, progress, handoff |
| Roadmap | add-phase, remove-phase |
| Milestone | milestone, complete-milestone, discuss-milestone |
| Pre-Planning | discuss, assumptions, discover, consider-issues |
| Research | research, research-phase |
| Specialized | flows, config, map-codebase |
| Quality | verify, plan-fix, audit |

---

## Core Loop Commands

### `/pace:init`
Initialize Pace Notes in a project.

- Creates `.paul/` directory structure
- Creates PROJECT.md, STATE.md, ROADMAP.md
- Prompts for project context and phases
- Optionally configures integrations (SonarQube, etc.)

Usage: `/pace:init`

---

### `/pace:plan [phase]`
Enter PLAN phase - create an executable plan.

- Reads current state from STATE.md
- Creates PLAN.md with tasks, acceptance criteria, boundaries
- Populates skills section from SPECIAL-FLOWS.md (if configured)
- Updates loop position

Usage: `/pace:plan` (auto-detects next phase)
Usage: `/pace:plan 3` (specific phase)

---

### `/pace:apply [plan-path]`
Execute an approved PLAN.md file.

- **Blocks if required skills not loaded** (from SPECIAL-FLOWS.md)
- Validates plan exists and hasn't been executed
- Executes tasks sequentially
- Handles checkpoints (decision, human-verify, human-action)
- Reports completion and prompts for UNIFY

Usage: `/pace:apply`
Usage: `/pace:apply .paul/phases/01-foundation/01-01-PLAN.md`

---

### `/pace:unify [plan-path]`
Reconcile plan vs actual and close the loop.

- Creates SUMMARY.md documenting what was built
- Audits skill invocations (if SPECIAL-FLOWS.md configured)
- Records decisions made, deferred issues
- Updates STATE.md with loop closure
- **Required** - never skip this step

Usage: `/pace:unify`
Usage: `/pace:unify .paul/phases/01-foundation/01-01-PLAN.md`

---

### `/pace:help`
Show this command reference.

Usage: `/pace:help`

---

### `/pace:status` *(deprecated)*
> Use `/pace:progress` instead.

Shows current loop position. Deprecated in favor of `/pace:progress` which provides better routing.

---

## Session Commands

### `/pace:pause [reason]`
Create handoff file and prepare for session break.

- Creates HANDOFF.md with complete context
- Updates STATE.md session continuity section
- Designed for context limits or multi-session work

Usage: `/pace:pause`
Usage: `/pace:pause "switching to other project"`

---

### `/pace:resume [handoff-path]`
Restore context from handoff and continue work.

- Reads STATE.md and any HANDOFF files
- Determines current loop position
- Suggests exactly ONE next action
- Archives consumed handoffs

Usage: `/pace:resume`
Usage: `/pace:resume .paul/HANDOFF-context.md`

---

### `/pace:progress [context]`
Smart status with routing - suggests ONE next action.

- Shows milestone and phase progress visually
- Displays current loop position
- Suggests exactly ONE next action (prevents decision fatigue)
- Accepts optional context to tailor suggestion
- Warns about context limits

Usage: `/pace:progress`
Usage: `/pace:progress "I only have 30 minutes"`

---

### `/pace:handoff [context]`
Generate comprehensive session handoff document.

- Creates detailed handoff for complex session breaks
- Captures decisions, progress, blockers, next steps
- More thorough than `/pace:pause`

Usage: `/pace:handoff`
Usage: `/pace:handoff "phase10-audit"`

---

## Roadmap Commands

### `/pace:add-phase <description>`
Append a new phase to the roadmap.

- Adds phase to end of ROADMAP.md
- Updates phase numbering
- Records in STATE.md decisions

Usage: `/pace:add-phase "API Authentication Layer"`

---

### `/pace:remove-phase <number>`
Remove a future (not started) phase from roadmap.

- Cannot remove completed or in-progress phases
- Renumbers subsequent phases
- Updates ROADMAP.md

Usage: `/pace:remove-phase 5`

---

## Milestone Commands

### `/pace:milestone <name>`
Create a new milestone with phases.

- Guides through milestone definition
- Creates phase structure
- Updates ROADMAP.md with milestone grouping

Usage: `/pace:milestone "v2.0 API Redesign"`

---

### `/pace:complete-milestone [version]`
Archive milestone, tag, and reorganize roadmap.

- Verifies all phases complete
- Creates git tag (if configured)
- Archives milestone to MILESTONES.md
- Evolves PROJECT.md for next milestone

Usage: `/pace:complete-milestone`
Usage: `/pace:complete-milestone v0.3`

---

### `/pace:discuss-milestone`
Explore and articulate vision before starting a milestone.

- Conversational exploration of goals
- Creates milestone context document
- Prepares for `/pace:milestone`

Usage: `/pace:discuss-milestone`

---

## Pre-Planning Commands

### `/pace:discuss <phase>`
Articulate vision and explore approach before planning.

- Conversational discussion of phase goals
- Creates CONTEXT.md capturing vision
- Prepares for `/pace:plan`

Usage: `/pace:discuss 3`
Usage: `/pace:discuss "authentication layer"`

---

### `/pace:assumptions <phase>`
Surface Claude's assumptions about a phase before planning.

- Shows what Claude would do if given free rein
- Identifies gaps in understanding
- Prevents misaligned planning

Usage: `/pace:assumptions 3`

---

### `/pace:discover <topic>`
Research technical options before planning a phase.

- Explores codebase for relevant patterns
- Documents findings for planning reference
- Lightweight alternative to full research

Usage: `/pace:discover "authentication patterns"`

---

### `/pace:consider-issues [source]`
Review deferred issues with codebase context, triage and route.

- Reads deferred issues from STATE.md or specified source
- Analyzes with current codebase context
- Suggests routing: fix now, defer, or close

Usage: `/pace:consider-issues`

---

## Research Commands

### `/pace:research <topic>`
Deploy research agents for documentation/web search.

- Spawns subagents for parallel research
- Gathers external documentation
- Creates RESEARCH.md with findings
- Main session vets and reviews results

Usage: `/pace:research "JWT best practices 2026"`

---

### `/pace:research-phase <number>`
Research unknowns for a phase using subagents.

- Identifies unknowns in phase scope
- Deploys research agents
- Synthesizes findings for planning

Usage: `/pace:research-phase 4`

---

## Specialized Commands

### `/pace:flows`
Configure specialized workflow integrations.

- Creates/updates SPECIAL-FLOWS.md
- Defines required skills per work type
- Skills are enforced at APPLY time

Usage: `/pace:flows`

---

### `/pace:config`
View or modify Pace Notes configuration.

- Shows current config.md settings
- Allows toggling integrations
- Manages project-level settings

Usage: `/pace:config`

---

### `/pace:map-codebase`
Generate codebase map for context.

- Creates structured overview of project
- Identifies key files and patterns
- Useful for research and planning

Usage: `/pace:map-codebase`

---

## Quality Commands

### `/pace:verify`
Guide manual user acceptance testing of recently built features.

- Generates verification checklist from SUMMARY.md
- Guides through manual testing
- Records verification results

Usage: `/pace:verify`

---

### `/pace:audit [plan-path]`
Run enterprise-grade architectural audit on a plan.

- Performs senior engineer + compliance review
- Auto-applies must-have and strongly-recommended findings to plan
- Creates AUDIT.md report in phase directory
- Optional: enabled via `enterprise_plan_audit` in config

Usage: `/pace:audit`
Usage: `/pace:audit .paul/phases/20-ai-schema/20-01-PLAN.md`

---

### `/pace:plan-fix`
Plan fixes for UAT issues from verify.

- Reads issues identified during verify
- Creates targeted fix plan
- Smaller scope than full phase plan

Usage: `/pace:plan-fix`

---

## Files & Structure

```
.paul/
├── PROJECT.md           # Project context and value prop
├── ROADMAP.md           # Phase breakdown and milestones
├── STATE.md             # Loop position and session state
├── config.md            # Optional integrations config
├── SPECIAL-FLOWS.md     # Optional skill requirements
├── MILESTONES.md        # Completed milestone archive
└── phases/
    ├── 01-foundation/
    │   ├── 01-01-PLAN.md
    │   ├── 01-01-AUDIT.md    (if enterprise audit enabled)
    │   └── 01-01-SUMMARY.md
    └── 02-features/
        ├── 02-01-PLAN.md
        ├── 02-01-AUDIT.md    (if enterprise audit enabled)
        └── 02-01-SUMMARY.md
```

## PLAN.md Structure

```markdown
---
phase: 01-foundation
plan: 01
type: execute
autonomous: true
---

<objective>
Goal, Purpose, Output
</objective>

<context>
@-references to relevant files
</context>

<skills>
Required skills from SPECIAL-FLOWS.md
</skills>

<acceptance_criteria>
Given/When/Then format
</acceptance_criteria>

<tasks>
<task type="auto">...</task>
</tasks>

<boundaries>
DO NOT CHANGE, SCOPE LIMITS
</boundaries>

<verification>
Completion checks
</verification>
```

## Task Types

| Type | Use For |
|------|---------|
| `auto` | Fully autonomous execution |
| `checkpoint:decision` | Choices requiring human input |
| `checkpoint:human-verify` | Visual/functional verification |
| `checkpoint:human-action` | Manual steps (rare) |

## Common Workflows

**Starting a new project:**
```
/pace:init
/pace:plan
# Approve plan
/pace:apply
/pace:unify
```

**Enterprise workflow (with audit enabled):**
```
/pace:plan        # Create plan
/pace:audit       # Audit + auto-fix plan
# Approve audited plan
/pace:apply       # Execute
/pace:unify       # Close loop
```

**Checking where you are:**
```
/pace:progress   # State + ONE next action (recommended)
```

**Resuming work (new session):**
```
/pace:resume     # Restores context, suggests next action
```

**Pausing work (before break):**
```
/pace:pause      # Creates handoff, updates state
```

**Pre-planning exploration:**
```
/pace:discuss 3       # Articulate vision
/pace:assumptions 3   # See Claude's assumptions
/pace:research "topic"  # Gather external info
/pace:plan 3          # Now create the plan
```

**Managing roadmap:**
```
/pace:add-phase "New Feature"    # Add phase
/pace:remove-phase 5             # Remove future phase
/pace:milestone "v2.0"           # Create milestone
/pace:complete-milestone         # Archive milestone
```

## Key Principles

1. **Loop must complete** - PLAN -> APPLY -> UNIFY, no shortcuts
2. **Commands are thin** - Logic lives in workflows
3. **State is tracked** - STATE.md knows where you are
4. **Boundaries are real** - Respect DO NOT CHANGE sections
5. **Acceptance criteria first** - Define done before starting
6. **Skills are enforced** - Required skills block APPLY until loaded

## Getting Help

- Run `/pace:progress` to see where you are and what to do next
- Read `.paul/PROJECT.md` for project context
- Read `.paul/STATE.md` for current position
- Check `.paul/ROADMAP.md` for phase overview

---

*Pace Notes v1.3.0 | 28 commands | Last updated: 2026-07-13*
</reference>
