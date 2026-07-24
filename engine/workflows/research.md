<purpose>
Research a non-trivial topic in the current session before planning or implementing, save durable findings with source evidence, and leave project state pointing to the result.
</purpose>

<when_to_use>
- Before planning or implementing when a specific topic needs factual investigation
- For repository questions that require reading multiple source or documentation locations
- For web or documentation questions whose answer depends on external sources
- Not for phase research; `research-phase.md` owns research scoped to planning a phase
</when_to_use>

<loop_context>
Expected phase: Before PLAN or before implementation begins
Prior phase: Any stable project state in which research can be reviewed independently
Next phase: User-directed planning or implementation after findings review
This workflow records last activity but does not advance the PLAN/APPLY/UNIFY position.
</loop_context>

<required_reading>
**Project state - load from the CURRENT project, never the launch directory.** Run `pwd`; the project root is the current working directory. State the resolved project root, then read each of the following from it using absolute paths:
.pace/PROJECT.md
.pace/STATE.md
If `.pace/` does not exist in the current working directory: in a driven segment (HEADLESS_CONTRACT active), halt loudly, name the current working directory in an error line, and end the segment without asking; otherwise STOP and ask the user for the project root. Never resolve `.pace/` against $HOME or the directory the session was launched from.
</required_reading>

<references>
@engine/references/subagent-criteria.md
</references>

<process>

<step name="validate_topic" priority="first">
1. Separate the topic text from the optional `--codebase` or `--web` flag.
2. If both flags, an unknown flag, or no topic text remains, stop and state the valid form: `<topic> [--codebase | --web]`.
3. Judge whether the topic is non-trivial using the required project context already read. A topic is trivial when it can be answered from that context in one read.
4. Refuse a trivial topic and state the specific project-context fact that makes research unnecessary.
</step>

<step name="resolve_lens_and_budget">
1. Resolve exactly one research lens:
   - `--codebase` selects the repository lens. Read repository source and documentation directly with this session's file tools.
   - `--web` selects the web lens. Use this session's web tools directly.
   - With no flag, judge repository versus web from the topic text alone. State the selected lens and the text-based reason before opening any research source.
2. Set and state a finite token budget appropriate to the topic before opening any research source. Treat it as a hard ceiling and stop research when it is reached, carrying unresolved items into open questions.
3. Perform all work in the current session. Do not invoke Task, delegate work, or spawn subagents.
</step>

<step name="research_in_session">
1. Identify the smallest useful set of sources within the selected lens and token budget.
2. Open each source at most once. Do not silently retry an unreachable source.
3. For each source, record its path or URL, title or identifier, access date, publication or revision date when available, and whether the attempt succeeded.
4. Extract findings relevant to the topic. Separate supported findings from inference.
5. Record disagreements between sources under contradictions; do not silently choose one account.
6. Record unresolved gaps, budget-cutoff items, and questions requiring user judgment under open questions.
7. Stop when the topic is adequately answered or the named token budget is reached, whichever comes first.
</step>

<step name="save_findings">
1. Derive the base slug from the topic: lowercase it, collapse every run of characters outside `[a-z0-9]` to one hyphen, strip leading and trailing hyphens, and use `topic` if the result is empty.
2. Create `.pace/research/` if it does not exist.
3. Select `.pace/research/{slug}.md`. If it exists, select the first available suffixed path in order (`{slug}-2.md`, `{slug}-3.md`, and so on). Never overwrite an existing findings file.
4. Write the findings file with this minimum structure:
   - Topic, research date, selected lens, named token budget, and outcome
   - `## Sources` with the recorded source identities, dates, and attempt status
   - `## Findings` with evidence-linked findings and clearly marked inference
   - `## Contradictions` with conflicting claims or `None found`
   - `## Open questions` with unresolved items or `None`
5. If any source was unreachable, include its single attempt in the appropriate section with a `FAILED` marker. If research produced no findings, set the outcome to `FAILED` and place a `FAILED` marker with the reason under `## Findings`. Save the file in both cases.
</step>

<step name="present_summary">
Present a summary of ten lines or fewer using the output format below. Include the exact findings path, research outcome, lens, budget use, key findings, contradictions, and open questions. Do not imply that budget-cutoff or failed items were resolved.
</step>

<step name="update_state" priority="required">
After the findings file is saved, update `.pace/STATE.md` `Last activity:` with the current timestamp, topic, selected lens, outcome, and exact findings path. Preserve all other state and do not advance the PLAN/APPLY/UNIFY position.
</step>

</process>

<output>
Emit no more than these ten lines, omitting optional lines that have no content:
```
RESEARCH {COMPLETE | FAILED}
Topic: {topic}
Lens: {repository | web}
Budget: {used} of {named token budget}
Sources: {successful count}; failed attempts: {count}
Findings: {one-line synthesis}
Contradictions: {one-line synthesis or none}
Open questions: {one-line synthesis or none}
Output: .pace/research/{selected-file}.md
Next: review the findings; use /pace:plan if planning follows.
```
</output>

<error_handling>
**Unreachable source:**
- Attempt it once only; do not silently retry or substitute a claim without evidence
- Record the source identity, date, failed attempt, and reason with a `FAILED` marker in the findings file
- Continue within the same lens and budget only when other already-identified sources remain

**Empty findings:**
- Do not report successful research
- Save the findings file with outcome `FAILED`, the attempted sources, a `FAILED` marker and reason under `## Findings`, and the remaining open questions

**Token budget reached:**
- Stop opening sources immediately
- Save supported findings gathered so far and move unresolved work to `## Open questions`

**Findings or state write fails:**
- Report the exact path and write failure; never claim completion
- Do not overwrite another findings file as recovery
</error_handling>
