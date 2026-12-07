#!/usr/bin/env python3
"""Propose (never apply) Markdown-to-Mermaid-reference migration.

Only exact unique matches are automatic. Similarity is for review, not evidence.
Run from the repository root (or any directory inside it). Standard library only.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import subprocess
import textwrap
from pathlib import Path
from urllib.parse import quote

FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})([^\r\n]*)$")
OUTPUT = Path("output/diagram_migration")


def git(root: Path, *args: str, data: bytes | None = None) -> bytes:
    result = subprocess.run(["git", *args], cwd=root, input=data,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", "replace").strip() or "Git command failed")
    return result.stdout


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalize(code: str) -> str:
    # Only outer blank lines and common indentation are ignored. Preserve
    # comments, labels, inner whitespace, arrows and statement ordering.
    return textwrap.dedent(code.replace("\r\n", "\n").strip("\n")).strip("\n")


def safe_path(root: Path, relative: Path) -> Path:
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"Unsafe path: {relative}")
    target = root
    for part in relative.parts:
        target = target / part
        if target.is_symlink():
            raise ValueError(f"Symlink not supported: {relative}")
    return target


def split_lf(content: str) -> list[str]:
    parts = content.split("\n")
    return [p + "\n" for p in parts[:-1]] + ([parts[-1]] if parts[-1] else [])


def scan_blocks(content: str):
    """Recognize top-level fenced blocks, ignoring examples in other fences.

    Nested blockquotes/list fences are not rewritten. An unclosed Mermaid
    fence is reported, never automatically repaired.
    """
    lines = split_lf(content)
    opened = None
    for i, line in enumerate(lines):
        m = FENCE.fullmatch(line.rstrip("\r\n"))
        if m is None:
            continue
        marker, info = m.groups()
        if opened is not None:
            start, char, length, lang = opened
            if marker[0] == char and len(marker) >= length and not info.strip():
                if lang == "mermaid":
                    yield start, i + 1, "".join(lines[start + 1:i]), True
                opened = None
        elif marker[0] != "`" or "`" not in info:
            lang = info.strip().split(maxsplit=1)
            opened = (i, marker[0], len(marker), lang[0].lower() if lang else "")
    if opened is not None and opened[3] == "mermaid":
        yield opened[0], len(lines), "".join(lines[opened[0]+1:]), False


def diff_file(path: str, old: str, new: str) -> str:
    if old == new:
        return ""
    # Git requires the EOF marker when a line has no terminating newline.
    # split on LF only, so Unicode separators are not mistaken for Git lines.
    # Git C quoting of unusual file names is avoided by refusing them.
    if not re.fullmatch(r"[A-Za-z0-9_./-]+", path):
        raise ValueError(f"Review manually: unsupported diff pathname {path!r}")
    pieces = [f"diff --git a/{path} b/{path}\n"]
    for line in difflib.unified_diff(split_lf(old), split_lf(new), "a/" + path, "b/" + path, n=3):
        pieces.append(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n")
    return "".join(pieces)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decisions", type=Path, help="JSON map of block IDs to {path, sha256}")
    parser.add_argument("--include-thesis-links", action="store_true",
                        help="Explicitly allow plain links in thesis chapters. Requires renderer adaptation for figures.")
    args = parser.parse_args()
    root = Path(git(Path.cwd(), "rev-parse", "--show-toplevel").decode().strip()).resolve()
    decisions = json.loads(args.decisions.read_text(encoding="utf-8")) if args.decisions else {}
    if not isinstance(decisions, dict):
        raise ValueError("Decisions must be a JSON object")
    diagram_dir = safe_path(root, Path("doc/diagrams"))
    if not diagram_dir.is_dir():
        raise ValueError("doc/diagrams/ not found")
    diagrams = {}
    for path in sorted(diagram_dir.rglob("*.mmd")):
        rel = path.relative_to(root)
        safe_path(root, rel)
        if not path.is_file():
            continue
        raw = path.read_bytes()
        diagrams[rel.as_posix()] = {"sha256": sha(raw), "code": normalize(raw.decode("utf-8"))}
    if not diagrams:
        raise ValueError("No Mermaid files found in doc/diagrams/")
    report = {"schema_version": 1, "scope": "tracked Markdown files", "auto_applied": False,
              "include_thesis_links": args.include_thesis_links, "diagram_count": len(diagrams),
              "blocks": [], "skipped_files": [], "changed_files": []}
    patches = []
    used = set()
    files = sorted(set(git(root, "ls-files", "-z").decode("utf-8").split("\0")))
    for name in files:
        relative = Path(name)
        if relative.suffix.lower() != ".md":
            continue
        try:
            path = safe_path(root, relative)
            if not path.is_file():
                raise ValueError("Missing or non-regular file")
            if not re.fullmatch(r"[A-Za-z0-9_./-]+", name):
                raise ValueError("Unsupported diff pathname")
            content = path.read_bytes().decode("utf-8")
        except (OSError, UnicodeError, ValueError) as exc:
            report["skipped_files"].append({"path": name, "reason": str(exc)})
            continue
        lines = split_lf(content)
        replacements = []
        for start, end, code, closed in scan_blocks(content):
            normalized = normalize(code)
            block_id = "block_" + sha((name + "\0" + str(start + 1) + "\0" + code).encode("utf-8"))[:24]
            exact = [p for p, d in diagrams.items() if normalized and d["code"] == normalized]
            # Suggestions only; no threshold can establish semantic equivalence.
            ranked = sorted(((difflib.SequenceMatcher(None, normalized.splitlines(), d["code"].splitlines(), autojunk=False).ratio(), p)
                             for p, d in diagrams.items()), key=lambda t: (-t[0], t[1]))[:5]
            item = {"id": block_id, "document": name, "start_line": start + 1, "end_line": end,
                    "block_sha256": sha(code.encode("utf-8")), "exact_matches": exact,
                    "candidates": [{"path": p, "sha256": diagrams[p]["sha256"],
                                    "line_similarity": round(score, 4)} for score, p in ranked]}
            report["blocks"].append(item)
            chosen = None
            if block_id in decisions:
                decision = decisions[block_id]
                used.add(block_id)
                if not isinstance(decision, dict) or set(decision) != {"path", "sha256"}:
                    raise ValueError(f"Invalid decision for {block_id}")
                chosen = decision["path"]
                if chosen not in diagrams or diagrams[chosen]["sha256"] != decision["sha256"]:
                    raise ValueError(f"Unknown or changed diagram in decision {block_id}")
            if not closed:
                item["status"] = "UNCLOSED_FENCE"
                continue
            if lines[start].startswith(" "):
                item["status"] = "INDENTED_FENCE_REVIEW"
                continue
            if relative.is_relative_to(Path("doc/thesis")) and not args.include_thesis_links:
                item["status"] = "THESIS_RENDERER_REVIEW"
                continue
            if chosen is not None:
                item["status"] = "MANUAL_MAPPING"
            elif len(exact) == 1:
                chosen = exact[0]
                item["status"] = "EXACT_MATCH"
            elif len(exact) > 1:
                item["status"] = "AMBIGUOUS_EXACT_MATCH"
                continue
            else:
                item["status"] = "NEEDS_REVIEW"
                continue
            item["target"] = chosen
            item["target_sha256"] = diagrams[chosen]["sha256"]
            link = quote(os.path.relpath(root / chosen, path.parent).replace(os.sep, "/"), safe="/._-")
            label = Path(chosen).stem.replace("_", " ").replace("-", " ")
            label = label.replace("[", "\\[").replace("]", "\\]")
            ending = "\r\n" if lines[end - 1].endswith("\r\n") else "\n" if lines[end - 1].endswith("\n") else ""
            # Keep a blank line around the reference to separate it from prose.
            eol = "\r\n" if "\r\n" in lines[start] else "\n"
            prefix = eol if start > 0 and lines[start-1].strip() else ""
            suffix = eol if end < len(lines) and lines[end].strip() else ""
            replacements.append((start, end, prefix + f"[Diagram: {label}]({link})" + ending + suffix))
        if replacements:
            new = lines[:]
            for start, end, text in reversed(replacements):
                new[start:end] = [text]
            patch = diff_file(name, content, "".join(new))
            if patch:
                patches.append(patch)
                report["changed_files"].append(name)
    if set(decisions) - used:
        raise ValueError("Unknown/stale block IDs: " + ", ".join(sorted(set(decisions) - used)))
    patch_bytes = "".join(patches).encode("utf-8")
    if patch_bytes:
        git(root, "apply", "--check", "--whitespace=error", "-", data=patch_bytes)
    out = safe_path(root, OUTPUT)
    out.mkdir(parents=True, exist_ok=True)
    # Never write through a symlink or replace a tracked artifact.
    for rel in (OUTPUT / "report.json", OUTPUT / "externalize.patch"):
        safe_path(root, rel)
        if rel.as_posix() in files:
            raise ValueError(f"Refusing to overwrite tracked output: {rel}")
    counts = {}
    for item in report["blocks"]:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    report["summary"] = counts
    report["patch_sha256"] = sha(patch_bytes)
    (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "externalize.patch").write_bytes(patch_bytes)
    print(json.dumps(counts, indent=2))
    print(f"Changed documents proposed: {len(report['changed_files'])}")
    print(f"Report: {OUTPUT / 'report.json'}")
    print(f"Patch:  {OUTPUT / 'externalize.patch'}")
    print("No tracked files modified. Review the patch before applying.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, UnicodeError) as exc:
        raise SystemExit(f"Migration blocked: {exc}")
