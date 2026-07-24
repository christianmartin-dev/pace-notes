<purpose>
Close the Goal Forge stage with two hard gates: Architecture Satisfaction (would two engineers build the same system from this spec) and the 4-Condition viability test (does any proposed automation actually earn a loop). Neither gate is a formality. Failing either routes back to intake, never forward to the Engine.
</purpose>

<when_to_use>
- @forge/workflows/forge.md has produced a SPEC.md + GOAL.md draft and the user wants to hand off
- A spec proposes a recurring loop, scheduled job, or `/loop`/`/schedule` automation of any kind (4-Condition test runs standalone in this case)
- Re-checking a spec after edits, before re-attempting handoff
</when_to_use>

<references>
@engine/templates/SPEC.md
@forge/workflows/forge.md
</references>

<process>

<step name="architecture_satisfaction_gate" priority="first">
## The Two-Engineer Test

**Test:** Would two engineers reading this SPEC independently build the same system?

Check each item against the SPEC.md draft:
- [ ] Core Objectives are unambiguous — no reader-dependent interpretation
- [ ] Exclusions rule out the adjacent-but-wrong solutions, not just restate the objectives
- [ ] Every done_when contract is machine-checkable (Check + Evidence + Passes when) — never a judgment call

**All three pass:** proceed to `four_condition_viability_test`.

**Any item fails:** gate does not clear. Name the exact ambiguous clause — quote it — and route back to @forge/workflows/forge.md's `scope_conversation` or `done_when_pass` step. Do not patch the ambiguity here; intake fixes intake-level problems.

**No path to the Engine bypasses this gate.** A spec cannot be marked Approved without it.
</step>

<step name="four_condition_viability_test">
## The 4-Condition Viability Test

Applies to any proposed loop, scheduled job, or automation named anywhere in the spec — Core Objectives, done_when checks, or Approval Boundaries.

All four required:
1. **Recurrence weekly or better** — a one-time or irregular event does not qualify
2. **An existing deterministic verification gate** — something already checks the automation's output without a human or a model judging it
3. **A token budget** covering retries and re-reads, not just the happy path
4. **Log-visible tooling** — the automation's actions and failures show up somewhere a human can audit later

**All four hold:** the automation clears.

**Any one missing:** reject the automation. The rejection must name the specific failed condition — not a vague "not ready." Prescribed outcome: default to a manual prompt. Replace the automation's done_when check with a manual-execution check (a human runs the step and confirms the result) and note the rejected condition in Exclusions.

See @forge/examples/sample-spec/rejected-automation.md for a worked rejection.
</step>

<step name="route_decision">
## Record the Verdict

- **Architecture Satisfaction fails:** SPEC.md stays Draft. Return to forge.md with the named clause. Stop here.
- **Architecture Satisfaction passes, no automation proposed:** update SPEC.md's Architecture Satisfaction Gate checklist — check all three items, set `Gate cleared: yes — [date], by [reviewer]`. Status → Approved. Ready for Engine handoff — route to @forge/workflows/launch.md.
- **Architecture Satisfaction passes, automation proposed and passes 4-Condition:** same as above; the automation's done_when check stands as written.
- **Architecture Satisfaction passes, automation proposed and fails 4-Condition:** SPEC.md's other objectives are unaffected. Swap only the failed automation's done_when check for the manual-prompt version, record the failed condition in Exclusions, then re-run `architecture_satisfaction_gate` on the amended spec before marking Approved (the swap changed the text — check it doesn't reintroduce ambiguity).
</step>

</process>

<output>
Gate verdict recorded directly in SPEC.md: the Architecture Satisfaction Gate checklist (checked/unchecked, `Gate cleared:` line) and, if a rejection happened, an updated Exclusions entry naming the failed condition. No separate gate-log file.
</output>

<success_criteria>
- [ ] Two-engineer test applied to Core Objectives, Exclusions, and every done_when contract
- [ ] Any ambiguity found names the exact clause and routes back to forge.md — never patched in place
- [ ] Every proposed automation checked against all four conditions before Approved
- [ ] Any 4-Condition failure names the specific failed condition and prescribes a manual prompt
- [ ] No SPEC.md reaches Approved status without the Architecture Satisfaction Gate cleared
</success_criteria>
