---
name: pace:init
description: Initialize Pace Notes in a project with conversational setup
argument-hint:
allowed-tools: [Read, Write, Bash, Glob, AskUserQuestion]
---
<!-- Source of truth: engine/commands/pace/init.md. Edits land there, then runtime/scripts/sync-commands --install regenerates the machine tree; machine copies are never hand-edited. -->

<objective>
Initialize the `.pace/` structure in a project directory through conversational setup.

**When to use:** Starting a new project with Pace Notes, or adding Pace Notes to an existing codebase.

Creates PROJECT.md, STATE.md, and ROADMAP.md populated from conversation - user does not manually edit templates.
</objective>

<execution_context>
@engine/workflows/init-project.md
@engine/templates/PROJECT.md
@engine/templates/STATE.md
@engine/templates/ROADMAP.md
</execution_context>

<context>
Current directory state (check for existing .pace/)
</context>

<process>
**Follow workflow: @engine/workflows/init-project.md**

The workflow implements conversational setup:

1. Check for existing .pace/ (route to resume if exists)
2. Create directory structure
3. Ask: "What's the core value this project delivers?"
4. Ask: "What are you building?"
5. Confirm project name (infer from directory)
6. Populate PROJECT.md, ROADMAP.md, STATE.md from answers
7. Display ONE next action: `/pace:plan`

**Key behaviors:**
- Ask ONE question at a time
- Wait for response before next question
- Populate files from answers (user doesn't edit templates)
- End with exactly ONE next action
- Build momentum into planning phase
</process>

<success_criteria>
- [ ] .pace/ directory created
- [ ] PROJECT.md populated with core value and description from conversation
- [ ] STATE.md initialized with correct loop position
- [ ] ROADMAP.md initialized (phases TBD until planning)
- [ ] User presented with ONE clear next action
</success_criteria>
