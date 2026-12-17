"""Isolated conversion worker process.

The API starts one short-lived Python process per job:
    python -m app.worker /path/to/job/work/request.json

The worker reads the request, runs the tool's service module, writes progress
to ``progress.json`` and finishes with ``result.json``. Running conversions in
a separate process gives each job private memory, a hard timeout controlled by
the supervisor and no shared state with the web server.
"""
from __future__ import annotations

import json
import sys
import time
import traceback
from pathlib import Path

from .errors import ConversionError, PfileError
from .services.base import Context, InputFile
from .services.dispatch import run_tool
from .utils import atomic_write_json, read_json


def main(argv: list) -> int:
    if len(argv) != 2:
        print("usage: python -m app.worker REQUEST_JSON", file=sys.stderr)
        return 2
    request_path = Path(argv[1]).resolve()
    request = read_json(request_path)
    if not isinstance(request, dict):
        print(f"Invalid request file: {request_path}", file=sys.stderr)
        return 2

    job_dir = Path(request["job_dir"]).resolve()
    out_dir = Path(request["output_dir"]).resolve()
    work_dir = Path(request["work_dir"]).resolve()
    progress_file = Path(request["progress_file"]).resolve()
    result_file = job_dir / "result.json"
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    inputs = [
        InputFile(path=Path(item["path"]), name=item["name"], ext=item["ext"], size=int(item["size"]))
        for item in request["inputs"]
    ]
    ctx = Context(
        tool=request["tool"],
        inputs=inputs,
        options=request.get("options") or {},
        out_dir=out_dir,
        work_dir=work_dir,
        progress_file=progress_file,
    )
    ctx.progress(1, "Starting conversion")
    started = time.time()
    try:
        run_tool(ctx)
        ctx.progress(100, "Done")
        result = {
            "status": "completed",
            "tool": ctx.tool,
            "outputs": ctx.outputs,
            "warnings": ctx.warnings,
            "summary": ctx.summary,
            "duration_seconds": round(time.time() - started, 2),
        }
    except PfileError as exc:
        result = {
            "status": "failed",
            "tool": ctx.tool,
            "error": exc.message,
            "code": exc.code,
            "warnings": ctx.warnings,
            "duration_seconds": round(time.time() - started, 2),
        }
    except ConversionError as exc:
        result = {
            "status": "failed",
            "tool": ctx.tool,
            "error": exc.message,
            "code": exc.code,
            "warnings": ctx.warnings,
            "duration_seconds": round(time.time() - started, 2),
        }
    except Exception as exc:  # unexpected: log details, show a safe message
        traceback.print_exc()
        print(f"[pfile-worker] job={request.get('job_id')} failed: {exc}", file=sys.stderr)
        result = {
            "status": "failed",
            "tool": ctx.tool,
            "error": "The conversion stopped unexpectedly. The file may use an unsupported feature or be damaged. "
                     "Try another tool or a simpler file.",
            "code": "internal_error",
            "warnings": ctx.warnings,
            "duration_seconds": round(time.time() - started, 2),
        }
    try:
        atomic_write_json(result_file, result)
    except OSError:
        print("Could not write result.json", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
