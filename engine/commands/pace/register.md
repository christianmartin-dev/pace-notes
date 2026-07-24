---
name: pace:register
description: Generate pace.json for an existing Pace Notes project that predates v1.1 satellite manifest support
argument-hint:
allowed-tools: [Read, Write, Bash]
---
<!-- Source of truth: engine/commands/pace/register.md. Edits land there, then runtime/scripts/sync-commands --install regenerates the machine tree; machine copies are never hand-edited. -->

<objective>
Generate `.pace/pace.json` for an existing project that has a `.pace/` directory but no satellite manifest.

**When to use:** Projects initialized before Pace Notes framework v1.1 that are missing `pace.json`. Required for BASE satellite auto-detection to discover and register the project.
</objective>

<execution_context>
@engine/workflows/register-manifest.md
</execution_context>

<context>
Current directory (check for .pace/ and existing pace.json)
</context>

<process>
Follow workflow: @engine/workflows/register-manifest.md
</process>

<success_criteria>
- [ ] .pace/pace.json created with correct project name and current state
- [ ] User confirmed BASE will detect the project on next session start
</success_criteria>
