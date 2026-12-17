"""Health, engine status and tool catalogue endpoints."""
from __future__ import annotations

import time

from fastapi import APIRouter

from .. import __version__, config
from ..engines import engine_status
from ..registry import TOOL_LIST

router = APIRouter(prefix="/api", tags=["meta"])

_cache = {"at": 0.0, "engines": None}


def _engines_cached() -> dict:
    if _cache["engines"] is None or time.time() - _cache["at"] > 15:
        _cache["engines"] = engine_status()
        _cache["at"] = time.time()
    return _cache["engines"]


def _tool_payload() -> list:
    engines = _engines_cached()
    labels = {key: value for key, value in engines.items()}
    tools = []
    for tool in TOOL_LIST:
        missing = [name for name in tool.requires if not engines.get(name, {}).get("available")]
        item = tool.public()
        item["available"] = not missing
        item["unavailable_reason"] = (
            "Needs " + " and ".join(labels.get(name, {}).get("label", name) for name in missing)
            if missing
            else ""
        )
        tools.append(item)
    return tools


@router.get("/health")
def health() -> dict:
    engines = _engines_cached()
    return {
        "status": "ok",
        "name": "Pfile",
        "version": __version__,
        "engines": engines,
        "limits": {
            "max_file_size_mb": config.MAX_FILE_SIZE // (1024 * 1024),
            "max_files": config.MAX_FILES,
            "upload_ttl_minutes": config.UPLOAD_TTL_SECONDS // 60,
            "job_ttl_minutes": config.JOB_TTL_SECONDS // 60,
            "max_options_mb": round(config.MAX_OPTIONS_BYTES / (1024 * 1024), 1),
        },
        "ocr_languages": engines.get("tesseract", {}).get("languages", []),
    }


@router.get("/tools")
def list_tools() -> dict:
    return {"tools": _tool_payload(), "count": len(TOOL_LIST)}
