#!/usr/bin/env python3
"""Append one [[segment]], [[review]], or [[task]] entry to a Pace Notes ledger.toml.

See @engine/templates/ledger.toml for the schema this script writes and the
three record types (segment: context-governor working stretch; review:
cross-model Clodex review at a milestone boundary or epistemic frontier;
task: one engine task's token cost with cache-split columns, Ledger v2).
@verify/workflows/clodex-review.md calls this after every review to record
findings_total, findings_high, iteration_count, and verdict; that instruction
predates the optional review_tokens key and stays valid without it.

Stdlib-only, no third-party imports (Python's stdlib has no TOML writer, so
entries are emitted as plain text - the schema is simple key = value pairs).

Append-only: the file is opened in append mode and existing content is never
read back or rewritten. If the ledger file is missing (or empty), the
template header comment is written first.

Concurrent-safe (10-03): the writer takes an exclusive flock on the ledger
fd, decides the header under the lock (the old stat-before-open check was a
TOCTOU race that let two first-writers both emit the header), and issues a
single write. If the lock cannot be acquired within the retry budget (about
5 seconds) it refuses loudly on stderr and exits 1 with nothing written; a
lost row beats a corrupted ledger.

A run missing a required key for
the given --type writes nothing and exits non-zero, naming the missing keys.
An empty-string (or whitespace-only) value for a required key also refuses
to write, reported separately from missing: the flag was passed, its value
was empty. Optional keys are written only when passed; an optional key
passed with an empty value also refuses to write.

Schema typing (V1.3 review F8): identity/label keys always render as quoted
TOML strings even when their value looks numeric; token-count and count keys
must be non-negative integers or the writer refuses loudly. String values
escape backslash, quote, and every C0 control character (TOML basic-string
escapes, \\uXXXX for the rest), so no value can break the ledger's
parseability or smuggle a fake row through an embedded newline.

Path hardening (V1.3 review F7): the ledger is opened with O_NOFOLLOW and
checked to be a regular file on the opened fd. A symlink final component, a
FIFO, or a device node refuses loudly and writes nothing (this hook-reachable
writer runs outside the Bash permission rail, so a project-controlled
.paul/ledger.toml must not be able to redirect the append elsewhere).
O_NOFOLLOW guards the final path component only; parent-directory symlinks
are out of scope here.
"""
import argparse
import fcntl
import io
import os
import shutil
import stat as stat_module
import sys
import tempfile
import time
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

# Lock retry budget: about 5 seconds total, safely under ledger-capture.py's
# 30-second subprocess timeout. Exhaustion refuses loudly and writes nothing.
LOCK_ATTEMPTS = 50
LOCK_INTERVAL_S = 0.1

HEADER = """# .paul/ledger.toml - token attribution and review catch-rate ledger.
#
# Append-only: write a new entry, never edit a past one.
#
# Three record types:
#
#   [[segment]] - one entry per context-governor segment (a working stretch
#   between a clear/re-prime cycle). Tracks token cost so the governor's
#   threshold (paul.toml [governor].threshold) can be evaluated against
#   real usage instead of estimate.
#
#   [[review]] - one entry per cross-model (Clodex) review at a milestone
#   boundary or epistemic frontier. Tracks catch-rate so review can be
#   demoted to frontiers-only if it stops finding anything (README
#   Interaction Design: 10 null milestone reviews on non-frontier code
#   demotes Clodex to frontiers-only). Optional key: review_tokens, the
#   review's own token cost, written when the caller can measure it.
#
#   [[task]] - one entry per engine task (Ledger v2), attributing token
#   cost at task granularity with the cache split: input_tokens,
#   cache_read_tokens, cache_creation_tokens, output_tokens.
"""

# Per type: required keys are validated and written in this order; optional
# keys are written (after the required block, in this order) only when passed.
SCHEMAS = {
    "segment": {
        "required": [
            "id",
            "started_at",
            "ended_at",
            "baseline_tokens",
            "reprime_tokens",
            "work_tokens",
            "trigger",
        ],
        "optional": [],
    },
    "review": {
        "required": [
            "id",
            "scope",
            "occurred_at",
            "findings_total",
            "findings_high",
            "iteration_count",
            "verdict",
        ],
        "optional": ["review_tokens"],
    },
    "task": {
        "required": [
            "id",
            "plan",
            "started_at",
            "ended_at",
            "input_tokens",
            "cache_read_tokens",
            "cache_creation_tokens",
            "output_tokens",
            "trigger",
        ],
        "optional": [],
    },
}


# Key typing (V1.3 review F8). INT_KEYS render bare and must be non-negative
# integers (validated in main before anything is written); every other key
# renders as a quoted, fully escaped TOML basic string, even when the value
# looks numeric (an id of "12345" is a label, not a count).
INT_KEYS = {
    "baseline_tokens", "reprime_tokens", "work_tokens",
    "input_tokens", "cache_read_tokens", "cache_creation_tokens",
    "output_tokens", "findings_total", "findings_high", "iteration_count",
    "review_tokens",
}

_BASIC_ESCAPES = {
    "\\": "\\\\", '"': '\\"',
    "\n": "\\n", "\r": "\\r", "\t": "\\t", "\b": "\\b", "\f": "\\f",
}


def toml_string(raw: str) -> str:
    """Render raw as a TOML basic string with every control character
    escaped, so an embedded newline can never terminate the value early and
    inject ledger content."""
    out = []
    for ch in raw:
        if ch in _BASIC_ESCAPES:
            out.append(_BASIC_ESCAPES[ch])
        elif ord(ch) < 0x20 or ch == "\x7f":
            out.append(f"\\u{ord(ch):04X}")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def is_canonical_int(raw: str) -> bool:
    """True only for a canonical non-negative TOML integer: ASCII digits,
    no leading zero (V1.3 review i2: str.isdigit() alone accepts "01" and
    Unicode digits, both of which tomllib rejects after the writer already
    reported success)."""
    return (
        raw.isascii()
        and raw.isdigit()
        and (raw == "0" or not raw.startswith("0"))
    )


def toml_value(key: str, raw: str) -> str:
    """Render a CLI string as a TOML scalar per the key's declared type."""
    if key in INT_KEYS:
        return raw
    return toml_string(raw)


def build_record(record_type: str, values: dict) -> str:
    schema = SCHEMAS[record_type]
    lines = [f"[[{record_type}]]"]
    for key in schema["required"]:
        lines.append(f"{key} = {toml_value(key, values[key])}")
    for key in schema["optional"]:
        if values.get(key) is not None:
            lines.append(f"{key} = {toml_value(key, values[key])}")
    return "\n".join(lines) + "\n"


# --- self-test ---------------------------------------------------------------


def self_test() -> int:
    results = []

    def record(name: str, condition: bool, detail: str = ""):
        results.append((name, condition))
        word = "PASS" if condition else "FAIL"
        suffix = f" ({detail})" if detail and not condition else ""
        print(f"SELF-TEST {name}: {word}{suffix}")

    def run_main(argv) -> tuple[str, str, int]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
        return out.getvalue(), err.getvalue(), code

    scratch = Path(tempfile.mkdtemp(prefix="ledger-append-selftest-"))
    ledger = scratch / "ledger.toml"
    segment_args = [
        "--ledger", str(ledger), "--type", "segment",
        "--id", "selftest-1", "--started-at", "2026-01-01T00:00:00Z",
        "--ended-at", "2026-01-01T01:00:00Z", "--baseline-tokens", "1000",
        "--reprime-tokens", "500", "--work-tokens", "9000",
    ]

    # Case 1 (BQ-13c): empty_string_distinct - an empty-string flag value is
    # its own error class, never reported as "missing": the flag WAS passed,
    # and calling it missing sends the operator hunting for a typo in the
    # flag name instead of the empty value.
    _, err1, code1 = run_main(segment_args + ["--trigger", ""])
    empty_ok = (
        code1 == 1
        and "empty" in err1.lower()
        and "trigger" in err1
        and "missing" not in err1.lower()
        and not ledger.exists()
    )
    record("empty_string_distinct", empty_ok, f"err={err1!r} code={code1}")

    # Case 2 (BQ-13c): missing_distinct - a genuinely absent flag still
    # reports as missing, and nothing is written.
    _, err2, code2 = run_main(segment_args)
    missing_ok = (
        code2 == 1
        and "missing" in err2.lower()
        and "trigger" in err2
        and not ledger.exists()
    )
    record("missing_distinct", missing_ok, f"err={err2!r} code={code2}")

    # Case 3: normal_append - a complete segment appends with the header.
    out3, _, code3 = run_main(segment_args + ["--trigger", "threshold"])
    content = ledger.read_text(encoding="utf-8") if ledger.exists() else ""
    normal_ok = (
        code3 == 0
        and "[[segment]]" in content
        and 'trigger = "threshold"' in content
        and "OK: appended" in out3
    )
    record("normal_append", normal_ok, f"out={out3!r} content={content!r}")

    # Cases 4-10 (10-01, Ledger v2): review/task coverage, pre-populated
    # ledgers, and the optional-key contract. tomllib is stdlib on the 3.11+
    # this repo runs; imported here so the writer itself stays import-light.
    import tomllib

    def parse(text: str) -> dict:
        try:
            return tomllib.loads(text)
        except Exception:
            return {}

    # Case 4: review_normal_append - a complete review row appends and
    # parses; without --review-tokens the optional key is omitted entirely
    # (asserted separately in case 8).
    ledger_r = scratch / "review.toml"
    _, _, code4 = run_main([
        "--ledger", str(ledger_r), "--type", "review",
        "--id", "selftest-r1", "--scope", "milestone",
        "--occurred-at", "2026-01-01T02:00:00Z", "--findings-total", "2",
        "--findings-high", "1", "--iteration-count", "1", "--verdict", "fail",
    ])
    content4 = ledger_r.read_text(encoding="utf-8") if ledger_r.exists() else ""
    reviews4 = parse(content4).get("review", [])
    review_ok = (
        code4 == 0
        and len(reviews4) == 1
        and reviews4[0].get("verdict") == "fail"
        and reviews4[0].get("findings_total") == 2
    )
    record("review_normal_append", review_ok, f"code={code4} content={content4!r}")

    # Case 5: task_normal_append - the Ledger v2 record type appends with
    # the cache split as bare integers, keys in schema order.
    ledger_t = scratch / "task.toml"
    _, _, code5 = run_main([
        "--ledger", str(ledger_t), "--type", "task",
        "--id", "selftest-t1", "--plan", "10-01",
        "--started-at", "2026-01-01T03:00:00Z", "--ended-at", "2026-01-01T03:10:00Z",
        "--input-tokens", "1200", "--cache-read-tokens", "90000",
        "--cache-creation-tokens", "4500", "--output-tokens", "3200",
        "--trigger", "atomic_complete",
    ])
    content5 = ledger_t.read_text(encoding="utf-8") if ledger_t.exists() else ""
    tasks5 = parse(content5).get("task", [])
    task_ok = (
        code5 == 0
        and len(tasks5) == 1
        and tasks5[0].get("cache_read_tokens") == 90000
        and isinstance(tasks5[0].get("output_tokens"), int)
        and list(tasks5[0].keys()) == SCHEMAS["task"]["required"]
    )
    record("task_normal_append", task_ok, f"code={code5} content={content5!r}")

    # Case 6: prepopulated_header_skip - appending to an existing non-empty
    # ledger never duplicates the header and preserves prior content
    # byte-for-byte as a prefix.
    before6 = ledger.read_text(encoding="utf-8")
    _, _, code6 = run_main([
        "--ledger", str(ledger), "--type", "segment",
        "--id", "selftest-2", "--started-at", "2026-01-01T04:00:00Z",
        "--ended-at", "2026-01-01T05:00:00Z", "--baseline-tokens", "2000",
        "--reprime-tokens", "0", "--work-tokens", "1000",
        "--trigger", "manual",
    ])
    after6 = ledger.read_text(encoding="utf-8") if ledger.exists() else ""
    prepop_ok = (
        code6 == 0
        and after6.startswith(before6)
        and after6.count("token attribution and review catch-rate") == 1
        and 'id = "selftest-2"' in after6
    )
    record("prepopulated_header_skip", prepop_ok, f"code={code6}")

    # Case 7: review_tokens_present - the optional key is written as a bare
    # integer when passed.
    _, _, code7 = run_main([
        "--ledger", str(ledger_r), "--type", "review",
        "--id", "selftest-r2", "--scope", "milestone",
        "--occurred-at", "2026-01-01T06:00:00Z", "--findings-total", "0",
        "--findings-high", "0", "--iteration-count", "2", "--verdict", "pass",
        "--review-tokens", "428000",
    ])
    reviews7 = parse(ledger_r.read_text(encoding="utf-8")).get("review", [])
    present_ok = (
        code7 == 0
        and len(reviews7) == 2
        and reviews7[1].get("review_tokens") == 428000
    )
    record("review_tokens_present", present_ok, f"code={code7}")

    # Case 8: review_tokens_absent - the case-4 row, written without the
    # flag, carries no review_tokens key at all (omitted, never empty).
    absent_ok = len(reviews7) == 2 and "review_tokens" not in reviews7[0]
    record(
        "review_tokens_absent",
        absent_ok,
        f"row0={(reviews7[0] if reviews7 else None)!r}",
    )

    # Case 9: task_missing_key - task validation reports a missing flag as
    # missing, and writes nothing.
    ledger_tm = scratch / "task-missing.toml"
    _, err9, code9 = run_main([
        "--ledger", str(ledger_tm), "--type", "task",
        "--id", "selftest-t2", "--plan", "10-01",
        "--started-at", "2026-01-01T07:00:00Z", "--ended-at", "2026-01-01T07:10:00Z",
        "--input-tokens", "100", "--cache-read-tokens", "200",
        "--cache-creation-tokens", "300", "--output-tokens", "400",
    ])
    missing9_ok = (
        code9 == 1
        and "missing" in err9.lower()
        and "trigger" in err9
        and not ledger_tm.exists()
    )
    record("task_missing_key", missing9_ok, f"err={err9!r} code={code9}")

    # Case 10: task_empty_value - an empty value on a task key reports as
    # empty (the BQ-13c distinction holds for the new type), writes nothing.
    _, err10, code10 = run_main([
        "--ledger", str(ledger_tm), "--type", "task",
        "--id", "selftest-t3", "--plan", "10-01",
        "--started-at", "2026-01-01T08:00:00Z", "--ended-at", "2026-01-01T08:10:00Z",
        "--input-tokens", "100", "--cache-read-tokens", "200",
        "--cache-creation-tokens", "300", "--output-tokens", "",
        "--trigger", "manual",
    ])
    empty10_ok = (
        code10 == 1
        and "empty" in err10.lower()
        and "output_tokens" in err10
        and "missing" not in err10.lower()
        and not ledger_tm.exists()
    )
    record("task_empty_value", empty10_ok, f"err={err10!r} code={code10}")

    # Cases 11-12 (10-03): concurrency contract. Both cases drive the writer
    # as real subprocesses: the lock lives on the file descriptor, and
    # in-process invocation would not model two independent writers.
    import subprocess

    script = str(Path(__file__).resolve())

    def spawn_append(ledger_path: Path, entry_id: str) -> subprocess.Popen:
        return subprocess.Popen(
            [
                sys.executable, script,
                "--ledger", str(ledger_path), "--type", "segment",
                "--id", entry_id, "--started-at", "2026-01-01T09:00:00Z",
                "--ended-at", "2026-01-01T09:10:00Z", "--baseline-tokens", "1",
                "--reprime-tokens", "2", "--work-tokens", "3",
                "--trigger", "manual",
            ],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )

    # Case 11: concurrent_first_writers - 8 first-writers race one empty
    # ledger; exactly one header, 8 parseable records. Pre-fix, the header
    # decision was a stat check before open (TOCTOU): two first-writers
    # could both see an empty path and both emit the header. The race is
    # probabilistic, so the pre-fix run records whatever shape it caught.
    ledger_c = scratch / "concurrent.toml"
    procs = [spawn_append(ledger_c, f"conc-{i}") for i in range(8)]
    codes11 = [p.wait() for p in procs]
    content11 = ledger_c.read_text(encoding="utf-8") if ledger_c.exists() else ""
    headers11 = content11.count("token attribution and review catch-rate")
    segs11 = parse(content11).get("segment", [])
    concurrent_ok = (
        all(code == 0 for code in codes11)
        and headers11 == 1
        and len(segs11) == 8
    )
    record(
        "concurrent_first_writers",
        concurrent_ok,
        f"codes={codes11} headers={headers11} parsed_rows={len(segs11)}",
    )

    # Case 12: lock_timeout_loud - another process holds LOCK_EX past the
    # retry budget; the writer must refuse loudly on stderr, exit 1, and
    # append nothing. Deterministic pre-fix watch: the unlocked writer
    # succeeded while the lock was held.
    ledger_l = scratch / "locked.toml"
    held_content = "# held\n"
    ledger_l.write_text(held_content, encoding="utf-8")
    holder = subprocess.Popen(
        [
            sys.executable, "-c",
            "import fcntl, sys, time\n"
            "handle = open(sys.argv[1], 'a')\n"
            "fcntl.flock(handle.fileno(), fcntl.LOCK_EX)\n"
            "print('LOCKED', flush=True)\n"
            "time.sleep(60)\n",
            str(ledger_l),
        ],
        stdout=subprocess.PIPE, text=True,
    )
    holder.stdout.readline()  # holder confirms the lock is held
    try:
        proc12 = spawn_append(ledger_l, "locked-1")
        _, err12 = proc12.communicate(timeout=30)
        after12 = ledger_l.read_text(encoding="utf-8")
    finally:
        holder.kill()
        holder.wait()
    appended12 = after12 != held_content
    locked_ok = (
        proc12.returncode == 1
        and "LEDGER LOCK TIMEOUT" in err12
        and not appended12
    )
    record(
        "lock_timeout_loud",
        locked_ok,
        f"code={proc12.returncode} err={err12!r} appended={appended12}",
    )

    # Cases 13-17 (V1.3 review F7/F8): schema typing and path hardening.

    # Case 13: numeric_id_stays_string - an all-digit id/plan renders as a
    # quoted TOML string, never a bare integer. Pre-fix, toml_value rendered
    # any digit-shaped value bare, so id/plan types flapped between str and
    # int depending on the label's spelling.
    ledger_n = scratch / "numeric-id.toml"
    _, _, code13 = run_main([
        "--ledger", str(ledger_n), "--type", "task",
        "--id", "12345", "--plan", "1001",
        "--started-at", "2026-01-01T10:00:00Z", "--ended-at", "2026-01-01T10:10:00Z",
        "--input-tokens", "1", "--cache-read-tokens", "2",
        "--cache-creation-tokens", "3", "--output-tokens", "4",
        "--trigger", "manual",
    ])
    tasks13 = parse(ledger_n.read_text(encoding="utf-8")).get("task", []) if ledger_n.exists() else []
    numeric_id_ok = (
        code13 == 0
        and len(tasks13) == 1
        and tasks13[0].get("id") == "12345"
        and isinstance(tasks13[0].get("id"), str)
        and isinstance(tasks13[0].get("plan"), str)
        and tasks13[0].get("input_tokens") == 1
    )
    record("numeric_id_stays_string", numeric_id_ok, f"code={code13} tasks={tasks13!r}")

    # Case 14: nonnumeric_tokens_refused - a non-integer value on an
    # integer-typed key refuses loudly and writes nothing. Pre-fix,
    # --input-tokens nope appended input_tokens = "nope" as a TOML string
    # and reported success.
    ledger_nn = scratch / "nonnumeric.toml"
    _, err14, code14 = run_main([
        "--ledger", str(ledger_nn), "--type", "task",
        "--id", "t-bad", "--plan", "10-01",
        "--started-at", "2026-01-01T11:00:00Z", "--ended-at", "2026-01-01T11:10:00Z",
        "--input-tokens", "nope", "--cache-read-tokens", "2",
        "--cache-creation-tokens", "3", "--output-tokens", "4",
        "--trigger", "manual",
    ])
    nonnumeric_ok = (
        code14 == 1
        and "non-integer" in err14.lower()
        and "input_tokens" in err14
        and not ledger_nn.exists()
    )
    record("nonnumeric_tokens_refused", nonnumeric_ok, f"err={err14!r} code={code14}")

    # Case 15: control_chars_escaped_roundtrip - a value carrying a raw
    # newline round-trips through tomllib as the same string and cannot
    # inject a line into the ledger. Pre-fix, the newline landed raw and the
    # file became unparsable (or worse, parsed with injected keys).
    ledger_cc = scratch / "control.toml"
    evil = "safe\necho PWNED\ttab"
    _, _, code15 = run_main([
        "--ledger", str(ledger_cc), "--type", "task",
        "--id", evil, "--plan", "10-01",
        "--started-at", "2026-01-01T12:00:00Z", "--ended-at", "2026-01-01T12:10:00Z",
        "--input-tokens", "1", "--cache-read-tokens", "2",
        "--cache-creation-tokens", "3", "--output-tokens", "4",
        "--trigger", "manual",
    ])
    parsed15 = parse(ledger_cc.read_text(encoding="utf-8")) if ledger_cc.exists() else {}
    tasks15 = parsed15.get("task", [])
    control_ok = (
        code15 == 0
        and len(tasks15) == 1
        and tasks15[0].get("id") == evil
    )
    record("control_chars_escaped_roundtrip", control_ok, f"code={code15} tasks={tasks15!r}")

    # Case 16: symlink_refused - a ledger path whose final component is a
    # symlink refuses loudly, writes nothing, and leaves the target
    # untouched (the hook-reachable writer must not follow a
    # project-controlled link outside the project).
    target16 = scratch / "innocent-target.toml"
    target16.write_text("# innocent\n", encoding="utf-8")
    link16 = scratch / "sneaky-link.toml"
    os.symlink(target16, link16)
    _, err16, code16 = run_main([
        "--ledger", str(link16), "--type", "segment",
        "--id", "sym-1", "--started-at", "2026-01-01T13:00:00Z",
        "--ended-at", "2026-01-01T13:10:00Z", "--baseline-tokens", "1",
        "--reprime-tokens", "2", "--work-tokens", "3", "--trigger", "manual",
    ])
    symlink_ok = (
        code16 == 1
        and "REFUSED" in err16
        and target16.read_text(encoding="utf-8") == "# innocent\n"
    )
    record("symlink_refused", symlink_ok, f"err={err16!r} code={code16}")

    # Case 17: fifo_refused - a FIFO at the ledger path refuses loudly
    # without hanging (O_NONBLOCK on open; ENXIO with no reader, S_ISREG
    # check if a reader exists).
    fifo17 = scratch / "fifo.toml"
    os.mkfifo(fifo17)
    _, err17, code17 = run_main([
        "--ledger", str(fifo17), "--type", "segment",
        "--id", "fifo-1", "--started-at", "2026-01-01T14:00:00Z",
        "--ended-at", "2026-01-01T14:10:00Z", "--baseline-tokens", "1",
        "--reprime-tokens", "2", "--work-tokens", "3", "--trigger", "manual",
    ])
    fifo_ok = code17 == 1 and "REFUSED" in err17
    record("fifo_refused", fifo_ok, f"err={err17!r} code={code17}")

    # Case 18 (V1.3 review i2): noncanonical_integers_refused - "01" (a
    # leading-zero integer tomllib rejects) and Unicode digits (isdigit-true
    # but not valid TOML) both refuse loudly and write nothing. Pre-fix,
    # str.isdigit() let both through bare and the writer reported success on
    # an unparsable ledger.
    ledger_nc = scratch / "noncanonical.toml"
    base18 = [
        "--ledger", str(ledger_nc), "--type", "task",
        "--id", "t-nc", "--plan", "10-01",
        "--started-at", "2026-01-01T15:00:00Z", "--ended-at", "2026-01-01T15:10:00Z",
        "--cache-read-tokens", "2", "--cache-creation-tokens", "3",
        "--output-tokens", "4", "--trigger", "manual",
    ]
    _, err18a, code18a = run_main(base18 + ["--input-tokens", "01"])
    _, err18b, code18b = run_main(base18 + ["--input-tokens", "١٢٣"])
    noncanonical_ok = (
        code18a == 1 and "input_tokens" in err18a
        and code18b == 1 and "input_tokens" in err18b
        and not ledger_nc.exists()
    )
    record(
        "noncanonical_integers_refused",
        noncanonical_ok,
        f"a=({code18a}, {err18a!r}) b=({code18b}, {err18b!r})",
    )

    shutil.rmtree(scratch, ignore_errors=True)

    all_pass = all(condition for _, condition in results)
    print(f"SELF-TEST TOTAL: {sum(1 for _, c in results if c)}/{len(results)} PASS")
    return 0 if all_pass else 1


def main(argv=None):
    args_list = sys.argv[1:] if argv is None else list(argv)
    if "--self-test" in args_list:
        return self_test()
    parser = argparse.ArgumentParser(
        description="Append one [[segment]] or [[review]] entry to a ledger.toml."
    )
    parser.add_argument(
        "--ledger",
        default=".paul/ledger.toml",
        help="Path to ledger.toml (created with the template header if missing)",
    )
    parser.add_argument(
        "--type", required=True, choices=sorted(SCHEMAS), help="Record type to append"
    )

    # Shared + segment fields
    parser.add_argument("--id")
    parser.add_argument("--started-at")
    parser.add_argument("--ended-at")
    parser.add_argument("--baseline-tokens")
    parser.add_argument("--reprime-tokens")
    parser.add_argument("--work-tokens")
    parser.add_argument("--trigger")

    # Review fields
    parser.add_argument("--scope")
    parser.add_argument("--occurred-at")
    parser.add_argument("--findings-total")
    parser.add_argument("--findings-high")
    parser.add_argument("--iteration-count")
    parser.add_argument("--verdict")

    # Task fields (Ledger v2 cache split)
    parser.add_argument("--plan")
    parser.add_argument("--input-tokens")
    parser.add_argument("--cache-read-tokens")
    parser.add_argument("--cache-creation-tokens")
    parser.add_argument("--output-tokens")

    # Optional fields (written only when passed)
    parser.add_argument("--review-tokens")

    args = parser.parse_args(args_list)

    values = {
        "id": args.id,
        "started_at": args.started_at,
        "ended_at": args.ended_at,
        "baseline_tokens": args.baseline_tokens,
        "reprime_tokens": args.reprime_tokens,
        "work_tokens": args.work_tokens,
        "trigger": args.trigger,
        "scope": args.scope,
        "occurred_at": args.occurred_at,
        "findings_total": args.findings_total,
        "findings_high": args.findings_high,
        "iteration_count": args.iteration_count,
        "verdict": args.verdict,
        "plan": args.plan,
        "input_tokens": args.input_tokens,
        "cache_read_tokens": args.cache_read_tokens,
        "cache_creation_tokens": args.cache_creation_tokens,
        "output_tokens": args.output_tokens,
        "review_tokens": args.review_tokens,
    }

    schema = SCHEMAS[args.type]
    required = schema["required"]
    # Missing (flag never passed) and empty (flag passed with "" or
    # whitespace) are different operator errors: conflating them sends the
    # caller hunting for a typo in the flag name instead of the empty value.
    # Both refuse to write. An optional key is never missing, but passing
    # one with an empty value is the same operator error and also refuses.
    missing = [key for key in required if values.get(key) is None]
    empty = [
        key
        for key in required
        if values.get(key) is not None and str(values[key]).strip() == ""
    ]
    empty_optional = [
        key
        for key in schema["optional"]
        if values.get(key) is not None and str(values[key]).strip() == ""
    ]
    if missing or empty or empty_optional:
        if missing:
            print(
                f"ERROR: missing required keys for {args.type}: {', '.join(missing)}",
                file=sys.stderr,
            )
        if empty:
            print(
                f"ERROR: empty values for required keys for {args.type}: {', '.join(empty)}",
                file=sys.stderr,
            )
        if empty_optional:
            print(
                f"ERROR: empty values for optional keys for {args.type}: {', '.join(empty_optional)}",
                file=sys.stderr,
            )
        return 1

    # V1.3 review F8: integer-typed keys must actually be non-negative
    # integers. A string smuggled into a count column would parse as a TOML
    # string and silently corrupt every downstream sum.
    non_numeric = [
        key
        for key in schema["required"] + schema["optional"]
        if key in INT_KEYS
        and values.get(key) is not None
        and not is_canonical_int(str(values[key]))
    ]
    if non_numeric:
        print(
            f"ERROR: non-integer values for integer keys for {args.type}: "
            f"{', '.join(non_numeric)}; nothing written",
            file=sys.stderr,
        )
        return 1

    record = build_record(args.type, values)

    ledger_path = Path(args.ledger)
    ledger_path.parent.mkdir(parents=True, exist_ok=True)

    # V1.3 review F7: refuse symlinks (O_NOFOLLOW on the final component),
    # FIFOs, and device nodes. O_NONBLOCK keeps a reader-less FIFO from
    # hanging the open; a FIFO with a reader is caught by the S_ISREG check
    # on the opened fd.
    open_flags = (
        os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NONBLOCK
        | getattr(os, "O_NOFOLLOW", 0)
    )
    try:
        fd = os.open(ledger_path, open_flags, 0o644)
    except OSError as exc:
        print(
            f"ERROR: LEDGER PATH REFUSED: cannot open {ledger_path} for append "
            f"({exc.__class__.__name__}: {exc}); nothing written",
            file=sys.stderr,
        )
        return 1
    if not stat_module.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        print(
            f"ERROR: LEDGER PATH REFUSED: {ledger_path} is not a regular file; "
            "nothing written",
            file=sys.stderr,
        )
        return 1

    with os.fdopen(fd, "a", encoding="utf-8") as fh:
        # 10-03: concurrent writers are real once the capture hook is wired,
        # and three of the four callers are prose-instructed Bash lines that
        # cannot wrap their own locking (macOS ships no flock(1) CLI), so
        # the lock lives here in the writer, on the ledger fd itself.
        for _ in range(LOCK_ATTEMPTS):
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                time.sleep(LOCK_INTERVAL_S)
        else:
            print(
                f"ERROR: LEDGER LOCK TIMEOUT: {ledger_path} still locked "
                f"after {LOCK_ATTEMPTS * LOCK_INTERVAL_S:.0f}s; "
                "nothing written",
                file=sys.stderr,
            )
            return 1
        # Header decision lives under the lock: fstat the locked fd, build
        # one payload (header if the file is empty, blank line, record),
        # issue one write. The lock releases when the fd closes.
        write_header = os.fstat(fh.fileno()).st_size == 0
        payload = (HEADER if write_header else "") + "\n" + record
        fh.write(payload)
        fh.flush()

    print(f"OK: appended [[{args.type}]] id={values['id']} to {ledger_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
