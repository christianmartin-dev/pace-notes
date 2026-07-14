#!/usr/bin/env python3
"""Ledger capture - PostToolUse hook, deterministic [[task]] row writer (Ledger v2).

E-1 (04-02-EVIDENCE.md): the only prior capture path is the pds-run baked
instruction, so a fully interactive session writes zero ledger rows. This
hook closes that gap by computing token cost straight from the session
transcript instead of relying on model self-report (the reprime_tokens=0
ambiguity LEDGER-REVIEW.md records).

Reads the hook JSON Claude Code writes to stdin after every tool call (cwd,
transcript_path). If `<cwd>/.paul/paul.json` is absent, this is not a Pace Notes
project (or not one running a loop): exit 0 silently, zero I/O beyond that
existence check.

FAST PATH: on every fire, only `stat` paul.json's mtime and compare
transcript_path to the stored watermark. If neither moved, return silently
- the transcript is never opened. Only a genuine boundary opens it:

  (a) paul.json's loop.plan or loop.position changed vs the stored
      watermark ("position-change"), or
  (b) transcript_path itself changed vs the watermark ("session-rotate":
      the PRIOR transcript, still on disk, is what gets parsed - the
      window belongs to the session that just ended, not the new one).

On a boundary, the consumed window is parsed from the stored byte offset to
the transcript's current end. Usage blocks are per-API-call, not
cumulative, and a multi-content-block response is written as MULTIPLE
assistant lines sharing one message.id with an IDENTICAL copy of
message.usage - summing every line overcounts 2x-3x. Aggregation dedupes by
message.id (one usage sample per id) and sums input_tokens +
cache_read_input_tokens + cache_creation_input_tokens + output_tokens
across the window; the iterations array is ignored. Leading lines whose
message.id equals the watermark's last-seen id are skipped, so a response
split across two windows by a boundary firing mid-stream is never counted
twice. started_at/ended_at are the first/last assistant timestamps in the
window.

Row id: "{loop.plan}-{position, lowercase}-{letter}" (fallback
"phase-{N}" when loop.plan is null, mirroring pds-run's build_segment_id).
plan column: the same base, taken from paul.json loop.plan. Trigger is
"position-change" or "session-rotate" (plus "manual" from --manual). The
row is appended by invoking verify/scripts/ledger-append.py - this script
never writes TOML itself.

State is keyed per session (V1.3 review F1): it lives at
`<cwd>/.paul/.ledger-capture-state-{session_id}.json` (session_id sanitized;
the legacy unsuffixed name is the fallback when the payload carries no
session_id), never shared with the governor's `.governor-state.json`.
Carries transcript_path, the consumed byte offset, the last-seen
message.id, the plan/position the watermark currently belongs to,
paul.json's mtime at last observation, and a monotonic sequence used to
letter successive rows. Per-session keying is what stops two concurrent
sessions in one project from mistaking each other's transcripts for
rotations and replaying history. Accepted residual: a session's final
window (after its last hook fire) is finalized only by that session's own
next fire; the old singleton state captured it via the next session's first
fire, at the cost of the replay/double-count class. --manual is NOT tail
recovery (post-cap correction 2026-07-12, V1.3 review i3): it recounts the
WHOLE given transcript from offset 0, ignoring every session watermark, so
on a project with automatic rows it double-counts their spans; use it for
unwired projects or deliberate whole-transcript recounts only. A lost row
beats a double-counted one. State files accumulate one small JSON file per
session; they are inert and cheap.

The whole read-modify-write is serialized under an exclusive flock on
`<cwd>/.paul/.ledger-capture.lock` (V1.3 review F1): two hook processes
firing concurrently for the same session would otherwise both read the same
watermark and append duplicate rows. On lock contention the fire skips
silently; the next fire catches up. A payload with no transcript_path
carries no watermark identity and is skipped silently too (V1.3 review F6):
treating it as a rotation would corrupt the offset.

A corrupt state file (unreadable, invalid JSON, wrong shape, or wrong field
types) resets to a fresh watermark LOUDLY (`LEDGER CAPTURE STATE RESET` on
the additionalContext channel) and writes no row for the fire that found it
corrupt. The fresh watermark's offset is set to the CURRENT transcript end
(V1.3 review F2), so everything already on disk before the reset is never
re-aggregated: the pre-reset window is permanently unrepresented, and a
lost row beats a double-counted one.

INTEGRITY RULE: the new watermark is persisted BEFORE the row is appended.
If persistence fails, the append is skipped entirely (no row lands) and a
loud `LEDGER CAPTURE PERSIST FAILED, ROW SKIPPED` note is emitted instead -
this ordering is what guarantees a persist failure never produces a row
whose watermark didn't actually advance (which would double-count on the
next fire). A lost row beats a double-counted one in an append-only ledger.

All emissions go out as `hookSpecificOutput.additionalContext` JSON on
stdout (the only PostToolUse channel that reaches the model without
blocking), governor style. Every path exits 0; run_hook wraps evaluate_hook
in a bare-except safety net so an internal error can never block the tool
result it followed.

Modes:
  (default, stdin JSON)  hook mode, described above.
  --manual --cwd C --transcript T [--ledger L]
                          run the same aggregation once over the WHOLE
                          given transcript (no stored offset), derive
                          id/plan from C's current paul.json, append with
                          trigger "manual", print the computed
                          input/cache_read/cache_creation/output quartet to
                          stdout. Verification seam and the option-c
                          (CLI-only) fallback surface. A whole-transcript
                          recount, never tail recovery: it ignores session
                          watermarks and double-counts spans already
                          captured automatically.
  --self-test [--fixtures-dir D]
                          fixture-driven suite against
                          runtime/examples/ledger-capture-fixtures/; prints
                          PASS/FAIL per case and a SELF-TEST TOTAL line.
                          Writes only to tempfile scratch paths, never the
                          repo ledger.

Stdlib-only (tomllib is stdlib since Python 3.11; used only inside the
self-test to read back what ledger-append.py wrote).
"""
import argparse
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

STATE_FILENAME = ".ledger-capture-state.json"
LOCK_FILENAME = ".ledger-capture.lock"
LEDGER_APPEND = Path(__file__).resolve().parent.parent.parent / "verify" / "scripts" / "ledger-append.py"
FIXTURES_DIR = Path(__file__).resolve().parent.parent / "examples" / "ledger-capture-fixtures"

QUARTET_FIELDS = ("input_tokens", "cache_read_tokens", "cache_creation_tokens", "output_tokens")


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def state_filename_for(session_id) -> str:
    """Per-session state filename (V1.3 review F1). Falls back to the legacy
    unsuffixed name when the payload carries no usable session_id."""
    if not session_id or not isinstance(session_id, str):
        return STATE_FILENAME
    safe = re.sub(r"[^A-Za-z0-9._-]", "-", session_id)[:64]
    return f".ledger-capture-state-{safe}.json"


# --- transcript parsing ------------------------------------------------------

def open_transcript_for_read(path: Path):
    """Indirection seam: the self-test monkeypatches this name to count real
    opens, proving the hook's fast path never touches the transcript."""
    return path.open("rb")


def aggregate_window(transcript_path: Path, start_offset: int, skip_leading_id):
    """Parse transcript_path from start_offset to EOF. Dedupe assistant
    lines by message.id (one usage sample per id, summed); leading lines
    whose message.id equals skip_leading_id are skipped (already counted by
    the prior window). Returns a dict, or None if the file cannot be
    opened."""
    seen = {}
    order = []
    first_ts = None
    last_ts = None
    last_message_id = None
    end_offset = start_offset
    skipping = skip_leading_id is not None

    try:
        fh = open_transcript_for_read(transcript_path)
    except OSError:
        return None

    with fh:
        fh.seek(start_offset)
        for raw_line in fh:
            if not raw_line.endswith(b"\n"):
                # Torn tail: a line still being written when the boundary
                # fired. Leave it unconsumed (offset stops here) so the next
                # window re-reads it complete instead of losing its tokens.
                break
            end_offset += len(raw_line)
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
            # V1.3 review F6: a valid-JSON line that is not an object (a bare
            # number, list, string) is malformed transcript content; skip it
            # like any other unparsable line instead of crashing to the
            # blanket handler and silently dropping the whole evaluation.
            if not isinstance(entry, dict):
                continue
            if entry.get("type") != "assistant":
                continue
            message = entry.get("message") or {}
            if not isinstance(message, dict):
                continue
            usage = message.get("usage")
            if not isinstance(usage, dict) or not usage:
                continue
            msg_id = message.get("id")
            timestamp = entry.get("timestamp")

            if skipping:
                if msg_id == skip_leading_id:
                    continue
                skipping = False

            # V1.3 review F6: lines carrying usage but no message.id must
            # each count individually; deduping them all under a shared None
            # key silently kept only the first.
            dedupe_key = msg_id if msg_id is not None else f"__noid@{end_offset}"
            if dedupe_key not in seen:
                seen[dedupe_key] = usage
                order.append(dedupe_key)
            # V1.3 review i2: only string timestamps count; a numeric or
            # otherwise malformed timestamp would flow into the row and die
            # as a TypeError inside subprocess AFTER the watermark advanced.
            if isinstance(timestamp, str) and timestamp:
                if first_ts is None:
                    first_ts = timestamp
                last_ts = timestamp
            last_message_id = msg_id

    def usage_int(u: dict, key: str) -> int:
        value = u.get(key, 0)
        return value if isinstance(value, int) and not isinstance(value, bool) else 0

    quartet = {field: 0 for field in QUARTET_FIELDS}
    for dedupe_key in order:
        u = seen[dedupe_key]
        quartet["input_tokens"] += usage_int(u, "input_tokens")
        quartet["cache_read_tokens"] += usage_int(u, "cache_read_input_tokens")
        quartet["cache_creation_tokens"] += usage_int(u, "cache_creation_input_tokens")
        quartet["output_tokens"] += usage_int(u, "output_tokens")

    return {
        "quartet": quartet,
        "started_at": first_ts,
        "ended_at": last_ts,
        "last_message_id": last_message_id,
        "end_offset": end_offset,
        "message_count": len(order),
    }


def naive_sum_all_lines(transcript_path: Path, start_offset: int = 0) -> int:
    """Watched-fail probe, self-test only: sum every assistant line's usage
    with NO dedupe, to prove a naive per-line sum overcounts a
    multi-content-block response."""
    total = 0
    try:
        fh = transcript_path.open("rb")
    except OSError:
        return 0
    with fh:
        fh.seek(start_offset)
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
            total += (
                (usage.get("input_tokens", 0) or 0)
                + (usage.get("cache_read_input_tokens", 0) or 0)
                + (usage.get("cache_creation_input_tokens", 0) or 0)
                + (usage.get("output_tokens", 0) or 0)
            )
    return total


# --- id / plan derivation ----------------------------------------------------

def derive_base(loop: dict, phase: dict) -> str:
    plan = (loop or {}).get("plan")
    if plan:
        return str(plan)
    phase_number = (phase or {}).get("number", 0)
    return f"phase-{phase_number}"


def derive_row_id(loop: dict, phase: dict, position, letter: str) -> str:
    base = derive_base(loop, phase)
    return f"{base}-{(position or '').lower()}-{letter}"


def derive_plan_value(loop: dict, phase: dict) -> str:
    return derive_base(loop, phase)


def letter_for(sequence: int) -> str:
    return chr(ord("a") + (sequence % 26))


def phase_number_from(pj: dict):
    """The current phase NUMBER from a parsed paul.json, or None when it is
    absent or malformed."""
    phase = pj.get("phase") or {}
    number = phase.get("number") if isinstance(phase, dict) else None
    return number if isinstance(number, int) and not isinstance(number, bool) else None


# --- state -------------------------------------------------------------------

def default_state(transcript_path=None, plan=None, position=None, paul_mtime=None, phase=None) -> dict:
    return {
        "transcript_path": transcript_path,
        "consumed_offset": 0,
        "last_message_id": None,
        "plan": plan,
        "position": position,
        "phase": phase,
        "paul_json_mtime": paul_mtime,
        "sequence": 0,
    }


_STATE_SHAPE = {
    "transcript_path": (str, type(None)),
    "consumed_offset": (int,),
    "last_message_id": (str, type(None)),
    "plan": (str, type(None)),
    "position": (str, type(None)),
    "paul_json_mtime": (float, int, type(None)),
    "sequence": (int,),
}

# V1.3 review i2: the watermark records the phase NUMBER its span belongs
# to, so a null-plan span is labeled with the phase it ran under, not the
# phase current at finalization time. Grandfathered: a state file written
# before this key existed is not corrupt; a missing phase reads as None and
# the finalizer falls back to the current paul.json phase.
_OPTIONAL_STATE_SHAPE = {
    "phase": (int, type(None)),
}


def load_state(state_path: Path):
    """Return (state, corrupt_reason). state is None with corrupt_reason
    None when the file is simply absent (the normal first-run case, never
    corruption). Any corruption returns (None, reason)."""
    if not state_path.exists():
        return None, None
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except OSError as exc:
        return None, f"unreadable ({exc.__class__.__name__})"
    except json.JSONDecodeError:
        return None, "invalid JSON"
    if not isinstance(data, dict):
        return None, "not a JSON object"
    for key, types in _STATE_SHAPE.items():
        if key not in data:
            return None, f"missing key {key}"
        value = data[key]
        if isinstance(value, bool) or not isinstance(value, types):
            return None, f"{key} has the wrong type"
    state = {key: data[key] for key in _STATE_SHAPE}
    for key, types in _OPTIONAL_STATE_SHAPE.items():
        value = data.get(key)
        if value is not None and (isinstance(value, bool) or not isinstance(value, types)):
            return None, f"{key} has the wrong type"
        state[key] = value
    # V1.3 review i3 (post-cap fix): a negative offset or sequence is
    # corruption, not a valid watermark. A negative consumed_offset makes
    # fh.seek() raise OSError at every later boundary, which the blanket
    # handler would swallow, silently disabling capture forever.
    if state["consumed_offset"] < 0:
        return None, "consumed_offset is negative"
    if state["sequence"] < 0:
        return None, "sequence is negative"
    return state, None


def save_state(state_path: Path, state: dict) -> str | None:
    """Persist state atomically (temp file + os.replace), so a torn write
    can never leave a half-written state file behind. Returns None on
    success, a short reason on OSError."""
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


def persist_failure_message(reason: str) -> str:
    return (
        "LEDGER CAPTURE STATE PERSIST FAILED\n"
        f".paul/{STATE_FILENAME} could not be written ({reason}). Fix the "
        "path (it may be a directory or unwritable)."
    )


def emit_directive(directive_text: str) -> str:
    return json.dumps(
        {
            "hookSpecificOutput": {
                "hookEventName": "PostToolUse",
                "additionalContext": directive_text,
            }
        }
    )


# --- writer invocation --------------------------------------------------------

def append_task_row(ledger_path: Path, row: dict) -> tuple[bool, str]:
    """Invoke verify/scripts/ledger-append.py --type task with its real
    flags (--id --plan --started-at --ended-at --input-tokens
    --cache-read-tokens --cache-creation-tokens --output-tokens --trigger).
    This script never writes TOML itself."""
    # V1.3 review F5: a None value (e.g. a window whose usage lines carried
    # no timestamps) would previously raise TypeError inside subprocess and
    # die in run_hook's blanket handler AFTER the watermark advanced - a
    # silent, permanent row loss. Refuse loudly instead.
    none_keys = [key for key, value in row.items() if value is None]
    if none_keys:
        return False, f"row values missing (None) for: {', '.join(none_keys)}"
    # V1.3 review i2: type guard, same loud-refusal contract. A non-str
    # value in a string column raises TypeError inside subprocess.run,
    # which the blanket handler would swallow after the watermark advanced.
    str_keys = ("id", "plan", "started_at", "ended_at", "trigger")
    badly_typed = [key for key in str_keys if not isinstance(row[key], str)]
    badly_typed += [
        key for key in QUARTET_FIELDS
        if not isinstance(row[key], int) or isinstance(row[key], bool)
    ]
    if badly_typed:
        return False, f"row values wrongly typed for: {', '.join(badly_typed)}"
    cmd = [
        sys.executable, str(LEDGER_APPEND),
        "--ledger", str(ledger_path),
        "--type", "task",
        "--id", row["id"],
        "--plan", row["plan"],
        "--started-at", row["started_at"],
        "--ended-at", row["ended_at"],
        "--input-tokens", str(row["input_tokens"]),
        "--cache-read-tokens", str(row["cache_read_tokens"]),
        "--cache-creation-tokens", str(row["cache_creation_tokens"]),
        "--output-tokens", str(row["output_tokens"]),
        "--trigger", row["trigger"],
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        # SubprocessError covers TimeoutExpired: a stalled writer must
        # surface as a loud APPEND FAILED, not reach the blanket handler.
        return False, f"{exc.__class__.__name__}: {exc}"
    if result.returncode != 0:
        return False, (result.stderr.strip() or result.stdout.strip())
    return True, result.stdout.strip()


# --- hook engine ---------------------------------------------------------------

def _finalize_and_advance(
    paul_json_path: Path,
    mtime: float,
    state: dict,
    state_path: Path,
    ledger_path: Path,
    trigger: str,
    window_transcript,
    new_transcript_path: str,
    new_plan=None,
    new_position=None,
) -> tuple[str, int]:
    """Close the span the watermark points at, advance the watermark, and
    (only if the advance persists) append the row. Order matters: the new
    state is saved BEFORE ledger-append.py is invoked, so a persist failure
    always skips the row rather than ever risking a row landing whose
    watermark never advanced."""
    window = None
    if window_transcript is not None:
        window = aggregate_window(window_transcript, state["consumed_offset"], state["last_message_id"])

    # V1.3 review F0: read paul.json once, up front, so the phase-N id
    # fallback for null-plan rows carries a REAL phase number (mirroring
    # --manual's derivation) instead of a hardcoded empty dict that
    # mislabeled every null-plan row as phase-0.
    try:
        pj = json.loads(paul_json_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        pj = {}
    next_phase = phase_number_from(pj) if pj else state.get("phase")

    # V1.3 review i2: the span being closed is labeled with the WATERMARK's
    # recorded phase, not the phase current at finalization time (a phase-10
    # span finalized after the transition to phase 11 stays phase-10).
    # Grandfathered pre-phase-key states carry None and fall back to the
    # current paul.json phase.
    span_phase = (
        {"number": state.get("phase")}
        if state.get("phase") is not None
        else (pj.get("phase") or {})
    )

    row_plan = state["plan"]
    row_position = state["position"]
    row = None
    if window is not None and window["message_count"] > 0:
        letter = letter_for(state["sequence"])
        row = {
            "id": derive_row_id({"plan": row_plan}, span_phase, row_position, letter),
            "plan": derive_plan_value({"plan": row_plan}, span_phase),
            "started_at": window["started_at"],
            "ended_at": window["ended_at"],
            "input_tokens": window["quartet"]["input_tokens"],
            "cache_read_tokens": window["quartet"]["cache_read_tokens"],
            "cache_creation_tokens": window["quartet"]["cache_creation_tokens"],
            "output_tokens": window["quartet"]["output_tokens"],
            "trigger": trigger,
        }

    if trigger == "session-rotate":
        # Rotation always starts the new transcript fresh; the paul.json
        # read above already reflects any position-change that coincided
        # with the rotation.
        if pj:
            loop = pj.get("loop") or {}
            next_plan = loop.get("plan")
            next_position = loop.get("position")
        else:
            next_plan = state["plan"]
            next_position = state["position"]
        new_state = default_state(
            transcript_path=new_transcript_path,
            plan=next_plan,
            position=next_position,
            paul_mtime=mtime,
            phase=next_phase,
        )
        new_state["sequence"] = state["sequence"] + (1 if row is not None else 0)
    else:
        new_state = {
            "transcript_path": new_transcript_path,
            "consumed_offset": window["end_offset"] if window is not None else state["consumed_offset"],
            # An empty window (boundary fired, no assistant usage read) must
            # PRESERVE the last-seen id: nulling it while consumed_offset
            # stays mid-message would re-count a response split across
            # windows on the next boundary.
            "last_message_id": (
                window["last_message_id"]
                if window is not None and window["last_message_id"] is not None
                else state["last_message_id"]
            ),
            "plan": new_plan,
            "position": new_position,
            "phase": next_phase,
            "paul_json_mtime": mtime,
            "sequence": state["sequence"] + (1 if row is not None else 0),
        }

    save_err = save_state(state_path, new_state)

    if save_err is not None:
        message = persist_failure_message(save_err)
        if row is not None:
            message = (
                "LEDGER CAPTURE PERSIST FAILED, ROW SKIPPED\n"
                f"Computed a [[task]] row (id={row['id']}, trigger={trigger}) but "
                "the new watermark could not be persisted. Skipping the append: "
                "a lost row beats a double-counted one.\n\n"
            ) + message
        return emit_directive(message), 0

    if row is None:
        return emit_directive(
            f"LEDGER CAPTURE EMPTY WINDOW\nBoundary ({trigger}) fired but no "
            "assistant usage was observed in the window; no [[task]] row written."
        ), 0

    ok, output = append_task_row(ledger_path, row)
    if not ok:
        return emit_directive(
            "LEDGER CAPTURE APPEND FAILED\n"
            f"ledger-append.py failed for id={row['id']}: {output}"
        ), 0

    return emit_directive(
        f"LEDGER CAPTURE ROW\nWrote [[task]] id={row['id']} trigger={trigger} "
        f"input={row['input_tokens']} cache_read={row['cache_read_tokens']} "
        f"cache_creation={row['cache_creation_tokens']} output={row['output_tokens']}."
    ), 0


def evaluate_hook(cwd: Path, hook_input: dict) -> tuple[str, int]:
    """Run the capture state machine once. Returns (stdout_text, exit_code).

    Guards ahead of the state machine: not a Pace Notes loop project, silent; a
    payload without a string transcript_path, silent (it carries no
    watermark identity, and treating it as a rotation corrupts the offset;
    V1.3 review F6). The state machine itself runs under an exclusive flock
    on .paul/.ledger-capture.lock (V1.3 review F1): two concurrent fires
    would otherwise both read the same watermark and append duplicate rows.
    On contention this fire skips silently; the next fire catches up."""
    transcript_path_raw = hook_input.get("transcript_path")

    paul_json_path = cwd / ".paul" / "paul.json"
    if not paul_json_path.exists():
        return "", 0

    if not isinstance(transcript_path_raw, str) or not transcript_path_raw:
        return "", 0

    try:
        mtime = paul_json_path.stat().st_mtime
    except OSError:
        return "", 0

    state_path = cwd / ".paul" / state_filename_for(hook_input.get("session_id"))
    ledger_path = cwd / ".paul" / "ledger.toml"
    lock_path = cwd / ".paul" / LOCK_FILENAME

    # V1.3 review i3 (post-cap fix): only genuine nonblocking contention
    # (BlockingIOError) skips silently; a persistent lock-setup failure (the
    # lock path is a directory, unwritable, or the filesystem lacks flock)
    # would otherwise disable capture forever with no diagnostic.
    try:
        lock_fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o644)
    except OSError as exc:
        return emit_directive(
            "LEDGER CAPTURE LOCK FAILED\n"
            f".paul/{LOCK_FILENAME} could not be opened "
            f"({exc.__class__.__name__}: {exc}). Capture is skipped on every "
            "fire until this is fixed (the path may be a directory or "
            "unwritable)."
        ), 0
    try:
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            # Another fire holds the lock; skip silently, the next fire
            # catches up.
            return "", 0
        except OSError as exc:
            return emit_directive(
                "LEDGER CAPTURE LOCK FAILED\n"
                f"flock on .paul/{LOCK_FILENAME} failed "
                f"({exc.__class__.__name__}: {exc}). Capture is skipped on "
                "every fire until this is fixed."
            ), 0
        return _evaluate_locked(
            paul_json_path, mtime, transcript_path_raw, state_path, ledger_path
        )
    finally:
        os.close(lock_fd)


def _evaluate_locked(
    paul_json_path: Path,
    mtime: float,
    transcript_path_raw: str,
    state_path: Path,
    ledger_path: Path,
) -> tuple[str, int]:
    state, corrupt_reason = load_state(state_path)

    if corrupt_reason is not None:
        try:
            pj = json.loads(paul_json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pj = {}
        if not isinstance(pj, dict):
            pj = {}
        loop = pj.get("loop") or {}
        plan, position = loop.get("plan"), loop.get("position")
        # V1.3 review F2: the fresh watermark starts at the transcript's
        # CURRENT end, never at 0. A zero offset would re-aggregate the
        # whole transcript at the next boundary, double-counting everything
        # already represented in rows written before the corruption.
        try:
            fresh_offset = os.stat(transcript_path_raw).st_size
        except OSError:
            fresh_offset = 0
        fresh = default_state(
            transcript_path=transcript_path_raw, plan=plan, position=position, paul_mtime=mtime,
            phase=phase_number_from(pj),
        )
        fresh["consumed_offset"] = fresh_offset
        save_err = save_state(state_path, fresh)
        message = (
            "LEDGER CAPTURE STATE RESET\n"
            f".paul/{state_path.name} was corrupt ({corrupt_reason}). Reset to a "
            "fresh watermark at the transcript's current end. Everything before "
            "this point will never be represented in any [[task]] row: a lost "
            "row beats a double-counted one."
        )
        if save_err is not None:
            message += "\n\n" + persist_failure_message(save_err)
        return emit_directive(message), 0

    if state is None:
        # First-run baseline: nothing to finalize yet. offset 0 means the
        # first boundary attributes everything observed since this baseline
        # to the plan/position recorded now.
        try:
            pj = json.loads(paul_json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return "", 0
        if not isinstance(pj, dict):
            return "", 0
        loop = pj.get("loop") or {}
        fresh = default_state(
            transcript_path=transcript_path_raw,
            plan=loop.get("plan"),
            position=loop.get("position"),
            paul_mtime=mtime,
            phase=phase_number_from(pj),
        )
        save_err = save_state(state_path, fresh)
        if save_err is not None:
            return emit_directive(persist_failure_message(save_err)), 0
        return "", 0

    # Fast path: neither paul.json nor transcript_path moved. Never opens
    # the transcript.
    if mtime == state["paul_json_mtime"] and transcript_path_raw == state["transcript_path"]:
        return "", 0

    if transcript_path_raw != state["transcript_path"]:
        window_transcript = Path(state["transcript_path"]) if state["transcript_path"] else None
        return _finalize_and_advance(
            paul_json_path, mtime, state, state_path, ledger_path,
            trigger="session-rotate",
            window_transcript=window_transcript,
            new_transcript_path=transcript_path_raw,
        )

    # Same transcript, mtime moved: only a real boundary if loop.plan or
    # loop.position actually changed (a paul.json touch that leaves both
    # fields alone is not a boundary).
    try:
        pj = json.loads(paul_json_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "", 0
    loop = pj.get("loop") or {}
    new_plan, new_position = loop.get("plan"), loop.get("position")

    if new_plan == state["plan"] and new_position == state["position"]:
        state["paul_json_mtime"] = mtime
        save_err = save_state(state_path, state)
        if save_err is not None:
            return emit_directive(persist_failure_message(save_err)), 0
        return "", 0

    window_transcript = Path(state["transcript_path"]) if state["transcript_path"] else None
    return _finalize_and_advance(
        paul_json_path, mtime, state, state_path, ledger_path,
        trigger="position-change",
        window_transcript=window_transcript,
        new_transcript_path=transcript_path_raw,
        new_plan=new_plan,
        new_position=new_position,
    )


def run_hook() -> int:
    try:
        raw = sys.stdin.read()
        hook_input = json.loads(raw) if raw.strip() else {}
    except (json.JSONDecodeError, ValueError):
        hook_input = {}
    if not isinstance(hook_input, dict):
        # Valid JSON that is not an object (null, [], 42): treat like an
        # empty payload rather than crashing to a nonzero exit.
        hook_input = {}

    try:
        # V1.3 review F6: cwd derivation lives INSIDE the safety net. A
        # truthy non-path cwd value (e.g. a number) raises in Path() and
        # must degrade to the documented silent exit 0, not a crash.
        cwd = Path(hook_input.get("cwd") or Path.cwd())
        text, exit_code = evaluate_hook(cwd, hook_input)
    except Exception:
        # Advisory hook: never let an internal error block the tool result.
        return 0

    if text:
        sys.stdout.write(text + "\n")
    return exit_code


# --- manual mode ---------------------------------------------------------------

def run_manual(cwd: Path, transcript_path: Path, ledger_path: Path):
    """Run the same aggregation once over the WHOLE given transcript (offset
    0, no stored skip id), derive id/plan from cwd's current paul.json, and
    append with trigger manual. Returns the computed row dict (with
    _append_ok/_append_output added), or None if the transcript carried no
    assistant usage."""
    window = aggregate_window(transcript_path, 0, None)
    if window is None or window["message_count"] == 0:
        return None

    paul_json_path = cwd / ".paul" / "paul.json"
    try:
        pj = json.loads(paul_json_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        pj = {}
    loop = pj.get("loop") or {}
    phase = pj.get("phase") or {}
    position = loop.get("position")

    row = {
        "id": derive_row_id(loop, phase, position, "manual"),
        "plan": derive_plan_value(loop, phase),
        "started_at": window["started_at"],
        "ended_at": window["ended_at"],
        "input_tokens": window["quartet"]["input_tokens"],
        "cache_read_tokens": window["quartet"]["cache_read_tokens"],
        "cache_creation_tokens": window["quartet"]["cache_creation_tokens"],
        "output_tokens": window["quartet"]["output_tokens"],
        "trigger": "manual",
    }
    ok, output = append_task_row(ledger_path, row)
    row["_append_ok"] = ok
    row["_append_output"] = output
    return row


# --- self-test -------------------------------------------------------------

def _hook_input(cwd: Path, transcript: Path) -> dict:
    return {
        "session_id": "self-test",
        "transcript_path": str(transcript),
        "cwd": str(cwd),
        "hook_event_name": "PostToolUse",
        "tool_name": "Bash",
    }


def _parse_directive(text: str) -> str | None:
    try:
        parsed = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None
    hook_specific = parsed.get("hookSpecificOutput", {})
    if hook_specific.get("hookEventName") != "PostToolUse":
        return None
    return hook_specific.get("additionalContext")


def _scratch_with_paul(fixtures_dir: Path, paul_fixture_name: str) -> Path:
    scratch = Path(tempfile.mkdtemp(prefix="ledger-capture-selftest-"))
    (scratch / ".paul").mkdir(parents=True)
    shutil.copy(fixtures_dir / paul_fixture_name, scratch / ".paul" / "paul.json")
    return scratch


def _read_tasks(ledger_path: Path) -> list:
    import tomllib
    if not ledger_path.exists():
        return []
    try:
        return tomllib.loads(ledger_path.read_text(encoding="utf-8")).get("task", [])
    except tomllib.TOMLDecodeError:
        return []


def self_test(fixtures_dir: Path) -> int:
    results = []

    def record(name: str, condition: bool, detail: str = ""):
        results.append((name, condition))
        word = "PASS" if condition else "FAIL"
        suffix = f" ({detail})" if detail and not condition else ""
        print(f"SELF-TEST {name}: {word}{suffix}")

    multiblock = fixtures_dir / "multiblock-session.jsonl"

    # Case 1: dedupe_multiblock_once - a fixture response is written as
    # THREE assistant lines sharing message.id "msg-A" with an identical
    # usage copy, followed by a single-line response "msg-B". Aggregation
    # must count msg-A once; the watched-fail probe shows a naive per-line
    # sum differs (and is larger).
    window = aggregate_window(multiblock, 0, None)
    expected = {"input_tokens": 17, "cache_read_tokens": 150, "cache_creation_tokens": 7, "output_tokens": 29}
    dedupe_ok = window is not None and window["quartet"] == expected and window["message_count"] == 2
    naive_total = naive_sum_all_lines(multiblock)
    dedupe_total = sum(expected.values())
    probe_ok = naive_total != dedupe_total and naive_total > dedupe_total
    record(
        "dedupe_multiblock_once",
        dedupe_ok and probe_ok,
        f"window={window} naive_total={naive_total} dedupe_total={dedupe_total}",
    )

    # Case 2: position_change_cuts_row - baseline fire establishes the
    # watermark, then loop.position moves (same plan) with the transcript
    # unchanged: the boundary must close exactly one [[task]] row with
    # trigger position-change, the pinned id convention, and the window's
    # first/last timestamps.
    scratch = _scratch_with_paul(fixtures_dir, "paul-plan-a.json")
    ledger_path = scratch / ".paul" / "ledger.toml"
    text0, code0 = evaluate_hook(scratch, _hook_input(scratch, multiblock))
    init_ok = text0 == "" and code0 == 0 and (scratch / ".paul" / state_filename_for("self-test")).exists()
    shutil.copy(fixtures_dir / "paul-plan-b.json", scratch / ".paul" / "paul.json")
    text1, code1 = evaluate_hook(scratch, _hook_input(scratch, multiblock))
    directive1 = _parse_directive(text1)
    tasks1 = _read_tasks(ledger_path)
    row_ok = (
        code1 == 0
        and directive1 is not None
        and len(tasks1) == 1
        and tasks1[0].get("trigger") == "position-change"
        and tasks1[0].get("id") == "10-02-plan-a"
        and tasks1[0].get("started_at") == "2026-07-10T01:00:00.120Z"
        and tasks1[0].get("ended_at") == "2026-07-10T01:00:05.647Z"
        and tasks1[0].get("input_tokens") == 17
    )
    record("position_change_cuts_row", init_ok and row_ok, f"tasks={tasks1}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 3: session_rotate_finalizes_prior_span - the PRIOR transcript
    # carries small numbers, the rotated-to transcript deliberately carries
    # 999s; the finalized row must reflect the prior transcript, proving
    # rotation reads the old file, not the new one.
    scratch = _scratch_with_paul(fixtures_dir, "paul-plan-a.json")
    ledger_path = scratch / ".paul" / "ledger.toml"
    prior = fixtures_dir / "prior-session.jsonl"
    rotated = fixtures_dir / "rotated-session.jsonl"
    text0, code0 = evaluate_hook(scratch, _hook_input(scratch, prior))
    init_ok = text0 == "" and code0 == 0
    text1, code1 = evaluate_hook(scratch, _hook_input(scratch, rotated))
    tasks1 = _read_tasks(ledger_path)
    rotate_ok = (
        code1 == 0
        and len(tasks1) == 1
        and tasks1[0].get("trigger") == "session-rotate"
        and tasks1[0].get("input_tokens") == 9
        and tasks1[0].get("cache_read_tokens") == 30
        and tasks1[0].get("cache_creation_tokens") == 3
        and tasks1[0].get("output_tokens") == 12
        and tasks1[0].get("started_at") == "2026-07-09T10:00:00.055Z"
        and tasks1[0].get("ended_at") == "2026-07-09T10:05:00.912Z"
    )
    record("session_rotate_finalizes_prior_span", init_ok and rotate_ok, f"tasks={tasks1}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 4: fastpath_no_transcript_read - an open-counting shim replaces
    # open_transcript_for_read; a second fire with nothing moved must not
    # call it at all.
    scratch = _scratch_with_paul(fixtures_dir, "paul-plan-a.json")
    evaluate_hook(scratch, _hook_input(scratch, multiblock))
    calls = []
    original_opener = open_transcript_for_read

    def _counting_shim(path):
        calls.append(path)
        return original_opener(path)

    globals()["open_transcript_for_read"] = _counting_shim
    try:
        text1, code1 = evaluate_hook(scratch, _hook_input(scratch, multiblock))
    finally:
        globals()["open_transcript_for_read"] = original_opener
    fastpath_ok = text1 == "" and code1 == 0 and len(calls) == 0
    record("fastpath_no_transcript_read", fastpath_ok, f"text={text1!r} opens={len(calls)}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 5: non_engine_cwd_silent - cwd has no .paul/paul.json at all.
    scratch = Path(tempfile.mkdtemp(prefix="ledger-capture-selftest-nopaul-"))
    text, code = evaluate_hook(scratch, _hook_input(scratch, multiblock))
    ok = text == "" and code == 0 and not (scratch / ".paul").exists()
    record("non_engine_cwd_silent", ok, f"text={text!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 6: corrupt_state_resets_loud - an unparseable state file resets
    # to a fresh watermark LOUDLY and writes no row for the fire that found
    # it corrupt. The fresh watermark's offset must sit at the transcript's
    # CURRENT end (V1.3 review F2), never 0.
    scratch = _scratch_with_paul(fixtures_dir, "paul-plan-a.json")
    state_path = scratch / ".paul" / state_filename_for("self-test")
    ledger_path = scratch / ".paul" / "ledger.toml"
    shutil.copy(fixtures_dir / "corrupt-state.json", state_path)
    text, code = evaluate_hook(scratch, _hook_input(scratch, multiblock))
    directive = _parse_directive(text)
    reset_ok = directive is not None and code == 0 and directive.startswith("LEDGER CAPTURE STATE RESET")
    try:
        new_state = json.loads(state_path.read_text(encoding="utf-8"))
        valid_after = (
            isinstance(new_state, dict)
            and new_state.get("sequence") == 0
            and new_state.get("consumed_offset") == multiblock.stat().st_size
        )
    except json.JSONDecodeError:
        valid_after = False
    no_row = not ledger_path.exists()
    record("corrupt_state_resets_loud", reset_ok and valid_after and no_row, f"text={text!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 7: persist_failure_skips_append_loud - the .paul directory made
    # read-only after a healthy baseline (save_state is atomic via temp
    # file + os.replace, so an unwritable DIRECTORY is what makes persist
    # fail; a read-only file alone would not). A boundary that would
    # otherwise compute a row must skip the append entirely (no row lands)
    # and say why loudly. The "ROW SKIPPED" directive proves the skip branch
    # ran, not the append-failed branch.
    scratch = _scratch_with_paul(fixtures_dir, "paul-plan-a.json")
    ledger_path = scratch / ".paul" / "ledger.toml"
    evaluate_hook(scratch, _hook_input(scratch, multiblock))
    shutil.copy(fixtures_dir / "paul-plan-b.json", scratch / ".paul" / "paul.json")
    os.chmod(scratch / ".paul", 0o555)
    text, code = evaluate_hook(scratch, _hook_input(scratch, multiblock))
    os.chmod(scratch / ".paul", 0o755)
    directive = _parse_directive(text)
    persist_fail_ok = (
        directive is not None
        and code == 0
        and "PERSIST FAILED" in directive
        and "ROW SKIPPED" in directive
        and not ledger_path.exists()
    )
    record("persist_failure_skips_append_loud", persist_fail_ok, f"text={text!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 8: empty_transcript_no_row - the transcript carries zero
    # assistant usage lines; a boundary fires but no row is written.
    scratch = _scratch_with_paul(fixtures_dir, "paul-plan-a.json")
    ledger_path = scratch / ".paul" / "ledger.toml"
    empty = fixtures_dir / "empty-session.jsonl"
    evaluate_hook(scratch, _hook_input(scratch, empty))
    shutil.copy(fixtures_dir / "paul-plan-b.json", scratch / ".paul" / "paul.json")
    text, code = evaluate_hook(scratch, _hook_input(scratch, empty))
    directive = _parse_directive(text)
    empty_ok = code == 0 and not ledger_path.exists() and directive is not None and "EMPTY WINDOW" in directive
    record("empty_transcript_no_row", empty_ok, f"text={text!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 9: offset_resume_skips_seen_message_id - a response ("msg-split")
    # is only partly on disk when the first boundary fires; the rest of it
    # (a duplicate leading line, same message.id) lands before the SECOND
    # boundary fires. The second window must skip that leading duplicate
    # and count only the genuinely new response ("msg-other") once.
    scratch = _scratch_with_paul(fixtures_dir, "paul-plan-a.json")
    ledger_path = scratch / ".paul" / "ledger.toml"
    transcript = scratch / "growing.jsonl"
    line_a1 = {
        "type": "assistant", "timestamp": "2026-07-11T02:00:00Z",
        "message": {"id": "msg-split", "usage": {
            "input_tokens": 11, "cache_read_input_tokens": 22,
            "cache_creation_input_tokens": 33, "output_tokens": 44,
        }},
    }
    transcript.write_text(json.dumps(line_a1) + "\n", encoding="utf-8")
    evaluate_hook(scratch, _hook_input(scratch, transcript))  # baseline, offset 0
    shutil.copy(fixtures_dir / "paul-plan-b.json", scratch / ".paul" / "paul.json")
    text1, code1 = evaluate_hook(scratch, _hook_input(scratch, transcript))  # boundary 1
    tasks1 = _read_tasks(ledger_path)
    row1_ok = (
        len(tasks1) == 1
        and tasks1[0].get("input_tokens") == 11
        and tasks1[0].get("output_tokens") == 44
    )
    line_a2 = dict(line_a1, timestamp="2026-07-11T02:00:01Z")  # duplicate leftover of msg-split
    line_b = {
        "type": "assistant", "timestamp": "2026-07-11T02:00:05Z",
        "message": {"id": "msg-other", "usage": {
            "input_tokens": 5, "cache_read_input_tokens": 6,
            "cache_creation_input_tokens": 7, "output_tokens": 8,
        }},
    }
    with transcript.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(line_a2) + "\n")
        fh.write(json.dumps(line_b) + "\n")
    shutil.copy(fixtures_dir / "paul-plan-c.json", scratch / ".paul" / "paul.json")
    text2, code2 = evaluate_hook(scratch, _hook_input(scratch, transcript))  # boundary 2
    tasks2 = _read_tasks(ledger_path)
    row2_ok = (
        len(tasks2) == 2
        and tasks2[1].get("input_tokens") == 5
        and tasks2[1].get("cache_read_tokens") == 6
        and tasks2[1].get("cache_creation_tokens") == 7
        and tasks2[1].get("output_tokens") == 8
    )
    record(
        "offset_resume_skips_seen_message_id",
        code1 == 0 and code2 == 0 and row1_ok and row2_ok,
        f"tasks1={tasks1} tasks2={tasks2}",
    )
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 10: manual_mode_matches_hook_math - --manual's aggregation over
    # the whole fixture must match the hook engine's own aggregate_window
    # call over the same file.
    scratch = _scratch_with_paul(fixtures_dir, "paul-plan-a.json")
    manual_ledger = scratch / ".paul" / "manual-ledger.toml"
    row = run_manual(scratch, multiblock, manual_ledger)
    hook_window = aggregate_window(multiblock, 0, None)
    manual_ok = (
        row is not None
        and row["_append_ok"]
        and row["trigger"] == "manual"
        and row["input_tokens"] == hook_window["quartet"]["input_tokens"]
        and row["cache_read_tokens"] == hook_window["quartet"]["cache_read_tokens"]
        and row["cache_creation_tokens"] == hook_window["quartet"]["cache_creation_tokens"]
        and row["output_tokens"] == hook_window["quartet"]["output_tokens"]
    )
    manual_tasks = _read_tasks(manual_ledger)
    manual_ok = manual_ok and len(manual_tasks) == 1 and manual_tasks[0].get("trigger") == "manual"
    record("manual_mode_matches_hook_math", manual_ok, f"row={row} hook_window={hook_window}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 11: empty_window_preserves_dedupe_marker - a response split
    # mid-stream by one boundary, an EMPTY-window boundary in between, then
    # the response's remaining duplicate lines. The empty window must not
    # clobber the last-seen-id watermark while the offset stays put:
    # msg-split is counted exactly once across all rows.
    scratch = _scratch_with_paul(fixtures_dir, "paul-plan-a.json")
    ledger_path = scratch / ".paul" / "ledger.toml"
    transcript = scratch / "growing.jsonl"
    line_s1 = {
        "type": "assistant", "timestamp": "2026-07-11T03:00:00.000Z",
        "message": {"id": "msg-split", "usage": {
            "input_tokens": 10, "cache_read_input_tokens": 20,
            "cache_creation_input_tokens": 30, "output_tokens": 40,
        }},
    }
    transcript.write_text(json.dumps(line_s1) + "\n", encoding="utf-8")
    evaluate_hook(scratch, _hook_input(scratch, transcript))  # baseline, offset 0
    shutil.copy(fixtures_dir / "paul-plan-b.json", scratch / ".paul" / "paul.json")
    text1, code1 = evaluate_hook(scratch, _hook_input(scratch, transcript))  # boundary 1: counts line 1 of msg-split
    shutil.copy(fixtures_dir / "paul-plan-c.json", scratch / ".paul" / "paul.json")
    text2, code2 = evaluate_hook(scratch, _hook_input(scratch, transcript))  # boundary 2: EMPTY window
    empty_directive = _parse_directive(text2)
    line_s2 = dict(line_s1, timestamp="2026-07-11T03:00:01.000Z")  # duplicate leftover of msg-split
    line_n = {
        "type": "assistant", "timestamp": "2026-07-11T03:00:05.000Z",
        "message": {"id": "msg-new", "usage": {
            "input_tokens": 1, "cache_read_input_tokens": 2,
            "cache_creation_input_tokens": 3, "output_tokens": 4,
        }},
    }
    with transcript.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(line_s2) + "\n")
        fh.write(json.dumps(line_n) + "\n")
    shutil.copy(fixtures_dir / "paul-plan-a.json", scratch / ".paul" / "paul.json")
    text3, code3 = evaluate_hook(scratch, _hook_input(scratch, transcript))  # boundary 3
    tasks = _read_tasks(ledger_path)
    total_input = sum(t.get("input_tokens", 0) for t in tasks)
    marker_ok = (
        code1 == 0 and code2 == 0 and code3 == 0
        and empty_directive is not None and "EMPTY WINDOW" in empty_directive
        and len(tasks) == 2
        and tasks[0].get("input_tokens") == 10
        and tasks[1].get("input_tokens") == 1
        and tasks[1].get("output_tokens") == 4
        and total_input == 11
    )
    record(
        "empty_window_preserves_dedupe_marker",
        marker_ok,
        f"tasks={tasks} total_input={total_input} empty_directive={empty_directive!r}",
    )
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 12: null_stdin_hook_exits_zero - stdin that is valid JSON but not
    # an object (null) must not crash hook mode: exit 0, no output, no I/O.
    # Runs as a subprocess from a non-engine temp cwd so the Path.cwd()
    # fallback can never touch a real project.
    scratch = Path(tempfile.mkdtemp(prefix="ledger-capture-selftest-null-"))
    proc = subprocess.run(
        [sys.executable, str(Path(__file__).resolve())],
        input="null", capture_output=True, text=True, cwd=str(scratch), timeout=30,
    )
    null_ok = proc.returncode == 0 and proc.stdout.strip() == "" and not (scratch / ".paul").exists()
    record(
        "null_stdin_hook_exits_zero",
        null_ok,
        f"rc={proc.returncode} out={proc.stdout!r} err={proc.stderr!r}",
    )
    shutil.rmtree(scratch, ignore_errors=True)

    # Cases 13-19 (V1.3 review F0/F1/F2/F5/F6): reset replay, session
    # keying, input guards, loud append refusals, lock contention.

    def _usage_line(msg_id, ts, quartet):
        entry = {
            "type": "assistant",
            "message": {"usage": {
                "input_tokens": quartet[0], "cache_read_input_tokens": quartet[1],
                "cache_creation_input_tokens": quartet[2], "output_tokens": quartet[3],
            }},
        }
        if msg_id is not None:
            entry["message"]["id"] = msg_id
        if ts is not None:
            entry["timestamp"] = ts
        return json.dumps(entry) + "\n"

    def _session_input(cwd: Path, transcript: Path, session_id: str) -> dict:
        payload = _hook_input(cwd, transcript)
        payload["session_id"] = session_id
        return payload

    # Case 13: corrupt_reset_no_replay - after a corrupt-state reset, the
    # next boundary must NOT re-aggregate the transcript content that
    # existed before the reset. Pre-fix (offset reset to 0), the whole
    # already-ledgered transcript was re-summed into a duplicate row.
    scratch = _scratch_with_paul(fixtures_dir, "paul-plan-a.json")
    ledger_path = scratch / ".paul" / "ledger.toml"
    state_path = scratch / ".paul" / state_filename_for("self-test")
    shutil.copy(fixtures_dir / "corrupt-state.json", state_path)
    evaluate_hook(scratch, _hook_input(scratch, multiblock))  # reset, offset at EOF
    shutil.copy(fixtures_dir / "paul-plan-b.json", scratch / ".paul" / "paul.json")
    text, code = evaluate_hook(scratch, _hook_input(scratch, multiblock))  # boundary
    directive = _parse_directive(text)
    no_replay_ok = (
        code == 0
        and directive is not None
        and "EMPTY WINDOW" in directive
        and not ledger_path.exists()
    )
    record("corrupt_reset_no_replay", no_replay_ok, f"text={text!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 14: interleaved_sessions_no_replay - two sessions alternate
    # fires in one project. Per-session state must keep their watermarks
    # independent: one position boundary closes exactly one row per
    # session, no session-rotate storm, no transcript replay. Pre-fix
    # (singleton state), each alternation looked like a rotation and
    # re-read the other session's history from offset 0.
    scratch = _scratch_with_paul(fixtures_dir, "paul-plan-a.json")
    ledger_path = scratch / ".paul" / "ledger.toml"
    ta = scratch / "session-a.jsonl"
    tb = scratch / "session-b.jsonl"
    ta.write_text(_usage_line("msg-ta", "2026-07-11T05:00:00Z", (11, 22, 33, 44)), encoding="utf-8")
    tb.write_text(_usage_line("msg-tb", "2026-07-11T05:00:10Z", (5, 6, 7, 8)), encoding="utf-8")
    evaluate_hook(scratch, _session_input(scratch, ta, "sess-a"))  # baseline A
    evaluate_hook(scratch, _session_input(scratch, tb, "sess-b"))  # baseline B
    both_states = (
        (scratch / ".paul" / state_filename_for("sess-a")).exists()
        and (scratch / ".paul" / state_filename_for("sess-b")).exists()
    )
    no_rows_yet = not ledger_path.exists()
    shutil.copy(fixtures_dir / "paul-plan-b.json", scratch / ".paul" / "paul.json")
    evaluate_hook(scratch, _session_input(scratch, ta, "sess-a"))  # boundary A
    evaluate_hook(scratch, _session_input(scratch, tb, "sess-b"))  # boundary B
    text_idle, code_idle = evaluate_hook(scratch, _session_input(scratch, ta, "sess-a"))  # fast path
    tasks = _read_tasks(ledger_path)
    triggers = [t.get("trigger") for t in tasks]
    total_input = sum(t.get("input_tokens", 0) for t in tasks)
    interleave_ok = (
        both_states and no_rows_yet
        and len(tasks) == 2
        and triggers == ["position-change", "position-change"]
        and total_input == 16
        and text_idle == "" and code_idle == 0
    )
    record(
        "interleaved_sessions_no_replay",
        interleave_ok,
        f"tasks={tasks} triggers={triggers} total_input={total_input}",
    )
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 15: none_transcript_silent - a payload with no transcript_path
    # carries no watermark identity: silent exit, no state file created.
    # Pre-fix, None was treated as a rotation and later replayed from 0.
    scratch = _scratch_with_paul(fixtures_dir, "paul-plan-a.json")
    payload15 = _hook_input(scratch, multiblock)
    del payload15["transcript_path"]
    text, code = evaluate_hook(scratch, payload15)
    state_files = list((scratch / ".paul").glob(".ledger-capture-state*"))
    none_transcript_ok = text == "" and code == 0 and state_files == []
    record("none_transcript_silent", none_transcript_ok, f"text={text!r} states={state_files}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 16: noid_and_nondict_lines - usage lines without message.id each
    # count individually (pre-fix they all deduped under None and only the
    # first survived); non-object JSON lines are skipped without crashing.
    scratch = Path(tempfile.mkdtemp(prefix="ledger-capture-selftest-noid-"))
    t16 = scratch / "noid.jsonl"
    t16.write_text(
        "42\n"
        + "[1, 2]\n"
        + _usage_line(None, "2026-07-11T06:00:00Z", (1, 0, 0, 0))
        + _usage_line(None, "2026-07-11T06:00:01Z", (2, 0, 0, 0))
        + _usage_line("msg-real", "2026-07-11T06:00:02Z", (4, 0, 0, 0)),
        encoding="utf-8",
    )
    window16 = aggregate_window(t16, 0, None)
    noid_ok = (
        window16 is not None
        and window16["quartet"]["input_tokens"] == 7
        and window16["message_count"] == 3
    )
    record("noid_and_nondict_lines", noid_ok, f"window={window16}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 17: none_timestamps_append_refused_loud - a window whose usage
    # lines carry no timestamps yields a row with None started_at/ended_at;
    # the append must refuse LOUDLY (naming the None keys) instead of dying
    # in the blanket handler after the watermark advanced. Pre-fix this was
    # a silent TypeError and a permanently lost row with no report.
    scratch = _scratch_with_paul(fixtures_dir, "paul-plan-a.json")
    ledger_path = scratch / ".paul" / "ledger.toml"
    t17 = scratch / "nots.jsonl"
    t17.write_text(_usage_line("msg-nots", None, (3, 0, 0, 9)), encoding="utf-8")
    evaluate_hook(scratch, _hook_input(scratch, t17))  # baseline
    shutil.copy(fixtures_dir / "paul-plan-b.json", scratch / ".paul" / "paul.json")
    text, code = evaluate_hook(scratch, _hook_input(scratch, t17))  # boundary
    directive = _parse_directive(text)
    refuse_ok = (
        code == 0
        and directive is not None
        and "APPEND FAILED" in directive
        and "started_at" in directive
        and not ledger_path.exists()
    )
    record("none_timestamps_append_refused_loud", refuse_ok, f"text={text!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 18: nonstr_cwd_exits_zero - a truthy non-path cwd in the payload
    # must degrade to the documented silent exit 0. Pre-fix, Path(42) raised
    # OUTSIDE the safety net and the hook crashed nonzero.
    scratch = Path(tempfile.mkdtemp(prefix="ledger-capture-selftest-badcwd-"))
    proc = subprocess.run(
        [sys.executable, str(Path(__file__).resolve())],
        input=json.dumps({"cwd": 42, "transcript_path": str(scratch / "x.jsonl")}),
        capture_output=True, text=True, cwd=str(scratch), timeout=30,
    )
    badcwd_ok = proc.returncode == 0 and proc.stdout.strip() == ""
    record(
        "nonstr_cwd_exits_zero",
        badcwd_ok,
        f"rc={proc.returncode} out={proc.stdout!r} err={proc.stderr!r}",
    )
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 19: lock_contention_skips_silent - while another process holds
    # the capture lock, a fire skips silently (no state mutation); after
    # release, the same fire baselines normally.
    scratch = _scratch_with_paul(fixtures_dir, "paul-plan-a.json")
    lock_path = scratch / ".paul" / LOCK_FILENAME
    holder_fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o644)
    fcntl.flock(holder_fd, fcntl.LOCK_EX)
    try:
        text_held, code_held = evaluate_hook(scratch, _hook_input(scratch, multiblock))
        state_during = (scratch / ".paul" / state_filename_for("self-test")).exists()
    finally:
        fcntl.flock(holder_fd, fcntl.LOCK_UN)
        os.close(holder_fd)
    text_free, code_free = evaluate_hook(scratch, _hook_input(scratch, multiblock))
    state_after = (scratch / ".paul" / state_filename_for("self-test")).exists()
    lock_ok = (
        text_held == "" and code_held == 0 and not state_during
        and text_free == "" and code_free == 0 and state_after
    )
    record("lock_contention_skips_silent", lock_ok, f"during={state_during} after={state_after}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 20: phase_span_attribution - a null-plan span that ran under
    # phase 10 must be labeled phase-10 even when the boundary that closes
    # it also advanced paul.json to phase 11. Pre-fix (V1.3 review i2), the
    # finalizer labeled the prior span with the CURRENT phase.
    scratch = Path(tempfile.mkdtemp(prefix="ledger-capture-selftest-phase-"))
    (scratch / ".paul").mkdir(parents=True)
    ledger_path = scratch / ".paul" / "ledger.toml"
    t20 = scratch / "phase.jsonl"
    t20.write_text(_usage_line("msg-p", "2026-07-11T07:00:00Z", (6, 0, 0, 0)), encoding="utf-8")
    pj10 = {"loop": {"plan": None, "position": "IDLE"}, "phase": {"number": 10, "name": "Ten", "status": "in_progress"}}
    pj11 = {"loop": {"plan": None, "position": "PLAN"}, "phase": {"number": 11, "name": "Eleven", "status": "planning"}}
    (scratch / ".paul" / "paul.json").write_text(json.dumps(pj10), encoding="utf-8")
    evaluate_hook(scratch, _hook_input(scratch, t20))  # baseline under phase 10
    (scratch / ".paul" / "paul.json").write_text(json.dumps(pj11), encoding="utf-8")
    text, code = evaluate_hook(scratch, _hook_input(scratch, t20))  # boundary after phase move
    tasks20 = _read_tasks(ledger_path)
    phase_ok = (
        code == 0
        and len(tasks20) == 1
        and str(tasks20[0].get("id", "")).startswith("phase-10-idle")
        and tasks20[0].get("plan") == "phase-10"
    )
    record("phase_span_attribution", phase_ok, f"tasks={tasks20}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 21: nonstring_timestamps_refused_loud - a numeric timestamp is
    # treated as absent by aggregation (so the row carries None and refuses
    # loudly), and the append-layer type guard refuses a wrongly typed row
    # on a direct call instead of raising inside subprocess. Pre-fix, a
    # numeric timestamp reached subprocess.run as an int and died as a
    # swallowed TypeError after the watermark advanced.
    scratch = _scratch_with_paul(fixtures_dir, "paul-plan-a.json")
    ledger_path = scratch / ".paul" / "ledger.toml"
    t21 = scratch / "numts.jsonl"
    entry21 = {
        "type": "assistant", "timestamp": 1752278400,
        "message": {"id": "msg-numts", "usage": {
            "input_tokens": 2, "cache_read_input_tokens": 0,
            "cache_creation_input_tokens": 0, "output_tokens": 3,
        }},
    }
    t21.write_text(json.dumps(entry21) + "\n", encoding="utf-8")
    evaluate_hook(scratch, _hook_input(scratch, t21))  # baseline
    shutil.copy(fixtures_dir / "paul-plan-b.json", scratch / ".paul" / "paul.json")
    text, code = evaluate_hook(scratch, _hook_input(scratch, t21))  # boundary
    directive = _parse_directive(text)
    loud_ok = (
        code == 0
        and directive is not None
        and "APPEND FAILED" in directive
        and not ledger_path.exists()
    )
    typed_row = {
        "id": "x", "plan": "x", "started_at": 123, "ended_at": "2026-07-11T07:00:00Z",
        "input_tokens": 1, "cache_read_tokens": 1, "cache_creation_tokens": 1,
        "output_tokens": 1, "trigger": "manual",
    }
    guard_ok_flag, guard_msg = append_task_row(scratch / ".paul" / "unused.toml", typed_row)
    guard_ok = guard_ok_flag is False and "wrongly typed" in guard_msg and "started_at" in guard_msg
    record(
        "nonstring_timestamps_refused_loud",
        loud_ok and guard_ok,
        f"text={text!r} guard=({guard_ok_flag}, {guard_msg!r})",
    )
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 22 (V1.3 review i3, post-cap): negative_offset_is_corrupt - a
    # shape-valid state with consumed_offset=-1 must reset LOUDLY like any
    # other corruption. Pre-fix it passed validation and every later
    # boundary died silently at fh.seek(), disabling capture forever.
    scratch = _scratch_with_paul(fixtures_dir, "paul-plan-a.json")
    state_path = scratch / ".paul" / state_filename_for("self-test")
    bad_state = default_state(
        transcript_path=str(multiblock), plan="10-02", position="PLAN",
        paul_mtime=0.0, phase=10,
    )
    bad_state["consumed_offset"] = -1
    state_path.write_text(json.dumps(bad_state), encoding="utf-8")
    text, code = evaluate_hook(scratch, _hook_input(scratch, multiblock))
    directive = _parse_directive(text)
    negative_ok = (
        code == 0
        and directive is not None
        and directive.startswith("LEDGER CAPTURE STATE RESET")
        and "negative" in directive
    )
    try:
        healed = json.loads(state_path.read_text(encoding="utf-8"))
        healed_ok = healed.get("consumed_offset") == multiblock.stat().st_size
    except json.JSONDecodeError:
        healed_ok = False
    record("negative_offset_is_corrupt", negative_ok and healed_ok, f"text={text!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    # Case 23 (V1.3 review i3, post-cap): lock_setup_failure_loud - the lock
    # path occupied by a DIRECTORY must emit a loud LOCK FAILED directive,
    # not the silent skip reserved for live contention (case 19 covers the
    # silent branch). Pre-fix every persistent lock failure skipped forever
    # with no diagnostic.
    scratch = _scratch_with_paul(fixtures_dir, "paul-plan-a.json")
    (scratch / ".paul" / LOCK_FILENAME).mkdir()
    text, code = evaluate_hook(scratch, _hook_input(scratch, multiblock))
    directive = _parse_directive(text)
    lock_loud_ok = (
        code == 0
        and directive is not None
        and "LOCK FAILED" in directive
    )
    record("lock_setup_failure_loud", lock_loud_ok, f"text={text!r}")
    shutil.rmtree(scratch, ignore_errors=True)

    all_pass = all(condition for _, condition in results)
    print(f"SELF-TEST TOTAL: {sum(1 for _, c in results if c)}/{len(results)} PASS")
    return 0 if all_pass else 1


# --- entry point ---------------------------------------------------------------

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Ledger capture PostToolUse hook (reads hook JSON on stdin), "
        "plus --manual and --self-test modes."
    )
    parser.add_argument("--manual", action="store_true", help="Run the capture computation once against --cwd/--transcript and append with trigger manual.")
    parser.add_argument("--cwd", help="Target project root for --manual mode (reads .paul/paul.json here).")
    parser.add_argument("--transcript", help="Transcript JSONL path for --manual mode.")
    parser.add_argument("--ledger", help="Ledger path for --manual mode (default <cwd>/.paul/ledger.toml).")
    parser.add_argument("--self-test", action="store_true", help="Run the fixture-driven suite and print PASS/FAIL per case.")
    parser.add_argument("--fixtures-dir", default=str(FIXTURES_DIR), help="Fixtures directory for --self-test.")
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test(Path(args.fixtures_dir))

    if args.manual:
        if not args.cwd or not args.transcript:
            print("ERROR: --manual requires --cwd and --transcript", file=sys.stderr)
            return 2
        cwd = Path(args.cwd)
        transcript_path = Path(args.transcript)
        ledger_path = Path(args.ledger) if args.ledger else cwd / ".paul" / "ledger.toml"
        row = run_manual(cwd, transcript_path, ledger_path)
        if row is None:
            print("NO ROW: transcript carried no assistant usage in window")
            return 0
        if not row["_append_ok"]:
            print(f"ERROR: ledger-append.py failed: {row['_append_output']}", file=sys.stderr)
            return 1
        print(
            f"input_tokens={row['input_tokens']} "
            f"cache_read_tokens={row['cache_read_tokens']} "
            f"cache_creation_tokens={row['cache_creation_tokens']} "
            f"output_tokens={row['output_tokens']}"
        )
        return 0

    return run_hook()


if __name__ == "__main__":
    raise SystemExit(main())
