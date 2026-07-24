# Changelog

This file summarizes the version history recorded in the repository's
milestone documents.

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
