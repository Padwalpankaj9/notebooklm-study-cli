"""Small tests for local preset and transcript logic."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from typing import Any

from notebooklm_study_cli.config import BOOK_DECK_PRESET_NAME, DEFAULT_PRESET_NAME, load_config, resolve_preset, upsert_preset
from notebooklm_study_cli.main import build_generation_overrides, build_parser
from notebooklm_study_cli.render import build_d2_from_mind_map, build_mermaid_from_mind_map
from notebooklm_study_cli.workflow import StudyWorkflow, collect_transcript_paths


class WorkflowTests(unittest.TestCase):
    def test_default_preset_includes_new_artifacts_pdf_deck_and_render_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            os.environ["NOTEBOOKLM_STUDY_HOME"] = tmpdir
            try:
                config = load_config()
                preset = resolve_preset(config, DEFAULT_PRESET_NAME, {})
            finally:
                os.environ.pop("NOTEBOOKLM_STUDY_HOME", None)

        artifacts = preset["artifacts"]
        self.assertEqual(preset["retry"], 2)
        self.assertTrue(artifacts["mind_map"]["render"])
        self.assertEqual(artifacts["mind_map"]["render_engine"], "d2")
        self.assertTrue(artifacts["mind_map"]["render_png"])
        self.assertTrue(artifacts["mind_map"]["render_svg"])
        self.assertEqual(artifacts["slide_deck"]["download_format"], "pdf")
        self.assertEqual(artifacts["infographic"]["style"], "auto")
        self.assertIn("report", artifacts)
        self.assertIn("flashcards", artifacts)
        self.assertIn("quiz", artifacts)
        self.assertIn("data_table", artifacts)

    def test_book_deck_preset_keeps_pdf_deck_and_turns_off_extra_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            os.environ["NOTEBOOKLM_STUDY_HOME"] = tmpdir
            try:
                config = load_config()
                preset = resolve_preset(config, BOOK_DECK_PRESET_NAME, {})
            finally:
                os.environ.pop("NOTEBOOKLM_STUDY_HOME", None)

        artifacts = preset["artifacts"]
        self.assertTrue(artifacts["slide_deck"]["enabled"])
        self.assertEqual(artifacts["slide_deck"]["download_format"], "pdf")
        self.assertFalse(artifacts["mind_map"]["enabled"])
        self.assertFalse(artifacts["video"]["enabled"])
        self.assertFalse(artifacts["audio"]["enabled"])

    def test_collect_transcript_paths_reads_files_and_folders(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            lecture = root / "lecture1.md"
            transcript = root / "lecture2.txt"
            noise = root / "image.png"
            lecture.write_text("week 1")
            transcript.write_text("week 2")
            noise.write_text("ignore me")

            paths = collect_transcript_paths(
                [str(lecture)],
                str(root),
                ["*.md", "*.txt"],
            )

            self.assertEqual(paths, [lecture.resolve(), transcript.resolve()])

    def test_resolve_preset_merges_saved_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            os.environ["NOTEBOOKLM_STUDY_HOME"] = tmpdir
            try:
                config = load_config()
                upsert_preset(
                    config,
                    "exam-review",
                    {
                        "artifacts": {
                            "video": {"enabled": True, "style": "anime"},
                            "audio": {"enabled": True, "length": "long"},
                        }
                    },
                )
                current = load_config()
                resolved = resolve_preset(current, "exam-review", {})
            finally:
                os.environ.pop("NOTEBOOKLM_STUDY_HOME", None)

            self.assertEqual(resolved["artifacts"]["video"]["style"], "anime")
            self.assertTrue(resolved["artifacts"]["audio"]["enabled"])
            self.assertEqual(resolved["artifacts"]["audio"]["length"], "long")
            self.assertIn(DEFAULT_PRESET_NAME, current["presets"])

    def test_build_generation_overrides_reads_deck_prompt_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            prompt_path = Path(tmpdir) / "deck-prompt.txt"
            prompt_path.write_text("Explain this book in simple steps.", encoding="utf-8")

            parser = build_parser()
            args = parser.parse_args(
                [
                    "generate",
                    "--notebook",
                    "nb-123",
                    "--output-dir",
                    str(Path(tmpdir) / "out"),
                    "--deck-description-file",
                    str(prompt_path),
                ]
            )

            overrides = build_generation_overrides(args)

        self.assertEqual(
            overrides["artifacts"]["slide_deck"]["description"],
            "Explain this book in simple steps.",
        )

    def test_build_generation_overrides_accepts_infographic_style(self) -> None:
        parser = build_parser()
        args = parser.parse_args(
            [
                "generate",
                "--notebook",
                "nb-123",
                "--output-dir",
                "/tmp/out",
                "--infographic-style",
                "professional",
            ]
        )

        overrides = build_generation_overrides(args)

        self.assertEqual(overrides["artifacts"]["infographic"]["style"], "professional")

    def test_ingest_course_adds_all_sources_before_waiting(self) -> None:
        class FakeBackend:
            def __init__(self) -> None:
                self.calls: list[str] = []

            def create_notebook(self, title: str) -> dict[str, str]:
                self.calls.append(f"create:{title}")
                return {"id": "nb-123", "title": title}

            def add_source(self, notebook_id: str, content: Path) -> dict[str, str]:
                self.calls.append(f"add:{content.name}")
                return {"id": f"src-{content.stem}", "title": content.name}

            def wait_for_source(
                self,
                notebook_id: str,
                source_id: str,
                timeout: int,
            ) -> dict[str, Any]:
                self.calls.append(f"wait:{source_id}")
                return {"source_id": source_id, "status": "ready"}

        backend = FakeBackend()
        workflow = StudyWorkflow(backend)  # type: ignore[arg-type]
        paths = [Path("/tmp/lecture-01.md"), Path("/tmp/lecture-02.md")]

        result = workflow.ingest_course(title="Course", transcript_paths=paths, wait_timeout=10)

        self.assertEqual(
            backend.calls,
            [
                "create:Course",
                "add:lecture-01.md",
                "add:lecture-02.md",
                "wait:src-lecture-01",
                "wait:src-lecture-02",
            ],
        )
        self.assertEqual(result["sources"][0]["wait"]["status"], "ready")

    def test_generate_bundle_starts_artifacts_before_waiting(self) -> None:
        class FakeBackend:
            def __init__(self) -> None:
                self.calls: list[str] = []

            def generate_slide_deck(self, notebook_id: str, **kwargs: Any) -> dict[str, str]:
                self.calls.append(f"generate:slide:{kwargs['wait']}")
                return {"task_id": "slide-1", "status": "pending"}

            def generate_video(self, notebook_id: str, **kwargs: Any) -> dict[str, str]:
                self.calls.append(f"generate:video:{kwargs['wait']}")
                return {"task_id": "video-1", "status": "pending"}

            def wait_for_artifact_status(
                self,
                notebook_id: str,
                artifact_id: str,
                *,
                timeout: int,
                interval: int,
            ) -> dict[str, str]:
                self.calls.append(f"wait:{artifact_id}")
                return {"artifact_id": artifact_id, "status": "completed"}

            def download_latest(
                self,
                artifact_type: str,
                notebook_id: str,
                output_dir: Path,
                **kwargs: Any,
            ) -> dict[str, str]:
                self.calls.append(f"download:{artifact_type}:{kwargs['artifact_id']}")
                return {"output_path": str(output_dir / f"{artifact_type}.out")}

        preset = {
            "language": "en",
            "retry": 0,
            "artifacts": {
                "slide_deck": {
                    "enabled": True,
                    "description": "Deck",
                    "format": "presenter",
                    "length": "short",
                    "download_format": "pdf",
                },
                "video": {
                    "enabled": True,
                    "description": "Video",
                    "format": "explainer",
                    "style": "whiteboard",
                },
            },
        }
        backend = FakeBackend()
        workflow = StudyWorkflow(backend)  # type: ignore[arg-type]

        with tempfile.TemporaryDirectory() as tmpdir:
            workflow.generate_bundle(
                notebook_id="nb-123",
                preset=preset,
                output_dir=Path(tmpdir),
                artifact_wait_timeout=10,
                artifact_wait_interval=1,
            )

        self.assertEqual(
            backend.calls,
            [
                "generate:slide:False",
                "generate:video:False",
                "wait:slide-1",
                "download:slide-deck:slide-1",
                "wait:video-1",
                "download:video:video-1",
            ],
        )

    def test_build_mermaid_from_mind_map_creates_edges(self) -> None:
        mermaid = build_mermaid_from_mind_map(
            {
                "name": "Root",
                "children": [
                    {"name": "Child A"},
                    {"name": "Child B", "children": [{"name": "Leaf"}]},
                ],
            }
        )

        self.assertIn("flowchart TD", mermaid)
        self.assertIn('["Root"]', mermaid)
        self.assertIn("-->", mermaid)
        self.assertIn('["Leaf"]', mermaid)

    def test_build_d2_from_mind_map_creates_edges(self) -> None:
        d2 = build_d2_from_mind_map(
            {
                "name": "Root",
                "children": [
                    {"name": "Child A"},
                    {"name": "Child B", "children": [{"name": "Leaf"}]},
                ],
            }
        )

        self.assertIn("direction: down", d2)
        self.assertIn('"Root"', d2)
        self.assertIn("->", d2)
        self.assertIn('"Leaf"', d2)


if __name__ == "__main__":
    unittest.main()
