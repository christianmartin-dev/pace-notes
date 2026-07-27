# Changelog

This file summarizes the version history recorded in the repository's
milestone documents.

## Unreleased

- Corrected README version references from v1.3.0 to v1.5.0 and removed the
  1.3-era claim that no one-command installer exists.
- Added a Getting started install block naming `sync-commands --install`
  (what it installs, where, and its `~/.claude/commands/paul/` removal side
  effect), the manual copy fallback, and the `/forge` install limitation.
- Removed internal issue-tracker annotations from the launch and init-project
  workflows (21 sites, rule text preserved).
- Reworded the governor fixture comment to current model-hint semantics,
  removing a stale internal model codename.
- Defined the Clodex term at its first-contact surfaces (the ledger template
  and the clodex-review workflow).
- Genericized the verify-work test-suite gate line to match its sibling gate
  lines, so all three name a project-relative manifest path.
- Hardened the governor hook (from the 1.5.0-era safety hotfix, first
  published here): fail-closed window sizing with configurable large-window
  model hints, a schema-drift canary, corrupt-state recovery, and file
  locking around state writes; the pace.toml template documents the
  `large_window_model_hints` key and the verify-work workflow runs the test
  suite gate in its deterministic layer.

## 1.5.0 - 2026-07-24

- Changed the project state contract to `.pace/`, with `pace.toml` for
  governor and gate configuration and `pace.json` for loop state.
- Removed the `/paul:` command namespace.
- Renamed the gate manifest and state directory flags to `--manifest` and
  `--pace-dir`.
- Added workflow tree integrity checks and current working directory guards
  for project state.
- Added a cross-family plan refute pass before plan approval.

## 1.3.0 - 2026-07-12

- Added task-level ledger entries with separate input, cache-read,
  cache-creation, and output token fields.
- Added deterministic transcript-based ledger capture with locking,
  de-duplication, and corruption handling.
- Added path and artifact validation to Forge intake and plan context
  references.
- Tightened launch derivation for research flags, version fields, TOML command
  encoding, and completion-evidence templates.

## 1.2.0 - 2026-07-11

- Added the `/pace:*` command aliases while retaining the existing
  compatibility namespace.
- Reconciled backlog and milestone evidence.
- Fixed a governor state-write failure mode so a checkpoint directive is not
  silently lost.

## 1.1.0 - 2026-07-05

- Added the command layer and repository-local `/forge` entry point.
- Added child-process argument passthrough to `pds-run`.
- Added governor re-arming for fresh transcripts on high-baseline sessions.
- Completed the first end-to-end external project exercise and recorded its
  runtime and permission findings.

## 1.0.0 - 2026-07-04

- Introduced the PLAN, APPLY, and UNIFY engine with durable state manifests.
- Added Goal Forge with explicit completion contracts and specification gates.
- Added deterministic task gates and optional boundary review.
- Added anti-spin rules, the context governor, and headless project launch.
