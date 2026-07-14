---
name: pace:register
description: Generate paul.json for an existing Pace Notes project that predates v1.1 satellite manifest support
argument-hint:
allowed-tools: [Read, Write, Bash]
---
<!-- Alias of ~/.claude/commands/paul/register.md under the pace namespace. Twin-copy discipline: edit the engine/commands/pace/ copy, then reinstall to ~/.claude/commands/pace/. -->

<objective>
Generate `.paul/paul.json` for an existing project that has a `.paul/` directory but no satellite manifest.

**When to use:** Projects initialized before paul-framework v1.1 that are missing `paul.json`. Required for BASE satellite auto-detection to discover and register the project.
</objective>

<execution_context>
@~/.claude/paul-framework/workflows/register-manifest.md
</execution_context>

<context>
Current directory (check for .paul/ and existing paul.json)
</context>

<process>
Follow workflow: @~/.claude/paul-framework/workflows/register-manifest.md
</process>

<success_criteria>
- [ ] .paul/paul.json created with correct project name and current state
- [ ] User confirmed BASE will detect the project on next session start
</success_criteria>
