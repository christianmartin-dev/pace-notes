#!/usr/bin/env python3
"""Deterministic gate runner — the per-task Qualify layer.

Reads [[gate]] entries from a project's pace.toml (see
@engine/templates/pace.toml for the schema: name, run, required, and
optional expect_exit), runs each gate command, and maps the results to the
PDS status vocabulary (DONE | DONE_WITH_CONCERNS | NEEDS_CONTEXT | BLOCKED —
see @forge/references/done-when-format.md). Consumed by
@engine/workflows/verify-work.md's deterministic layer.

A gate passes when its exit code equals expect_exit (default 0). Negative
tests — contracts whose correct behavior is a non-zero exit, like a
validation gate that must reject bad input with exit 1 — set expect_exit
accordingly instead of weakening the tool under test. Commands run under
bash (not sh) so done_when Check lines using process substitution
(`diff <(...) ...`) execute verbatim.

Stdlib-only, no third-party imports. Mapping is deterministic and total:

  all gates pass                        -> DONE                 exit 0
  only non-required gates fail          -> DONE_WITH_CONCERNS    exit 0
  any required gate fails               -> BLOCKED               exit 1
  no [[gate]] entries, unparseable
  pace.toml, or a gate command not
  found                                 -> NEEDS_CONTEXT          exit 2

NEEDS_CONTEXT never resolves to a silent pass.

A command-not-found gate (exit 127, CMD_NOT_FOUND_EXIT below) always maps to
NEEDS_CONTEXT and takes precedence over BLOCKED even when other required
gates fail in the same run, because an unrunnable gate makes the verdict
unknowable rather than failed.
"""
import argparse
import io
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from contextlib import redirect_stdout
from pathlib import Path

TAIL_LINES = 20
CMD_NOT_FOUND_EXIT = 127

EXIT_DONE = 0
EXIT_BLOCKED = 1
EXIT_NEEDS_CONTEXT = 2


def load_gates(manifest_path: Path):
    """Return (gates, error). error is a NEEDS_CONTEXT reason, or None."""
    if not manifest_path.exists():
        # WHERE-I-LOOKED, in full: a wrong-cwd run with the relative default
        # must be diagnosable from this line alone, never a bare relative
        # path that reads the same from every directory.
        return None, (
            f"pace.toml not found at {manifest_path.absolute()} "
            f"(cwd: {Path.cwd()}; pass --manifest an absolute path)"
        )

    try:
        data = tomllib.loads(manifest_path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        return None, f"unparseable pace.toml: {exc}"

    gates = data.get("gate", [])
    if not gates:
        return None, "no [[gate]] entries in manifest"

    for entry in gates:
        missing = [key for key in ("name", "run", "required") if key not in entry]
        if missing:
            return None, f"gate entry missing keys: {', '.join(missing)}"
        if not isinstance(entry["required"], bool):
            # A malformed required flag must never silently demote a
            # load-bearing gate to optional.
            return None, f"gate '{entry['name']}': required must be true or false"
        expect = entry.get("expect_exit", 0)
        if not isinstance(expect, int) or isinstance(expect, bool):
            return None, f"gate '{entry['name']}': expect_exit must be an integer"

    return gates, None


def run_gate(entry):
    name = entry["name"]
    cmd = entry["run"]
    expect = entry.get("expect_exit", 0)
    try:
        proc = subprocess.run(
            cmd,
            shell=True,
            executable="/bin/bash",
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        exit_code = proc.returncode
        output = proc.stdout or ""
    except OSError as exc:
        # The shell itself could not be launched — treat like command-not-found.
        exit_code = CMD_NOT_FOUND_EXIT
        output = str(exc)

    return {
        "name": name,
        "required": bool(entry["required"]),
        "exit_code": exit_code,
        "passed": exit_code == expect,
        "not_found": exit_code == CMD_NOT_FOUND_EXIT and expect != CMD_NOT_FOUND_EXIT,
        "tail": output.splitlines()[-TAIL_LINES:],
    }


# --- self-test ---------------------------------------------------------------


def self_test() -> int:
    results = []

    def record(name: str, condition: bool, detail: str = ""):
        results.append((name, condition))
        word = "PASS" if condition else "FAIL"
        suffix = f" ({detail})" if detail and not condition else ""
        print(f"SELF-TEST {name}: {word}{suffix}")

    def run_main(argv) -> tuple[str, int]:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(argv)
        return buf.getvalue(), code

    # Case 1 (BQ-13b): wrong_cwd_names_location — running with the default
    # relative --manifest from a directory with no manifest must say WHERE it
    # looked (absolute path + cwd), never a bare relative path. NEEDS_CONTEXT
    # from the wrong cwd was previously indistinguishable from a genuinely
    # missing manifest.
    scratch = Path(tempfile.mkdtemp(prefix="gate-runner-selftest-"))
    old_cwd = os.getcwd()
    try:
        os.chdir(scratch)
        looked_at = str(Path.cwd() / ".pace" / "pace.toml")
        out, code = run_main([])
    finally:
        os.chdir(old_cwd)
    shutil.rmtree(scratch, ignore_errors=True)
    wrong_cwd_ok = (
        code == EXIT_NEEDS_CONTEXT
        and "STATUS: NEEDS_CONTEXT" in out
        and looked_at in out
        and "cwd:" in out
    )
    record("wrong_cwd_names_location", wrong_cwd_ok, f"out={out!r} code={code}")

    # Case 2: normal_done — a manifest with one passing gate maps to DONE.
    scratch = Path(tempfile.mkdtemp(prefix="gate-runner-selftest-"))
    manifest = scratch / "pace.toml"
    manifest.write_text(
        '[[gate]]\nname = "always-passes"\nrun = "true"\nrequired = true\n',
        encoding="utf-8",
    )
    out2, code2 = run_main(["--manifest", str(manifest)])
    record(
        "normal_done",
        code2 == EXIT_DONE and "STATUS: DONE" in out2,
        f"out={out2!r} code={code2}",
    )

    # Case 3: required_fail_blocked — a failing required gate maps to BLOCKED.
    manifest.write_text(
        '[[gate]]\nname = "always-fails"\nrun = "false"\nrequired = true\n',
        encoding="utf-8",
    )
    out3, code3 = run_main(["--manifest", str(manifest)])
    record(
        "required_fail_blocked",
        code3 == EXIT_BLOCKED and "STATUS: BLOCKED" in out3,
        f"out={out3!r} code={code3}",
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
        description="Run [[gate]] commands from a pace.toml manifest and print a STATUS line."
    )
    parser.add_argument(
        "--manifest",
        default=".pace/pace.toml",
        help="Path to pace.toml (default: .pace/pace.toml)",
    )
    args = parser.parse_args(args_list)

    manifest_path = Path(args.manifest)
    gates, error = load_gates(manifest_path)

    if error is not None:
        print(f"NEEDS_CONTEXT: {error}")
        print("STATUS: NEEDS_CONTEXT")
        return EXIT_NEEDS_CONTEXT

    results = [run_gate(entry) for entry in gates]

    for result in results:
        word = "PASS" if result["passed"] else "FAIL"
        print(f"GATE {result['name']} {word} exit={result['exit_code']}")
        if not result["passed"]:
            for line in result["tail"]:
                print(f"  | {line}")

    if any(result["not_found"] for result in results):
        print("STATUS: NEEDS_CONTEXT")
        return EXIT_NEEDS_CONTEXT

    failed_required = [r for r in results if r["required"] and not r["passed"]]
    failed_optional = [r for r in results if not r["required"] and not r["passed"]]

    if failed_required:
        print("STATUS: BLOCKED")
        return EXIT_BLOCKED

    if failed_optional:
        print("STATUS: DONE_WITH_CONCERNS")
        return EXIT_DONE

    print("STATUS: DONE")
    return EXIT_DONE


if __name__ == "__main__":
    raise SystemExit(main())
