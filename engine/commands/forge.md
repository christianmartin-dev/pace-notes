---
name: forge
description: Turn a raw idea into SPEC.md and GOAL.md through typed intake, gated before any Engine code starts
argument-hint: "[idea] [target-path]"
allowed-tools: [Read, Write, Glob, AskUserQuestion]
---

<!-- Twin files: engine/commands/forge.md and .claude/commands/forge.md. Edit the engine copy, then re-copy to .claude/commands/. Never edit the installed copy directly. -->

<objective>
Run the Goal Forge: turn a raw idea into SPEC.md and GOAL.md via short collaborative intake, no code before the closing gates clear.

**When to use:** No SPEC.md exists yet, or an existing spec was bounced back from the gates for ambiguity.

**Requires:** the session starts at the Pace Notes repo root: command discovery loads project commands from the session's starting directory, and every `@`-reference in this file (execution_context, templates, examples) resolves relative to it.
</objective>

<execution_context>
@forge/workflows/forge.md
@forge/references/done-when-format.md
</execution_context>

<context>
$ARGUMENTS

@forge/examples/sample-spec/SPEC.md
</context>

<process>
Follow workflow: @forge/workflows/forge.md
</process>

<success_criteria>
- [ ] Type and rigor determined before Core Objectives discussion
- [ ] SPEC.md and GOAL.md written to the target project root captured at intake, Status: Draft
- [ ] Handoff routed through @forge/workflows/gates.md before Engine work begins
</success_criteria>
