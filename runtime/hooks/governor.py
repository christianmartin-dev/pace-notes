#!/usr/bin/env python3
"""Context governor — PostToolUse hook, the always-on clear-over-compact trip wire.

Reads the hook JSON Claude Code writes to stdin after every tool call
(session_id, transcript_path, cwd, hook_event_name, tool_name). If
`<cwd>/.pace/pace.toml` is absent, this is not a PDS project: exit 0 silently.
If present but its `[governor]` block is missing, the governor has not been
adopted yet: exit 0 silently.

Context used is computed from the last assistant `message.usage` entry in
`transcript_path`: input_tokens + cache_read_input_tokens +
cache_creation_input_tokens (output_tokens is excluded — it is not context
the next turn pays to reload). Window size is `[governor].window_tokens` if
set, else derived from that entry's `message.model`: a model name containing
`opus-4` or `opus-5`, or any substring configured in
`[governor].large_window_model_hints`, maps to 1,000,000; everything else
fails closed to 200,000 (an early trip over-fires ceremony but is never
silent), and a trip on that fail-closed default names the model and both
override paths in its directive. Trip level = threshold * window.

Below trip level: exit 0 silently. At or above: exit 0 emitting JSON on
stdout in the Claude Code hook shape
`{"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "<directive>"}}`
— this is the only PostToolUse channel that reaches the model without
blocking (plain stdout on exit 0 lands only in the transcript viewer, never
in Claude's context). The directive text inside `additionalContext` is an
exact, greppable block starting `GOVERNOR TRIP`.

Thrash guard state lives at `<cwd>/.pace/.governor-state.json`
(`armed`, `last_trip_at`, `trip_transcript_path`). On trip, `armed` is set to
false and the tripping transcript_path is recorded. While disarmed, no
second directive is ever emitted. Re-arm fires only when the checkpoint
marker `<cwd>/.pace/.governor-checkpoint-done` exists (written by the
operator following the directive; this hook deletes it on re-arm) AND EITHER
observed usage has dropped below half the trip level, OR the current
transcript_path differs from the one recorded at trip time (a genuinely new
session, exactly what a real clear produces and what pds-run's per-segment
fresh process guarantees). On re-arm, trip_transcript_path resets to None.
No other state transition exists.

A corrupt state file (unreadable, invalid JSON, wrong shape, or wrong field
types) resets to the fail-closed default (armed=true) LOUDLY: the file is
rewritten and a `GOVERNOR STATE RESET` directive is emitted on the
additionalContext channel. A missing file is the normal first-run case and
stays silent.

State persistence failure (the state path is a directory, or the file or its
parent is unwritable) must never cost the session a directive: save_state
reports the failure instead of raising into run_hook's advisory except (the
V1.2 milestone review i1-F1 fail-open path). Every branch that was about to
speak still speaks, with a `GOVERNOR STATE PERSIST FAILED` note appended; the
trip wire stays live on in-memory fail-closed defaults, so a trip-level
transcript still emits `GOVERNOR TRIP` even when nothing can be written. The
note may repeat on subsequent events because the thrash guard has no memory
without the file; loud repetition beats silent absence.

Unfit window: while disarmed with the checkpoint marker present, if usage is
still at or above trip level AND usage minus reprime_budget_tokens is still
above trip level (a fresh re-prime landed above the trip line), this emits
`GOVERNOR UNFIT WINDOW` (same additionalContext JSON channel) naming baseline
+ budget vs trip level and stays disarmed rather than clear-looping.

`--self-test` runs the whole state machine against the fixtures in
`@runtime/examples/governor-fixtures/` and prints PASS/FAIL per case.

Absolute ceiling + arm-time validation: `[governor].ceiling_tokens` in
`.pace/pace.toml` is the maximum permitted trip value — never a fallback
trip, only a cap. `--arm TRIP_TOKENS` explicitly (re)arms the governor with
an absolute trip threshold, refusing (loudly, naming trip/ceiling/baseline)
unless `baseline <= TRIP_TOKENS <= ceiling_tokens`, where baseline is the
same live-usage measurement `evaluate()` already uses, read fresh from
`--transcript-path` and required to be no older than
`[governor].baseline_max_age_seconds` (default 900s). A refused arm never
leaves the governor inactive: it persists a DISPATCH-BLOCKING state
(`blocked: true`) that makes every PostToolUse event emit a loud
`GOVERNOR DISPATCH BLOCKED` directive — not just once, every single event —
until a fresh valid baseline lets a normal arm (trip = threshold * window,
the existing per-event formula) succeed, at which point it clears silently.
Missing or unreadable `ceiling_tokens` is the same DISPATCH-BLOCKING
condition. This extends the existing armed=true reset doctrine below; it
never replaces it — corrupt-state resets are unaffected and always land on
armed=true, blocked=false.

Stdlib-only (tomllib is stdlib since Python 3.11).
"""
import argparse
import fcntl
import json
import os
import shutil
import sys
import tempfile
import time
import tomllib
from datetime import datetime, timezone
from pathlib import Path

STATE_FILENAME = ".governor-state.json"
STATE_LOCK_FILENAME = ".governor-state.lock"
CHECKPOINT_MARKER = ".governor-checkpoint-done"

DEFAULT_WINDOW = 200_000
LARGE_WINDOW = 1_000_000
LARGE_WINDOW_MODEL_HINTS = ("opus-4", "opus-5")
DEFAULT_BASELINE_MAX_AGE_SECONDS = 900

RESTARTABLE_HANDOFF_FIELDS = (
    "Current Goal",
    "Last Decision Gate",
    "Untouched Scope",
    "Off-limits Areas",
    "Uncertainties/Risks",
    "One Safe Next Action",
)


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve_window(governor_cfg: dict, model: str | None) -> tuple[int, bool]:
    """Return (window_tokens, used_unknown_model_default).

    used_unknown_model_default is True only when no window_tokens override
    is configured AND the model matched none of the large-window hints —
    the fail-closed 200k path whose resulting trip directive must name the
    model and both override paths. Keeping this default small is the
    fail-closed direction: an unknown-small model wrongly defaulting to 1M
    would compute a trip level it can never reach before its real window
    exhausts, a NEW silent fail-open; an early trip on the small default
    over-fires ceremony but is never silent (refute-pass F1, 2026-07-26)."""
    configured = governor_cfg.get("window_tokens")
    if configured:
        return int(configured), False
    hints = LARGE_WINDOW_MODEL_HINTS
    configured_hints = governor_cfg.get("large_window_model_hints")
    if isinstance(configured_hints, list):
        hints = hints + tuple(hint for hint in configured_hints if isinstance(hint, str))
    if model:
        lowered = model.lower()
        if any(hint.lower() in lowered for hint in hints):
            return LARGE_WINDOW, False
    return DEFAULT_WINDOW, True


def unknown_model_assumption_note(model: str | None) -> str:
    label = model if model else "(no model field in the usage entry)"
    return (
        f"Assumption: model {label!r} matched no large-window hint, so this trip sized the "
        f"window at the fail-closed {DEFAULT_WINDOW:,} token default. If this model's real "
        "window is larger, set [governor].window_tokens explicitly or add a matching "
        "substring to [governor].large_window_model_hints in .pace/pace.toml."
    )


def last_assistant_usage(transcript_path: Path):
    """Return (usage_dict, model) from the last assistant usage entry, or
    None. Reads in binary mode and skips any line that fails UTF-8 decoding
    (ledger-capture.py's aggregate_window, :186-189, is the reference
    pattern): a text-mode open let that UnicodeDecodeError — a ValueError,
    not the OSError this function's outer contract catches — escape all the
    way to run_hook's advisory except, which silently dropped the whole
    event (the fail-open path this rework closes)."""
    last = None
    try:
        fh = transcript_path.open("rb")
    except OSError:
        return None
    with fh:
        for raw_line in fh:
            try:
                line = raw_line.decode("utf-8").strip()
            except UnicodeDecodeError:
                continue
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if entry.get("type") != "assistant":
                continue
            message = entry.get("message") or {}
            usage = message.get("usage")
            if not usage:
                continue
            last = (usage, message.get("model"))
    return last


EXPECTED_USAGE_KEYS = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")


def usage_tokens(usage: dict) -> int:
    return (
        usage.get("input_tokens", 0)
        + usage.get("cache_read_input_tokens", 0)
        + usage.get("cache_creation_input_tokens", 0)
    )


def usage_has_expected_keys(usage: dict) -> bool:
    """True if usage carries at least one of the three expected token keys,
    even with value 0 (a legitimate quiet turn). False only when the dict is
    present but carries NONE of them — schema drift, not a quiet event.
    Key-presence is the trigger, never usage_tokens() == 0 (refute-pass F4,
    2026-07-26)."""
    return any(key in usage for key in EXPECTED_USAGE_KEYS)


def schema_drift_message(transcript_path: str, usage: dict) -> str:
    observed_keys = ", ".join(sorted(usage.keys())) if usage else "(empty)"
    return f"""GOVERNOR SCHEMA DRIFT
Transcript: {transcript_path}
The last assistant usage entry carries none of the expected token keys
(input_tokens, cache_read_input_tokens, cache_creation_input_tokens).
Observed keys: {observed_keys}.
The harness usage schema may have changed; the governor cannot compute
context used from this entry until this is fixed. This is a tripwire, not a
trip: armed state is unchanged.
"""


def default_state() -> dict:
    return {
        "armed": True,
        "last_trip_at": None,
        "trip_transcript_path": None,
        "blocked": False,
    }


def load_state(state_path: Path) -> tuple[dict, str | None]:
    """Return (state, corrupt_reason).

    corrupt_reason is None for a healthy or absent file (absence is the
    normal first-run case, never corruption). Any corruption — unreadable,
    unparseable, wrong shape, wrong field types — returns the fail-closed
    default (armed=true) with a short reason so the caller can reset the
    file and say so LOUDLY. Before this contract, wrong-shape JSON raised
    AttributeError, which run_hook's advisory except swallowed: the governor
    silently skipped the event entirely (the fail-open path)."""
    if not state_path.exists():
        return default_state(), None
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except OSError as exc:
        return default_state(), f"unreadable ({exc.__class__.__name__})"
    except json.JSONDecodeError:
        return default_state(), "invalid JSON"
    if not isinstance(data, dict):
        return default_state(), "not a JSON object"
    armed = data.get("armed", True)
    last_trip_at = data.get("last_trip_at")
    # Absent on states written by older versions; defaults None, which
    # must never re-arm on its own (see the disarmed branch in evaluate).
    trip_transcript_path = data.get("trip_transcript_path")
    # Absent on states written before dispatch-blocking existed; defaults
    # False, same backward-compat treatment as trip_transcript_path above.
    blocked = data.get("blocked", False)
    if not isinstance(armed, bool):
        return default_state(), "armed is not a boolean"
    if last_trip_at is not None and not isinstance(last_trip_at, str):
        return default_state(), "last_trip_at is not a string"
    if trip_transcript_path is not None and not isinstance(trip_transcript_path, str):
        return default_state(), "trip_transcript_path is not a string"
    if not isinstance(blocked, bool):
        return default_state(), "blocked is not a boolean"
    return {
        "armed": armed,
        "last_trip_at": last_trip_at,
        "trip_transcript_path": trip_transcript_path,
        "blocked": blocked,
    }, None


def save_state(state_path: Path, state: dict) -> str | None:
    """Persist state atomically (temp file + os.replace), so a torn write
    can never leave a half-written state file behind (ledger-capture.py's
    save_state, :396-417, is the reference pattern). Returns None on
    success, a short reason on OSError.

    Raising here would land in run_hook's advisory except and silently
    swallow whatever directive the caller was about to emit (the i1-F1
    fail-open path: a directory at the state path killed every event's
    evaluation). Callers append the reason to their directive instead."""
    tmp_path = None
    try:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            dir=state_path.parent, prefix=STATE_FILENAME + ".", suffix=".tmp"
        )
        tmp_path = Path(tmp_name)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(state, indent=2) + "\n")
        os.replace(tmp_path, state_path)
        return None
    except OSError as exc:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
        return f"{exc.__class__.__name__}: {exc}"


LOCK_CONTENTION = "contention"


def acquire_state_lock(cwd: Path) -> tuple[int | None, str | None]:
    """Open + exclusively, non-blockingly flock the lock file beside the
    governor state file (ledger-capture.py:654-677 is the reference shape).

    Returns (lock_fd, error):
      - (fd, None) on success. The caller MUST os.close(fd) once its
        load-through-save span is done, which releases the flock.
      - (None, LOCK_CONTENTION) on BlockingIOError: another event holds the
        lock right now. Governor state only moves toward a trip or re-arm,
        so skipping this event quietly is safe — the next event catches up
        (refute-pass F2, 2026-07-26).
      - (None, reason) on any other lock-setup failure (unwritable lock
        path, no flock support): NOT contention, so it must not be silent;
        callers route it through the same GOVERNOR STATE PERSIST FAILED
        path a save_state failure uses.
    """
    lock_path = cwd / ".pace" / STATE_LOCK_FILENAME
    try:
        lock_fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o644)
    except OSError as exc:
        return None, f"{exc.__class__.__name__}: {exc}"
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(lock_fd)
        return None, LOCK_CONTENTION
    except OSError as exc:
        os.close(lock_fd)
        return None, f"{exc.__class__.__name__}: {exc}"
    return lock_fd, None


def persist_failure_message(reason: str) -> str:
    return (
        "GOVERNOR STATE PERSIST FAILED\n"
        f".pace/{STATE_FILENAME} could not be written ({reason}). Fix the "
        "path (it may be a directory or unwritable). Until then the governor "
        "runs on fail-closed in-memory defaults: this notice may repeat and "
        "the thrash guard has no memory."
    )


def trip_message(
    usage_value: int,
    window: int,
    threshold: float,
    trip_level: float,
    assumption_note: str | None = None,
) -> str:
    percent = (usage_value / window) * 100 if window else 0.0
    fields = "\n".join(f"     - {name}" for name in RESTARTABLE_HANDOFF_FIELDS)
    # Absolute path so the directive works from any target project's cwd,
    # same portability rule as the hook wiring itself.
    ledger_tool = Path(__file__).resolve().parent.parent.parent / "verify" / "scripts" / "ledger-append.py"
    header = (
        "GOVERNOR TRIP\n"
        f"Context used: {usage_value} / {window} tokens "
        f"({percent:.1f}% >= {threshold * 100:.0f}% threshold, trip level {trip_level:.0f})\n"
    )
    if assumption_note:
        header += f"{assumption_note}\n"
    return header + f"""
1. Finish the current atomic process only — do not start new work.
2. Checkpoint .pace/STATE.md's Restartable Handoff section with all six fields:
{fields}
   Canonical format: each field is a bare bold paragraph, exactly
   `**Field Name:** value` on its own line — never bullets, never extra
   fields (the driven-resume extractor and every other writer share this shape).
3. Commit or stash in-flight work (skip silently if the project has no VCS).
4. Append a [[segment]] ledger entry (trigger "threshold"; log any overshoot
   in work_tokens, never skip it):
     {ledger_tool} --ledger .pace/ledger.toml --type segment \\
       --trigger threshold ...
5. Touch the re-arm marker: .pace/.governor-checkpoint-done
6. Clear and re-prime per @runtime/workflows/reload-protocol.md.
"""


def unfit_window_message(
    usage_value: int, reprime_budget: int, window: int, threshold: float, trip_level: float
) -> str:
    after_budget = usage_value - reprime_budget
    return f"""GOVERNOR UNFIT WINDOW
Baseline after re-prime: {usage_value} tokens. Baseline - reprime_budget_tokens ({reprime_budget}) = {after_budget}, still >= trip level {trip_level:.0f} ({window} window, {threshold * 100:.0f}% threshold).
This window cannot fit the Active Contract under the configured re-prime budget. Staying disarmed — this is not a clear-loop signal. Escalate to a human: shrink the Active Contract, raise [governor].window_tokens, or split the segment.
"""


def emit_directive(directive_text: str) -> str:
    """Wrap a directive in the Claude Code PostToolUse hook JSON shape.

    Plain stdout on exit 0 is only visible in the transcript viewer — it
    never reaches Claude's context. `hookSpecificOutput.additionalContext`
    is the channel that does, without blocking the tool result it followed.
    Emitted as a single JSON line.
    """
    return json.dumps(
        {
            "hookSpecificOutput": {
                "hookEventName": "PostToolUse",
                "additionalContext": directive_text,
            }
        }
    )


def read_ceiling(governor_cfg: dict) -> tuple[int | None, str | None]:
    """Return (ceiling_tokens, error). error is None on success.

    The ceiling is the maximum permitted trip value — never a fallback trip,
    only a cap checked at arm time. Missing or wrong-shape config is the
    same class of failure as an unreadable baseline: it must never leave the
    governor silently inactive (see DISPATCH-BLOCKING in validate_arm)."""
    if "ceiling_tokens" not in governor_cfg:
        return None, "ceiling_tokens is missing from [governor] in .pace/pace.toml"
    raw = governor_cfg.get("ceiling_tokens")
    if isinstance(raw, bool) or not isinstance(raw, int):
        return None, "ceiling_tokens must be an integer"
    if raw <= 0:
        return None, "ceiling_tokens must be positive"
    return raw, None


def read_live_baseline(
    transcript_path: Path | None, max_age_seconds: float
) -> tuple[int | None, str | None, str | None]:
    """Return (baseline_tokens, model, error) — the same last-assistant-usage
    measurement evaluate() uses for trip_level, plus a freshness check on the
    transcript file's mtime. error is None on success."""
    if transcript_path is None or not transcript_path.exists():
        return None, None, "baseline unreadable (transcript not found)"
    try:
        mtime = transcript_path.stat().st_mtime
    except OSError as exc:
        return None, None, f"baseline unreadable ({exc.__class__.__name__})"
    age = time.time() - mtime
    if age > max_age_seconds:
        return None, None, f"baseline stale ({age:.0f}s old, exceeds {max_age_seconds:.0f}s max)"
    result = last_assistant_usage(transcript_path)
    if result is None:
        return None, None, "baseline unreadable (no assistant usage entries in transcript)"
    usage, model = result
    return usage_tokens(usage), model, None


def resolve_baseline_max_age(governor_cfg: dict) -> float:
    raw = governor_cfg.get("baseline_max_age_seconds", DEFAULT_BASELINE_MAX_AGE_SECONDS)
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or raw <= 0:
        return DEFAULT_BASELINE_MAX_AGE_SECONDS
    return float(raw)


def validate_arm(
    trip_tokens: int,
    ceiling: int | None,
    ceiling_err: str | None,
    baseline: int | None,
    baseline_err: str | None,
) -> str | None:
    """Return None if arming at trip_tokens is valid, else a short refusal
    reason. The ceiling is checked before the baseline so a missing-ceiling
    project reports that first regardless of baseline health."""
    if ceiling_err is not None:
        return ceiling_err
    if baseline_err is not None:
        return baseline_err
    if trip_tokens > ceiling:
        return f"trip {trip_tokens} exceeds ceiling {ceiling}"
    if trip_tokens < baseline:
        return f"trip {trip_tokens} is below live baseline {baseline}"
    return None


def arm_refused_message(trip_tokens: int, ceiling, baseline, reason: str) -> str:
    return f"""GOVERNOR ARM REFUSED
Requested trip: {trip_tokens} tokens. Ceiling: {ceiling if ceiling is not None else 'unknown'} tokens. Live baseline: {baseline if baseline is not None else 'unknown'} tokens.
Reason: {reason}
The governor is NOT armed at this trip. It is holding in DISPATCH-BLOCKING:
every delegated dispatch is treated as blocked until a fresh valid baseline
is read and a normal arm succeeds.
"""


def dispatch_blocked_message(reason: str) -> str:
    return f"""GOVERNOR DISPATCH BLOCKED
A prior arm was refused ({reason}) and no valid arm has succeeded since.
Every delegated dispatch is blocked until a fresh valid baseline is read and
a normal arm succeeds — run governor.py --arm <trip_tokens> with a current
--transcript-path, or fix [governor].ceiling_tokens in .pace/pace.toml and
wait for the next tool event to retry automatically.
"""


def evaluate(cwd: Path, hook_input: dict) -> tuple[str, int]:
    """Run the governor state machine once. Returns (stdout_text, exit_code)."""
    pace_toml_path = cwd / ".pace" / "pace.toml"
    if not pace_toml_path.exists():
        return "", 0

    try:
        manifest = tomllib.loads(pace_toml_path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, OSError):
        return "", 0

    governor_cfg = manifest.get("governor")
    if not governor_cfg:
        return "", 0

    # Invalid config must be LOUD, not a silent disable — a safety mechanism
    # that quietly turns itself off on a typo contradicts always-on. Emit the
    # complaint on every tool batch until the config is fixed.
    raw_threshold = governor_cfg.get("threshold", 0.20)
    raw_budget = governor_cfg.get("reprime_budget_tokens", 10000)
    config_error = None
    # Validate types BEFORE any coercion: booleans are ints in Python, floats
    # would silently truncate, strings would crash — all must be loud.
    if isinstance(raw_threshold, bool) or not isinstance(raw_threshold, (int, float)):
        config_error = "threshold must be a number"
    elif not (0 < float(raw_threshold) < 1):
        config_error = "threshold must be a fraction between 0 and 1"
    elif isinstance(raw_budget, bool) or not isinstance(raw_budget, int):
        config_error = "reprime_budget_tokens must be an integer"
    elif raw_budget <= 0:
        config_error = "reprime_budget_tokens must be positive"
    if config_error is not None:
        return emit_directive(
            "GOVERNOR CONFIG INVALID\n"
            f"[governor] in .pace/pace.toml could not be applied ({config_error}). "
            "The context governor is NOT running. Fix threshold (a fraction "
            "between 0 and 1) and reprime_budget_tokens (a positive integer) "
            "before continuing long-running work."
        ), 0
    threshold = float(raw_threshold)
    reprime_budget = raw_budget
    thrash_guard = bool(governor_cfg.get("thrash_guard", True))

    transcript_path_raw = hook_input.get("transcript_path")
    if not transcript_path_raw:
        return "", 0
    transcript_path = Path(transcript_path_raw)

    # Dispatch-blocking check (extends, does not replace, the thrash guard
    # below). A prior refused arm — ceiling missing/unreadable, baseline
    # unreadable or stale at arm time, or trip outside [baseline, ceiling] —
    # leaves `blocked: true` in state rather than silently standing down.
    # This must run before the transcript-unreadable early return a few
    # lines down: an unreadable transcript is itself one of the conditions
    # dispatch-blocking exists to keep loud about, every event, until fixed.
    if thrash_guard:
        state_path_peek = cwd / ".pace" / STATE_FILENAME
        # This span (peek load through its maybe-save) runs under its own
        # LOCK_EX | LOCK_NB flock (refute-pass F6): contention skips this
        # whole event quietly (it self-heals on the next fire); a
        # persistent lock-setup failure here is rare and not itself a
        # write, so it falls through and lets the main span's own lock
        # (below) surface the same failure loudly on the write that
        # actually matters.
        lock_fd, lock_err = acquire_state_lock(cwd)
        if lock_err == LOCK_CONTENTION:
            return "", 0
        if lock_err is None:
            try:
                blocked_state, blocked_corrupt_reason = load_state(state_path_peek)
                if blocked_corrupt_reason is None and blocked_state.get("blocked"):
                    ceiling, ceiling_err = read_ceiling(governor_cfg)
                    max_age = resolve_baseline_max_age(governor_cfg)
                    baseline, retry_model, baseline_err = read_live_baseline(transcript_path, max_age)
                    retry_window, _ = resolve_window(governor_cfg, retry_model)
                    retry_trip = threshold * retry_window
                    refusal = validate_arm(retry_trip, ceiling, ceiling_err, baseline, baseline_err)
                    if refusal is None:
                        blocked_state["armed"] = True
                        blocked_state["blocked"] = False
                        save_err = save_state(state_path_peek, blocked_state)
                        if save_err is not None:
                            return emit_directive(persist_failure_message(save_err)), 0
                        return "", 0
                    return emit_directive(dispatch_blocked_message(refusal)), 0
            finally:
                os.close(lock_fd)

    result = last_assistant_usage(transcript_path)
    if result is None:
        return "", 0
    usage, model = result
    if not usage_has_expected_keys(usage):
        # Loud canary, not a decision: do not trip, do not touch armed
        # state. A genuinely absent usage entry took the `result is None`
        # branch above and stays silent; this branch only fires when a
        # usage dict IS present but the harness renamed/dropped every key
        # the governor knows how to read.
        return emit_directive(schema_drift_message(transcript_path_raw, usage)), 0
    usage_value = usage_tokens(usage)
    window, used_unknown_window_default = resolve_window(governor_cfg, model)
    trip_level = threshold * window

    state_path = cwd / ".pace" / STATE_FILENAME
    marker_path = cwd / ".pace" / CHECKPOINT_MARKER

    if not thrash_guard:
        if usage_value >= trip_level:
            assumption_note = (
                unknown_model_assumption_note(model) if used_unknown_window_default else None
            )
            return emit_directive(
                trip_message(usage_value, window, threshold, trip_level, assumption_note)
            ), 0
        return "", 0

    # Main read-modify-write span (refute-pass F6): load_state through
    # whichever branch's final save_state fires, all under one
    # LOCK_EX | LOCK_NB flock. Contention skips this event quietly (usage
    # only grows, so a skipped trip re-fires and a skipped re-arm retries —
    # both self-heal). A persistent lock-setup failure cannot safely
    # read-modify-write at all: mirror the corrupt-state-with-failed-reset
    # precedent below and stay live on the in-memory fail-closed default,
    # naming the failure every time (loud repetition beats silent absence).
    lock_fd2, lock_err2 = acquire_state_lock(cwd)
    if lock_err2 == LOCK_CONTENTION:
        return "", 0
    if lock_err2 is not None:
        message = persist_failure_message(lock_err2)
        if usage_value >= trip_level:
            assumption_note = (
                unknown_model_assumption_note(model) if used_unknown_window_default else None
            )
            message = (
                trip_message(usage_value, window, threshold, trip_level, assumption_note)
                + "\n\n"
                + message
            )
        return emit_directive(message), 0

    try:
        state, corrupt_reason = load_state(state_path)
        if corrupt_reason is not None:
            # Fail-closed and LOUD: rewrite the file as the armed default so the
            # trip wire is live again, and say what was lost. Silent defaulting
            # is indistinguishable from a healthy quiet event.
            save_err = save_state(state_path, state)
            message = (
                "GOVERNOR STATE RESET\n"
                f".pace/{STATE_FILENAME} was corrupt ({corrupt_reason}). "
                "Reset to the fail-closed default (armed=true). Thrash-guard "
                "history was lost: if a trip directive was already issued this "
                "session, it may fire again on the next tool batch."
            )
            if save_err is not None:
                # The reset could not be written, so no later event will see a
                # healthy file: the trip wire must stay live in memory NOW, or a
                # permanently unwritable path means the governor never trips.
                message += "\n\n" + persist_failure_message(save_err)
                if usage_value >= trip_level:
                    assumption_note = (
                        unknown_model_assumption_note(model) if used_unknown_window_default else None
                    )
                    message += "\n\n" + trip_message(
                        usage_value, window, threshold, trip_level, assumption_note
                    )
            return emit_directive(message), 0

        if not state["armed"]:
            marker_present = marker_path.exists()
            if not marker_present:
                # Thrash guard holding: no second directive without a completed
                # atomic process (checkpoint) in between.
                return "", 0

            half_trip = trip_level / 2
            # A None trip_transcript_path (state written by an older version)
            # must never re-arm on its own; old state files stay conservative.
            trip_transcript_path = state.get("trip_transcript_path")
            new_transcript = (
                trip_transcript_path is not None and transcript_path_raw != trip_transcript_path
            )

            # Unfit window escalates BEFORE any re-arm signal is honored
            # (V1.1 milestone review, high finding): when even this transcript's
            # baseline exceeds trip level plus the re-prime budget, no window can
            # fit work, and a new-transcript re-arm would only schedule
            # trip/checkpoint churn. Escalation outranks re-arm.
            if usage_value >= trip_level and (usage_value - reprime_budget) > trip_level:
                return emit_directive(
                    unfit_window_message(usage_value, reprime_budget, window, threshold, trip_level)
                ), 0

            if usage_value < half_trip or new_transcript:
                state["armed"] = True
                state["trip_transcript_path"] = None
                save_err = save_state(state_path, state)
                if save_err is not None:
                    # Keep the marker so the re-arm retries next event; without
                    # this, a failed write plus a consumed marker leaves the
                    # governor disarmed forever with nothing left to say so.
                    return emit_directive(persist_failure_message(save_err)), 0
                marker_path.unlink(missing_ok=True)
                return "", 0

            # Re-primed but not yet cleared below half trip, and not unfit — hold.
            return "", 0

        # Armed: evaluate for a fresh trip.
        if usage_value >= trip_level:
            state["armed"] = False
            state["last_trip_at"] = now_iso()
            state["trip_transcript_path"] = transcript_path_raw
            save_err = save_state(state_path, state)
            assumption_note = (
                unknown_model_assumption_note(model) if used_unknown_window_default else None
            )
            message = trip_message(usage_value, window, threshold, trip_level, assumption_note)
            if save_err is not None:
                # The trip directive is the product; losing it to a failed write
                # is the same fail-open class as i1-F1. Say both things.
                message += "\n\n" + persist_failure_message(save_err)
            return emit_directive(message), 0

        return "", 0
    finally:
        os.close(lock_fd2)


def run_hook() -> int:
    try:
        raw = sys.stdin.read()
        hook_input = json.loads(raw) if raw.strip() else {}
    except (json.JSONDecodeError, ValueError):
        hook_input = {}

    cwd = Path(hook_input.get("cwd") or Path.cwd())
    try:
        text, exit_code = evaluate(cwd, hook_input)
    except Exception:
        # Advisory hook: never let an internal error block the tool result.
        return 0

    if text:
        sys.stdout.write(text + "\n")
    return exit_code


def arm(cwd: Path, trip_tokens: int, transcript_path: Path | None) -> tuple[str, int]:
    """Explicitly (re)arm the governor at cwd with an absolute trip
    threshold, validating against [governor].ceiling_tokens and a fresh live
    baseline before committing. Returns (message, exit_code): 0 on a
    successful arm, 1 on refusal — refusal persists DISPATCH-BLOCKING state
    rather than leaving the governor inactive (see module docstring)."""
    pace_toml_path = cwd / ".pace" / "pace.toml"
    state_path = cwd / ".pace" / STATE_FILENAME

    governor_cfg: dict = {}
    if pace_toml_path.exists():
        try:
            manifest = tomllib.loads(pace_toml_path.read_text(encoding="utf-8"))
            governor_cfg = manifest.get("governor") or {}
        except (tomllib.TOMLDecodeError, OSError):
            governor_cfg = {}

    ceiling, ceiling_err = read_ceiling(governor_cfg)
    max_age = resolve_baseline_max_age(governor_cfg)
    baseline, _model, baseline_err = read_live_baseline(transcript_path, max_age)

    refusal = validate_arm(trip_tokens, ceiling, ceiling_err, baseline, baseline_err)

    prior_state, _ = load_state(state_path)

    if refusal is not None:
        new_state = {
            "armed": False,
            "last_trip_at": prior_state.get("last_trip_at"),
            "trip_transcript_path": prior_state.get("trip_transcript_path"),
            "blocked": True,
        }
        save_err = save_state(state_path, new_state)
        message = arm_refused_message(trip_tokens, ceiling, baseline, refusal)
        if save_err is not None:
            message += "\n" + persist_failure_message(save_err)
        return message, 1

    new_state = {
        "armed": True,
        "last_trip_at": prior_state.get("last_trip_at"),
        "trip_transcript_path": prior_state.get("trip_transcript_path"),
        "blocked": False,
    }
    save_err = save_state(state_path, new_state)
    message = (
        f"GOVERNOR ARMED\nTrip threshold: {trip_tokens} tokens "
        f"(ceiling {ceiling}, live baseline {baseline})."
    )
    if save_err is not None:
        message += "\n" + persist_failure_message(save_err)
    return message, 0


# --- self-test -------------------------------------------------------------

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "examples" / "governor-fixtures"


def _make_scratch(fixtures_dir: Path) -> Path:
    scratch = Path(tempfile.mkdtemp(prefix="governor-selftest-"))
    (scratch / ".pace").mkdir(parents=True)
    shutil.copy(fixtures_dir / "pace.toml", scratch / ".pace" / "pace.toml")
    return scratch


def _hook_input(scratch: Path, transcript: Path) -> dict:
    return {
        "session_id": "self-test",
        "transcript_path": str(transcript),
        "cwd": str(scratch),
        "hook_event_name": "PostToolUse",
        "tool_name": "Bash",
    }


def _parse_directive(text: str) -> str | None:
    """Parse a hook JSON emission and return additionalContext, or None if
    `text` isn't valid hook-shaped JSON (e.g. it's the empty silent string)."""
    try:
        parsed = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None
    hook_specific = parsed.get("hookSpecificOutput", {})
    if hook_specific.get("hookEventName") != "PostToolUse":
        return None
    return hook_specific.get("additionalContext")


def self_test(fixtures_dir: Path) -> int:
    below = fixtures_dir / "below-threshold.jsonl"
    above = fixtures_dir / "above-threshold.jsonl"
    unfit = fixtures_dir / "unfit-window.jsonl"

    results = []

    def record(name: str, condition: bool, detail: str = ""):
        results.append((name, condition, detail))
        word = "PASS" if condition else "FAIL"
        suffix = f" ({detail})" if detail and not condition else ""
        print(f"SELF-TEST {name}: {word}{suffix}")

    # Case 1: below_threshold — armed by default, usage under trip level.
    scratch = _make_scratch(fixtures_dir)
    text, code = evaluate(scratch, _hook_input(scratch, below))
    record("below_threshold", text == "" and code == 0, f"text={text!r} code={code}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 2: trip — armed by default, usage at/above trip level. Emitted as
    # hook JSON: {"hookSpecificOutput": {"hookEventName": "PostToolUse",
    # "additionalContext": "<directive>"}}.
    scratch = _make_scratch(fixtures_dir)
    text, code = evaluate(scratch, _hook_input(scratch, above))
    directive = _parse_directive(text)
    trip_ok = directive is not None and code == 0
    trip_ok = trip_ok and directive.startswith("GOVERNOR TRIP")
    trip_ok = trip_ok and all(field in directive for field in RESTARTABLE_HANDOFF_FIELDS)
    trip_ok = trip_ok and "ledger" in directive.lower()
    state_after, _ = load_state(scratch / ".pace" / STATE_FILENAME)
    trip_ok = trip_ok and state_after["armed"] is False
    record("trip", trip_ok, f"text={text!r}")

    # Case 3: thrash_guard_hold — disarmed, no marker, another above-threshold
    # event arrives. No second directive.
    text2, code2 = evaluate(scratch, _hook_input(scratch, above))
    record("thrash_guard_hold", text2 == "" and code2 == 0, f"text={text2!r} code={code2}")

    # Case 4: re_arm — operator writes the checkpoint marker, usage drops
    # below half trip level (below-threshold fixture qualifies: 4000 tokens
    # vs half-trip 20000). Hook re-arms silently and deletes the marker.
    marker_path = scratch / ".pace" / CHECKPOINT_MARKER
    marker_path.write_text("", encoding="utf-8")
    text3, code3 = evaluate(scratch, _hook_input(scratch, below))
    state_rearmed, _ = load_state(scratch / ".pace" / STATE_FILENAME)
    rearm_ok = (
        text3 == ""
        and code3 == 0
        and state_rearmed["armed"] is True
        and not marker_path.exists()
    )
    record("re_arm", rearm_ok, f"text={text3!r} armed={state_rearmed['armed']} marker_exists={marker_path.exists()}")

    # Re-armed state can trip again.
    text4, code4 = evaluate(scratch, _hook_input(scratch, above))
    directive4 = _parse_directive(text4)
    trip_again_ok = directive4 is not None and code4 == 0 and directive4.startswith("GOVERNOR TRIP")
    record("re_arm_trips_again", trip_again_ok, f"text={text4!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 5: unfit_window — disarmed, marker present, usage still >= trip
    # level even after subtracting reprime_budget_tokens.
    scratch = _make_scratch(fixtures_dir)
    save_state(scratch / ".pace" / STATE_FILENAME, {"armed": False, "last_trip_at": now_iso()})
    (scratch / ".pace" / CHECKPOINT_MARKER).write_text("", encoding="utf-8")
    text5, code5 = evaluate(scratch, _hook_input(scratch, unfit))
    directive5 = _parse_directive(text5)
    unfit_ok = directive5 is not None and code5 == 0
    unfit_ok = unfit_ok and "GOVERNOR UNFIT WINDOW" in directive5
    unfit_ok = unfit_ok and "baseline" in directive5.lower() and "reprime_budget_tokens" in directive5.lower()
    state_unfit, _ = load_state(scratch / ".pace" / STATE_FILENAME)
    unfit_ok = unfit_ok and state_unfit["armed"] is False
    unfit_ok = unfit_ok and (scratch / ".pace" / CHECKPOINT_MARKER).exists()
    record("unfit_window", unfit_ok, f"text={text5!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 6: non_pds_cwd — no .pace/pace.toml at all.
    scratch = Path(tempfile.mkdtemp(prefix="governor-selftest-nopds-"))
    text6, code6 = evaluate(scratch, _hook_input(scratch, above))
    record("non_pds_cwd", text6 == "" and code6 == 0, f"text={text6!r} code={code6}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 7: heavy_baseline_new_transcript_rearms: disarmed, marker present,
    # trip_transcript_path recorded from a prior (different) session, and
    # current usage is well above half trip level (above-threshold.jsonl:
    # 45002 tokens vs half-trip 20000), so the existing usage-based re-arm
    # signal alone would NOT fire here. A changed transcript_path must
    # re-arm anyway: that is a genuinely new session, exactly what a real
    # clear (or a fresh pds-run segment) produces.
    scratch = _make_scratch(fixtures_dir)
    save_state(
        scratch / ".pace" / STATE_FILENAME,
        {"armed": False, "last_trip_at": now_iso(), "trip_transcript_path": str(below)},
    )
    (scratch / ".pace" / CHECKPOINT_MARKER).write_text("", encoding="utf-8")
    text7, code7 = evaluate(scratch, _hook_input(scratch, above))
    state_rearmed_heavy, _ = load_state(scratch / ".pace" / STATE_FILENAME)
    rearm_heavy_ok = (
        text7 == ""
        and code7 == 0
        and state_rearmed_heavy["armed"] is True
        and state_rearmed_heavy["trip_transcript_path"] is None
        and not (scratch / ".pace" / CHECKPOINT_MARKER).exists()
    )
    record(
        "heavy_baseline_new_transcript_rearms",
        rearm_heavy_ok,
        f"text={text7!r} armed={state_rearmed_heavy['armed']} "
        f"trip_transcript_path={state_rearmed_heavy['trip_transcript_path']!r}",
    )
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 8: heavy_baseline_same_transcript_holds: sibling negative. Same
    # heavy-baseline fixture and marker, but trip_transcript_path matches the
    # current transcript_path exactly: no genuinely new session, so the
    # thrash guard must hold (still disarmed, marker untouched).
    scratch = _make_scratch(fixtures_dir)
    save_state(
        scratch / ".pace" / STATE_FILENAME,
        {"armed": False, "last_trip_at": now_iso(), "trip_transcript_path": str(above)},
    )
    (scratch / ".pace" / CHECKPOINT_MARKER).write_text("", encoding="utf-8")
    text8, code8 = evaluate(scratch, _hook_input(scratch, above))
    state_held, _ = load_state(scratch / ".pace" / STATE_FILENAME)
    hold_ok = (
        text8 == ""
        and code8 == 0
        and state_held["armed"] is False
        and state_held["trip_transcript_path"] == str(above)
        and (scratch / ".pace" / CHECKPOINT_MARKER).exists()
    )
    record(
        "heavy_baseline_same_transcript_holds",
        hold_ok,
        f"text={text8!r} armed={state_held['armed']}",
    )
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 9 (V1.1 milestone review, high finding): unfit window outranks the
    # new-transcript re-arm. Disarmed, marker present, trip_transcript_path
    # from a different session (so new_transcript is true), but the current
    # transcript's usage (unfit-window.jsonl, ~60,800) exceeds trip level plus
    # reprime budget (40,000 + 10,000): the hook must escalate UNFIT WINDOW,
    # stay disarmed, and leave the marker, never silently re-arm into
    # trip/checkpoint churn.
    scratch = _make_scratch(fixtures_dir)
    save_state(
        scratch / ".pace" / STATE_FILENAME,
        {"armed": False, "last_trip_at": now_iso(), "trip_transcript_path": str(below)},
    )
    (scratch / ".pace" / CHECKPOINT_MARKER).write_text("", encoding="utf-8")
    text9, code9 = evaluate(scratch, _hook_input(scratch, unfit))
    directive9 = _parse_directive(text9)
    state_unfit_new, _ = load_state(scratch / ".pace" / STATE_FILENAME)
    unfit_precedence_ok = (
        directive9 is not None
        and code9 == 0
        and "GOVERNOR UNFIT WINDOW" in directive9
        and state_unfit_new["armed"] is False
        and (scratch / ".pace" / CHECKPOINT_MARKER).exists()
    )
    record(
        "unfit_outranks_new_transcript_rearm",
        unfit_precedence_ok,
        f"text={text9!r} armed={state_unfit_new['armed']}",
    )
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 10 (BQ-13a): corrupt_state_garbage_resets_loud — an unparseable
    # state file must reset to the fail-closed default (armed=true) LOUDLY:
    # the reset directive is the only trace that thrash-guard history was
    # lost. Silent defaulting is indistinguishable from a healthy quiet event.
    scratch = _make_scratch(fixtures_dir)
    state_path10 = scratch / ".pace" / STATE_FILENAME
    state_path10.write_text("{this is not json", encoding="utf-8")
    text10, code10 = evaluate(scratch, _hook_input(scratch, below))
    directive10 = _parse_directive(text10)
    try:
        reset_raw10 = json.loads(state_path10.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        reset_raw10 = None
    garbage_ok = (
        directive10 is not None
        and code10 == 0
        and directive10.startswith("GOVERNOR STATE RESET")
        and isinstance(reset_raw10, dict)
        and reset_raw10.get("armed") is True
    )
    record("corrupt_state_garbage_resets_loud", garbage_ok, f"text={text10!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 11 (BQ-13a): corrupt_state_wrong_types_resets_loud — armed as a
    # string must count as corruption (bool("false") is True; truthy coercion
    # would masquerade as a real state). Same loud reset contract.
    scratch = _make_scratch(fixtures_dir)
    state_path11 = scratch / ".pace" / STATE_FILENAME
    state_path11.write_text(
        json.dumps({"armed": "false", "last_trip_at": None, "trip_transcript_path": None}),
        encoding="utf-8",
    )
    text11, code11 = evaluate(scratch, _hook_input(scratch, below))
    directive11 = _parse_directive(text11)
    try:
        reset_raw11 = json.loads(state_path11.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        reset_raw11 = None
    wrong_types_ok = (
        directive11 is not None
        and code11 == 0
        and directive11.startswith("GOVERNOR STATE RESET")
        and isinstance(reset_raw11, dict)
        and reset_raw11.get("armed") is True
    )
    record("corrupt_state_wrong_types_resets_loud", wrong_types_ok, f"text={text11!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 12 (BQ-13a): corrupt_state_wrong_shape_resets_loud — valid JSON of
    # the wrong shape (a list) historically raised AttributeError inside
    # evaluate, which run_hook's advisory except swallowed: the governor
    # silently skipped the whole event. That is the fail-open path this case
    # pins shut.
    scratch = _make_scratch(fixtures_dir)
    state_path12 = scratch / ".pace" / STATE_FILENAME
    state_path12.write_text("[]", encoding="utf-8")
    text12, code12 = evaluate(scratch, _hook_input(scratch, below))
    directive12 = _parse_directive(text12)
    try:
        reset_raw12 = json.loads(state_path12.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        reset_raw12 = None
    wrong_shape_ok = (
        directive12 is not None
        and code12 == 0
        and directive12.startswith("GOVERNOR STATE RESET")
        and isinstance(reset_raw12, dict)
        and reset_raw12.get("armed") is True
    )
    record("corrupt_state_wrong_shape_resets_loud", wrong_shape_ok, f"text={text12!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 14 (V1.2 milestone review, i1-F1): state_path_directory_resets_loud —
    # a DIRECTORY at the state path made load_state report corruption, then
    # the reset write raised IsADirectoryError, which run_hook's advisory
    # except swallowed: no directive, every event, forever. The reset must
    # still be spoken with the persist failure named.
    scratch = _make_scratch(fixtures_dir)
    (scratch / ".pace" / STATE_FILENAME).mkdir()
    text14, code14 = evaluate(scratch, _hook_input(scratch, below))
    directive14 = _parse_directive(text14)
    dir_state_ok = (
        directive14 is not None
        and code14 == 0
        and directive14.startswith("GOVERNOR STATE RESET")
        and "GOVERNOR STATE PERSIST FAILED" in directive14
    )
    record("state_path_directory_resets_loud", dir_state_ok, f"text={text14!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 15 (i1-F1): unwritable_state_still_trips — same directory state
    # path, but the transcript is at trip level. With the file unwritable no
    # later event will ever see a healthy state, so the trip wire must fire
    # in memory NOW alongside the reset and persist-failure notes.
    scratch = _make_scratch(fixtures_dir)
    (scratch / ".pace" / STATE_FILENAME).mkdir()
    text15, code15 = evaluate(scratch, _hook_input(scratch, above))
    directive15 = _parse_directive(text15)
    dir_trip_ok = (
        directive15 is not None
        and code15 == 0
        and "GOVERNOR STATE PERSIST FAILED" in directive15
        and "GOVERNOR TRIP" in directive15
    )
    record("unwritable_state_still_trips", dir_trip_ok, f"text={text15!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 16 (i1-F1): trip_persist_failure_still_speaks — healthy readable
    # state, but the write fails, so the armed-branch trip write fails. The
    # trip directive must still be emitted with the failure named.
    #
    # Fix round 1, item 1 (opus review confirmed root cause, Christian
    # approved relaxing this case's injection mechanism; name, position, and
    # every assertion below are byte-untouched): under the mandated
    # tempfile.mkstemp + os.replace atomic persist (plan 19-01 Task 3),
    # chmodding the TARGET FILE alone no longer induces a failure —
    # os.replace only checks the containing directory's write permission,
    # never the destination file's own bits (verified empirically; see
    # 19-01-EVIDENCE.md). ledger-capture.py's own equivalent persist-failure
    # case (:1029-1051) hit this identically and primes state, then chmods
    # the PARENT DIRECTORY, for exactly this reason — the same technique
    # used here. The state file AND the lock file are primed while .pace is
    # still writable (so acquire_state_lock still succeeds against the
    # existing lock file below), then the directory itself is made
    # read-only so save_state's mkstemp call fails to create a new temp
    # file. Permissions are restored before cleanup so later cases are
    # unaffected. (Runs as a normal user; root would bypass the permission
    # bit.)
    scratch = _make_scratch(fixtures_dir)
    state_file16 = scratch / ".pace" / STATE_FILENAME
    save_state(state_file16, default_state())
    os.close(os.open(scratch / ".pace" / STATE_LOCK_FILENAME, os.O_CREAT | os.O_RDWR, 0o644))
    os.chmod(scratch / ".pace", 0o555)
    text16, code16 = evaluate(scratch, _hook_input(scratch, above))
    os.chmod(scratch / ".pace", 0o755)
    directive16 = _parse_directive(text16)
    trip_persist_ok = (
        directive16 is not None
        and code16 == 0
        and directive16.startswith("GOVERNOR TRIP")
        and "GOVERNOR STATE PERSIST FAILED" in directive16
    )
    record("trip_persist_failure_still_speaks", trip_persist_ok, f"text={text16!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # --- Arm-time validation + DISPATCH-BLOCKING (ceiling/baseline gate) ---

    def _write_transcript(path: Path, usage_value: int, model: str = "claude-sonnet-5") -> None:
        # Same JSONL shape as the shared fixtures: a user line, then one
        # assistant line whose usage sums to usage_value exactly (cache_read
        # carries the bulk, matching the existing fixtures' convention).
        lines = [
            json.dumps({"type": "user", "message": {"role": "user", "content": "hi"}}),
            json.dumps(
                {
                    "type": "assistant",
                    "message": {
                        "model": model,
                        "usage": {
                            "input_tokens": 2,
                            "cache_read_input_tokens": max(usage_value - 2, 0),
                            "cache_creation_input_tokens": 0,
                            "output_tokens": 100,
                        },
                    },
                }
            ),
        ]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def _arm_scratch(ceiling_tokens: int | None) -> Path:
        scratch = Path(tempfile.mkdtemp(prefix="governor-selftest-arm-"))
        (scratch / ".pace").mkdir(parents=True)
        toml_lines = [
            "[governor]",
            "threshold = 0.20",
            "reprime_budget_tokens = 10000",
            "thrash_guard = true",
        ]
        if ceiling_tokens is not None:
            toml_lines.append(f"ceiling_tokens = {ceiling_tokens}")
        (scratch / ".pace" / "pace.toml").write_text("\n".join(toml_lines) + "\n", encoding="utf-8")
        return scratch

    # Case 17: under_baseline_trip_refused_at_arm — ceiling generous, but
    # the requested trip is below the live baseline: refused (this is the
    # class of arm that would otherwise trip on its very next event).
    scratch = _arm_scratch(ceiling_tokens=200000)
    transcript17 = scratch / "transcript17.jsonl"
    _write_transcript(transcript17, 8000)
    message17, code17 = arm(scratch, 5000, transcript17)
    state17, _ = load_state(scratch / ".pace" / STATE_FILENAME)
    under_ok = (
        code17 == 1
        and message17.startswith("GOVERNOR ARM REFUSED")
        and "5000" in message17
        and "8000" in message17
        and state17["armed"] is False
        and state17["blocked"] is True
    )
    record("under_baseline_trip_refused_at_arm", under_ok, f"message={message17!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 18: trip_above_ceiling_refused_at_arm — baseline is fine, but the
    # requested trip exceeds the configured ceiling: refused.
    scratch = _arm_scratch(ceiling_tokens=200000)
    transcript18 = scratch / "transcript18.jsonl"
    _write_transcript(transcript18, 4000)
    message18, code18 = arm(scratch, 250000, transcript18)
    state18, _ = load_state(scratch / ".pace" / STATE_FILENAME)
    ceiling_ok = (
        code18 == 1
        and message18.startswith("GOVERNOR ARM REFUSED")
        and "250000" in message18
        and "200000" in message18
        and state18["armed"] is False
        and state18["blocked"] is True
    )
    record("trip_above_ceiling_refused_at_arm", ceiling_ok, f"message={message18!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 19: divergent_configured_live_baseline_refused — the exact
    # incident this feature exists to prevent: a 10k trip requested under a
    # ~91k live baseline. Must refuse, not arm-then-instantly-trip.
    scratch = _arm_scratch(ceiling_tokens=200000)
    transcript19 = scratch / "transcript19.jsonl"
    _write_transcript(transcript19, 91000)
    message19, code19 = arm(scratch, 10000, transcript19)
    state19, _ = load_state(scratch / ".pace" / STATE_FILENAME)
    divergent_ok = (
        code19 == 1
        and message19.startswith("GOVERNOR ARM REFUSED")
        and "10000" in message19
        and "91000" in message19
        and state19["armed"] is False
        and state19["blocked"] is True
    )
    record("divergent_configured_live_baseline_refused", divergent_ok, f"message={message19!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 20: unreadable_baseline_yields_dispatch_blocking — arm refuses
    # because the transcript cannot be read at all, and the same condition
    # is observable through evaluate(): the next PostToolUse event reports
    # blocked rather than silently no-op'ing (the old behavior).
    scratch = _arm_scratch(ceiling_tokens=200000)
    missing_transcript = scratch / "does-not-exist.jsonl"
    message20, code20 = arm(scratch, 10000, missing_transcript)
    unreadable_arm_ok = (
        code20 == 1
        and message20.startswith("GOVERNOR ARM REFUSED")
        and "unreadable" in message20.lower()
    )
    text20, ecode20 = evaluate(scratch, _hook_input(scratch, missing_transcript))
    directive20 = _parse_directive(text20)
    state20, _ = load_state(scratch / ".pace" / STATE_FILENAME)
    unreadable_eval_ok = (
        directive20 is not None
        and ecode20 == 0
        and directive20.startswith("GOVERNOR DISPATCH BLOCKED")
        and state20["blocked"] is True
    )
    record(
        "unreadable_baseline_yields_dispatch_blocking",
        unreadable_arm_ok and unreadable_eval_ok,
        f"arm={message20!r} evaluate={text20!r}",
    )
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 21: stale_baseline_yields_dispatch_blocking — transcript exists
    # and parses fine, but its mtime is older than baseline_max_age_seconds:
    # same DISPATCH-BLOCKING outcome as unreadable, both at arm and at the
    # next evaluate() event.
    scratch = _arm_scratch(ceiling_tokens=200000)
    transcript21 = scratch / "transcript21.jsonl"
    _write_transcript(transcript21, 4000)
    old_time = time.time() - (DEFAULT_BASELINE_MAX_AGE_SECONDS + 3600)
    os.utime(transcript21, (old_time, old_time))
    message21, code21 = arm(scratch, 10000, transcript21)
    stale_arm_ok = (
        code21 == 1
        and message21.startswith("GOVERNOR ARM REFUSED")
        and "stale" in message21.lower()
    )
    text21, ecode21 = evaluate(scratch, _hook_input(scratch, transcript21))
    directive21 = _parse_directive(text21)
    state21, _ = load_state(scratch / ".pace" / STATE_FILENAME)
    stale_eval_ok = (
        directive21 is not None
        and ecode21 == 0
        and directive21.startswith("GOVERNOR DISPATCH BLOCKED")
        and state21["blocked"] is True
    )
    record(
        "stale_baseline_yields_dispatch_blocking",
        stale_arm_ok and stale_eval_ok,
        f"arm={message21!r} evaluate={text21!r}",
    )
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 22: missing_ceiling_config_yields_dispatch_blocking — [governor]
    # is present and threshold/reprime_budget_tokens are valid, but
    # ceiling_tokens is absent. Refused at arm, and the block persists
    # across repeated evaluate() events — not just once — since the retry
    # sees the same missing ceiling every time.
    scratch = _arm_scratch(ceiling_tokens=None)
    transcript22 = scratch / "transcript22.jsonl"
    _write_transcript(transcript22, 4000)
    message22, code22 = arm(scratch, 10000, transcript22)
    missing_ceiling_arm_ok = (
        code22 == 1
        and message22.startswith("GOVERNOR ARM REFUSED")
        and "ceiling_tokens" in message22
    )
    text22a, ecode22a = evaluate(scratch, _hook_input(scratch, transcript22))
    text22b, ecode22b = evaluate(scratch, _hook_input(scratch, transcript22))
    directive22a = _parse_directive(text22a)
    directive22b = _parse_directive(text22b)
    state22, _ = load_state(scratch / ".pace" / STATE_FILENAME)
    missing_ceiling_eval_ok = (
        directive22a is not None
        and directive22a.startswith("GOVERNOR DISPATCH BLOCKED")
        and directive22b is not None
        and directive22b.startswith("GOVERNOR DISPATCH BLOCKED")
        and ecode22a == 0
        and ecode22b == 0
        and state22["blocked"] is True
    )
    record(
        "missing_ceiling_config_yields_dispatch_blocking",
        missing_ceiling_arm_ok and missing_ceiling_eval_ok,
        f"arm={message22!r} evaluate1={text22a!r} evaluate2={text22b!r}",
    )
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 23: correct_trip_arms_and_evaluate_passes — trip within
    # [baseline, ceiling] arms silently and successfully, and a later
    # evaluate() call still trips normally through the existing
    # threshold*window mechanism: arm-time validation gates the arm, it does
    # not replace the per-event trip formula.
    scratch = _arm_scratch(ceiling_tokens=200000)
    transcript23 = scratch / "transcript23.jsonl"
    _write_transcript(transcript23, 4000)
    message23, code23 = arm(scratch, 40000, transcript23)
    state23, _ = load_state(scratch / ".pace" / STATE_FILENAME)
    arm_ok = (
        code23 == 0
        and message23.startswith("GOVERNOR ARMED")
        and state23["armed"] is True
        and state23["blocked"] is False
    )
    text23, ecode23 = evaluate(scratch, _hook_input(scratch, above))
    directive23 = _parse_directive(text23)
    trip_after_arm_ok = (
        directive23 is not None and ecode23 == 0 and directive23.startswith("GOVERNOR TRIP")
    )
    record(
        "correct_trip_arms_and_evaluate_passes",
        arm_ok and trip_after_arm_ok,
        f"arm={message23!r} evaluate={text23!r}",
    )
    shutil.rmtree(scratch, ignore_errors=True)

    # --- Plan 19-01 additions (2026-07-26): transcript read hardening,
    # schema-drift canary, large-window hint config, atomic/locked state
    # persistence. ---------------------------------------------------------

    # Case 24 (AC-1): a valid trip-level assistant usage line followed by an
    # undecodable line must still trip — the invalid line is skipped, not
    # allowed to raise UnicodeDecodeError into run_hook's advisory except
    # (which previously swallowed the whole event, a fail-open).
    scratch = _make_scratch(fixtures_dir)
    transcript24 = scratch / "utf8-invalid-tail.jsonl"
    transcript24.write_bytes(
        b"".join(
            [
                json.dumps({"type": "user", "message": {"role": "user", "content": "hi"}}).encode(
                    "utf-8"
                )
                + b"\n",
                json.dumps(
                    {
                        "type": "assistant",
                        "message": {
                            "model": "claude-sonnet-5",
                            "usage": {
                                "input_tokens": 2,
                                "cache_read_input_tokens": 44000,
                                "cache_creation_input_tokens": 1000,
                                "output_tokens": 1659,
                            },
                        },
                    }
                ).encode("utf-8")
                + b"\n",
                b"\xff\xfe\x00\x01 not valid utf-8\n",
            ]
        )
    )
    text24, code24 = evaluate(scratch, _hook_input(scratch, transcript24))
    directive24 = _parse_directive(text24)
    utf8_ok = directive24 is not None and code24 == 0 and directive24.startswith("GOVERNOR TRIP")
    record("utf8_invalid_tail_trip_still_emitted", utf8_ok, f"text={text24!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 25 (AC-2): last usage dict present but renamed keys (schema
    # drift) must canary loudly, not silently compute usage 0. State is
    # untouched and armed state is not affected.
    scratch = _make_scratch(fixtures_dir)
    transcript25 = scratch / "schema-drift.jsonl"
    transcript25.write_text(
        "\n".join(
            [
                json.dumps({"type": "user", "message": {"role": "user", "content": "hi"}}),
                json.dumps(
                    {
                        "type": "assistant",
                        "message": {
                            "model": "claude-sonnet-5",
                            "usage": {"prompt_tokens": 5000, "completion_tokens": 200},
                        },
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    text25, code25 = evaluate(scratch, _hook_input(scratch, transcript25))
    directive25 = _parse_directive(text25)
    drift_ok = (
        directive25 is not None
        and code25 == 0
        and directive25.startswith("GOVERNOR SCHEMA DRIFT")
        and "prompt_tokens" in directive25
        and not (scratch / ".pace" / STATE_FILENAME).exists()
    )
    record("schema_drift_renamed_keys_canary", drift_ok, f"text={text25!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 26 (AC-3): a value carrying an expected key at 0 is a legitimate
    # quiet turn, not schema drift — key-presence is the trigger, never
    # usage_tokens() == 0 (refute-pass F4).
    zero_value_ok = usage_has_expected_keys({"input_tokens": 0}) and not usage_has_expected_keys(
        {"prompt_tokens": 0}
    )
    record(
        "schema_drift_key_presence_not_zero_value",
        zero_value_ok,
        f"input_tokens=0 -> {usage_has_expected_keys({'input_tokens': 0})}, "
        f"prompt_tokens=0 -> {usage_has_expected_keys({'prompt_tokens': 0})}",
    )

    # Case 27 (AC-3): "claude-opus-5" resolves the large window with no
    # config, and the already-shipped "claude-opus-4-8" variant is
    # unaffected by dropping the retired private-codename hint.
    window27, used_default27 = resolve_window({}, "claude-opus-5")
    window27b, used_default27b = resolve_window({}, "claude-opus-4-8")
    opus_hints_ok = (
        window27 == LARGE_WINDOW
        and used_default27 is False
        and window27b == LARGE_WINDOW
        and used_default27b is False
    )
    record(
        "opus5_hint_resolves_large_window_opus4_variant_preserved",
        opus_hints_ok,
        f"opus-5 -> {(window27, used_default27)}, opus-4-8 -> {(window27b, used_default27b)}",
    )

    # Case 28 (AC-3): an unknown model fails closed to 200,000, and its TRIP
    # directive carries the one-line assumption note naming the model and
    # both override paths (window_tokens, large_window_model_hints).
    window28, used_default28 = resolve_window({}, "claude-haiku-9")
    scratch = _make_scratch(fixtures_dir)
    transcript28 = scratch / "unknown-model-trip.jsonl"
    _write_transcript(transcript28, 45002, model="claude-haiku-9")
    text28, code28 = evaluate(scratch, _hook_input(scratch, transcript28))
    directive28 = _parse_directive(text28)
    unknown_model_ok = (
        window28 == DEFAULT_WINDOW
        and used_default28 is True
        and directive28 is not None
        and code28 == 0
        and directive28.startswith("GOVERNOR TRIP")
        and "claude-haiku-9" in directive28
        and "window_tokens" in directive28
        and "large_window_model_hints" in directive28
    )
    record("unknown_model_trip_carries_assumption_note", unknown_model_ok, f"text={text28!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 29 (AC-3): [governor].large_window_model_hints extends the
    # shipped defaults, and an explicit window_tokens wins unconditionally
    # with no assumption note attached.
    window29, used_default29 = resolve_window(
        {"large_window_model_hints": ["acme-mega"]}, "acme-mega-v3"
    )
    window29b, used_default29b = resolve_window(
        {"window_tokens": 55000, "large_window_model_hints": ["acme-mega"]}, "acme-mega-v3"
    )
    configured_hint_ok = (
        window29 == LARGE_WINDOW
        and used_default29 is False
        and window29b == 55000
        and used_default29b is False
    )
    record(
        "configured_hint_extends_match_window_tokens_wins",
        configured_hint_ok,
        f"configured hint -> {(window29, used_default29)}, window_tokens set -> {(window29b, used_default29b)}",
    )

    # Case 30 (AC-4): with the lock already held by another event, the
    # current event returns quietly — no exception, no partial write, and
    # (since the lock is contended before the state file exists here) no
    # state file written at all.
    scratch = _make_scratch(fixtures_dir)
    state_path30 = scratch / ".pace" / STATE_FILENAME
    lock_path30 = scratch / ".pace" / STATE_LOCK_FILENAME
    held_fd30 = os.open(lock_path30, os.O_CREAT | os.O_RDWR, 0o644)
    fcntl.flock(held_fd30, fcntl.LOCK_EX)
    text30, code30 = evaluate(scratch, _hook_input(scratch, above))
    os.close(held_fd30)
    contention_ok = text30 == "" and code30 == 0 and not state_path30.exists()
    record("lock_contention_skips_quietly", contention_ok, f"text={text30!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 31 (AC-4): save_state persists via tempfile.mkstemp + os.replace,
    # not a direct write to the target path (monkeypatch os.replace and
    # confirm it is called exactly once, with a distinct source path).
    scratch = _make_scratch(fixtures_dir)
    state_path31 = scratch / ".pace" / STATE_FILENAME
    original_replace = os.replace
    replace_calls = []

    def _spy_replace(src, dst):
        replace_calls.append((str(src), str(dst)))
        return original_replace(src, dst)

    os.replace = _spy_replace
    try:
        save_err31 = save_state(state_path31, default_state())
    finally:
        os.replace = original_replace
    replace_mechanism_ok = (
        save_err31 is None
        and len(replace_calls) == 1
        and replace_calls[0][1] == str(state_path31)
        and replace_calls[0][0] != str(state_path31)
        and state_path31.exists()
    )
    record("save_state_uses_tempfile_then_replace", replace_mechanism_ok, f"calls={replace_calls!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 32 (AC-4): a lock-setup failure that is NOT contention (here, a
    # stray directory sitting at the lock filename) must not be silent: the
    # event still speaks with the PERSIST FAILED note, even though the
    # state file's own directory is fully writable.
    scratch = _make_scratch(fixtures_dir)
    (scratch / ".pace" / STATE_LOCK_FILENAME).mkdir()
    text32, code32 = evaluate(scratch, _hook_input(scratch, above))
    directive32 = _parse_directive(text32)
    lock_failure_ok = (
        directive32 is not None
        and code32 == 0
        and directive32.startswith("GOVERNOR TRIP")
        and "GOVERNOR STATE PERSIST FAILED" in directive32
    )
    record("lock_setup_failure_still_speaks_persist_failed", lock_failure_ok, f"text={text32!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 33 (AC-4): the atomic-write analogue of legacy case 16. Under
    # tempfile.mkstemp + os.replace, chmodding the TARGET FILE alone (case
    # 16's mechanism) no longer induces a failure — os.replace only checks
    # directory write permission, not the destination file's own bits
    # (verified empirically; ledger-capture.py's own equivalent persist-
    # failure case, :1029-1051, primes state first and then chmods the
    # PARENT DIRECTORY for exactly this reason). Case 16 is left
    # byte-untouched per the plan's boundary and is expected to go red as a
    # direct, verified consequence of adopting the mandated atomic-persist
    # pattern; this case proves the same safety property still holds via
    # the mechanism that actually defeats tempfile+replace.
    scratch = _make_scratch(fixtures_dir)
    evaluate(scratch, _hook_input(scratch, below))  # primes the lock file while writable
    os.chmod(scratch / ".pace", 0o555)
    text33, code33 = evaluate(scratch, _hook_input(scratch, above))
    os.chmod(scratch / ".pace", 0o755)
    directive33 = _parse_directive(text33)
    atomic_persist_fail_ok = (
        directive33 is not None
        and code33 == 0
        and directive33.startswith("GOVERNOR TRIP")
        and "GOVERNOR STATE PERSIST FAILED" in directive33
    )
    record(
        "trip_persist_failure_still_speaks_atomic_write_variant",
        atomic_persist_fail_ok,
        f"text={text33!r}",
    )
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 34 (AC-4): true multi-process stress (fix round 1, item 2 — the
    # plan's letter is "fork N concurrent writers"; threads share one GIL
    # and cannot exercise concurrent os.replace calls for real). N real OS
    # processes fork and hammer evaluate()/save_state() concurrently on one
    # state path (genuine flock + os.replace syscalls across process
    # boundaries, not a monkeypatch); after the storm the state file must
    # still parse as one complete, valid JSON object.
    scratch = _make_scratch(fixtures_dir)
    stress_child_pids = []
    for _ in range(8):
        child_pid = os.fork()
        if child_pid == 0:
            # Child: hammer evaluate() and exit with a status code; never
            # fall through to the rest of self_test() or its cleanup.
            exit_status = 0
            try:
                for _ in range(25):
                    evaluate(scratch, _hook_input(scratch, above))
            except Exception:  # pragma: no cover - diagnostic only
                exit_status = 1
            os._exit(exit_status)
        stress_child_pids.append(child_pid)
    stress_child_failures = []
    for child_pid in stress_child_pids:
        _, status = os.waitpid(child_pid, 0)
        if not (os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0):
            stress_child_failures.append((child_pid, status))
    state_path34 = scratch / ".pace" / STATE_FILENAME
    stress_valid_json = False
    if state_path34.exists():
        try:
            parsed34 = json.loads(state_path34.read_text(encoding="utf-8"))
            stress_valid_json = isinstance(parsed34, dict) and "armed" in parsed34
        except json.JSONDecodeError:
            stress_valid_json = False
    stress_ok = not stress_child_failures and stress_valid_json
    record(
        "concurrent_writers_state_always_valid_json",
        stress_ok,
        f"child_failures={stress_child_failures!r} valid_json={stress_valid_json}",
    )
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 35 (fix round 1, item 3 — review finding): the corrupt-reset +
    # failed-persist trip branch built its trip_message() without
    # assumption_note, so an unknown-model trip on that path omitted the
    # note every other trip-emission site carries. Same setup as legacy
    # case 15 (directory at the state path forces both corrupt_reason and a
    # failed reset-write; above.jsonl's claude-sonnet-5 is an "unknown"
    # model), asserting the note is now present alongside the existing
    # RESET/PERSIST FAILED/TRIP content case 15 already covers.
    scratch = _make_scratch(fixtures_dir)
    (scratch / ".pace" / STATE_FILENAME).mkdir()
    text35, code35 = evaluate(scratch, _hook_input(scratch, above))
    directive35 = _parse_directive(text35)
    corrupt_reset_note_ok = (
        directive35 is not None
        and code35 == 0
        and "GOVERNOR STATE RESET" in directive35
        and "GOVERNOR STATE PERSIST FAILED" in directive35
        and "GOVERNOR TRIP" in directive35
        and "Assumption:" in directive35
        and "claude-sonnet-5" in directive35
    )
    record(
        "corrupt_reset_persist_failure_trip_carries_assumption_note",
        corrupt_reset_note_ok,
        f"text={text35!r}",
    )
    shutil.rmtree(scratch, ignore_errors=True)

    all_pass = all(condition for _, condition, _ in results)
    print(f"SELF-TEST TOTAL: {sum(1 for _, c, _ in results if c)}/{len(results)} PASS")
    return 0 if all_pass else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Context governor PostToolUse hook (reads hook JSON on stdin)."
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run the state machine against runtime/examples/governor-fixtures/ and print PASS/FAIL per case.",
    )
    parser.add_argument(
        "--fixtures-dir",
        default=str(FIXTURES_DIR),
        help="Fixtures directory for --self-test (default: runtime/examples/governor-fixtures/).",
    )
    parser.add_argument(
        "--arm",
        type=int,
        default=None,
        metavar="TRIP_TOKENS",
        help=(
            "Explicitly (re)arm the governor at --cwd with an absolute trip "
            "threshold. Refuses (loudly, into DISPATCH-BLOCKING) unless "
            "baseline <= TRIP_TOKENS <= [governor].ceiling_tokens."
        ),
    )
    parser.add_argument(
        "--cwd",
        default=None,
        help="Project root for --arm (default: current working directory).",
    )
    parser.add_argument(
        "--transcript-path",
        default=None,
        help="Transcript file for --arm's live baseline reading (same measurement evaluate() uses).",
    )
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test(Path(args.fixtures_dir))

    if args.arm is not None:
        arm_cwd = Path(args.cwd) if args.cwd else Path.cwd()
        arm_transcript = Path(args.transcript_path) if args.transcript_path else None
        message, code = arm(arm_cwd, args.arm, arm_transcript)
        print(message)
        return code

    return run_hook()


if __name__ == "__main__":
    raise SystemExit(main())
