<div align="center">

<img src="assets/wordmark.jpg" alt="Pace Notes" width="840">

<h3>Pace notes let a rally driver push flat out on a road they've never seen.<br>This is the same deal, but for agents.</h3>

</div>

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

The current release is v1.5.0. Pace Notes is actively developed and is built
and used daily by its author.

The repository includes a command installer. See Getting started for install
options, the `/forge` limitation, and other current scope notes.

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

<div align="center">
<img src="assets/engine.png" alt="Forge Engine, from parts to assembled engine" width="720">
</div>

### Engine

The [`engine/`](engine/) directory contains the PLAN, APPLY, and UNIFY
workflows, command definitions, reference material, and templates for project
state. A managed project stores its working state under `.pace/`, including
`PROJECT.md`, `ROADMAP.md`, `STATE.md`, `pace.json`, and `pace.toml`. Command
definitions under [`engine/commands/pace/`](engine/commands/pace/) resolve
workflows from the repository's own [`engine/workflows/`](engine/workflows/)
tree.

### Forge

The [`forge/`](forge/) directory contains the requirements intake,
specification gates, and launch workflow. It produces `SPEC.md` and `GOAL.md`,
checks that completion conditions have observable evidence, and derives the
initial engine state for a target project.

### Runtime

The [`runtime/`](runtime/) directory contains Python hooks for context-window
governance and token-ledger capture, plus the
[`pds-run`](runtime/scripts/pds-run) driver script for fresh headless execution
segments. The driver accepts `--pace-dir` when the state directory is not
`.pace/`. The governor checkpoints a restartable handoff before a session
exceeds its configured threshold. The ledger hook derives usage from Claude
Code transcript data.

### Verify

The [`verify/`](verify/) directory contains the deterministic gate runner,
append-only ledger writer, review verdict schema, and the optional cross-model
review workflow. Gate results map to `DONE`, `DONE_WITH_CONCERNS`,
`NEEDS_CONTEXT`, or `BLOCKED`, so a check that could not run is not reported
as a pass. The gate runner accepts `--manifest` to select a `pace.toml` file.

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

### Installing the commands

Install the `/pace:*` command set with the bundled installer:

```bash
runtime/scripts/sync-commands --install
```

This copies the 28 commands in
[`engine/commands/pace/`](engine/commands/pace/) into
`~/.claude/commands/pace/`. Warning: `--install` also removes any existing
`~/.claude/commands/paul/` directory, so back up local changes there first if
you have an existing PAUL install.

To skip the installer, copy the directory by hand instead:

```bash
cp -r engine/commands/pace ~/.claude/commands/pace
```

`/forge` is not installed by `sync-commands`. Its only current install path
is a manual copy:

```bash
cp engine/commands/forge.md ~/.claude/commands/forge.md
```

Installed commands resolve their workflow files from the cloned repository,
not from a separate copy, so keep the clone in place after installing the
commands.

Start Claude Code from the target project's root:

```bash
claude
```

Initialize Pace Notes in that project:

```text
/pace:init
```

`/pace:init` creates the `.pace/` state layout. Continue with `/pace:plan`,
approve the plan, run `/pace:apply`, and close the loop with `/pace:unify`.
Use `/pace:verify` for guided acceptance testing. `/pace:help` lists the full
command surface.

## Naming

Pace Notes is the project name. Managed projects use `.pace/`, `pace.json`,
and `pace.toml` for state. Workflow commands use the `/pace:*` namespace. The
`pds-run` executable keeps its name as the driver script.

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

<div align="center">
<img src="assets/car.jpg" alt="Pace Notes rally car" width="840">
</div>
