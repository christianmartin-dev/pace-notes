# Pace Notes

Pace Notes is a plan-driven development workflow for Claude Code. It turns a
project brief into explicit milestones, phases, approved plans, verified
implementation work, and durable state files that can be resumed in a later
session.

The project addresses two common problems in long-running AI-assisted work:
context is lost between sessions, and implementation drifts away from the
agreed plan. Pace Notes keeps the current objective, boundaries, decisions,
verification evidence, and next action in files that remain available after a
conversation ends.

It is intended for developers who use Claude Code on projects that span
multiple sessions and want human approval points, repeatable checks, and a
written record of what changed.

## Status

The current release is v1.3.0. Pace Notes is actively developed and is built
and used daily by its author.

The repository is usable today, but installation is still manual. There is no
supported one-command installer in v1.3.0. See Getting started for the current
scope and limitations.

## How it works

1. Goal Forge turns an idea into `SPEC.md` and `GOAL.md`, including explicit
   exclusions and machine-checkable completion contracts.
2. The engine organizes work into milestones and phases, then runs each unit
   through PLAN, APPLY, and UNIFY.
3. Deterministic gates run tests, linters, type checks, builds, or other
   commands declared by the project.
4. State and handoff files record the current position and one safe next
   action so another session can continue without reconstructing the project
   from chat history.

Human checkpoints remain part of the workflow for plan approval, acceptance
testing, irreversible actions, and other boundaries declared by the project.

## Architecture

### Engine

The [`engine/`](engine/) directory contains the PLAN, APPLY, and UNIFY
workflows, command definitions, reference material, and templates for project
state. A managed project stores its working state under `.paul/`, including
`PROJECT.md`, `ROADMAP.md`, `STATE.md`, `paul.json`, and `paul.toml`.

### Forge

The [`forge/`](forge/) directory contains the requirements intake,
specification gates, and launch workflow. It produces `SPEC.md` and `GOAL.md`,
checks that completion conditions have observable evidence, and derives the
initial engine state for a target project.

### Runtime

The [`runtime/`](runtime/) directory contains Python hooks for context-window
governance and token-ledger capture, plus the `pds-run` wrapper for fresh
headless execution segments. The governor checkpoints a restartable handoff
before a session exceeds its configured threshold. The ledger hook derives
usage from Claude Code transcript data.

### Verify

The [`verify/`](verify/) directory contains the deterministic gate runner,
append-only ledger writer, review verdict schema, and the optional cross-model
review workflow. Gate results map to `DONE`, `DONE_WITH_CONCERNS`,
`NEEDS_CONTEXT`, or `BLOCKED`, so a check that could not run is not reported
as a pass.

## Getting started

### Requirements

- Claude Code
- Git
- Python 3.11 or newer
- macOS or Linux for the current Python tooling, which uses Unix file locking
- Codex CLI credentials only if you use the optional cross-model review
  workflow

Clone the repository and run the built-in self-tests:

```bash
git clone <repository-url> pace-notes
cd pace-notes

python3 runtime/hooks/governor.py --self-test
python3 runtime/hooks/ledger-capture.py --self-test
python3 verify/scripts/gate-runner.py --self-test
python3 verify/scripts/ledger-append.py --self-test
```

Start Claude Code from the repository root. The checked-in project command is
then discoverable:

```bash
claude
```

Inside that session, begin Forge with an idea and target path:

```text
/forge "describe the project" ~/dev/example-project
```

The current `/forge` command is repository-local and expects the session to
start at this repository root. It can create and launch the target project,
including its `.paul/` state and runtime hook configuration.

Continuing the generated project through `/pace:*` or `/paul:*` currently
requires a compatible framework installation at
`~/.claude/paul-framework/`. The command aliases in
`engine/commands/pace/` target that installed location. This repository does
not yet provide a public installer or a supported migration procedure for
that dependency, so copying the alias files alone is not a complete install.

## Naming

Pace Notes is the public project name. The `.paul/` directory, `paul.json`,
`paul.toml`, `/paul:*` compatibility commands, and `pds-run` executable keep
their existing names because they are part of the working interface.
`/pace:*` provides the public command namespace when the compatible framework
is installed.

## Repository layout

```text
engine/   Workflows, commands, references, and state templates
forge/    Specification intake, gates, and project launch
runtime/  Context governor, ledger capture, and headless runner
verify/   Deterministic gates, ledger writer, and review workflow
```

## Provenance

Pace Notes began as a fork of [PAUL](https://github.com/ChristopherKahler/paul)
and [SEED](https://github.com/ChristopherKahler/seed) by Chris Kahler (MIT),
then was rebuilt around Goal Forge, the runtime governor, the token ledger,
and the verify layer. The upstream copyright notice is retained in the
license.

Release history is recorded in [CHANGELOG.md](CHANGELOG.md). The project is
licensed under the [MIT License](LICENSE).
