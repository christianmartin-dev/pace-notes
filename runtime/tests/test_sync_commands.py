#!/usr/bin/env python3
"""Focused probes for runtime/scripts/sync-commands."""

import contextlib
import importlib.util
import io
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPO_ROOT / "runtime" / "scripts" / "sync-commands"


def load_sync_commands():
    loader = SourceFileLoader("sync_commands", str(SCRIPT_PATH))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


sync_commands = load_sync_commands()


def provenance(filename: str) -> bytes:
    return (
        f"<!-- Source of truth: engine/commands/pace/{filename}. Edits land "
        "there, then runtime/scripts/sync-commands --install regenerates the "
        "machine tree; machine copies are never hand-edited. -->"
    ).encode("utf-8")


def run_main(argv):
    stdout = io.StringIO()
    stderr = io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = sync_commands.main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


class SyncCommandsTestCase(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.scratch = Path(self.temporary_directory.name)
        self.source = self.scratch / "source"
        self.dest_root = self.scratch / "commands"
        self.source.mkdir()
        self.dest_root.mkdir()

        alpha = (
            b"---\n"
            b"name: pace:alpha\n"
            b'description: "Use /pace:beta instead"\n'
            b"---\n"
            + provenance("alpha.md")
            + b"\n\nCall /pace:beta, then /pace:alpha.\n"
        )
        audit = (
            b"---\r\n"
            b"name: pace:audit\r\n"
            b"---\r\n"
            + provenance("audit.md")
            + b"\r\n\r\nRun /pace:audit.\r\n"
        )
        (self.source / "alpha.md").write_bytes(alpha)
        (self.source / "audit.md").write_bytes(audit)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def argv(self, mode: str):
        return [
            mode,
            "--source",
            str(self.source),
            "--dest-root",
            str(self.dest_root),
        ]

    def install(self):
        code, stdout, stderr = run_main(self.argv("--install"))
        self.assertEqual(code, 0, stderr)
        self.assertEqual(stderr, "")
        return stdout


class InstallAndCheckProbeTest(SyncCommandsTestCase):
    def test_install_then_check_round_trip_is_clean(self):
        self.install()

        code, stdout, stderr = run_main(self.argv("--check"))

        self.assertEqual(code, 0, stderr)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")
        self.assertEqual(
            (self.dest_root / "pace" / "alpha.md").read_bytes(),
            (self.source / "alpha.md").read_bytes(),
        )
        self.assertFalse((self.dest_root / "paul").exists())

    def test_seeded_one_byte_drift_is_named_exactly(self):
        self.install()
        drifted = self.dest_root / "pace" / "alpha.md"
        drifted.write_bytes(drifted.read_bytes() + b"x")

        code, stdout, stderr = run_main(self.argv("--check"))

        self.assertEqual(code, 1)
        self.assertEqual(stdout.splitlines(), [f"DRIFT {drifted}"])
        self.assertEqual(stderr, "")

    def test_missing_and_extra_pace_files_are_both_named(self):
        self.install()
        missing = self.dest_root / "pace" / "audit.md"
        extra = self.dest_root / "pace" / "extra.md"
        missing.unlink()
        extra.write_bytes(b"extra\n")

        code, stdout, stderr = run_main(self.argv("--check"))

        self.assertEqual(code, 1)
        self.assertEqual(
            stdout.splitlines(),
            [f"MISSING {missing}", f"EXTRA {extra}"],
        )
        self.assertEqual(stderr, "")

    def test_install_removes_pace_file_without_source_counterpart(self):
        self.install()
        stale = self.dest_root / "pace" / "stale.md"
        nested_stale = self.dest_root / "pace" / "nested" / "stale.md"
        stale.write_bytes(b"stale\n")
        nested_stale.parent.mkdir()
        nested_stale.write_bytes(b"stale\n")

        code, stdout, stderr = run_main(self.argv("--install"))

        self.assertEqual(code, 0, stderr)
        self.assertEqual(
            stdout.splitlines(),
            [f"REMOVE {nested_stale}", f"REMOVE {stale}"],
        )
        self.assertFalse(stale.exists())
        self.assertFalse(nested_stale.exists())

    def test_second_install_invokes_no_copy_or_write_entry_point(self):
        self.install()

        with mock.patch.object(sync_commands, "copy_file") as copy_file:
            with mock.patch.object(sync_commands, "write_file") as write_file:
                code, stdout, stderr = run_main(self.argv("--install"))

        self.assertEqual(code, 0, stderr)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")
        copy_file.assert_not_called()
        write_file.assert_not_called()

    def test_install_sweeps_leftover_paul_tree(self):
        self.install()
        legacy = self.dest_root / "paul" / "alpha.md"
        nested = self.dest_root / "paul" / "nested" / "beta.md"
        legacy.parent.mkdir(parents=True, exist_ok=True)
        legacy.write_bytes(b"legacy\n")
        nested.parent.mkdir(parents=True, exist_ok=True)
        nested.write_bytes(b"legacy\n")

        code, stdout, stderr = run_main(self.argv("--install"))

        self.assertEqual(code, 0, stderr)
        self.assertEqual(
            stdout.splitlines(),
            [f"REMOVE {legacy}", f"REMOVE {nested}"],
        )
        self.assertEqual(stderr, "")
        self.assertFalse(legacy.exists())
        self.assertFalse(nested.exists())
        self.assertTrue((self.dest_root / "pace" / "alpha.md").is_file())

    def test_check_names_leftover_paul_tree_as_extra(self):
        self.install()
        legacy = self.dest_root / "paul" / "alpha.md"
        legacy.parent.mkdir(parents=True, exist_ok=True)
        legacy.write_bytes(b"legacy\n")

        code, stdout, stderr = run_main(self.argv("--check"))

        self.assertEqual(code, 1)
        self.assertEqual(stdout.splitlines(), [f"EXTRA {legacy}"])
        self.assertEqual(stderr, "")

    def test_install_does_not_follow_symlink_legacy_root_into_pace(self):
        # A legacy paul root that is a SYMLINK to the freshly installed pace
        # tree must be unlinked as a symlink; following it would delete the
        # pace files it points at. This is the P1 regression guard.
        self.install()
        legacy = self.dest_root / "paul"
        legacy.symlink_to(self.dest_root / "pace", target_is_directory=True)

        code, stdout, stderr = run_main(self.argv("--install"))

        self.assertEqual(code, 0, stderr)
        self.assertEqual(stdout.splitlines(), [f"REMOVE {legacy}"])
        self.assertEqual(stderr, "")
        # The symlink is gone; its target pace tree is untouched.
        self.assertFalse(legacy.is_symlink())
        self.assertFalse(legacy.exists())
        self.assertTrue((self.dest_root / "pace" / "alpha.md").is_file())
        self.assertTrue((self.dest_root / "pace" / "audit.md").is_file())
        self.assertEqual(
            (self.dest_root / "pace" / "alpha.md").read_bytes(),
            (self.source / "alpha.md").read_bytes(),
        )
        self.assertEqual(
            (self.dest_root / "pace" / "audit.md").read_bytes(),
            (self.source / "audit.md").read_bytes(),
        )

    def test_check_names_symlink_legacy_root_without_following(self):
        self.install()
        legacy = self.dest_root / "paul"
        legacy.symlink_to(self.dest_root / "pace", target_is_directory=True)

        code, stdout, stderr = run_main(self.argv("--check"))

        self.assertEqual(code, 1)
        self.assertEqual(stdout.splitlines(), [f"EXTRA {legacy}"])
        self.assertEqual(stderr, "")
        # Check never mutates; the pace tree survives.
        self.assertTrue(legacy.is_symlink())
        self.assertTrue((self.dest_root / "pace" / "alpha.md").is_file())

    def test_install_removes_empty_legacy_root_dir(self):
        self.install()
        legacy = self.dest_root / "paul"
        legacy.mkdir()

        code, stdout, stderr = run_main(self.argv("--install"))

        self.assertEqual(code, 0, stderr)
        self.assertEqual(stdout.splitlines(), [f"REMOVE {legacy}"])
        self.assertEqual(stderr, "")
        self.assertFalse(legacy.exists())

    def test_check_names_empty_legacy_root_dir_as_extra(self):
        self.install()
        legacy = self.dest_root / "paul"
        legacy.mkdir()

        code, stdout, stderr = run_main(self.argv("--check"))

        self.assertEqual(code, 1)
        self.assertEqual(stdout.splitlines(), [f"EXTRA {legacy}"])
        self.assertEqual(stderr, "")
        self.assertTrue(legacy.is_dir())

    def test_install_removes_regular_file_legacy_root(self):
        self.install()
        legacy = self.dest_root / "paul"
        legacy.write_bytes(b"stale root file\n")

        code, stdout, stderr = run_main(self.argv("--install"))

        self.assertEqual(code, 0, stderr)
        self.assertEqual(stdout.splitlines(), [f"REMOVE {legacy}"])
        self.assertEqual(stderr, "")
        self.assertFalse(legacy.exists())

    def test_check_names_regular_file_legacy_root_as_extra(self):
        self.install()
        legacy = self.dest_root / "paul"
        legacy.write_bytes(b"stale root file\n")

        code, stdout, stderr = run_main(self.argv("--check"))

        self.assertEqual(code, 1)
        self.assertEqual(stdout.splitlines(), [f"EXTRA {legacy}"])
        self.assertEqual(stderr, "")
        self.assertTrue(legacy.is_file())

    def test_install_removes_broken_symlink_legacy_root(self):
        self.install()
        legacy = self.dest_root / "paul"
        legacy.symlink_to(self.dest_root / "absent-target", target_is_directory=True)
        self.assertTrue(legacy.is_symlink())
        self.assertFalse(legacy.exists())

        code, stdout, stderr = run_main(self.argv("--install"))

        self.assertEqual(code, 0, stderr)
        self.assertEqual(stdout.splitlines(), [f"REMOVE {legacy}"])
        self.assertEqual(stderr, "")
        self.assertFalse(legacy.is_symlink())

    def test_check_names_broken_symlink_legacy_root_as_extra(self):
        self.install()
        legacy = self.dest_root / "paul"
        legacy.symlink_to(self.dest_root / "absent-target", target_is_directory=True)

        code, stdout, stderr = run_main(self.argv("--check"))

        self.assertEqual(code, 1)
        self.assertEqual(stdout.splitlines(), [f"EXTRA {legacy}"])
        self.assertEqual(stderr, "")
        self.assertTrue(legacy.is_symlink())


class PreconditionProbeTest(SyncCommandsTestCase):
    def test_absent_source_tree_exits_two_with_needs_context(self):
        missing_source = self.scratch / "missing-source"

        code, stdout, stderr = run_main(
            [
                "--check",
                "--source",
                str(missing_source),
                "--dest-root",
                str(self.dest_root),
            ]
        )

        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertIn("NEEDS_CONTEXT", stderr)
        self.assertIn(str(missing_source), stderr)

    def test_absent_machine_commands_dir_exits_two_with_needs_context(self):
        missing_dest = self.scratch / "missing-commands"

        code, stdout, stderr = run_main(
            [
                "--install",
                "--source",
                str(self.source),
                "--dest-root",
                str(missing_dest),
            ]
        )

        self.assertEqual(code, 2)
        self.assertEqual(stdout, "")
        self.assertIn("NEEDS_CONTEXT", stderr)
        self.assertIn(str(missing_dest), stderr)


if __name__ == "__main__":
    unittest.main()
