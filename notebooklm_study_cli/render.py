"""Render helpers for NotebookLM study artifacts."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def _escape_label(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def build_mermaid_from_mind_map(data: dict) -> str:
    """Convert NotebookLM mind map JSON into a Mermaid flowchart."""
    lines = ["flowchart TD"]
    counter = 0

    def walk(node: dict, parent_id: str | None = None) -> None:
        nonlocal counter
        counter += 1
        node_id = f"n{counter}"
        label = _escape_label(node["name"])
        lines.append(f'    {node_id}["{label}"]')
        if parent_id:
            lines.append(f"    {parent_id} --> {node_id}")
        for child in node.get("children", []) or []:
            walk(child, node_id)

    walk(data)
    return "\n".join(lines) + "\n"


def build_d2_from_mind_map(data: dict) -> str:
    """Convert NotebookLM mind map JSON into a D2 diagram."""
    lines = ["direction: down"]
    counter = 0

    def walk(node: dict, parent_id: str | None = None) -> None:
        nonlocal counter
        counter += 1
        node_id = f"n{counter}"
        label = _escape_label(node["name"])
        lines.append(f'{node_id}: "{label}"')
        if parent_id:
            lines.append(f"{parent_id} -> {node_id}")
        for child in node.get("children", []) or []:
            walk(child, node_id)

    walk(data)
    return "\n".join(lines) + "\n"


def _find_mmdc() -> str:
    mmdc = shutil.which("mmdc")
    if not mmdc:
        raise FileNotFoundError("Mermaid CLI (mmdc) not found in PATH")
    return mmdc


def _find_d2() -> str:
    d2 = shutil.which("d2")
    if not d2:
        raise FileNotFoundError("D2 CLI (d2) not found in PATH")
    return d2


def _find_playwright_chrome() -> Path:
    base = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if base:
        browser_root = Path(base)
    else:
        browser_root = Path(__file__).resolve().parents[1] / ".runtime" / "ms-playwright"

    candidates = sorted(
        browser_root.rglob(
            "Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"
        )
    )
    if candidates:
        return candidates[-1]
    raise FileNotFoundError("Could not find a Playwright Chrome executable")


def _resolve_output_base(source: Path, output_base: Path | None) -> Path:
    if output_base is None:
        return source.with_suffix("")

    candidate = output_base.expanduser().resolve()
    if candidate.suffix in {".png", ".svg", ".d2", ".mmd"}:
        return candidate.with_suffix("")
    return candidate


def write_graph_file(
    json_path: Path,
    *,
    engine: str,
    graph_path: Path | None = None,
) -> Path:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    target = graph_path or json_path.with_suffix(".d2" if engine == "d2" else ".mmd")

    if engine == "d2":
        target.write_text(build_d2_from_mind_map(data), encoding="utf-8")
    elif engine == "mermaid":
        target.write_text(build_mermaid_from_mind_map(data), encoding="utf-8")
    else:
        raise ValueError(f"Unsupported render engine: {engine}")
    return target


def _render_with_mermaid(graph_file: Path, output_path: Path) -> None:
    mmdc = _find_mmdc()
    chrome = _find_playwright_chrome()

    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tmp:
        config_path = Path(tmp.name)
        tmp.write(
            json.dumps(
                {
                    "executablePath": str(chrome),
                    "args": ["--no-sandbox", "--disable-setuid-sandbox"],
                }
            )
        )

    try:
        subprocess.run(
            [
                mmdc,
                "-p",
                str(config_path),
                "-i",
                str(graph_file),
                "-o",
                str(output_path),
                "-w",
                "2000",
                "-H",
                "1600",
                "-b",
                "white",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
    finally:
        config_path.unlink(missing_ok=True)


def _render_with_d2(graph_file: Path, output_path: Path) -> None:
    d2 = _find_d2()
    subprocess.run(
        [
            d2,
            str(graph_file),
            str(output_path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )


def render_mind_map_visual(
    json_path: Path,
    *,
    engine: str = "d2",
    output_base: Path | None = None,
    graph_path: Path | None = None,
    render_png: bool = True,
    render_svg: bool = True,
) -> dict[str, str]:
    """Render a NotebookLM mind map JSON file into visual outputs."""
    source = json_path.expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"Mind map JSON not found: {source}")
    if not render_png and not render_svg:
        raise ValueError("Enable at least one visual output")

    base = _resolve_output_base(source, output_base)
    base.parent.mkdir(parents=True, exist_ok=True)
    graph_file = write_graph_file(
        source,
        engine=engine,
        graph_path=graph_path or base.with_suffix(".d2" if engine == "d2" else ".mmd"),
    )

    result = {
        "engine": engine,
        "json_path": str(source),
        "graph_path": str(graph_file),
    }

    if render_svg:
        svg_path = base.with_suffix(".svg")
        if engine == "d2":
            _render_with_d2(graph_file, svg_path)
        else:
            _render_with_mermaid(graph_file, svg_path)
        result["svg_path"] = str(svg_path)

    if render_png:
        png_path = base.with_suffix(".png")
        if engine == "d2":
            _render_with_d2(graph_file, png_path)
        else:
            _render_with_mermaid(graph_file, png_path)
        result["png_path"] = str(png_path)

    return result


def render_mind_map_png(
    json_path: Path,
    png_path: Path | None = None,
    mermaid_path: Path | None = None,
) -> dict[str, str]:
    """Backward-compatible PNG helper for Mermaid-based rendering."""
    result = render_mind_map_visual(
        json_path,
        engine="mermaid",
        output_base=png_path,
        graph_path=mermaid_path,
        render_png=True,
        render_svg=False,
    )
    return {
        "json_path": result["json_path"],
        "mermaid_path": result["graph_path"],
        "png_path": result["png_path"],
    }
