#!/usr/bin/env python3
"""Prepare a non-destructive thesis build workspace and render Mermaid figures."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})([^\r\n]*)$")
FIGURE = re.compile(
    r'^ {0,3}!?\[((?:\\.|[^]\\])+)]\((<[^>]+>|[^()\s]+)'
    r'(?:[ \t]+(?:"[^"]*"|\'[^\']*\'))?\)'
    r'([ \t]*\{[^{}\r\n]+})?[ \t]*$'
)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

PUPPETEER_CONFIG: dict[str, list[str]] = {
    "args": ["--no-sandbox", "--disable-setuid-sandbox"]
}

PUPPETEER_CACHE = Path(os.environ.get("PUPPETEER_CACHE_DIR", "/opt/puppeteer/cache"))
PUPPETEER_CONFIG_FILE = PUPPETEER_CACHE.parent / "puppeteer-config.json"


def extract_caption(content: str, match_start: int) -> str:
    before = content[:match_start]
    headings = re.findall(r"^(#+)\s+(.+)$", before, re.MULTILINE)
    return headings[-1][1] if headings else "Diagram"


def ensure_puppeteer_config() -> None:
    PUPPETEER_CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    if not PUPPETEER_CONFIG_FILE.exists():
        PUPPETEER_CONFIG_FILE.write_text(json.dumps(PUPPETEER_CONFIG, indent=2))


def find_chrome_executable() -> str | None:
    executable = os.environ.get("PUPPETEER_EXECUTABLE_PATH")
    if executable and Path(executable).is_file() and os.access(executable, os.X_OK):
        return executable
    cache_dir = PUPPETEER_CACHE
    if not cache_dir.exists():
        return None
    chrome_binaries = list(cache_dir.rglob("chrome-headless-shell"))
    if not chrome_binaries:
        return None
    for binary in chrome_binaries:
        if binary.is_file() and os.access(binary, os.X_OK):
            return str(binary)
    binary = chrome_binaries[0]
    binary.chmod(0o755)
    return str(binary)


def render_mermaid(mermaid_code: str, output_path: Path, *,
                   scale: int = 1, background: str = "transparent",
                   theme_config: Path | None = None) -> bool:
    if theme_config is not None and not theme_config.is_file():
        raise ValueError(f"Missing Mermaid theme: {theme_config}")
    ensure_puppeteer_config()
    chrome_path = find_chrome_executable()
    if not chrome_path:
        print("  Error: Could not find chrome-headless-shell executable")
        return False
    env = os.environ.copy()
    env.update({
        "PUPPETEER_CACHE_DIR": str(PUPPETEER_CACHE),
        "PUPPETEER_EXECUTABLE_PATH": chrome_path,
    })
    with tempfile.NamedTemporaryFile(mode="w", suffix=".mmd", delete=False) as f:
        f.write(mermaid_code)
        temp_mmd = f.name
    try:
        cli = shutil.which('mmdc')
        result = subprocess.run(
            [
                *([cli] if cli else ['npx', 'mmdc']),
                '-i', temp_mmd,
                '-o', str(output_path),
                '-e', 'png',
                '-b', background,
                '-s', str(scale),
                *(['-c', str(theme_config)] if theme_config is not None else []),
                '-w', '1200',
                '-H', '800',
                '-p', str(PUPPETEER_CONFIG_FILE),
            ],
            capture_output=True, text=True, timeout=120, env=env,
        )
        if result.returncode != 0:
            print(f"  mmdc error: {result.stderr}")
            return False
        return True
    finally:
        Path(temp_mmd).unlink(missing_ok=True)


def safe_path(root: Path, relative: Path) -> Path:
    """Reject symlinks and paths outside the repository."""
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"Unsafe path: {relative}")
    path = root
    for part in relative.parts:
        path = path / part
        if path.is_symlink():
            raise ValueError(f"Symlink not supported: {path}")
    return path


def diagram_source(root: Path, chapter: Path, destination: str) -> Path | None:
    """Resolve a local .mmd reference relative to its original chapter."""
    if destination.startswith("<") and destination.endswith(">"):
        destination = destination[1:-1]
    url = urlsplit(destination)
    decoded = unquote(url.path)
    if not decoded.lower().endswith(".mmd"):
        return None
    if (url.scheme or url.netloc or url.query or url.fragment or
            decoded.startswith("/") or "\\" in decoded or "\x00" in decoded):
        raise ValueError(f"Invalid local Mermaid reference: {destination}")
    relative = Path(os.path.normpath(str(chapter.parent.relative_to(root) / decoded)))
    if not relative.is_relative_to(Path("doc/diagrams")):
        raise ValueError(f"Mermaid reference must be under doc/diagrams/: {destination}")
    # Check the original path components as well, so symlink/../ cannot bypass
    # the normalized path check. Ordinary .. from a chapter is permitted.
    current = chapter.parent
    for part in Path(decoded).parts:
        current = current.parent if part == ".." else current / part
        if not current.is_relative_to(root) or current.is_symlink():
            raise ValueError(f"Unsafe Mermaid reference: {destination}")
    path = safe_path(root, relative)
    if not path.is_file():
        raise ValueError(f"Missing Mermaid diagram: {relative}")
    return path


def asset_source(root: Path, chapter: Path, destination: str) -> Path | None:
    """Recognize local figure sources and generated charts, not arbitrary output files."""
    raw = destination.removeprefix("<").removesuffix(">")
    url = urlsplit(raw)
    decoded = unquote(url.path)
    if Path(decoded).suffix.lower() not in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}:
        return None
    if url.scheme or url.netloc or url.query or url.fragment or decoded.startswith("/") or "\\" in decoded or "\x00" in decoded:
        return None
    relative = Path(os.path.normpath(str(chapter.parent.relative_to(root) / decoded)))
    if not (relative.is_relative_to(Path("doc/assets")) or
            relative.is_relative_to(Path("output/charts"))):
        return None
    current = chapter.parent
    for part in Path(decoded).parts:
        current = current.parent if part == ".." else current / part
        if not current.is_relative_to(root) or current.is_symlink():
            raise ValueError(f"Unsafe asset reference: {destination}")
    path = safe_path(root, relative)
    if not path.is_file():
        raise ValueError(f"Missing figure asset: {relative}")
    return path


def prepare_chapter(
        root: Path,
        chapter: Path,
        content: str,
        image: Callable[[str], str],
) -> str:
    """Expand standalone figure links and legacy Mermaid fences, not examples.

    The caller supplies a renderer returning a workspace-relative image path.
    The source chapter is never written. Ordinary links/images are preserved.
    """
    lines = content.splitlines(keepends=True)
    result: list[str] = []
    fence: tuple[int, str, bool, list[str]] | None = None
    heading = "Diagram"
    yaml = bool(
        lines and lines[0].strip() == "---" and any(
            line.strip() in {"---", "..."} for line in lines[1:]
        )
    )
    comment = False
    for index, line in enumerate(lines):
        stripped = line.rstrip("\r\n")
        if yaml:
            result.append(line)
            if index > 0 and stripped.strip() in {"---", "..."}:
                yaml = False
            continue
        match = FENCE.fullmatch(stripped)
        if fence is not None:
            start, marker, mermaid, code = fence
            if (match and match[1][0] == marker[0] and len(match[1]) >= len(marker)
                    and not match[2].strip()):
                if mermaid:
                    result.append(f"![{heading}]({image(''.join(code))})\n")
                else:
                    result.append(line)
                fence = None
            elif mermaid:
                code.append(line)
            else:
                result.append(line)
            continue
        if comment or "<!--" in stripped:
            # Do not expand Markdown inside HTML comments.
            comment = (
                stripped.rfind("<!--") > stripped.rfind("-->")
                if "<!--" in stripped
                else "-->" not in stripped
            )
            result.append(line)
            continue
        if match and (match[1][0] != "`" or "`" not in match[2]):
            language = match[2].strip().split(maxsplit=1)
            mermaid = bool(language and language[0].lower() == "mermaid")
            fence = (index + 1, match[1], mermaid, [])
            if not mermaid:
                result.append(line)
            continue
        header = re.match(r"^#{1,6} +(.+?) *#* *$", stripped)
        if header:
            heading = header[1].replace("[", r"\[").replace("]", r"\]")
        link = FIGURE.fullmatch(stripped)
        if link:
            try:
                source = diagram_source(root, chapter, link[2])
                if source is not None:
                    attributes = (link[3] or "").strip()
                    result.append(f"\n![{link[1]}]({image(source.read_text(encoding='utf-8'))}){attributes}\n\n")
                    continue
                asset = asset_source(root, chapter, link[2])
                if asset is not None:
                    if asset.is_relative_to(root / "output/charts"):
                        result.append(f"![{link[1]}]({asset.relative_to(root).as_posix()}){(link[3] or '').strip()}\n")
                    else:
                        result.append(line if stripped.lstrip().startswith("![") else f"![{link[1]}]({link[2]}){(link[3] or '').strip()}\n")
                    continue
            except (ValueError, OSError, UnicodeError) as exc:
                raise ValueError(f"{chapter.name}:{index + 1}: {exc}") from exc
        result.append(line)
    if fence is not None and fence[2]:
        raise ValueError(f"{chapter.name}:{fence[0]}: unclosed Mermaid fence")
    return "".join(result)


def prepare_thesis(
        root: Path | str,
        workspace: Path | str,
        renderer: Callable[[str, Path], bool] | None = None,
) -> Path:
    """Stage chapters and freshly rendered PNGs below an empty output workspace."""
    resolved_root = Path(root).resolve()
    requested = Path(os.path.abspath(workspace))
    if not requested.is_relative_to(resolved_root / "output") or requested == resolved_root / "output":
        raise ValueError("Thesis workspace must be a dedicated directory under output/")
    resolved_workspace = safe_path(resolved_root, requested.relative_to(resolved_root))
    if resolved_workspace.exists() and (not resolved_workspace.is_dir() or any(resolved_workspace.iterdir())):
        raise ValueError("Thesis workspace must be empty")
    thesis = safe_path(resolved_root, Path("doc/thesis"))
    chapters = sorted(thesis.glob("*.md"))
    if not chapters:
        raise ValueError(f"No Markdown chapters in {thesis}")
    staged = resolved_workspace / "chapters"
    figures = resolved_workspace / "rendered_diagrams"
    staged.mkdir(parents=True)
    figures.mkdir()
    # Theme is a build input, not a modification to the approved Mermaid.
    theme = safe_path(resolved_root, Path("config/pandoc/mermaid-thesis.json"))
    active_renderer: Callable[[str, Path], bool] = (
        (lambda code, target: render_mermaid(code, target, scale=3, background="white",
                                             theme_config=theme))
        if renderer is None else renderer
    )
    rendered: set[str] = set()

    def image(code: str) -> str:
        if not code.strip():
            raise ValueError("Empty Mermaid diagram")
        digest = hashlib.sha256(code.encode("utf-8")).hexdigest()
        name = f"diagram_{digest}.png"
        target = figures / name
        if digest not in rendered:
            print(f"  Rendering: {name}", flush=True)
            if not active_renderer(code, target) or not target.is_file():
                raise ValueError(f"Mermaid render failed: {name}")
            with target.open("rb") as handle:
                if handle.read(len(PNG_SIGNATURE)) != PNG_SIGNATURE:
                    raise ValueError(f"Mermaid did not produce PNG: {name}")
            rendered.add(digest)
        return f"rendered_diagrams/{name}"

    for chapter in chapters:
        safe_path(resolved_root, chapter.relative_to(resolved_root))
        content = chapter.read_bytes().decode("utf-8")
        prepared = prepare_chapter(resolved_root, chapter, content, image)
        (staged / chapter.name).write_text(prepared, encoding="utf-8")
    return staged


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--workspace", type=Path, required=True,
        help="Empty build directory under output/",
    )
    args = parser.parse_args()
    try:
        directory = prepare_thesis(ROOT, args.workspace)
    except (ValueError, OSError, UnicodeError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"Thesis preparation blocked: {exc}\n")
    print(f"Prepared thesis chapters: {directory}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())