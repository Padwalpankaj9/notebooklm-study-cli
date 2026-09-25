"""Preset storage for notebooklm-study."""

from __future__ import annotations

import copy
import json
import os
import tempfile
from pathlib import Path
from typing import Any

DEFAULT_PRESET_NAME = "course-review"
BOOK_DECK_PRESET_NAME = "book-deck"
DRIVING_AUDIO_PRESET_NAME = "driving-audio"

DEFAULT_CONFIG: dict[str, Any] = {
    "default_preset": DEFAULT_PRESET_NAME,
    "presets": {
        DEFAULT_PRESET_NAME: {
            "language": "en",
            "chat_mode": "learning-guide",
            "persona": None,
            "response_length": "default",
            "retry": 2,
            "artifacts": {
                "mind_map": {
                    "enabled": True,
                    "render": True,
                    "render_engine": "d2",
                    "render_png": True,
                    "render_svg": True,
                },
                "slide_deck": {
                    "enabled": True,
                    "description": "Build a study-ready slide deck from these course transcripts.",
                    "format": "presenter",
                    "length": "short",
                    "download_format": "pdf",
                },
                "infographic": {
                    "enabled": False,
                    "description": "Create a visual study infographic with key ideas, examples, and takeaways.",
                    "orientation": "portrait",
                    "detail": "standard",
                    "style": "auto",
                },
                "video": {
                    "enabled": True,
                    "description": "Create a clear teaching video that explains the main ideas and examples.",
                    "format": "explainer",
                    "style": "whiteboard",
                },
                "audio": {
                    "enabled": False,
                    "description": "Create a deep review podcast that covers the key ideas and likely exam points.",
                    "format": "deep-dive",
                    "length": "default",
                },
                "report": {
                    "enabled": False,
                    "description": None,
                    "format": "study-guide",
                    "append_instructions": None,
                },
                "flashcards": {
                    "enabled": False,
                    "description": "Focus on key terms, definitions, and exam-relevant memory hooks.",
                    "quantity": "standard",
                    "difficulty": "medium",
                    "download_format": "json",
                },
                "quiz": {
                    "enabled": False,
                    "description": "Create a quiz that tests the most important course ideas and common mistakes.",
                    "quantity": "standard",
                    "difficulty": "medium",
                    "download_format": "json",
                },
                "data_table": {
                    "enabled": False,
                    "description": "Create a comparison table of the major ideas, metrics, and pitfalls in these sources.",
                },
            },
        },
        BOOK_DECK_PRESET_NAME: {
            "language": "en",
            "chat_mode": "learning-guide",
            "persona": None,
            "response_length": "default",
            "retry": 2,
            "artifacts": {
                "mind_map": {
                    "enabled": False,
                    "render": True,
                    "render_engine": "d2",
                    "render_png": True,
                    "render_svg": True,
                },
                "slide_deck": {
                    "enabled": True,
                    "description": "Build an ordered learning deck from these book chapters using simple language.",
                    "format": "presenter",
                    "length": "default",
                    "download_format": "pdf",
                },
                "infographic": {
                    "enabled": False,
                    "description": "Create a visual study infographic with key ideas, examples, and takeaways.",
                    "orientation": "portrait",
                    "detail": "standard",
                    "style": "auto",
                },
                "video": {
                    "enabled": False,
                    "description": "Create a clear teaching video that explains the main ideas and examples.",
                    "format": "explainer",
                    "style": "whiteboard",
                },
                "audio": {
                    "enabled": False,
                    "description": "Create a deep review podcast that covers the key ideas and likely exam points.",
                    "format": "deep-dive",
                    "length": "default",
                },
                "report": {
                    "enabled": False,
                    "description": None,
                    "format": "study-guide",
                    "append_instructions": None,
                },
                "flashcards": {
                    "enabled": False,
                    "description": "Focus on key terms, definitions, and exam-relevant memory hooks.",
                    "quantity": "standard",
                    "difficulty": "medium",
                    "download_format": "json",
                },
                "quiz": {
                    "enabled": False,
                    "description": "Create a quiz that tests the most important course ideas and common mistakes.",
                    "quantity": "standard",
                    "difficulty": "medium",
                    "download_format": "json",
                },
                "data_table": {
                    "enabled": False,
                    "description": "Create a comparison table of the major ideas, metrics, and pitfalls in these sources.",
                },
            },
        },
        DRIVING_AUDIO_PRESET_NAME: {
            "language": "en",
            "chat_mode": "learning-guide",
            "persona": None,
            "response_length": "default",
            "retry": 2,
            "artifacts": {
                "mind_map": {
                    "enabled": False,
                },
                "slide_deck": {
                    "enabled": False,
                },
                "infographic": {
                    "enabled": False,
                },
                "video": {
                    "enabled": False,
                },
                "audio": {
                    "enabled": True,
                    "description": "Create a long, detailed deep-dive walkthrough of all the material. Cover every major section in order, explain ideas with concrete examples, and end with the key takeaways. Make it engaging and easy to follow while driving.",
                    "format": "deep-dive",
                    "length": "long",
                },
                "report": {
                    "enabled": False,
                },
                "flashcards": {
                    "enabled": False,
                },
                "quiz": {
                    "enabled": False,
                },
                "data_table": {
                    "enabled": False,
                },
            },
        },
    },
}


def get_state_home() -> Path:
    """Allow a local override so tests do not touch the real home folder."""
    override = os.environ.get("NOTEBOOKLM_STUDY_HOME")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".config" / "notebooklm-study-cli"


def get_config_path() -> Path:
    return get_state_home() / "config.json"


def _deep_merge(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    """Merge nested settings so preset overrides stay small."""
    merged = copy.deepcopy(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
            continue
        if value is not None:
            merged[key] = copy.deepcopy(value)
    return merged


def load_config() -> dict[str, Any]:
    path = get_config_path()
    if not path.exists():
        return save_config(copy.deepcopy(DEFAULT_CONFIG))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid config JSON at {path}: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Invalid config at {path}: expected a JSON object")
    return _deep_merge(DEFAULT_CONFIG, data)


def save_config(config: dict[str, Any]) -> dict[str, Any]:
    path = get_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(config, indent=2, ensure_ascii=False) + "\n"
    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        dir=path.parent,
        prefix=f".{path.name}.",
        delete=False,
    ) as handle:
        temp_path = Path(handle.name)
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp_path, path)
    return config


def get_preset(config: dict[str, Any], name: str | None = None) -> dict[str, Any]:
    preset_name = name or config["default_preset"]
    presets = config.get("presets", {})
    if preset_name not in presets:
        raise KeyError(f"Unknown preset: {preset_name}")
    base = config["presets"][DEFAULT_PRESET_NAME]
    return _deep_merge(base, presets[preset_name])


def upsert_preset(config: dict[str, Any], name: str, updates: dict[str, Any]) -> dict[str, Any]:
    current = config.get("presets", {}).get(name, {})
    merged = _deep_merge(DEFAULT_CONFIG["presets"][DEFAULT_PRESET_NAME], current)
    config.setdefault("presets", {})[name] = _deep_merge(merged, updates)
    return save_config(config)


def delete_preset(config: dict[str, Any], name: str) -> dict[str, Any]:
    if name == DEFAULT_PRESET_NAME:
        raise ValueError(f"Cannot delete built-in preset: {DEFAULT_PRESET_NAME}")
    if name == config.get("default_preset"):
        raise ValueError("Cannot delete the active default preset")
    presets = config.get("presets", {})
    if name not in presets:
        raise KeyError(f"Unknown preset: {name}")
    del presets[name]
    return save_config(config)


def set_default_preset(config: dict[str, Any], name: str) -> dict[str, Any]:
    if name not in config.get("presets", {}):
        raise KeyError(f"Unknown preset: {name}")
    config["default_preset"] = name
    return save_config(config)


def resolve_preset(config: dict[str, Any], name: str | None, overrides: dict[str, Any]) -> dict[str, Any]:
    preset = get_preset(config, name)
    return _deep_merge(preset, overrides)
