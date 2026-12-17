"""Job endpoints: start, poll, cancel, download and delete conversions."""
from __future__ import annotations

from typing import Any, Dict, Optional
from urllib.parse import quote

from fastapi import APIRouter, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ..errors import PfileError
from ..jobs import manager
from ..utils import sanitize_filename

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


class JobCreate(BaseModel):
    upload_id: str
    tool: str
    options: Dict[str, Any] = Field(default_factory=dict)


def _download_headers(name: str) -> dict:
    safe = sanitize_filename(name, "download")
    ascii_fallback = safe.encode("ascii", "ignore").decode().strip() or "pfile-download"
    ascii_fallback = ascii_fallback.replace('"', "").replace("\\", "")
    return {
        "Content-Disposition": f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{quote(safe)}",
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
    }


@router.post("", status_code=202)
def create_job(payload: JobCreate) -> dict:
    job = manager.create_job(payload.upload_id, payload.tool, payload.options)
    return job.public()


@router.get("/{job_id}")
def read_job(job_id: str) -> dict:
    return manager.get_job(job_id).public()


@router.post("/{job_id}/cancel")
def cancel_job(job_id: str) -> dict:
    return manager.cancel_job(job_id).public()


@router.delete("/{job_id}", status_code=204)
def delete_job(job_id: str) -> Response:
    manager.delete_job(job_id)
    return Response(status_code=204)


@router.get("/{job_id}/download/{file_id}")
def download_file(job_id: str, file_id: str) -> FileResponse:
    info = manager.output_info(job_id, file_id)
    if info is None:
        raise PfileError("This download is no longer available. It may have expired or been deleted.", "not_found", 410)
    path, name, mime = info
    return FileResponse(path, media_type=mime, headers=_download_headers(name))


@router.get("/{job_id}/download-zip")
def download_zip(job_id: str) -> FileResponse:
    job = manager.get_job(job_id)
    path = manager.zip_path_for(job_id)
    if path is None:
        if job.status != "completed":
            raise PfileError("The conversion is not complete yet.", "not_ready", 409)
        raise PfileError("This ZIP download is no longer available.", "not_found", 410)
    return FileResponse(path, media_type="application/zip", headers=_download_headers("pfile-converted-files.zip"))
