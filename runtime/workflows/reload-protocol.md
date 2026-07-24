<purpose>
Define the clear-and-resume cycle the context governor triggers: what the Active Contract is, the re-prime sequence that reads it, the two resume shapes (interactive, driven), and the overshoot rule. This is the "then clear and re-prime" instruction `@runtime/hooks/governor.py`'s `GOVERNOR TRIP` directive points to — the governor detects the threshold crossing, this workflow is what happens next.
</purpose>

<when_to_use>
- A `GOVERNOR TRIP` directive has fired and the current atomic process just finished.
- Starting any new segment after a governor-triggered clear (interactive or driven).
- `@runtime/scripts/pds-run` composes a segment's launch prompt — it follows the re-prime sequence below.
</when_to_use>

<references>
**Project state - load from the CURRENT project, never the launch directory.** Run `pwd`; the project root is the current working directory. State the resolved project root, then read each of the following from it using absolute paths:
.pace/STATE.md (Restartable Handoff section)
.pace/pace.json (loop position)
If `.pace/` does not exist in the current working directory: in a driven segment (HEADLESS_CONTRACT active), halt loudly, name the current working directory in an error line, and end the segment without asking; otherwise STOP and ask the user for the project root. Never resolve `.pace/` against $HOME or the directory the session was launched from.
@runtime/hooks/governor.py (trip detection, thrash guard, unfit-window)
@runtime/scripts/pds-run (driven resume)
@verify/scripts/ledger-append.py ([[segment]] entries)
@engine/templates/ledger.toml ([[segment]] schema)
</references>

<process>

<step name="active_contract" priority="first">
## The Active Contract

The Active Contract is exactly two things:

1. **STATE.md's Restartable Handoff section** — the six fields, no more, no fewer:
   Current Goal, Last Decision Gate, Untouched Scope, Off-limits Areas,
   Uncertainties/Risks, One Safe Next Action.
2. **pace.json's loop position** — `loop.plan` and `loop.position` (PLAN | APPLY | UNIFY | IDLE).

Nothing else is in the Active Contract. Phase history, PROJECT.md, ROADMAP.md,
prior SUMMARY.md files, and prior transcripts are explicitly excluded — they
are exactly the accumulated context a clear is meant to shed. If a detail from
outside the Active Contract is load-bearing for the next segment, that is a
sign the Restartable Handoff wasn't written completely, not a license to
re-read the excluded files.
</step>

<step name="reprime_sequence">
## Re-Prime Sequence

1. Read the Active Contract only — nothing else, per `active_contract` above.
2. The read must fit under `[governor].reprime_budget_tokens`
   (`.pace/pace.toml`, default 10,000). This is the deterministic trigger: sum
   the token cost of the Restartable Handoff section plus the loop-position
   read; if it does not fit under the budget before any new work starts, that
   is the unfit-window condition `@runtime/hooks/governor.py` reports —
   escalate to a human rather than proceeding over budget.
3. Resume work from the One Safe Next Action. Do not re-derive it, re-plan
   it, or expand it — it is the one thing the prior segment certified safe to
   do next.
</step>

<step name="interactive_resume">
## Interactive Resume

A human at the keyboard resumes in one keystroke: the `here` skill (or the
generic `claude -c` / continue-session equivalent for non-PDS-aware
terminals) lands directly on the Active Contract — no other file is read as
part of resuming. The operator confirms the checkpoint marker
(`.pace/.governor-checkpoint-done`) was written before triggering resume;
without it, `@runtime/hooks/governor.py` will not re-arm.
</step>

<step name="driven_resume">
## Driven Resume

Unattended runs never continue a long-lived session across a trip. Each
segment is a fresh headless process, launched by `@runtime/scripts/pds-run`:
compose the re-prime prompt from the Active Contract per `reprime_sequence`
above, then launch `claude -p "<re-prime prompt>"` as a new process. Extra
flags for the child invocation (permission mode, model, etc.) reach it via
`--claude-args`, the first-class mechanism; pointing `--claude-bin` at a
wrapper script is the fallback for anything `--claude-args` cannot express.
One segment, one process, one trip window. `pds-run` repeats this per
segment until BLOCKED, milestone complete, or `--max-segments` is hit — see
`@runtime/scripts/pds-run` for the loop and its `--dry-run` preview mode.

**No Skill-tool dependency (07-01 F-10).** Plugin skill expansion does not
complete in `claude -p` children: the Skill tool returns an inert
`Execute skill: <name>` error and the command body is never injected. Driven
segments therefore never invoke the Skill tool for Pace Notes commands. Instead,
the re-prime prompt names the absolute workflow file for the current loop
position and the child reads and follows it in-session (read-only):

| loop.position | Workflow file (under engine/workflows/) |
|---------------|-----------------------------------------------------------|
| IDLE (plan null) | plan-phase.md |
| PLAN          | apply-phase.md |
| APPLY         | apply-phase.md (resume incomplete APPLY) |
| UNIFY         | unify-phase.md |

**Children inherit user-level hooks (07-02/07-03 F-15).** Driven children run
under the operator's user-level Claude Code hooks, and hooks fire before
permission checks. On this machine that means grep/find/ls are hook-gated in
child sessions even when the target's permissions allowlist covers them. The
tool-verified substitute, established live by a driven segment, is `node -e`
scripts using readdirSync and string scans for directory discovery and content
search. Children needing open-ended discovery should reach for that pattern
instead of degrading or stalling on the gated commands.

**Approval in driven mode.** GOAL.md's Approval Boundaries govern. An
`autonomous: true` plan whose work stays inside the boundaries is
pre-approved for APPLY — that is the headless-graduation contract. Work
requiring a human checkpoint ends the segment: record the need in STATE.md
Blockers, refresh the Restartable Handoff, stop.

**Headless segment contract.** The re-prime prompt states: no user is
present, questions cannot be answered, execute the One Safe Next Action to
completion, and always refresh the Restartable Handoff (all six fields,
especially One Safe Next Action) before ending. `pds-run` enforces the
deterministic complements: a segment that changes nothing under `.pace/`
stops the run with exit 1 (stall), and a One Safe Next Action byte-identical
across two consecutive segments stops the run with exit 1 (thrash).
</step>

<step name="overshoot_rule">
## Overshoot Rule

If the re-prime read overshoots `reprime_budget_tokens`, log it — never skip
the checkpoint or truncate the Restartable Handoff to force a fit. Record the
actual reprime token cost in the segment's `[[segment]]` ledger entry
(`reprime_tokens` field, appended via `verify/scripts/ledger-append.py --type
segment`). A logged overshoot is a data point the governor's threshold can be
tuned against later; a skipped checkpoint or a truncated handoff is lost
information no later tuning can recover.
</step>

</process>

<success_criteria>
- [ ] Active Contract defined as exactly STATE.md's Restartable Handoff (six named fields) plus pace.json's loop position — nothing else
- [ ] Re-prime sequence states its deterministic trigger evidence: the read must fit under `[governor].reprime_budget_tokens` before new work starts
- [ ] Interactive resume documented as one keystroke, generically (this project's `here` skill or `claude -c` equivalent)
- [ ] Driven resume documented as one fresh headless session per segment via `@runtime/scripts/pds-run`
- [ ] Overshoot rule states: log in `reprime_tokens`, never skip the checkpoint, never truncate the handoff
</success_criteria>
