---
name: pace:research
description: Research a topic in-session and save findings for review
argument-hint: "<topic> [--codebase | --web]"
allowed-tools: [Read, Bash, Write, WebSearch, WebFetch]
---
<!-- Source of truth: engine/commands/pace/research.md. Edits land there, then runtime/scripts/sync-commands --install regenerates the machine tree; machine copies are never hand-edited. -->

<objective>
Research a specific topic in the current session and save findings for review.

**When to use:** When you need to gather information on a topic before planning or implementing.

**In-session contract:** All research runs in the current session per subagent-criteria.md, which excludes subagent and Task fan-out for engine workflows. The workflow names a token budget up front and stops at it.
</objective>

<execution_context>
@engine/workflows/research.md
@engine/references/subagent-criteria.md
</execution_context>

<context>
Topic: $ARGUMENTS (required)

Optional flags:
- `--codebase`: Repository lens (read source and docs directly with this session's file tools)
- `--web`: Web lens (use this session's web tools directly)
- No flag: Judge the lens from the topic text, stating the reason

**Project state - load from the CURRENT project, never the launch directory.** Run `pwd`; the project root is the current working directory. Read each of the following from the project root using absolute paths:
- `.pace/PROJECT.md`
- `.pace/STATE.md`
If `.pace/` does not exist in the current working directory, STOP and ask the user for the project root. Never resolve `.pace/` against $HOME or the directory the session was launched from.
</context>

<process>
Follow workflow: @engine/workflows/research.md
</process>

<success_criteria>
- [ ] Topic validated (not trivial)
- [ ] Lens selected and token budget named
- [ ] Research performed in-session within the budget
- [ ] Findings saved to .pace/research/{slug}.md
- [ ] Summary presented for review
</success_criteria>
