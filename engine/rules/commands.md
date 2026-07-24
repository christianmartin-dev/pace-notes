---
paths:
  - "engine/commands/**/*.md"
---

# Command Rules

Rules for editing files in `engine/commands/`.

**Note (v1.1):** `engine/commands/` now exists. `engine/commands/forge.md` (installed at `.claude/commands/forge.md`) is its first resident. New command files added to this layer must follow the same structure documented below.

## File Structure

```yaml
---
name: pace:command-name
description: One-line description
argument-hint: "<required>" or "[optional]"
allowed-tools: [Read, Write, Bash, Glob, Grep, Edit, AskUserQuestion]
---
```

## Section Order

1. `<objective>` — What/why/when (always present)
2. `<execution_context>` — @-references to workflows, templates, references
3. `<context>` — Dynamic content: `$ARGUMENTS`, bash output, @file refs
4. `<process>` or `<step>` elements — Implementation steps (thin, delegates to workflow)
5. `<success_criteria>` — Measurable completion checklist

## Core Principle

**Commands are thin wrappers.** Delegate detailed logic to workflows.

Commands answer "what to do", workflows answer "how to do it".

A command should fit on one screen. If it grows beyond that, logic belongs in a workflow.

## @-Reference Patterns

```markdown
<execution_context>
@engine/workflows/plan-phase.md
@engine/templates/PLAN.md
@engine/references/checkpoints.md
</execution_context>

<context>
$ARGUMENTS

**Project state - load from the CURRENT project, never the launch directory.** Run `pwd`; the project root is the current working directory. State the resolved project root, then read each of the following from it using absolute paths:
- `.pace/PROJECT.md`
- `.pace/STATE.md`
- `.pace/ROADMAP.md`
If `.pace/` does not exist in the current working directory, STOP and ask the user for the project root. Never resolve `.pace/` against $HOME or the directory the session was launched from.
</context>
```

- `execution_context`: Static resources (workflows, templates, references from Pace Notes framework)
- `context`: Dynamic project state (from `.pace/` directory) and user arguments

## Success Criteria Format

```xml
<success_criteria>
- [ ] Specific, measurable criterion
- [ ] Another verifiable outcome
</success_criteria>
```

Use checkbox format. Each criterion must be objectively verifiable.

## Example Command Structure

```markdown
---
name: pace:plan
description: Enter PLAN phase for current or new plan
argument-hint: "[phase-plan]"
allowed-tools: [Read, Write, Glob, AskUserQuestion]
---

<objective>
Create or continue a PLAN for the specified phase.

**When to use:** Starting new work or resuming incomplete plan.
</objective>

<execution_context>
@engine/workflows/plan-phase.md
@engine/templates/PLAN.md
@engine/references/plan-format.md
</execution_context>

<context>
$ARGUMENTS

**Project state - load from the CURRENT project, never the launch directory.** Run `pwd`; the project root is the current working directory. State the resolved project root, then read each of the following from it using absolute paths:
- `.pace/PROJECT.md`
- `.pace/STATE.md`
- `.pace/ROADMAP.md`
If `.pace/` does not exist in the current working directory, STOP and ask the user for the project root. Never resolve `.pace/` against $HOME or the directory the session was launched from.
</context>

<process>
Follow workflow: @engine/workflows/plan-phase.md
</process>

<success_criteria>
- [ ] PLAN.md created in correct phase directory
- [ ] All acceptance criteria defined
- [ ] STATE.md updated with loop position
</success_criteria>
```
