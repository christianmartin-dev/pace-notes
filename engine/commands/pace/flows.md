---
name: pace:flows
description: Configure specialized workflow integrations
argument-hint: "[add|audit|list]"
allowed-tools: [Read, Write, Bash, Glob]
---
<!-- Source of truth: engine/commands/pace/flows.md. Edits land there, then runtime/scripts/sync-commands --install regenerates the machine tree; machine copies are never hand-edited. -->

<objective>
Configure, amend, or audit specialized skill integrations for a Pace Notes project.

**When to use:**
- Setting up skill dependencies for a new project
- Adding a skill mapping to an existing project
- Checking if required skills were used in current phase
- Viewing current skill configuration

**Subcommands:**
- (no argument): Full interactive configuration
- `add`: Quick-add single skill mapping
- `audit`: Check current phase against declared flows
- `list`: Display current configuration
</objective>

<execution_context>
@engine/workflows/configure-special-flows.md
@engine/references/specialized-workflow-integration.md
</execution_context>

<context>
Subcommand: $ARGUMENTS (optional)

**Project state - load from the CURRENT project, never the launch directory.** Run `pwd`; the project root is the current working directory. Read each of the following from the project root using absolute paths:
- `.pace/PROJECT.md`
- `.pace/STATE.md`
- `.pace/SPECIAL-FLOWS.md` (if exists)
If `.pace/` does not exist in the current working directory, STOP and ask the user for the project root. Never resolve `.pace/` against $HOME or the directory the session was launched from.
</context>

<process>
**Route based on argument:**

**No argument (full configuration):**
1. Follow @workflows/configure-special-flows.md
2. Interactive skill discovery and mapping
3. Generate .pace/SPECIAL-FLOWS.md
4. Update PROJECT.md with quick reference

**`add` (quick add):**
1. Ask for skill name
2. Ask for work type trigger
3. Ask for priority (required/optional)
4. Append to SPECIAL-FLOWS.md table
5. Confirm addition

**`audit` (check current phase):**
1. Read .pace/SPECIAL-FLOWS.md
2. Read .pace/STATE.md for current phase
3. Check ROADMAP.md for phase skill requirements
4. Display required skills for this phase
5. Remind: "Verify invocations before UNIFY"

**`list` (display configuration):**
1. Read .pace/SPECIAL-FLOWS.md
2. Display formatted summary:
   - Project-level skills (with priority)
   - Phase overrides
   - Templates/assets count
</process>

<success_criteria>
- [ ] SPECIAL-FLOWS.md created or updated (for config/add)
- [ ] PROJECT.md quick reference updated (for config)
- [ ] Current phase skills displayed (for audit)
- [ ] Configuration summary shown (for list)
</success_criteria>
