"""Conversion context shared by all service modules."""
from __future__ import annotations

import mimetypes
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from ..errors import ConversionError
from ..utils import atomic_write_json, sanitize_filename, unique_filename


@dataclass
class InputFile:
    path: Path
    name: str
    ext: str
    size: int


@dataclass
class Context:
    tool: str
    inputs: List[InputFile]
    options: Dict
    out_dir: Path
    work_dir: Path
    progress_file: Optional[Path] = None
    _progress: int = 0
    warnings: List[dict] = field(default_factory=list)
    summary: dict = field(default_factory=dict)
    outputs: List[dict] = field(default_factory=list)

    # ── progress ─────────────────────────────────────────────────────────────
    def progress(self, percent: float, stage: str = "") -> None:
        value = int(max(0, min(100, round(percent))))
        if self.progress_file is not None:
            atomic_write_json(
                self.progress_file, {"progress": value, "stage": stage, "pid": os.getpid()}
            )
        self._progress = value

    def warn(self, code: str, message: str, severity: str = "warning") -> None:
        """Attach a non-fatal, user-visible notice (deduplicated)."""
        for existing in self.warnings:
            if existing.get("code") == code and existing.get("message") == message:
                return
        self.warnings.append({"code": code, "message": message, "severity": severity})

    # ── outputs ──────────────────────────────────────────────────────────────
    def add_output(
        self,
        path: Path,
        filename: str,
        mime: Optional[str] = None,
        description: str = "",
    ) -> dict:
        path = Path(path)
        if not path.is_file() or path.stat().st_size == 0:
            raise ConversionError("The converter did not produce a usable output file.")
        name = unique_filename([o["name"] for o in self.outputs], sanitize_filename(filename))
        mime = mime or mimetypes.guess_type(name)[0] or "application/octet-stream"
        entry = {
            "path": str(path),
            "name": name,
            "size": path.stat().st_size,
            "mime": mime,
            "description": description,
        }
        self.outputs.append(entry)
        return entry

    def scratch(self, name: str) -> Path:
        """A fresh path inside this job's private work directory."""
        target = self.work_dir / sanitize_filename(name, "work")
        target.parent.mkdir(parents=True, exist_ok=True)
        return target

    def temp_dir(self, name: str) -> Path:
        target = self.work_dir / sanitize_filename(name, "tmp")
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
        target.mkdir(parents=True, exist_ok=True)
        return target
