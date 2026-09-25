"""Command line entry point for notebooklm-study."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from . import __version__
from .backend import BackendError, NotebookLMBackend
from .config import (
    DEFAULT_CONFIG,
    DEFAULT_PRESET_NAME,
    delete_preset,
    get_preset,
    load_config,
    resolve_preset,
    set_default_preset,
    upsert_preset,
)
from .render import render_mind_map_visual
from .workflow import StudyWorkflow, collect_transcript_paths

CHAT_MODES = ("default", "learning-guide", "concise", "detailed")
RESPONSE_LENGTHS = ("default", "longer", "shorter")
SLIDE_FORMATS = ("detailed", "presenter")
SLIDE_LENGTHS = ("default", "short")
SLIDE_DOWNLOAD_FORMATS = ("pdf", "pptx")
REPORT_FORMATS = ("briefing-doc", "study-guide", "blog-post", "custom")
INFOGRAPHIC_ORIENTATIONS = ("landscape", "portrait", "square")
INFOGRAPHIC_DETAILS = ("concise", "standard", "detailed")
VIDEO_FORMATS = ("explainer", "brief", "cinematic")
VIDEO_STYLES = (
    "auto",
    "classic",
    "whiteboard",
    "kawaii",
    "anime",
    "watercolor",
    "retro-print",
    "heritage",
    "paper-craft",
)
INFOGRAPHIC_STYLES = (
    "auto",
    "sketch-note",
    "professional",
    "bento-grid",
    "editorial",
    "instructional",
    "bricks",
    "clay",
    "anime",
    "kawaii",
    "scientific",
)
AUDIO_FORMATS = ("deep-dive", "brief", "critique", "debate")
AUDIO_LENGTHS = ("short", "default", "long")
CARD_QUANTITIES = ("fewer", "standard", "more")
CARD_DIFFICULTIES = ("easy", "medium", "hard")
INTERACTIVE_DOWNLOAD_FORMATS = ("json", "markdown", "html")
ARTIFACT_TYPES = (
    "all",
    "audio",
    "video",
    "slide-deck",
    "quiz",
    "flashcard",
    "infographic",
    "data-table",
    "mind-map",
    "report",
)
SOURCE_TYPES = ("url", "text", "file", "youtube")
DRIVE_MIME_TYPES = ("google-doc", "google-slides", "google-sheets", "pdf")
RESEARCH_SOURCES = ("web", "drive")
RESEARCH_MODES = ("fast", "deep")
MIND_MAP_RENDER_ENGINES = ("d2", "mermaid")
DOWNLOADABLE_ARTIFACT_TYPES = (
    "audio",
    "video",
    "slide-deck",
    "quiz",
    "flashcards",
    "infographic",
    "data-table",
    "mind-map",
    "report",
)
DOWNLOAD_FORMATS = (
    "pdf",
    "pptx",
    "json",
    "markdown",
    "html",
)
DEFAULT_PRESET = DEFAULT_CONFIG["presets"][DEFAULT_PRESET_NAME]


def parser_for_bool_flag(parser: argparse.ArgumentParser, name: str, help_text: str) -> None:
    parser.add_argument(
        f"--{name}",
        dest=name.replace("-", "_"),
        action=argparse.BooleanOptionalAction,
        default=None,
        help=help_text,
    )


def positive_int(value: str) -> int:
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return parsed


def nonnegative_int(value: str) -> int:
    parsed = int(value)
    if parsed < 0:
        raise argparse.ArgumentTypeError("must be 0 or greater")
    return parsed


def _default_artifact_value(artifact_name: str, key: str) -> Any:
    return DEFAULT_PRESET["artifacts"][artifact_name][key]


def _build_knob_catalog() -> dict[str, Any]:
    return {
        "default_preset_name": DEFAULT_PRESET_NAME,
        "chat": {
            "default_preset": {
                "language": DEFAULT_PRESET["language"],
                "chat_mode": DEFAULT_PRESET["chat_mode"],
                "response_length": DEFAULT_PRESET["response_length"],
                "retry": DEFAULT_PRESET["retry"],
            },
            "choices": {
                "chat_mode": list(CHAT_MODES),
                "response_length": list(RESPONSE_LENGTHS),
            },
        },
        "artifacts": {
            "mind_map": {
                "default_preset": DEFAULT_PRESET["artifacts"]["mind_map"],
                "choices": {
                    "render_engine": list(MIND_MAP_RENDER_ENGINES),
                },
                "downloads": ["json", "d2", "svg", "png"],
                "notes": [
                    "NotebookLM exports the native mind map as JSON.",
                    "This wrapper can render the JSON into D2 or Mermaid visuals.",
                ],
            },
            "slide_deck": {
                "default_preset": DEFAULT_PRESET["artifacts"]["slide_deck"],
                "choices": {
                    "format": list(SLIDE_FORMATS),
                    "length": list(SLIDE_LENGTHS),
                    "download_format": list(SLIDE_DOWNLOAD_FORMATS),
                },
                "downloads": ["pdf", "pptx"],
            },
            "infographic": {
                "default_preset": DEFAULT_PRESET["artifacts"]["infographic"],
                "choices": {
                    "orientation": list(INFOGRAPHIC_ORIENTATIONS),
                    "detail": list(INFOGRAPHIC_DETAILS),
                    "style": list(INFOGRAPHIC_STYLES),
                },
                "downloads": ["png"],
            },
            "video": {
                "default_preset": DEFAULT_PRESET["artifacts"]["video"],
                "choices": {
                    "format": list(VIDEO_FORMATS),
                    "style": list(VIDEO_STYLES),
                },
                "downloads": ["mp4"],
                "notes": [
                    "The browser UI shows a custom style card, but the installed backend only exposes the listed styles.",
                ],
            },
            "audio": {
                "default_preset": DEFAULT_PRESET["artifacts"]["audio"],
                "choices": {
                    "format": list(AUDIO_FORMATS),
                    "length": list(AUDIO_LENGTHS),
                },
                "downloads": ["m4a"],
            },
            "report": {
                "default_preset": DEFAULT_PRESET["artifacts"]["report"],
                "choices": {
                    "format": list(REPORT_FORMATS),
                },
                "downloads": ["md"],
            },
            "flashcards": {
                "default_preset": DEFAULT_PRESET["artifacts"]["flashcards"],
                "choices": {
                    "quantity": list(CARD_QUANTITIES),
                    "difficulty": list(CARD_DIFFICULTIES),
                    "download_format": list(INTERACTIVE_DOWNLOAD_FORMATS),
                },
                "downloads": list(INTERACTIVE_DOWNLOAD_FORMATS),
            },
            "quiz": {
                "default_preset": DEFAULT_PRESET["artifacts"]["quiz"],
                "choices": {
                    "quantity": list(CARD_QUANTITIES),
                    "difficulty": list(CARD_DIFFICULTIES),
                    "download_format": list(INTERACTIVE_DOWNLOAD_FORMATS),
                },
                "downloads": list(INTERACTIVE_DOWNLOAD_FORMATS),
            },
            "data_table": {
                "default_preset": DEFAULT_PRESET["artifacts"]["data_table"],
                "choices": {},
                "downloads": ["csv"],
            },
        },
    }


def add_generation_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--preset", help="Saved preset name")
    parser.add_argument("--language", help=f"Artifact output language. Built-in default: {DEFAULT_PRESET['language']}")
    parser.add_argument(
        "--chat-mode",
        choices=CHAT_MODES,
        help=f"NotebookLM chat mode. Built-in default: {DEFAULT_PRESET['chat_mode']}",
    )
    parser.add_argument("--persona", help="Custom study persona")
    parser.add_argument(
        "--response-length",
        choices=RESPONSE_LENGTHS,
        help=f"NotebookLM chat response length. Built-in default: {DEFAULT_PRESET['response_length']}",
    )
    parser.add_argument(
        "--retry",
        type=nonnegative_int,
        help=f"Retry count for generation rate limits. Built-in default: {DEFAULT_PRESET['retry']}",
    )

    parser_for_bool_flag(parser, "mind-map", "Enable or disable the mind map output")
    parser_for_bool_flag(
        parser,
        "mind-map-render",
        f"Render downloaded mind map JSON into visuals. Built-in default: {_default_artifact_value('mind_map', 'render')}",
    )
    parser.add_argument(
        "--mind-map-engine",
        choices=MIND_MAP_RENDER_ENGINES,
        help=f"Mind map render engine. Built-in default: {_default_artifact_value('mind_map', 'render_engine')}",
    )
    parser_for_bool_flag(
        parser,
        "mind-map-png",
        f"Write a PNG when rendering mind maps. Built-in default: {_default_artifact_value('mind_map', 'render_png')}",
    )
    parser_for_bool_flag(
        parser,
        "mind-map-svg",
        f"Write an SVG when rendering mind maps. Built-in default: {_default_artifact_value('mind_map', 'render_svg')}",
    )

    parser_for_bool_flag(parser, "deck", "Enable or disable the slide deck output")
    parser.add_argument("--deck-description", help="Custom prompt for the slide deck")
    parser.add_argument("--deck-description-file", help="Path to a text file for the slide deck prompt")
    parser.add_argument(
        "--deck-format",
        choices=SLIDE_FORMATS,
        help=f"Slide deck mode. Built-in default: {_default_artifact_value('slide_deck', 'format')}",
    )
    parser.add_argument(
        "--deck-length",
        choices=SLIDE_LENGTHS,
        help=f"Slide deck length. Built-in default: {_default_artifact_value('slide_deck', 'length')}",
    )
    parser.add_argument(
        "--deck-download-format",
        choices=SLIDE_DOWNLOAD_FORMATS,
        help=f"Slide deck download file type. Built-in default: {_default_artifact_value('slide_deck', 'download_format')}",
    )

    parser_for_bool_flag(parser, "infographic", "Enable or disable the infographic output")
    parser.add_argument("--infographic-description", help="Custom prompt for the infographic")
    parser.add_argument(
        "--infographic-orientation",
        choices=INFOGRAPHIC_ORIENTATIONS,
        help=f"Infographic layout. Built-in default: {_default_artifact_value('infographic', 'orientation')}",
    )
    parser.add_argument(
        "--infographic-detail",
        choices=INFOGRAPHIC_DETAILS,
        help=f"Infographic detail level. Built-in default: {_default_artifact_value('infographic', 'detail')}",
    )
    parser.add_argument(
        "--infographic-style",
        choices=INFOGRAPHIC_STYLES,
        help=f"Infographic style. Built-in default: {_default_artifact_value('infographic', 'style')}",
    )

    parser_for_bool_flag(parser, "video", "Enable or disable the video output")
    parser.add_argument("--video-description", help="Custom prompt for the video")
    parser.add_argument(
        "--video-format",
        choices=VIDEO_FORMATS,
        help=f"Video mode. Built-in default: {_default_artifact_value('video', 'format')}",
    )
    parser.add_argument(
        "--video-style",
        choices=VIDEO_STYLES,
        help=f"Video style. Built-in default: {_default_artifact_value('video', 'style')}",
    )

    parser_for_bool_flag(parser, "audio", "Enable or disable the audio output")
    parser.add_argument("--audio-description", help="Custom prompt for the audio overview")
    parser.add_argument(
        "--audio-format",
        choices=AUDIO_FORMATS,
        help=f"Audio mode. Built-in default: {_default_artifact_value('audio', 'format')}",
    )
    parser.add_argument(
        "--audio-length",
        choices=AUDIO_LENGTHS,
        help=f"Audio length. Built-in default: {_default_artifact_value('audio', 'length')}",
    )

    parser_for_bool_flag(parser, "report", "Enable or disable the report output")
    parser.add_argument("--report-description", help="Custom prompt for the report")
    parser.add_argument(
        "--report-format",
        choices=REPORT_FORMATS,
        help=f"Report format. Built-in default: {_default_artifact_value('report', 'format')}",
    )
    parser.add_argument(
        "--report-append",
        help="Extra instructions appended to built-in report formats",
    )

    parser_for_bool_flag(parser, "flashcards", "Enable or disable the flashcards output")
    parser.add_argument("--flashcards-description", help="Custom prompt for the flashcards")
    parser.add_argument(
        "--flashcards-quantity",
        choices=CARD_QUANTITIES,
        help=f"Flashcard count. Built-in default: {_default_artifact_value('flashcards', 'quantity')}",
    )
    parser.add_argument(
        "--flashcards-difficulty",
        choices=CARD_DIFFICULTIES,
        help=f"Flashcard difficulty. Built-in default: {_default_artifact_value('flashcards', 'difficulty')}",
    )
    parser.add_argument(
        "--flashcards-download-format",
        choices=INTERACTIVE_DOWNLOAD_FORMATS,
        help=f"Flashcard download format. Built-in default: {_default_artifact_value('flashcards', 'download_format')}",
    )

    parser_for_bool_flag(parser, "quiz", "Enable or disable the quiz output")
    parser.add_argument("--quiz-description", help="Custom prompt for the quiz")
    parser.add_argument(
        "--quiz-quantity",
        choices=CARD_QUANTITIES,
        help=f"Quiz length. Built-in default: {_default_artifact_value('quiz', 'quantity')}",
    )
    parser.add_argument(
        "--quiz-difficulty",
        choices=CARD_DIFFICULTIES,
        help=f"Quiz difficulty. Built-in default: {_default_artifact_value('quiz', 'difficulty')}",
    )
    parser.add_argument(
        "--quiz-download-format",
        choices=INTERACTIVE_DOWNLOAD_FORMATS,
        help=f"Quiz download format. Built-in default: {_default_artifact_value('quiz', 'download_format')}",
    )

    parser_for_bool_flag(parser, "data-table", "Enable or disable the data table output")
    parser.add_argument("--data-table-description", help="Custom prompt for the data table")


def add_transcript_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--transcript",
        action="append",
        default=[],
        help="Transcript file to add. Repeat for multiple files.",
    )
    parser.add_argument("--transcript-dir", help="Directory to scan for transcripts")
    parser.add_argument(
        "--pattern",
        action="append",
        default=[],
        help="File pattern for transcript discovery. Repeat as needed.",
    )
    parser.add_argument(
        "--source-wait-timeout",
        type=positive_int,
        default=600,
        help="Seconds to wait for each source to finish processing",
    )


def add_runtime_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--artifact-wait-timeout",
        type=positive_int,
        default=900,
        help="Seconds to wait for slow artifacts like slide decks",
    )
    parser.add_argument(
        "--artifact-wait-interval",
        type=positive_int,
        default=10,
        help="Seconds between artifact status checks",
    )
    parser.add_argument("--open", action="store_true", help="Open downloaded outputs")


def _resolve_text_argument(raw_value: str | None, file_value: str | None, label: str) -> str | None:
    if raw_value and file_value:
        raise ValueError(f"Use either {label} or {label}-file, not both")
    if not file_value:
        return raw_value
    path = Path(file_value).expanduser().resolve()
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"{label}-file is empty: {path}")
    return text


def build_generation_overrides(args: argparse.Namespace) -> dict[str, Any]:
    artifacts: dict[str, Any] = {}
    deck_description = _resolve_text_argument(
        getattr(args, "deck_description", None),
        getattr(args, "deck_description_file", None),
        "--deck-description",
    )

    mind_map_updates = {}
    if args.mind_map is not None:
        mind_map_updates["enabled"] = args.mind_map
    if getattr(args, "mind_map_render", None) is not None:
        mind_map_updates["render"] = args.mind_map_render
    if getattr(args, "mind_map_engine", None):
        mind_map_updates["render_engine"] = args.mind_map_engine
    if getattr(args, "mind_map_png", None) is not None:
        mind_map_updates["render_png"] = args.mind_map_png
    if getattr(args, "mind_map_svg", None) is not None:
        mind_map_updates["render_svg"] = args.mind_map_svg
    if mind_map_updates:
        artifacts["mind_map"] = mind_map_updates

    slide_updates = {}
    if args.deck is not None:
        slide_updates["enabled"] = args.deck
    if deck_description:
        slide_updates["description"] = deck_description
    if args.deck_format:
        slide_updates["format"] = args.deck_format
    if args.deck_length:
        slide_updates["length"] = args.deck_length
    if args.deck_download_format:
        slide_updates["download_format"] = args.deck_download_format
    if slide_updates:
        artifacts["slide_deck"] = slide_updates

    infographic_updates = {}
    if args.infographic is not None:
        infographic_updates["enabled"] = args.infographic
    if args.infographic_description:
        infographic_updates["description"] = args.infographic_description
    if args.infographic_orientation:
        infographic_updates["orientation"] = args.infographic_orientation
    if args.infographic_detail:
        infographic_updates["detail"] = args.infographic_detail
    if args.infographic_style:
        infographic_updates["style"] = args.infographic_style
    if infographic_updates:
        artifacts["infographic"] = infographic_updates

    video_updates = {}
    if args.video is not None:
        video_updates["enabled"] = args.video
    if args.video_description:
        video_updates["description"] = args.video_description
    if args.video_format:
        video_updates["format"] = args.video_format
    if args.video_style:
        video_updates["style"] = args.video_style
    if video_updates:
        artifacts["video"] = video_updates

    audio_updates = {}
    if args.audio is not None:
        audio_updates["enabled"] = args.audio
    if args.audio_description:
        audio_updates["description"] = args.audio_description
    if args.audio_format:
        audio_updates["format"] = args.audio_format
    if args.audio_length:
        audio_updates["length"] = args.audio_length
    if audio_updates:
        artifacts["audio"] = audio_updates

    report_updates = {}
    if args.report is not None:
        report_updates["enabled"] = args.report
    if args.report_description:
        report_updates["description"] = args.report_description
    if args.report_format:
        report_updates["format"] = args.report_format
    if args.report_append:
        report_updates["append_instructions"] = args.report_append
    if report_updates:
        artifacts["report"] = report_updates

    flashcard_updates = {}
    if args.flashcards is not None:
        flashcard_updates["enabled"] = args.flashcards
    if args.flashcards_description:
        flashcard_updates["description"] = args.flashcards_description
    if args.flashcards_quantity:
        flashcard_updates["quantity"] = args.flashcards_quantity
    if args.flashcards_difficulty:
        flashcard_updates["difficulty"] = args.flashcards_difficulty
    if args.flashcards_download_format:
        flashcard_updates["download_format"] = args.flashcards_download_format
    if flashcard_updates:
        artifacts["flashcards"] = flashcard_updates

    quiz_updates = {}
    if args.quiz is not None:
        quiz_updates["enabled"] = args.quiz
    if args.quiz_description:
        quiz_updates["description"] = args.quiz_description
    if args.quiz_quantity:
        quiz_updates["quantity"] = args.quiz_quantity
    if args.quiz_difficulty:
        quiz_updates["difficulty"] = args.quiz_difficulty
    if args.quiz_download_format:
        quiz_updates["download_format"] = args.quiz_download_format
    if quiz_updates:
        artifacts["quiz"] = quiz_updates

    data_table_updates = {}
    if args.data_table is not None:
        data_table_updates["enabled"] = args.data_table
    if args.data_table_description:
        data_table_updates["description"] = args.data_table_description
    if data_table_updates:
        artifacts["data_table"] = data_table_updates

    updates: dict[str, Any] = {}
    if args.language:
        updates["language"] = args.language
    if args.chat_mode:
        updates["chat_mode"] = args.chat_mode
    if args.persona:
        updates["persona"] = args.persona
    if args.response_length:
        updates["response_length"] = args.response_length
    if getattr(args, "retry", None) is not None:
        updates["retry"] = args.retry
    if artifacts:
        updates["artifacts"] = artifacts
    return updates


def print_output(data: Any, as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return
    if isinstance(data, str):
        print(data)
        return
    print(json.dumps(data, indent=2, ensure_ascii=False))


def write_manifest(path: Path, payload: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        dir=path.parent,
        prefix=f".{path.name}.",
        delete=False,
    ) as handle:
        temp_path = Path(handle.name)
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp_path, path)
    return path


def _open_generated_outputs(payload: dict[str, Any]) -> None:
    # Open only finished local files so the run feels complete.
    seen: set[Path] = set()
    for artifact in payload.get("artifacts", {}).values():
        download = artifact.get("download")
        if not isinstance(download, dict):
            continue
        output_path = download.get("output_path")
        if not output_path:
            continue
        path = Path(output_path)
        if path in seen or not path.exists():
            continue
        _open_path(path)
        seen.add(path)


def require_transcripts(args: argparse.Namespace) -> list[Path]:
    if not args.transcript and not args.transcript_dir:
        raise ValueError("Provide --transcript or --transcript-dir")
    patterns = args.pattern or None
    return collect_transcript_paths(args.transcript, args.transcript_dir, patterns)


def handle_login(args: argparse.Namespace) -> int:
    backend = NotebookLMBackend()
    backend.login()
    return 0


def handle_doctor(args: argparse.Namespace) -> int:
    backend = NotebookLMBackend()
    payload = backend.doctor(fix=args.fix)
    print_output(payload, args.json)
    return 0


def handle_artifact_knobs(args: argparse.Namespace) -> int:
    payload = _build_knob_catalog()
    print_output(payload, args.json)
    return 0


def handle_artifact_list(args: argparse.Namespace) -> int:
    backend = NotebookLMBackend()
    artifact_type = None if args.type == "all" else args.type
    payload = backend.list_artifacts(args.notebook, artifact_type=artifact_type)
    print_output(payload, args.json)
    return 0


def handle_artifact_get(args: argparse.Namespace) -> int:
    backend = NotebookLMBackend()
    payload = backend.get_artifact(args.notebook, args.artifact_id)
    print_output(payload, args.json)
    return 0


def handle_artifact_wait(args: argparse.Namespace) -> int:
    backend = NotebookLMBackend()
    payload = backend.wait_for_artifact(
        args.notebook,
        args.artifact_id,
        timeout=args.timeout,
        interval=args.interval,
    )
    print_output(payload, args.json)
    return 0


def handle_artifact_suggestions(args: argparse.Namespace) -> int:
    backend = NotebookLMBackend()
    payload = backend.artifact_suggestions(args.notebook)
    print_output(payload, args.json)
    return 0


def handle_artifact_download(args: argparse.Namespace) -> int:
    backend = NotebookLMBackend()
    interactive_types = {"quiz", "flashcards"}
    if args.format and args.type not in {"slide-deck", *interactive_types}:
        raise ValueError("--format is only supported for slide-deck, quiz, and flashcards")
    output_path = Path(args.output).expanduser() if args.output else None

    payload = backend.download_artifact(
        args.type,
        args.notebook,
        output_path=output_path,
        latest=not args.earliest and not args.all_artifacts,
        earliest=args.earliest,
        all_artifacts=args.all_artifacts,
        name=args.name,
        artifact_id=args.artifact_id,
        force=not args.no_clobber,
        no_clobber=args.no_clobber,
        dry_run=args.dry_run,
        slide_download_format=args.format if args.type == "slide-deck" else None,
        interactive_output_format=args.format if args.type in interactive_types else None,
    )
    if args.open and isinstance(payload, dict) and payload.get("output_path"):
        _open_path(Path(payload["output_path"]))
    print_output(payload, args.json)
    return 0


def handle_source_list(args: argparse.Namespace) -> int:
    backend = NotebookLMBackend()
    payload = backend.list_sources(args.notebook)
    print_output(payload, args.json)
    return 0


def handle_source_get(args: argparse.Namespace) -> int:
    backend = NotebookLMBackend()
    payload = backend.get_source(args.notebook, args.source_id)
    print_output(payload, args.json)
    return 0


def handle_source_guide(args: argparse.Namespace) -> int:
    backend = NotebookLMBackend()
    payload = backend.source_guide(args.notebook, args.source_id)
    print_output(payload, args.json)
    return 0


def handle_source_fulltext(args: argparse.Namespace) -> int:
    backend = NotebookLMBackend()
    output_path = Path(args.output).expanduser() if args.output else None
    payload = backend.source_fulltext(
        args.notebook,
        args.source_id,
        output_path=output_path,
        as_json=args.json,
    )
    print_output(payload, args.json)
    return 0


def handle_source_refresh(args: argparse.Namespace) -> int:
    backend = NotebookLMBackend()
    payload = backend.refresh_source(args.notebook, args.source_id)
    print_output({"status": payload} if args.json else payload, args.json)
    return 0


def handle_source_add(args: argparse.Namespace) -> int:
    backend = NotebookLMBackend()
    source = backend.add_source_item(
        args.notebook,
        args.content,
        source_type=args.type,
        title=args.title,
        mime_type=args.mime_type,
    )
    payload: dict[str, Any] = {"source": source}
    if args.wait:
        payload["wait"] = backend.wait_for_source(
            args.notebook,
            source["id"],
            timeout=args.timeout,
        )
    print_output(payload, args.json)
    return 0


def handle_source_add_drive(args: argparse.Namespace) -> int:
    backend = NotebookLMBackend()
    result = backend.add_drive_source(
        args.notebook,
        file_id=args.file_id,
        title=args.title,
        mime_type=args.mime_type,
    )
    print_output(
        {"status": result} if args.json else result,
        args.json,
    )
    return 0


def handle_source_add_research(args: argparse.Namespace) -> int:
    backend = NotebookLMBackend()
    result = backend.add_research_source(
        args.notebook,
        query=args.query,
        search_source=args.search_source,
        mode=args.mode,
        import_all=args.import_all,
        no_wait=args.no_wait,
    )
    print_output({"status": result} if args.json else result, args.json)
    return 0


def handle_research_wait(args: argparse.Namespace) -> int:
    backend = NotebookLMBackend()
    result = backend.wait_for_research(
        args.notebook,
        timeout=args.timeout,
        import_all=args.import_all,
    )
    print_output({"status": result} if args.json else result, args.json)
    return 0


def handle_preset_list(args: argparse.Namespace) -> int:
    config = load_config()
    payload = {
        "default_preset": config["default_preset"],
        "presets": sorted(config["presets"].keys()),
    }
    print_output(payload, args.json)
    return 0


def handle_preset_show(args: argparse.Namespace) -> int:
    config = load_config()
    preset = get_preset(config, args.name)
    payload = {
        "name": args.name or config["default_preset"],
        "preset": preset,
    }
    print_output(payload, args.json)
    return 0


def handle_preset_save(args: argparse.Namespace) -> int:
    config = load_config()
    updates = build_generation_overrides(args)
    updated = upsert_preset(config, args.name, updates)
    payload = {
        "name": args.name,
        "default_preset": updated["default_preset"],
        "preset": updated["presets"][args.name],
    }
    print_output(payload, args.json)
    return 0


def handle_preset_delete(args: argparse.Namespace) -> int:
    config = load_config()
    updated = delete_preset(config, args.name)
    payload = {
        "default_preset": updated["default_preset"],
        "presets": sorted(updated["presets"].keys()),
    }
    print_output(payload, args.json)
    return 0


def handle_preset_set_default(args: argparse.Namespace) -> int:
    config = load_config()
    updated = set_default_preset(config, args.name)
    print_output({"default_preset": updated["default_preset"]}, args.json)
    return 0


def handle_ingest(args: argparse.Namespace) -> int:
    backend = NotebookLMBackend()
    workflow = StudyWorkflow(backend)
    transcript_paths = require_transcripts(args)
    ingest = workflow.ingest_course(
        title=args.title,
        transcript_paths=transcript_paths,
        wait_timeout=args.source_wait_timeout,
    )

    if args.manifest:
        manifest_path = write_manifest(Path(args.manifest).expanduser(), ingest)
        ingest["manifest"] = str(manifest_path)

    print_output(ingest, args.json)
    return 0


def resolve_selected_preset(args: argparse.Namespace) -> dict[str, Any]:
    config = load_config()
    overrides = build_generation_overrides(args)
    return resolve_preset(config, args.preset, overrides)


def handle_generate(args: argparse.Namespace) -> int:
    backend = NotebookLMBackend()
    workflow = StudyWorkflow(backend)
    preset = resolve_selected_preset(args)
    output_dir = Path(args.output_dir).expanduser().resolve()

    configure_result = workflow.configure_chat(args.notebook, preset)
    generation = workflow.generate_bundle(
        notebook_id=args.notebook,
        preset=preset,
        output_dir=output_dir,
        source_ids=args.source_id or None,
        artifact_wait_timeout=args.artifact_wait_timeout,
        artifact_wait_interval=args.artifact_wait_interval,
    )

    payload = {
        "notebook_id": args.notebook,
        "preset": preset,
        "chat_configuration": {
            "applied": configure_result.applied,
            "message": configure_result.message,
        },
        **generation,
    }
    manifest_path = write_manifest(output_dir / "notebooklm-study-manifest.json", payload)
    payload["manifest"] = str(manifest_path)
    if args.open:
        _open_generated_outputs(generation)
    print_output(payload, args.json)
    return 0


def handle_run(args: argparse.Namespace) -> int:
    backend = NotebookLMBackend()
    workflow = StudyWorkflow(backend)
    preset = resolve_selected_preset(args)
    transcript_paths = require_transcripts(args)
    output_dir = Path(args.output_dir).expanduser().resolve()

    ingest = workflow.ingest_course(
        title=args.title,
        transcript_paths=transcript_paths,
        wait_timeout=args.source_wait_timeout,
    )
    notebook_id = ingest["notebook"]["id"]
    configure_result = workflow.configure_chat(notebook_id, preset)
    generation = workflow.generate_bundle(
        notebook_id=notebook_id,
        preset=preset,
        output_dir=output_dir,
        artifact_wait_timeout=args.artifact_wait_timeout,
        artifact_wait_interval=args.artifact_wait_interval,
    )

    payload = {
        "title": args.title,
        "preset": preset,
        "chat_configuration": {
            "applied": configure_result.applied,
            "message": configure_result.message,
        },
        "ingest": ingest,
        "generation": generation,
    }
    manifest_path = write_manifest(output_dir / "notebooklm-study-manifest.json", payload)
    payload["manifest"] = str(manifest_path)
    if args.open:
        _open_generated_outputs(generation)
    print_output(payload, args.json)
    return 0


def _open_path(path: Path) -> None:
    if sys.platform == "darwin":
        subprocess.run(["open", str(path)], check=False)


def handle_render_mind_map(args: argparse.Namespace) -> int:
    result = render_mind_map_visual(
        Path(args.json_path),
        engine=args.engine,
        output_base=Path(args.output).expanduser() if args.output else None,
        render_png=args.png,
        render_svg=args.svg,
    )
    if args.open:
        open_target = result.get("png_path") or result.get("svg_path")
        if open_target:
            _open_path(Path(open_target))
    print_output(result, args.json)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="notebooklm-study",
        description="Course transcript workflows for NotebookLM",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    login_parser = subparsers.add_parser("login", help="Authenticate with NotebookLM")
    login_parser.set_defaults(func=handle_login)

    doctor_parser = subparsers.add_parser("doctor", help="Check local NotebookLM setup and authentication")
    doctor_parser.add_argument("--fix", action="store_true", help="Repair backend setup issues when possible")
    doctor_parser.add_argument("--json", action="store_true", help="Output JSON")
    doctor_parser.set_defaults(func=handle_doctor)

    artifact_knobs_parser = subparsers.add_parser(
        "artifact-knobs",
        help="Show artifact knobs, choices, and built-in defaults",
    )
    artifact_knobs_parser.add_argument("--json", action="store_true", help="Output JSON")
    artifact_knobs_parser.set_defaults(func=handle_artifact_knobs)

    artifact_list_parser = subparsers.add_parser(
        "artifact-list",
        help="List NotebookLM artifacts in a notebook",
    )
    artifact_list_parser.add_argument("--notebook", required=True, help="Notebook ID")
    artifact_list_parser.add_argument(
        "--type",
        choices=ARTIFACT_TYPES,
        default="all",
        help="Artifact type filter",
    )
    artifact_list_parser.add_argument("--json", action="store_true", help="Output JSON")
    artifact_list_parser.set_defaults(func=handle_artifact_list)

    artifact_get_parser = subparsers.add_parser(
        "artifact-get",
        help="Show details for one artifact",
    )
    artifact_get_parser.add_argument("--notebook", required=True, help="Notebook ID")
    artifact_get_parser.add_argument("artifact_id", help="Artifact ID or unique prefix")
    artifact_get_parser.add_argument("--json", action="store_true", help="Output JSON when possible")
    artifact_get_parser.set_defaults(func=handle_artifact_get)

    artifact_wait_parser = subparsers.add_parser(
        "artifact-wait",
        help="Wait for an artifact to finish generating",
    )
    artifact_wait_parser.add_argument("--notebook", required=True, help="Notebook ID")
    artifact_wait_parser.add_argument("artifact_id", help="Artifact ID or unique prefix")
    artifact_wait_parser.add_argument(
        "--timeout",
        type=positive_int,
        default=300,
        help="Maximum seconds to wait",
    )
    artifact_wait_parser.add_argument(
        "--interval",
        type=positive_int,
        default=2,
        help="Seconds between status checks",
    )
    artifact_wait_parser.add_argument("--json", action="store_true", help="Output JSON")
    artifact_wait_parser.set_defaults(func=handle_artifact_wait)

    artifact_suggestions_parser = subparsers.add_parser(
        "artifact-suggestions",
        help="Get NotebookLM report suggestions for a notebook",
    )
    artifact_suggestions_parser.add_argument("--notebook", required=True, help="Notebook ID")
    artifact_suggestions_parser.add_argument("--json", action="store_true", help="Output JSON")
    artifact_suggestions_parser.set_defaults(func=handle_artifact_suggestions)

    artifact_download_parser = subparsers.add_parser(
        "artifact-download",
        help="Download an existing artifact by type, ID, or name",
    )
    artifact_download_parser.add_argument("--notebook", required=True, help="Notebook ID")
    artifact_download_parser.add_argument(
        "--type",
        choices=DOWNLOADABLE_ARTIFACT_TYPES,
        required=True,
        help="Artifact type to download",
    )
    artifact_download_parser.add_argument("--artifact-id", help="Artifact ID or unique prefix")
    artifact_download_parser.add_argument("--name", help="Artifact name filter for non-interactive types")
    artifact_download_parser.add_argument("--earliest", action="store_true", help="Download the earliest matching artifact")
    artifact_download_parser.add_argument(
        "--all-artifacts",
        action="store_true",
        help="Download all matching artifacts into the output directory",
    )
    artifact_download_parser.add_argument(
        "--output",
        help="Optional file path or directory, depending on the artifact and selection mode",
    )
    artifact_download_parser.add_argument(
        "--format",
        choices=DOWNLOAD_FORMATS,
        help="Download format when the artifact type supports it",
    )
    artifact_download_parser.add_argument("--dry-run", action="store_true", help="Preview without downloading")
    artifact_download_parser.add_argument("--no-clobber", action="store_true", help="Skip existing files")
    artifact_download_parser.add_argument("--open", action="store_true", help="Open the downloaded file")
    artifact_download_parser.add_argument("--json", action="store_true", help="Output JSON")
    artifact_download_parser.set_defaults(func=handle_artifact_download)

    source_list_parser = subparsers.add_parser(
        "source-list",
        help="List NotebookLM sources in a notebook",
    )
    source_list_parser.add_argument("--notebook", required=True, help="Notebook ID")
    source_list_parser.add_argument("--json", action="store_true", help="Output JSON")
    source_list_parser.set_defaults(func=handle_source_list)

    source_get_parser = subparsers.add_parser(
        "source-get",
        help="Show details for one source",
    )
    source_get_parser.add_argument("--notebook", required=True, help="Notebook ID")
    source_get_parser.add_argument("source_id", help="Source ID or unique prefix")
    source_get_parser.add_argument("--json", action="store_true", help="Output JSON when possible")
    source_get_parser.set_defaults(func=handle_source_get)

    source_guide_parser = subparsers.add_parser(
        "source-guide",
        help="Get NotebookLM's source guide for one source",
    )
    source_guide_parser.add_argument("--notebook", required=True, help="Notebook ID")
    source_guide_parser.add_argument("source_id", help="Source ID or unique prefix")
    source_guide_parser.add_argument("--json", action="store_true", help="Output JSON")
    source_guide_parser.set_defaults(func=handle_source_guide)

    source_fulltext_parser = subparsers.add_parser(
        "source-fulltext",
        help="Read the indexed full text for one source",
    )
    source_fulltext_parser.add_argument("--notebook", required=True, help="Notebook ID")
    source_fulltext_parser.add_argument("source_id", help="Source ID or unique prefix")
    source_fulltext_parser.add_argument("--output", help="Optional text output path")
    source_fulltext_parser.add_argument("--json", action="store_true", help="Output JSON")
    source_fulltext_parser.set_defaults(func=handle_source_fulltext)

    source_refresh_parser = subparsers.add_parser(
        "source-refresh",
        help="Refresh a URL or Drive source",
    )
    source_refresh_parser.add_argument("--notebook", required=True, help="Notebook ID")
    source_refresh_parser.add_argument("source_id", help="Source ID or unique prefix")
    source_refresh_parser.add_argument("--json", action="store_true", help="Output JSON")
    source_refresh_parser.set_defaults(func=handle_source_refresh)

    source_add_parser = subparsers.add_parser(
        "source-add",
        help="Add a source to an existing notebook",
    )
    source_add_parser.add_argument("--notebook", required=True, help="Notebook ID")
    source_add_parser.add_argument("content", help="URL, file path, or text content")
    source_add_parser.add_argument("--type", choices=SOURCE_TYPES, help="Source type override")
    source_add_parser.add_argument("--title", help="Title for text sources")
    source_add_parser.add_argument("--mime-type", help="MIME type for file sources")
    source_add_parser.add_argument(
        "--wait",
        action="store_true",
        help="Wait for the new source to finish processing",
    )
    source_add_parser.add_argument(
        "--timeout",
        type=positive_int,
        default=600,
        help="Wait timeout in seconds when --wait is used",
    )
    source_add_parser.add_argument("--json", action="store_true", help="Output JSON")
    source_add_parser.set_defaults(func=handle_source_add)

    source_add_drive_parser = subparsers.add_parser(
        "source-add-drive",
        help="Add a Google Drive document source to an existing notebook",
    )
    source_add_drive_parser.add_argument("--notebook", required=True, help="Notebook ID")
    source_add_drive_parser.add_argument("file_id", help="Google Drive file ID")
    source_add_drive_parser.add_argument("title", help="Source title")
    source_add_drive_parser.add_argument(
        "--mime-type",
        choices=DRIVE_MIME_TYPES,
        default="google-doc",
        help="Google Drive document type",
    )
    source_add_drive_parser.add_argument("--json", action="store_true", help="Output JSON")
    source_add_drive_parser.set_defaults(func=handle_source_add_drive)

    source_add_research_parser = subparsers.add_parser(
        "source-add-research",
        help="Search the web or Drive and add research sources",
    )
    source_add_research_parser.add_argument("--notebook", required=True, help="Notebook ID")
    source_add_research_parser.add_argument("query", help="Research query")
    source_add_research_parser.add_argument(
        "--from",
        dest="search_source",
        choices=RESEARCH_SOURCES,
        default="web",
        help="Research source",
    )
    source_add_research_parser.add_argument(
        "--mode",
        choices=RESEARCH_MODES,
        default="fast",
        help="Research depth",
    )
    source_add_research_parser.add_argument(
        "--import-all",
        action="store_true",
        help="Import all discovered sources",
    )
    source_add_research_parser.add_argument(
        "--no-wait",
        action="store_true",
        help="Start research and return immediately",
    )
    source_add_research_parser.add_argument("--json", action="store_true", help="Output JSON")
    source_add_research_parser.set_defaults(func=handle_source_add_research)

    research_wait_parser = subparsers.add_parser(
        "research-wait",
        help="Wait for an in-progress research task to finish",
    )
    research_wait_parser.add_argument("--notebook", required=True, help="Notebook ID")
    research_wait_parser.add_argument(
        "--timeout",
        type=positive_int,
        default=600,
        help="Wait timeout in seconds",
    )
    research_wait_parser.add_argument(
        "--import-all",
        action="store_true",
        help="Import all research sources after completion",
    )
    research_wait_parser.add_argument("--json", action="store_true", help="Output JSON")
    research_wait_parser.set_defaults(func=handle_research_wait)

    preset_parser = subparsers.add_parser("preset", help="Manage saved presets")
    preset_subparsers = preset_parser.add_subparsers(dest="preset_command", required=True)

    preset_list = preset_subparsers.add_parser("list", help="List preset names")
    preset_list.add_argument("--json", action="store_true", help="Output JSON")
    preset_list.set_defaults(func=handle_preset_list)

    preset_show = preset_subparsers.add_parser("show", help="Show a saved preset")
    preset_show.add_argument("name", nargs="?", help="Preset name. Uses default if omitted.")
    preset_show.add_argument("--json", action="store_true", help="Output JSON")
    preset_show.set_defaults(func=handle_preset_show)

    preset_save = preset_subparsers.add_parser("save", help="Create or update a preset")
    preset_save.add_argument("name", help="Preset name")
    add_generation_options(preset_save)
    preset_save.add_argument("--json", action="store_true", help="Output JSON")
    preset_save.set_defaults(func=handle_preset_save)

    preset_delete = preset_subparsers.add_parser("delete", help="Delete a saved preset")
    preset_delete.add_argument("name", help="Preset name")
    preset_delete.add_argument("--json", action="store_true", help="Output JSON")
    preset_delete.set_defaults(func=handle_preset_delete)

    preset_default = preset_subparsers.add_parser("set-default", help="Choose the default preset")
    preset_default.add_argument("name", help="Preset name")
    preset_default.add_argument("--json", action="store_true", help="Output JSON")
    preset_default.set_defaults(func=handle_preset_set_default)

    ingest_parser = subparsers.add_parser("ingest", help="Create a notebook and add transcripts")
    ingest_parser.add_argument("title", help="Notebook title")
    add_transcript_options(ingest_parser)
    ingest_parser.add_argument("--manifest", help="Optional manifest output path")
    ingest_parser.add_argument("--json", action="store_true", help="Output JSON")
    ingest_parser.set_defaults(func=handle_ingest)

    generate_parser = subparsers.add_parser(
        "generate",
        help="Generate outputs for an existing notebook",
    )
    generate_parser.add_argument("--notebook", required=True, help="Notebook ID")
    generate_parser.add_argument("--output-dir", required=True, help="Output folder")
    generate_parser.add_argument(
        "--source-id",
        action="append",
        default=[],
        help="Limit generation to one or more source IDs. Repeat as needed.",
    )
    add_generation_options(generate_parser)
    add_runtime_options(generate_parser)
    generate_parser.add_argument("--json", action="store_true", help="Output JSON")
    generate_parser.set_defaults(func=handle_generate)

    run_parser = subparsers.add_parser(
        "run",
        help="Create a notebook, add transcripts, and generate outputs",
    )
    run_parser.add_argument("title", help="Notebook title")
    run_parser.add_argument("--output-dir", required=True, help="Output folder")
    add_transcript_options(run_parser)
    add_generation_options(run_parser)
    add_runtime_options(run_parser)
    run_parser.add_argument("--json", action="store_true", help="Output JSON")
    run_parser.set_defaults(func=handle_run)

    render_parser = subparsers.add_parser(
        "render-mind-map",
        help="Render a NotebookLM mind map JSON file into D2 or Mermaid visuals",
    )
    render_parser.add_argument("json_path", help="Path to NotebookLM mind map JSON")
    render_parser.add_argument(
        "--output",
        help="Optional output base path. The command writes matching .d2/.mmd, .svg, and .png files.",
    )
    render_parser.add_argument(
        "--engine",
        choices=MIND_MAP_RENDER_ENGINES,
        default="d2",
        help="Render engine to use. Default: d2",
    )
    render_parser.add_argument(
        "--png",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Write the PNG output. Default: true",
    )
    render_parser.add_argument(
        "--svg",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Write the SVG output. Default: true",
    )
    render_parser.add_argument("--open", action="store_true", help="Open the rendered visual")
    render_parser.add_argument("--json", action="store_true", help="Output JSON")
    render_parser.set_defaults(func=handle_render_mind_map)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        return args.func(args)
    except BackendError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except (FileNotFoundError, KeyError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Cancelled.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
