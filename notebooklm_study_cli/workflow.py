"""Workflow helpers for transcript -> NotebookLM bundles."""

from __future__ import annotations

import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .backend import BackendError, ConfigureResult, NotebookLMBackend
from .render import render_mind_map_visual

DEFAULT_TRANSCRIPT_PATTERNS = ("*.md", "*.txt", "*.srt", "*.vtt", "*.pdf", "*.docx", "*.pptx")


def collect_transcript_paths(
    transcript_files: list[str] | None,
    transcript_dir: str | None,
    patterns: list[str] | None,
) -> list[Path]:
    """Collect transcripts from direct files and folders without duplicates."""
    discovered: dict[Path, Path] = {}

    for file_name in transcript_files or []:
        path = Path(file_name).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Transcript file not found: {path}")
        discovered[path] = path

    if transcript_dir:
        base_dir = Path(transcript_dir).expanduser().resolve()
        if not base_dir.is_dir():
            raise FileNotFoundError(f"Transcript directory not found: {base_dir}")

        # Scan with simple patterns so course folders can stay messy.
        for pattern in patterns or list(DEFAULT_TRANSCRIPT_PATTERNS):
            for match in sorted(base_dir.rglob(pattern)):
                if match.is_file():
                    discovered[match.resolve()] = match.resolve()

    ordered = sorted(discovered.values(), key=lambda item: str(item))
    if not ordered:
        raise FileNotFoundError("No transcript files were found")
    return ordered


class StudyWorkflow:
    """Higher-level course workflows built on top of notebooklm."""

    def __init__(self, backend: NotebookLMBackend) -> None:
        self.backend = backend

    def ingest_course(
        self,
        *,
        title: str,
        transcript_paths: list[Path],
        wait_timeout: int,
    ) -> dict[str, Any]:
        notebook = self.backend.create_notebook(title)
        notebook_id = notebook["id"]
        sources: list[dict[str, Any]] = []

        for transcript_path in transcript_paths:
            # Add all files first so NotebookLM can process them at the same time.
            source = self.backend.add_source(notebook_id, transcript_path)
            sources.append(
                {
                    "path": str(transcript_path),
                    "source": source,
                    "wait": None,
                }
            )

        for item in sources:
            item["wait"] = self.backend.wait_for_source(
                notebook_id,
                item["source"]["id"],
                timeout=wait_timeout,
            )

        return {
            "created_at": datetime.now(timezone.utc).isoformat(),
            "notebook": notebook,
            "sources": sources,
        }

    def configure_chat(self, notebook_id: str, preset: dict[str, Any]) -> ConfigureResult:
        if not any(
            [
                preset.get("chat_mode"),
                preset.get("persona"),
                preset.get("response_length"),
            ]
        ):
            return ConfigureResult(applied=False, message="No chat settings to apply")

        # Keep chat tuning separate so later Q&A feels like a study session.
        return self.backend.configure_chat(
            notebook_id,
            mode=preset.get("chat_mode"),
            persona=preset.get("persona"),
            response_length=preset.get("response_length"),
        )

    @staticmethod
    def _artifact_id_from_generation(payload: dict[str, Any]) -> str | None:
        # The backend usually returns task_id for newly generated artifacts.
        return (
            payload.get("task_id")
            or payload.get("artifact_id")
            or payload.get("id")
            or payload.get("artifact", {}).get("id")
        )

    def _wait_for_artifact(
        self,
        *,
        notebook_id: str,
        artifact_type: str,
        generation: dict[str, Any],
        wait_timeout: int,
        wait_interval: int,
    ) -> dict[str, Any] | None:
        artifact_id = self._artifact_id_from_generation(generation)
        if not artifact_id:
            return None
        wait = self.backend.wait_for_artifact_status(
            notebook_id,
            artifact_id,
            timeout=wait_timeout,
            interval=wait_interval,
        )
        # "removed" can fire while the server is still working (quota flaps or
        # list races; issue #1198 upstream). Re-check the artifact list a few
        # times before treating it as terminal so slow runs are not abandoned.
        if wait and wait.get("status") == "removed":
            for _ in range(5):
                time.sleep(60)
                try:
                    listing = self.backend.list_artifacts(notebook_id, artifact_type)
                except BackendError:
                    continue
                for row in listing.get("artifacts", []):
                    if str(row.get("id", "")).startswith(artifact_id[:8]):
                        if row.get("status") == "completed":
                            return {
                                "artifact_id": row.get("id"),
                                "status": "completed",
                                "recovered": True,
                                "url": row.get("url"),
                            }
                        break
            return wait
        return wait

    def _finish_artifact(
        self,
        *,
        notebook_id: str,
        artifact_type: str,
        generation: dict[str, Any],
        output_dir: Path,
        wait_timeout: int,
        wait_interval: int,
        download_kwargs: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        artifact_id = self._artifact_id_from_generation(generation)
        payload: dict[str, Any] = {"generation": generation}

        if not artifact_id:
            payload["wait"] = None
            payload["download"] = {
                "status": "skipped",
                "reason": f"{artifact_type} generation did not return an artifact ID",
            }
            return payload

        wait = self._wait_for_artifact(
            notebook_id=notebook_id,
            artifact_type=artifact_type,
            generation=generation,
            wait_timeout=wait_timeout,
            wait_interval=wait_interval,
        )
        payload["wait"] = wait
        if wait and wait.get("status") != "completed":
            payload["download"] = {
                "status": "skipped",
                "reason": f"{artifact_type} is not ready for download yet",
            }
            return payload

        payload["download"] = self.backend.download_latest(
            artifact_type,
            notebook_id,
            output_dir,
            artifact_id=artifact_id,
            **(download_kwargs or {}),
        )
        return payload

    def generate_bundle(
        self,
        *,
        notebook_id: str,
        preset: dict[str, Any],
        output_dir: Path,
        source_ids: list[str] | None = None,
        artifact_wait_timeout: int = 900,
        artifact_wait_interval: int = 10,
    ) -> dict[str, Any]:
        output_dir.mkdir(parents=True, exist_ok=True)
        artifacts: dict[str, Any] = {}
        language = preset.get("language")
        retry = preset.get("retry")
        artifact_settings = preset.get("artifacts", {})
        pending_artifacts: list[dict[str, Any]] = []

        if artifact_settings.get("mind_map", {}).get("enabled"):
            generation = self.backend.generate_mind_map(
                notebook_id,
                source_ids=source_ids,
                retry=retry,
            )
            download = self.backend.download_latest(
                "mind-map",
                notebook_id,
                output_dir / "mind-maps",
                artifact_id=self._artifact_id_from_generation(generation),
            )
            artifact_payload = {
                "generation": generation,
                "download": download,
            }
            if artifact_settings.get("mind_map", {}).get("render"):
                try:
                    render = render_mind_map_visual(
                        Path(download["output_path"]),
                        engine=artifact_settings["mind_map"].get("render_engine", "d2"),
                        render_png=artifact_settings["mind_map"].get("render_png", True),
                        render_svg=artifact_settings["mind_map"].get("render_svg", True),
                    )
                except (FileNotFoundError, subprocess.CalledProcessError, ValueError) as exc:
                    render = {"status": "skipped", "message": str(exc)}
                artifact_payload["render"] = render
            artifacts["mind_map"] = artifact_payload

        slide_settings = artifact_settings.get("slide_deck", {})
        if slide_settings.get("enabled"):
            generation = self.backend.generate_slide_deck(
                notebook_id,
                description=slide_settings.get("description"),
                slide_format=slide_settings.get("format"),
                length=slide_settings.get("length"),
                language=language,
                source_ids=source_ids,
                retry=retry,
                wait=False,
            )
            pending_artifacts.append(
                {
                    "key": "slide_deck",
                    "artifact_type": "slide-deck",
                    "generation": generation,
                    "output_dir": output_dir / "slide-decks",
                    "download_kwargs": {
                        "slide_download_format": slide_settings.get("download_format"),
                    },
                }
            )

        infographic_settings = artifact_settings.get("infographic", {})
        if infographic_settings.get("enabled"):
            generation = self.backend.generate_infographic(
                notebook_id,
                description=infographic_settings.get("description"),
                orientation=infographic_settings.get("orientation"),
                detail=infographic_settings.get("detail"),
                style=infographic_settings.get("style"),
                language=language,
                source_ids=source_ids,
                retry=retry,
                wait=False,
            )
            pending_artifacts.append(
                {
                    "key": "infographic",
                    "artifact_type": "infographic",
                    "generation": generation,
                    "output_dir": output_dir / "infographics",
                }
            )

        video_settings = artifact_settings.get("video", {})
        if video_settings.get("enabled"):
            generation = self.backend.generate_video(
                notebook_id,
                description=video_settings.get("description"),
                video_format=video_settings.get("format"),
                style=video_settings.get("style"),
                language=language,
                source_ids=source_ids,
                retry=retry,
                wait=False,
            )
            pending_artifacts.append(
                {
                    "key": "video",
                    "artifact_type": "video",
                    "generation": generation,
                    "output_dir": output_dir / "videos",
                }
            )

        audio_settings = artifact_settings.get("audio", {})
        if audio_settings.get("enabled"):
            generation = self.backend.generate_audio(
                notebook_id,
                description=audio_settings.get("description"),
                audio_format=audio_settings.get("format"),
                length=audio_settings.get("length"),
                language=language,
                source_ids=source_ids,
                retry=retry,
                wait=False,
            )
            pending_artifacts.append(
                {
                    "key": "audio",
                    "artifact_type": "audio",
                    "generation": generation,
                    "output_dir": output_dir / "audio",
                }
            )

        report_settings = artifact_settings.get("report", {})
        if report_settings.get("enabled"):
            generation = self.backend.generate_report(
                notebook_id,
                description=report_settings.get("description"),
                report_format=report_settings.get("format"),
                append_instructions=report_settings.get("append_instructions"),
                language=language,
                source_ids=source_ids,
                retry=retry,
                wait=False,
            )
            pending_artifacts.append(
                {
                    "key": "report",
                    "artifact_type": "report",
                    "generation": generation,
                    "output_dir": output_dir / "reports",
                }
            )

        flashcard_settings = artifact_settings.get("flashcards", {})
        if flashcard_settings.get("enabled"):
            generation = self.backend.generate_flashcards(
                notebook_id,
                description=flashcard_settings.get("description"),
                quantity=flashcard_settings.get("quantity"),
                difficulty=flashcard_settings.get("difficulty"),
                source_ids=source_ids,
                retry=retry,
                wait=False,
            )
            flashcard_format = flashcard_settings.get("download_format", "json")
            pending_artifacts.append(
                {
                    "key": "flashcards",
                    "artifact_type": "flashcards",
                    "generation": generation,
                    "output_dir": output_dir / "flashcards",
                    "download_kwargs": {
                        "interactive_output_format": flashcard_format,
                        "output_filename": f"flashcards.{flashcard_format}",
                    },
                }
            )

        quiz_settings = artifact_settings.get("quiz", {})
        if quiz_settings.get("enabled"):
            generation = self.backend.generate_quiz(
                notebook_id,
                description=quiz_settings.get("description"),
                quantity=quiz_settings.get("quantity"),
                difficulty=quiz_settings.get("difficulty"),
                source_ids=source_ids,
                retry=retry,
                wait=False,
            )
            quiz_format = quiz_settings.get("download_format", "json")
            pending_artifacts.append(
                {
                    "key": "quiz",
                    "artifact_type": "quiz",
                    "generation": generation,
                    "output_dir": output_dir / "quizzes",
                    "download_kwargs": {
                        "interactive_output_format": quiz_format,
                        "output_filename": f"quiz.{quiz_format}",
                    },
                }
            )

        data_table_settings = artifact_settings.get("data_table", {})
        if data_table_settings.get("enabled"):
            generation = self.backend.generate_data_table(
                notebook_id,
                description=data_table_settings.get("description"),
                language=language,
                source_ids=source_ids,
                retry=retry,
                wait=False,
            )
            pending_artifacts.append(
                {
                    "key": "data_table",
                    "artifact_type": "data-table",
                    "generation": generation,
                    "output_dir": output_dir / "data-tables",
                }
            )

        for item in pending_artifacts:
            artifacts[item["key"]] = self._finish_artifact(
                notebook_id=notebook_id,
                artifact_type=item["artifact_type"],
                generation=item["generation"],
                output_dir=item["output_dir"],
                wait_timeout=artifact_wait_timeout,
                wait_interval=artifact_wait_interval,
                download_kwargs=item.get("download_kwargs"),
            )

        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "output_dir": str(output_dir),
            "artifacts": artifacts,
        }
