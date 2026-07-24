#!/usr/bin/env python3
"""Focused probes for the repository-local behavior in runtime/scripts/pds-run."""

import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPO_ROOT / "runtime" / "scripts" / "pds-run"


def load_pds_run():
    loader = SourceFileLoader("pds_run", str(SCRIPT_PATH))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


pds_run = load_pds_run()


def write_fixture_project(root: Path, *, name: str = "Fixture Project") -> Path:
    pace_dir = root / ".pace"
    pace_dir.mkdir(parents=True)
    (pace_dir / "pace.json").write_text(
        json.dumps(
            {
                "name": name,
                "phase": {"number": 16},
                "loop": {"plan": "16-02", "position": "APPLY"},
                "milestone": {"status": "in_progress"},
            }
        ),
        encoding="utf-8",
    )
    (pace_dir / "STATE.md").write_text(
        "## Restartable Handoff\n\n"
        "**Current Goal:** Exercise the runtime wrapper.\n\n"
        "**Last Decision Gate:** The lane plan is approved.\n\n"
        "**Untouched Scope:** Unrelated files.\n\n"
        "**Off-limits Areas:** Other lanes.\n\n"
        "**Uncertainties/Risks:** None recorded.\n\n"
        "**One Safe Next Action:** Run the fixture segment.\n",
        encoding="utf-8",
    )
    return pace_dir


class PdsRunRepositoryPathsTest(unittest.TestCase):
    def test_workflow_for_every_position_uses_existing_repo_file(self):
        expected_names = {
            "IDLE": "plan-phase.md",
            "PLAN": "apply-phase.md",
            "APPLY": "apply-phase.md",
            "UNIFY": "unify-phase.md",
        }

        for position, name in expected_names.items():
            with self.subTest(position=position):
                expected = REPO_ROOT / "engine" / "workflows" / name
                actual = pds_run.workflow_for_position(
                    {"loop": {"position": position}}
                )
                self.assertEqual(actual, expected)
                self.assertTrue(actual.is_file())

    def test_workflow_for_unknown_or_missing_position_falls_back_to_plan(self):
        expected = REPO_ROOT / "engine" / "workflows" / "plan-phase.md"

        for pace_json in ({"loop": {"position": "UNKNOWN"}}, {"loop": {}}, {}):
            with self.subTest(pace_json=pace_json):
                actual = pds_run.workflow_for_position(pace_json)
                self.assertEqual(actual, expected)
                self.assertTrue(actual.is_file())

    def test_compose_add_dirs_deduplicates_and_preserves_order(self):
        engine_dir = REPO_ROOT / "engine"
        source_one = REPO_ROOT / "example-source-one"
        source_two = REPO_ROOT / "example-source-two"

        with tempfile.TemporaryDirectory() as temporary_dir:
            pace_dir = Path(temporary_dir)
            (pace_dir / "pace.toml").write_text(
                "[project]\n"
                "source_dirs = [\n"
                f'  "{REPO_ROOT}",\n'
                f'  "{source_one}",\n'
                f'  "{source_one}",\n'
                f'  "{source_two}",\n'
                "]\n",
                encoding="utf-8",
            )

            self.assertEqual(
                pds_run.compose_add_dirs(pace_dir),
                [
                    str(REPO_ROOT),
                    str(engine_dir),
                    str(source_one),
                    str(source_two),
                ],
            )

    def test_read_source_dirs_rejects_malformed_toml_loudly(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            pace_dir = Path(temporary_dir)
            (pace_dir / "pace.toml").write_text(
                "[project\nsource_dirs = []\n", encoding="utf-8"
            )
            stderr = io.StringIO()

            with contextlib.redirect_stderr(stderr):
                with self.assertRaises(SystemExit) as raised:
                    pds_run.read_source_dirs(pace_dir)

            self.assertEqual(raised.exception.code, 2)
            self.assertIn("NEEDS_CONTEXT", stderr.getvalue())
            self.assertIn("pace.toml", stderr.getvalue())


class PdsRunTargetIdentityTest(unittest.TestCase):
    def test_contract_and_composed_prompt_have_no_framework_authored_paul(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            pace_dir = write_fixture_project(root)
            pace_json, handoff = pds_run.read_active_contract(pace_dir)
            prompt = pds_run.compose_reprime_prompt(
                pace_json, handoff, "16-02-a", root.resolve()
            )

            self.assertNotIn("PAUL", prompt)
            self.assertNotIn("PAUL", pds_run.HEADLESS_CONTRACT)
            self.assertIn(
                "If the project state you read does not match the stated target, "
                "halt loudly naming both, and end the segment.",
                pds_run.HEADLESS_CONTRACT,
            )

    def test_live_segment_uses_target_root_as_child_cwd(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            temporary_root = Path(temporary_dir)
            target_root = temporary_root / "target"
            invoker_root = temporary_root / "invoker"
            pace_dir = write_fixture_project(target_root)
            invoker_root.mkdir()
            calls = []

            def capture_run(command, **kwargs):
                calls.append((command, kwargs))
                return SimpleNamespace(returncode=1)

            with (
                mock.patch.object(pds_run.Path, "cwd", return_value=invoker_root),
                mock.patch.object(pds_run, "governor_hook_configured", return_value=True),
                mock.patch.object(pds_run, "governor_armed_state", return_value=None),
                mock.patch.object(pds_run.subprocess, "run", side_effect=capture_run),
            ):
                result = pds_run.main(["--pace-dir", str(pace_dir), "--max-segments", "1"])

            self.assertEqual(result, 1)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][1].get("cwd"), str(target_root.resolve()))

    def test_dry_run_prints_pinned_target_cwd(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            temporary_root = Path(temporary_dir)
            target_root = temporary_root / "target"
            invoker_root = temporary_root / "invoker"
            pace_dir = write_fixture_project(target_root)
            invoker_root.mkdir()
            stdout = io.StringIO()

            with (
                mock.patch.object(pds_run.Path, "cwd", return_value=invoker_root),
                contextlib.redirect_stdout(stdout),
            ):
                result = pds_run.main(["--pace-dir", str(pace_dir), "--dry-run"])

            self.assertEqual(result, 0)
            self.assertIn(f"CWD: {target_root.resolve()}", stdout.getvalue())

    def test_governor_preflight_uses_target_root(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            temporary_root = Path(temporary_dir)
            target_root = temporary_root / "target"
            invoker_root = temporary_root / "invoker"
            pace_dir = write_fixture_project(target_root)
            invoker_root.mkdir()
            hook_roots = []
            state_roots = []

            def hook_configured(root):
                hook_roots.append(root)
                return True

            def armed_state(root):
                state_roots.append(root)
                return None

            with (
                mock.patch.object(pds_run.Path, "cwd", return_value=invoker_root),
                mock.patch.object(pds_run, "governor_hook_configured", side_effect=hook_configured),
                mock.patch.object(pds_run, "governor_armed_state", side_effect=armed_state),
                mock.patch.object(
                    pds_run.subprocess,
                    "run",
                    return_value=SimpleNamespace(returncode=1),
                ),
            ):
                result = pds_run.main(["--pace-dir", str(pace_dir), "--max-segments", "1"])

            self.assertEqual(result, 1)
            self.assertEqual(hook_roots, [target_root.resolve()])
            self.assertEqual(state_roots, [target_root.resolve()])

    def test_post_segment_checkpoint_marker_uses_target_root(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            temporary_root = Path(temporary_dir)
            target_root = temporary_root / "target"
            invoker_root = temporary_root / "invoker"
            pace_dir = write_fixture_project(target_root)
            (invoker_root / ".pace").mkdir(parents=True)
            states = iter(({"armed": True}, {"armed": False}))

            def complete_segment(command, **kwargs):
                pace_json = json.loads((pace_dir / "pace.json").read_text(encoding="utf-8"))
                pace_json["milestone"]["status"] = "complete"
                (pace_dir / "pace.json").write_text(json.dumps(pace_json), encoding="utf-8")
                return SimpleNamespace(returncode=0)

            with (
                mock.patch.object(pds_run.Path, "cwd", return_value=invoker_root),
                mock.patch.object(pds_run, "governor_hook_configured", return_value=True),
                mock.patch.object(pds_run, "governor_armed_state", side_effect=lambda root: next(states)),
                mock.patch.object(pds_run.subprocess, "run", side_effect=complete_segment),
            ):
                result = pds_run.main(["--pace-dir", str(pace_dir), "--max-segments", "1"])

            marker = pds_run.governor.CHECKPOINT_MARKER
            self.assertEqual(result, 0)
            self.assertTrue((target_root.resolve() / ".pace" / marker).is_file())
            self.assertFalse((invoker_root / ".pace" / marker).exists())

    def test_relative_source_dirs_resolve_from_target_root(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            temporary_root = Path(temporary_dir)
            target_root = temporary_root / "target"
            invoker_root = temporary_root / "invoker"
            pace_dir = write_fixture_project(target_root)
            source_dir = target_root / "src"
            source_dir.mkdir()
            invoker_root.mkdir()
            (pace_dir / "pace.toml").write_text(
                '[project]\nsource_dirs = ["src"]\n', encoding="utf-8"
            )
            calls = []

            def capture_run(command, **kwargs):
                calls.append((command, kwargs))
                return SimpleNamespace(returncode=1)

            with (
                mock.patch.object(pds_run.Path, "cwd", return_value=invoker_root),
                mock.patch.object(pds_run, "governor_hook_configured", return_value=True),
                mock.patch.object(pds_run, "governor_armed_state", return_value=None),
                mock.patch.object(pds_run.subprocess, "run", side_effect=capture_run),
            ):
                result = pds_run.main(["--pace-dir", str(pace_dir), "--max-segments", "1"])

            self.assertEqual(result, 1)
            self.assertEqual(len(calls), 1)
            self.assertIn(str(source_dir.resolve()), calls[0][0])

    def test_canonical_root_and_identity_appear_in_dry_run(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            target_root = Path(temporary_dir) / "target"
            pace_dir = write_fixture_project(target_root, name="Canonical Fixture")
            (target_root / "nested").mkdir()
            noncanonical_pace_dir = target_root / "nested" / ".." / pace_dir.name
            canonical_root = target_root.resolve()
            stdout = io.StringIO()

            with contextlib.redirect_stdout(stdout):
                result = pds_run.main(
                    ["--pace-dir", str(noncanonical_pace_dir), "--dry-run"]
                )

            output = stdout.getvalue()
            self.assertEqual(result, 0)
            self.assertIn(f"CWD: {canonical_root}", output)
            self.assertIn(f"TARGET: Canonical Fixture at {canonical_root}", output)
            self.assertIn(
                f"Target project: Canonical Fixture at {canonical_root}", output
            )


if __name__ == "__main__":
    unittest.main()
