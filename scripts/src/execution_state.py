"""Atomic run-manifest persistence without making liveness claims."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile
import uuid


def new_run_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"run-{stamp}-{uuid.uuid4().hex}"


def run_manifest_path(state_file: Path, run_id: str) -> Path:
    if not re.fullmatch(r"run-[A-Za-z0-9-]+", run_id):
        raise ValueError("invalid run ID")
    return state_file.parent / "harness_runs" / run_id / "manifest.json"


def atomic_write_json(path: Path, payload: dict) -> None:
    """Replace a JSON file atomically, preserving the previous file on failure."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
