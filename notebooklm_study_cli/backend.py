"""Thin wrapper around the notebooklm backend CLI."""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class BackendError(RuntimeError):
    """Wrap backend failures with the command that failed."""

    def __init__(self, message: str, command: list[str], stdout: str, stderr: str, returncode: int):
        super().__init__(message)
        self.command = command
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode

    def __str__(self) -> str:
        parts = [super().__str__(), f"Command: {shlex.join(self.command)}"]
        if self.stderr:
            parts.append(f"stderr: {self.stderr.strip()}")
        if self.stdout:
            parts.append(f"stdout: {self.stdout.strip()}")
        return "\n".join(parts)


@dataclass
class ConfigureResult:
    """Keep configure failures from blocking artifact generation."""

    applied: bool
    message: str | None = None


class NotebookLMBackend:
    """Call notebooklm through the current Python environment."""

    def __init__(self) -> None:
        self.base_command = [sys.executable, "-m", "notebooklm.notebooklm_cli"]
        self.environment = os.environ.copy()
        self.environment.setdefault("PYTHONUNBUFFERED", "1")
        self.environment.setdefault("PYTHONIOENCODING", "utf-8")
        self.environment.setdefault("NO_COLOR", "1")
        self.environment.setdefault("COLUMNS", "240")

    @staticmethod
    def _append_source_filters(args: list[str], source_ids: list[str] | None) -> None:
        # Let agents target a subset of sources when needed.
        for source_id in source_ids or []:
            args.extend(["-s", source_id])

    @staticmethod
    def _append_retry(args: list[str], retry: int | None) -> None:
        if retry is not None:
            args.extend(["--retry", str(retry)])

    @staticmethod
    def _parse_json_output(text: str) -> Any | None:
        cleaned = (text or "").strip()
        if not cleaned:
            return None
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            try:
                return json.loads(cleaned.replace("\n", ""))
            except json.JSONDecodeError:
                return None

    def _run(
        self,
        args: list[str],
        *,
        expect_json: bool = False,
        cwd: Path | None = None,
        timeout: int | None = None,
    ) -> Any:
        command = [*self.base_command, *args]
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                cwd=str(cwd) if cwd else None,
                env=self.environment,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise BackendError(
                "NotebookLM backend command timed out",
                command,
                exc.stdout or "",
                exc.stderr or "",
                124,
            ) from exc

        if completed.returncode != 0:
            raise BackendError(
                "NotebookLM backend command failed",
                command,
                completed.stdout,
                completed.stderr,
                completed.returncode,
            )

        stdout = completed.stdout.strip()
        if not expect_json:
            return stdout
        try:
            return json.loads(stdout or "{}")
        except json.JSONDecodeError as exc:
            # Rich can wrap long JSON lines. Strip hard wraps and try once more.
            try:
                return json.loads(stdout.replace("\n", ""))
            except json.JSONDecodeError:
                pass
            raise BackendError(
                "NotebookLM backend returned non-JSON output",
                command,
                completed.stdout,
                completed.stderr,
                completed.returncode,
            ) from exc

    def login(self) -> None:
        self._run(["login"])

    def create_notebook(self, title: str) -> dict[str, Any]:
        data = self._run(["create", title, "--json"], expect_json=True)
        return data["notebook"]

    def add_source(self, notebook_id: str, content: Path) -> dict[str, Any]:
        data = self._run(
            ["source", "add", str(self._resolve_upload_path(content)), "-n", notebook_id, "--json"],
            expect_json=True,
        )
        return data["source"]

    @staticmethod
    def _resolve_upload_path(content: Path | str) -> Path | str:
        # 0.8.x refuses symlinked paths (e.g. macOS /tmp -> /private/tmp);
        # resolve real paths for local files so agents do not trip on it.
        path = Path(content)
        if path.exists():
            return path.expanduser().resolve()
        return content

    def add_source_item(
        self,
        notebook_id: str,
        content: str,
        *,
        source_type: str | None = None,
        title: str | None = None,
        mime_type: str | None = None,
    ) -> dict[str, Any]:
        args = ["source", "add", str(self._resolve_upload_path(content)), "-n", notebook_id, "--json"]
        if source_type:
            args.extend(["--type", source_type])
        if title:
            args.extend(["--title", title])
        if mime_type:
            args.extend(["--mime-type", mime_type])
        data = self._run(args, expect_json=True)
        return data["source"]

    def list_sources(self, notebook_id: str) -> dict[str, Any]:
        return self._run(
            ["source", "list", "-n", notebook_id, "--json"],
            expect_json=True,
            timeout=30,
        )

    def get_source(self, notebook_id: str, source_id: str) -> str:
        return self._run(
            ["source", "get", source_id, "-n", notebook_id],
            timeout=30,
        )

    def source_guide(self, notebook_id: str, source_id: str) -> dict[str, Any]:
        return self._run(
            ["source", "guide", source_id, "-n", notebook_id, "--json"],
            expect_json=True,
            timeout=60,
        )

    def source_fulltext(
        self,
        notebook_id: str,
        source_id: str,
        *,
        output_path: Path | None = None,
        as_json: bool = False,
    ) -> Any:
        args = ["source", "fulltext", source_id, "-n", notebook_id]
        if output_path:
            args.extend(["-o", str(output_path)])
        if as_json:
            args.append("--json")
        return self._run(args, expect_json=as_json, timeout=120)

    def refresh_source(self, notebook_id: str, source_id: str) -> str:
        return self._run(
            ["source", "refresh", source_id, "-n", notebook_id],
            timeout=120,
        )

    def add_drive_source(
        self,
        notebook_id: str,
        *,
        file_id: str,
        title: str,
        mime_type: str,
    ) -> str:
        return self._run(
            [
                "source",
                "add-drive",
                file_id,
                title,
                "-n",
                notebook_id,
                "--mime-type",
                mime_type,
            ],
            timeout=60,
        )

    def add_research_source(
        self,
        notebook_id: str,
        *,
        query: str,
        search_source: str,
        mode: str,
        import_all: bool,
        no_wait: bool,
    ) -> str:
        args = [
            "source",
            "add-research",
            query,
            "-n",
            notebook_id,
            "--from",
            search_source,
            "--mode",
            mode,
        ]
        if import_all:
            args.append("--import-all")
        if no_wait:
            args.append("--no-wait")
        return self._run(args, timeout=300)

    def wait_for_source(self, notebook_id: str, source_id: str, timeout: int) -> dict[str, Any]:
        return self._run(
            [
                "source",
                "wait",
                source_id,
                "-n",
                notebook_id,
                "--timeout",
                str(timeout),
                "--json",
            ],
            expect_json=True,
        )

    def wait_for_research(
        self,
        notebook_id: str,
        *,
        timeout: int,
        import_all: bool,
    ) -> str:
        args = [
            "research",
            "wait",
            "-n",
            notebook_id,
            "--timeout",
            str(timeout),
        ]
        if import_all:
            args.append("--import-all")
        return self._run(args, timeout=max(timeout + 30, 60))

    def list_artifacts(self, notebook_id: str, artifact_type: str | None = None) -> dict[str, Any]:
        args = ["artifact", "list", "-n", notebook_id, "--json"]
        if artifact_type:
            args.extend(["--type", artifact_type])
        return self._run(args, expect_json=True, timeout=30)

    def get_artifact(self, notebook_id: str, artifact_id: str) -> str:
        return self._run(
            ["artifact", "get", artifact_id, "-n", notebook_id],
            timeout=30,
        )

    def wait_for_artifact(
        self,
        notebook_id: str,
        artifact_id: str,
        *,
        timeout: int,
        interval: int,
    ) -> dict[str, Any]:
        return self._run(
            [
                "artifact",
                "wait",
                artifact_id,
                "-n",
                notebook_id,
                "--timeout",
                str(timeout),
                "--interval",
                str(interval),
                "--json",
            ],
            expect_json=True,
            timeout=max(timeout + 30, 60),
        )

    def wait_for_artifact_status(
        self,
        notebook_id: str,
        artifact_id: str,
        *,
        timeout: int,
        interval: int,
    ) -> dict[str, Any]:
        try:
            return self.wait_for_artifact(
                notebook_id,
                artifact_id,
                timeout=timeout,
                interval=interval,
            )
        except BackendError as exc:
            payload = self._parse_json_output(exc.stdout)
            if isinstance(payload, dict) and payload.get("artifact_id"):
                payload["returncode"] = exc.returncode
                return payload
            raise

    def artifact_suggestions(self, notebook_id: str) -> dict[str, Any]:
        return self._run(
            ["artifact", "suggestions", "-n", notebook_id, "--json"],
            expect_json=True,
            timeout=60,
        )

    def configure_chat(
        self,
        notebook_id: str,
        *,
        mode: str | None,
        persona: str | None,
        response_length: str | None,
    ) -> ConfigureResult:
        args = ["configure", "-n", notebook_id]
        if mode:
            args.extend(["--mode", mode])
        if persona:
            args.extend(["--persona", persona])
        if response_length:
            args.extend(["--response-length", response_length])
        if len(args) == 3:
            return ConfigureResult(applied=False, message="No chat settings to apply")
        try:
            self._run(args, timeout=20)
        except BackendError as exc:
            return ConfigureResult(
                applied=False,
                message=f"Skipped chat configure: {exc}",
            )
        return ConfigureResult(applied=True)

    def generate_mind_map(
        self,
        notebook_id: str,
        *,
        source_ids: list[str] | None = None,
        retry: int | None = None,
        instructions: str | None = None,
        kind: str | None = None,
    ) -> dict[str, Any]:
        # 0.8.x mind-map generation is synchronous/interactive and no longer
        # accepts --retry; kept in the signature so presets keep passing retry.
        args = ["generate", "mind-map", "-n", notebook_id]
        if instructions:
            args.extend(["--instructions", instructions])
        if kind:
            args.extend(["--kind", kind])
        self._append_source_filters(args, source_ids)
        args.append("--json")
        return self._run(args, expect_json=True)

    def generate_slide_deck(
        self,
        notebook_id: str,
        *,
        description: str | None,
        slide_format: str | None,
        length: str | None,
        language: str | None,
        source_ids: list[str] | None,
        retry: int | None,
        wait: bool = True,
    ) -> dict[str, Any]:
        args = ["generate", "slide-deck"]
        if description:
            args.append(description)
        args.extend(["-n", notebook_id])
        if slide_format:
            args.extend(["--format", slide_format])
        if length:
            args.extend(["--length", length])
        if language:
            args.extend(["--language", language])
        self._append_source_filters(args, source_ids)
        self._append_retry(args, retry)
        if wait:
            args.append("--wait")
        args.append("--json")
        return self._run(args, expect_json=True)

    def generate_video(
        self,
        notebook_id: str,
        *,
        description: str | None,
        video_format: str | None,
        style: str | None,
        language: str | None,
        source_ids: list[str] | None,
        retry: int | None,
        wait: bool = True,
    ) -> dict[str, Any]:
        args = ["generate", "video"]
        if description:
            args.append(description)
        args.extend(["-n", notebook_id])
        if video_format:
            args.extend(["--format", video_format])
        if style:
            args.extend(["--style", style])
        if language:
            args.extend(["--language", language])
        self._append_source_filters(args, source_ids)
        self._append_retry(args, retry)
        if wait:
            args.append("--wait")
        args.append("--json")
        return self._run(args, expect_json=True)

    def generate_infographic(
        self,
        notebook_id: str,
        *,
        description: str | None,
        orientation: str | None,
        detail: str | None,
        style: str | None,
        language: str | None,
        source_ids: list[str] | None,
        retry: int | None,
        wait: bool = True,
    ) -> dict[str, Any]:
        args = ["generate", "infographic"]
        if description:
            args.append(description)
        args.extend(["-n", notebook_id])
        if orientation:
            args.extend(["--orientation", orientation])
        if detail:
            args.extend(["--detail", detail])
        if style:
            args.extend(["--style", style])
        if language:
            args.extend(["--language", language])
        self._append_source_filters(args, source_ids)
        self._append_retry(args, retry)
        if wait:
            args.append("--wait")
        args.append("--json")
        return self._run(args, expect_json=True)

    def generate_audio(
        self,
        notebook_id: str,
        *,
        description: str | None,
        audio_format: str | None,
        length: str | None,
        language: str | None,
        source_ids: list[str] | None,
        retry: int | None,
        wait: bool = True,
    ) -> dict[str, Any]:
        args = ["generate", "audio"]
        if description:
            args.append(description)
        args.extend(["-n", notebook_id])
        if audio_format:
            args.extend(["--format", audio_format])
        if length:
            args.extend(["--length", length])
        if language:
            args.extend(["--language", language])
        self._append_source_filters(args, source_ids)
        self._append_retry(args, retry)
        if wait:
            args.append("--wait")
        args.append("--json")
        return self._run(args, expect_json=True)

    def generate_report(
        self,
        notebook_id: str,
        *,
        description: str | None,
        report_format: str | None,
        append_instructions: str | None,
        language: str | None,
        source_ids: list[str] | None,
        retry: int | None,
        wait: bool = True,
    ) -> dict[str, Any]:
        args = ["generate", "report"]
        if description:
            args.append(description)
        args.extend(["-n", notebook_id])
        if report_format:
            args.extend(["--format", report_format])
        if language:
            args.extend(["--language", language])
        if append_instructions:
            args.extend(["--append", append_instructions])
        self._append_source_filters(args, source_ids)
        self._append_retry(args, retry)
        if wait:
            args.append("--wait")
        args.append("--json")
        return self._run(args, expect_json=True)

    def generate_quiz(
        self,
        notebook_id: str,
        *,
        description: str | None,
        quantity: str | None,
        difficulty: str | None,
        source_ids: list[str] | None,
        retry: int | None,
        wait: bool = True,
    ) -> dict[str, Any]:
        args = ["generate", "quiz"]
        if description:
            args.append(description)
        args.extend(["-n", notebook_id])
        if quantity:
            args.extend(["--quantity", quantity])
        if difficulty:
            args.extend(["--difficulty", difficulty])
        self._append_source_filters(args, source_ids)
        self._append_retry(args, retry)
        if wait:
            args.append("--wait")
        args.append("--json")
        return self._run(args, expect_json=True)

    def generate_flashcards(
        self,
        notebook_id: str,
        *,
        description: str | None,
        quantity: str | None,
        difficulty: str | None,
        source_ids: list[str] | None,
        retry: int | None,
        wait: bool = True,
    ) -> dict[str, Any]:
        args = ["generate", "flashcards"]
        if description:
            args.append(description)
        args.extend(["-n", notebook_id])
        if quantity:
            args.extend(["--quantity", quantity])
        if difficulty:
            args.extend(["--difficulty", difficulty])
        self._append_source_filters(args, source_ids)
        self._append_retry(args, retry)
        if wait:
            args.append("--wait")
        args.append("--json")
        return self._run(args, expect_json=True)

    def generate_data_table(
        self,
        notebook_id: str,
        *,
        description: str | None,
        language: str | None,
        source_ids: list[str] | None,
        retry: int | None,
        wait: bool = True,
    ) -> dict[str, Any]:
        prompt = description or "Create a study-ready data table from these sources."
        args = ["generate", "data-table", prompt, "-n", notebook_id]
        if language:
            args.extend(["--language", language])
        self._append_source_filters(args, source_ids)
        self._append_retry(args, retry)
        if wait:
            args.append("--wait")
        args.append("--json")
        return self._run(args, expect_json=True)

    def download_artifact(
        self,
        artifact_type: str,
        notebook_id: str,
        *,
        output_path: Path | None = None,
        latest: bool = True,
        earliest: bool = False,
        all_artifacts: bool = False,
        name: str | None = None,
        artifact_id: str | None = None,
        force: bool = True,
        no_clobber: bool = False,
        dry_run: bool = False,
        slide_download_format: str | None = None,
        interactive_output_format: str | None = None,
    ) -> Any:
        if output_path:
            output_path = output_path.expanduser().resolve()
            output_path.parent.mkdir(parents=True, exist_ok=True)
        args = ["download", artifact_type]
        if output_path:
            args.append(str(output_path))
        args.extend(["-n", notebook_id])

        interactive_types = {"quiz", "flashcards"}
        if artifact_id:
            args.extend(["-a", artifact_id])
        elif artifact_type not in interactive_types:
            if all_artifacts:
                args.append("--all")
            elif earliest:
                args.append("--earliest")
            elif latest:
                args.append("--latest")
            if name:
                args.extend(["--name", name])
        if artifact_type not in interactive_types:
            args.append("--json")
            if dry_run:
                args.append("--dry-run")
            elif no_clobber:
                args.append("--no-clobber")
            elif force:
                args.append("--force")
        if artifact_type == "slide-deck" and slide_download_format:
            args.extend(["--format", slide_download_format])
        if artifact_type in interactive_types and interactive_output_format:
            args.extend(["--format", interactive_output_format])

        if artifact_type in interactive_types:
            stdout = self._run(args, cwd=output_path.parent if output_path else None)
            payload = {"status": "downloaded", "stdout": stdout}
            if output_path:
                payload["output_path"] = str(output_path)
            return payload

        return self._run(
            args,
            expect_json=True,
            cwd=output_path.parent if output_path else None,
        )

    def download_latest(
        self,
        artifact_type: str,
        notebook_id: str,
        output_dir: Path,
        *,
        force: bool = True,
        slide_download_format: str | None = None,
        interactive_output_format: str | None = None,
        artifact_id: str | None = None,
        output_filename: str | None = None,
    ) -> dict[str, Any]:
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / output_filename if output_filename else None
        result = self.download_artifact(
            artifact_type,
            notebook_id,
            output_path=output_path,
            artifact_id=artifact_id,
            force=force,
            slide_download_format=slide_download_format,
            interactive_output_format=interactive_output_format,
        )
        if artifact_type in {"quiz", "flashcards"} and not output_path:
            resolved_name = f"{artifact_type}.{interactive_output_format or 'json'}"
            result["output_path"] = str(output_dir / resolved_name)
        return result
