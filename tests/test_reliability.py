"""Regression tests for launcher and failure-handling paths."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from notebooklm_study_cli.backend import NotebookLMBackend
from notebooklm_study_cli.config import load_config
from notebooklm_study_cli.main import build_parser
from notebooklm_study_cli.workflow import StudyWorkflow


PROJECT_DIR = Path(__file__).resolve().parents[1]
WRAPPER = PROJECT_DIR / "notebooklm-study"


class ReliabilityTests(unittest.TestCase):
    def test_wrapper_starts_outside_project_without_editable_install(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            work_dir = root / "unrelated-folder"
            work_dir.mkdir()
            clean_venv = root / ".venv"
            environment = {
                "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
                "NOTEBOOKLM_STUDY_VENV": str(clean_venv),
            }
            completed = subprocess.run(
                [str(WRAPPER), "--version"],
                cwd=work_dir,
                env=environment,
                capture_output=True,
                text=True,
                timeout=60,
            )
            site_packages = next((clean_venv / "lib").glob("python*/site-packages"))
            editable_files = list(site_packages.glob("__editable__*notebooklm*"))

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stdout.strip(), "notebooklm-study 0.3.0")
        self.assertEqual(editable_files, [])

    def test_invalid_config_reports_its_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            config_path = Path(tmpdir) / "config.json"
            config_path.write_text("{broken", encoding="utf-8")
            with patch.dict(os.environ, {"NOTEBOOKLM_STUDY_HOME": tmpdir}):
                with self.assertRaisesRegex(ValueError, str(config_path)):
                    load_config()

    def test_timeouts_and_retries_reject_invalid_values(self) -> None:
        parser = build_parser()
        with self.assertRaises(SystemExit):
            parser.parse_args(
                [
                    "generate",
                    "--notebook",
                    "nb-1",
                    "--output-dir",
                    "/tmp/out",
                    "--artifact-wait-timeout",
                    "0",
                ]
            )
        with self.assertRaises(SystemExit):
            parser.parse_args(
                [
                    "generate",
                    "--notebook",
                    "nb-1",
                    "--output-dir",
                    "/tmp/out",
                    "--retry",
                    "-1",
                ]
            )

    def test_removed_artifact_recovery_uses_the_requested_type(self) -> None:
        class FakeBackend:
            def __init__(self) -> None:
                self.listed_type: str | None = None

            def wait_for_artifact_status(self, *args: object, **kwargs: object) -> dict[str, str]:
                return {"artifact_id": "artifact-123", "status": "removed"}

            def list_artifacts(self, notebook_id: str, artifact_type: str) -> dict[str, object]:
                self.listed_type = artifact_type
                return {
                    "artifacts": [
                        {"id": "artifact-123", "status": "completed", "url": "https://example.test"}
                    ]
                }

        backend = FakeBackend()
        workflow = StudyWorkflow(backend)  # type: ignore[arg-type]
        with patch("notebooklm_study_cli.workflow.time.sleep"):
            result = workflow._wait_for_artifact(
                notebook_id="nb-1",
                artifact_type="audio",
                generation={"task_id": "artifact-123"},
                wait_timeout=10,
                wait_interval=1,
            )

        self.assertEqual(backend.listed_type, "audio")
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result["status"], "completed")

    @patch("notebooklm_study_cli.backend.subprocess.run")
    def test_flashcard_download_uses_json_receipt_and_selection_flags(self, run: MagicMock) -> None:
        run.return_value = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=json.dumps({"status": "downloaded", "output_path": "/tmp/cards.json"}),
            stderr="",
        )
        backend = NotebookLMBackend()

        result = backend.download_artifact(
            "flashcards",
            "nb-1",
            artifact_id="artifact-1",
            interactive_output_format="json",
        )

        command = run.call_args.args[0]
        self.assertIn("--json", command)
        self.assertIn("--force", command)
        self.assertIn("-a", command)
        self.assertEqual(result["status"], "downloaded")


if __name__ == "__main__":
    unittest.main()
