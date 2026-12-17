"""Upload endpoints: create, append, remove, reorder, preview and discard."""
from __future__ import annotations

from typing import List

from fastapi import APIRouter, File, Form, Query, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .. import storage

router = APIRouter(prefix="/api/uploads", tags=["uploads"])


@router.post("", status_code=201)
async def create_upload(tool: str = Form(...), files: List[UploadFile] = File(...)) -> dict:
    return await storage.create_upload(files, tool)


@router.get("/{upload_id}")
def read_upload(upload_id: str) -> dict:
    return storage.public_upload(storage.get_upload(upload_id))


@router.post("/{upload_id}/files")
async def add_files(upload_id: str, files: List[UploadFile] = File(...)) -> dict:
    return await storage.append_files(upload_id, files)


@router.delete("/{upload_id}/files/{file_id}")
def remove_file(upload_id: str, file_id: str) -> dict:
    return storage.remove_file(upload_id, file_id)


class OrderPayload(BaseModel):
    file_ids: List[str] = Field(default_factory=list)


@router.patch("/{upload_id}/order")
def reorder(upload_id: str, payload: OrderPayload) -> dict:
    return storage.reorder_files(upload_id, payload.file_ids)


@router.get("/{upload_id}/files/{file_id}/preview")
def preview(
    upload_id: str,
    file_id: str,
    page: int = Query(1, ge=1, le=5000),
    width: int = Query(460, ge=120, le=1400),
) -> FileResponse:
    path, media_type = storage.generate_preview(upload_id, file_id, page=page, width=width)
    return FileResponse(
        path,
        media_type=media_type,
        headers={"Cache-Control": "private, max-age=600", "X-Content-Type-Options": "nosniff"},
    )


@router.delete("/{upload_id}", status_code=204)
def discard_upload(upload_id: str) -> Response:
    storage.delete_upload(upload_id)
    return Response(status_code=204)
