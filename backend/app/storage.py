"""Secure upload handling and file-signature validation.

Uploaded files are never trusted by extension alone. Every file is checked
against its real magic bytes / container structure before it is accepted, and
is stored under a random name inside a per-upload private directory.
"""
from __future__ import annotations

import os
import shutil
import threading
import time
import uuid
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import olefile
from fastapi import UploadFile
from PIL import Image

from . import config
from .errors import PfileError
from .registry import TOOLS
from .utils import atomic_write_json, is_safe_id, read_json, sanitize_filename

Image.MAX_IMAGE_PIXELS = 90_000_000

MIME = {
    "pdf": "application/pdf",
    "doc": "application/msword",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "odt": "application/vnd.oasis.opendocument.text",
    "ppt": "application/vnd.ms-powerpoint",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "odp": "application/vnd.oasis.opendocument.presentation",
    "xls": "application/vnd.ms-excel",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "ods": "application/vnd.oasis.opendocument.spreadsheet",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
    "tif": "image/tiff",
    "tiff": "image/tiff",
    "bmp": "image/bmp",
    "txt": "text/plain",
    "html": "text/html",
    "htm": "text/html",
}

KIND = {
    "pdf": "pdf",
    "doc": "word", "docx": "word", "odt": "word",
    "ppt": "slides", "pptx": "slides", "odp": "slides",
    "xls": "sheets", "xlsx": "sheets", "ods": "sheets",
    "jpg": "image", "jpeg": "image", "png": "image", "webp": "image", "tif": "image", "tiff": "image", "bmp": "image",
    "txt": "text", "html": "html", "htm": "html",
}

_IMAGE_FORMATS = {"jpg": "JPEG", "jpeg": "JPEG", "png": "PNG", "webp": "WEBP", "tif": "TIFF", "tiff": "TIFF", "bmp": "BMP"}
_ODF_MIME = {
    "odt": "application/vnd.oasis.opendocument.text",
    "odp": "application/vnd.oasis.opendocument.presentation",
    "ods": "application/vnd.oasis.opendocument.spreadsheet",
}
_OOXML = {
    "docx": ("word/document.xml", "This is not a valid Word document."),
    "pptx": ("ppt/presentation.xml", "This is not a valid PowerPoint presentation."),
    "xlsx": ("xl/workbook.xml", "This is not a valid Excel workbook."),
}
_OLE_STREAMS = {
    "doc": ("WordDocument", "This is not a valid legacy Word document."),
    "xls": ("Workbook", "This is not a valid legacy Excel workbook."),
    "ppt": ("PowerPoint Document", "This is not a valid legacy PowerPoint presentation."),
}

_locks_guard = threading.Lock()
_upload_locks: Dict[str, threading.RLock] = {}


def _lock_for(upload_id: str) -> threading.RLock:
    with _locks_guard:
        lock = _upload_locks.get(upload_id)
        if lock is None:
            lock = threading.RLock()
            _upload_locks[upload_id] = lock
        return lock


# ── Signature validation ─────────────────────────────────────────────────────
def _bad(message: str, ext: str) -> PfileError:
    return PfileError(message, "invalid_file", 415, {"ext": ext})


def _starts_with(path: Path, count: int = 8192) -> bytes:
    with open(path, "rb") as handle:
        return handle.read(count)


def _validate_pdf(path: Path) -> None:
    head = _starts_with(path)
    if b"%PDF-" not in head[:1024]:
        raise _bad("This file does not have a valid PDF signature.", "pdf")


def _validate_zip_container(path: Path, ext: str) -> None:
    head = _starts_with(path, 8)
    if head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1") and ext in _OOXML:
        raise _bad(
            "This looks like a password-protected Office file. Remove its password in Office first, then upload it again.",
            ext,
        )
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            if ext in _OOXML:
                required, message = _OOXML[ext]
                if required not in names or "[Content_Types].xml" not in names:
                    raise _bad(message, ext)
            elif ext in _ODF_MIME:
                if "content.xml" not in names or "mimetype" not in names:
                    raise _bad(f"This is not a valid OpenDocument .{ext} file.", ext)
                try:
                    mimetype = archive.read("mimetype").decode("ascii", errors="ignore").strip()
                except Exception:
                    mimetype = ""
                if mimetype != _ODF_MIME[ext]:
                    raise _bad(f"The OpenDocument content does not match the .{ext} extension.", ext)
            # Guard against zip bombs that are mostly padding.
            info = archive.infolist()
            if len(info) > 50000:
                raise _bad("This archive contains too many internal parts to process safely.", ext)
    except PfileError:
        raise
    except (zipfile.BadZipFile, OSError):
        raise _bad(f"This is not a valid .{ext} file. Its internal structure is missing or damaged.", ext)


def _validate_ole(path: Path, ext: str) -> None:
    stream, message = _OLE_STREAMS[ext]
    try:
        if not olefile.isOleFile(str(path)):
            raise _bad(f"This is not a valid legacy .{ext} file.", ext)
        with olefile.OleFileIO(str(path)) as ole:
            if not ole.exists(stream):
                # Encrypted OOXML files are OLE containers with EncryptionInfo, not WordDocument.
                if ole.exists("EncryptionInfo"):
                    raise _bad(
                        "This Office file is encrypted. Remove its password in Office before uploading it.",
                        ext,
                    )
                raise _bad(message, ext)
    except PfileError:
        raise
    except Exception:
        raise _bad(message, ext)


def _validate_image(path: Path, ext: str) -> Tuple[Optional[int], Optional[int]]:
    expected = _IMAGE_FORMATS[ext]
    try:
        with Image.open(path) as img:
            img.verify()
        with Image.open(path) as img:
            actual = (img.format or "").upper()
            width, height = img.size
    except Image.DecompressionBombError:
        raise _bad("This image has too many pixels to process safely.", ext)
    except Exception:
        raise _bad(f"This is not a valid {expected} image.", ext)
    if actual != expected:
        raise _bad(f"The file content is {actual or 'unknown'}, which does not match the .{ext} extension.", ext)
    if width < 1 or height < 1 or width > 60000 or height > 60000:
        raise _bad("This image has invalid dimensions.", ext)
    return width, height


def _validate_text(path: Path, ext: str) -> None:
    raw = _starts_with(path, 65536)
    if b"\x00" in raw[:4096] and not raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise _bad("This file looks binary, not like a text document.", ext)
    if ext == "txt":
        # Plain text can be UTF-8, UTF-16 or legacy single-byte; the binary check above is enough.
        return
    else:
        decoded = None
        for enc in ("utf-8-sig", "utf-16", "utf-8", "windows-1252"):
            try:
                decoded = raw.decode(enc)
                break
            except (UnicodeDecodeError, UnicodeError):
                continue
        if decoded is None or "<" not in decoded:
            raise _bad("This file does not contain any HTML markup.", ext)


def validate_file(path: Path, ext: str) -> Tuple[str, Optional[int], Optional[int]]:
    """Validate the real signature for *ext*; return (kind, width, height)."""
    ext = ext.lower().lstrip(".")
    if ext == "pdf":
        _validate_pdf(path)
        return "pdf", None, None
    if ext in _OOXML or ext in _ODF_MIME:
        _validate_zip_container(path, ext)
        return KIND[ext], None, None
    if ext in _OLE_STREAMS:
        _validate_ole(path, ext)
        return KIND[ext], None, None
    if ext in _IMAGE_FORMATS:
        width, height = _validate_image(path, ext)
        return "image", width, height
    if ext in ("txt", "html", "htm"):
        _validate_text(path, ext)
        return KIND[ext], None, None
    raise PfileError(f".{ext} files are not supported.", "unsupported_type", 415)


# ── PDF metadata for previews ────────────────────────────────────────────────
def _pdf_info(path: Path) -> Tuple[int, List[List[float]], bool]:
    """Return (page_count, page_sizes[[w,h]], encrypted)."""
    try:
        import pymupdf as fitz

        doc = fitz.open(str(path), filetype="pdf")
        try:
            if doc.needs_pass:
                return 0, [], True
            sizes = [[round(float(p.rect.width), 2), round(float(p.rect.height), 2)] for p in doc][:4000]
            return len(sizes), sizes, False
        finally:
            doc.close()
    except Exception:
        return 0, [], False


# ── Upload lifecycle ─────────────────────────────────────────────────────────
def _upload_dir(upload_id: str) -> Path:
    if not is_safe_id(upload_id):
        raise PfileError("Upload not found.", "not_found", 404)
    return config.UPLOAD_DIR / upload_id


def _meta_path(upload_id: str) -> Path:
    return _upload_dir(upload_id) / "meta.json"


def _files_dir(upload_id: str) -> Path:
    return _upload_dir(upload_id) / "files"


def _preview_file(upload_id: str, stored: str, page: int, width: int) -> Path:
    safe_stored = Path(stored).name
    return _upload_dir(upload_id) / "previews" / f"{Path(safe_stored).stem}_p{page}_w{width}.png"


def public_upload(meta: dict) -> dict:
    upload_id = meta["id"]
    files = []
    for f in meta["files"]:
        previews: List[str] = []
        if f.get("kind") == "pdf" and f.get("page_count") and not f.get("encrypted"):
            previews = [
                f"/api/uploads/{upload_id}/files/{f['id']}/preview?page={n}"
                for n in range(1, int(f["page_count"]) + 1)
            ]
        elif f.get("kind") == "image":
            previews = [f"/api/uploads/{upload_id}/files/{f['id']}/preview"]
        files.append(
            {
                "id": f["id"],
                "name": f["name"],
                "size": f["size"],
                "ext": f["ext"],
                "kind": f["kind"],
                "mime": f["mime"],
                "page_count": f.get("page_count"),
                "page_sizes": f.get("page_sizes") or [],
                "first_page_size": (f.get("page_sizes") or [[None, None]])[0],
                "encrypted": bool(f.get("encrypted")),
                "previews": previews,
            }
        )
    return {
        "id": upload_id,
        "tool": meta["tool"],
        "files": files,
        "created_at": meta.get("created_at"),
    }


def _lock_existing(upload_id: str) -> threading.RLock:
    """Lock an upload that exists. Random IDs never create lock-table entries."""
    meta_path = _meta_path(upload_id)
    if not meta_path.is_file():
        raise PfileError("Upload not found. It may have expired.", "not_found", 404)
    return _lock_for(upload_id)


def get_upload(upload_id: str) -> dict:
    if not is_safe_id(upload_id):
        raise PfileError("Upload not found. It may have expired.", "not_found", 404)
    meta_path = _meta_path(upload_id)
    if not meta_path.is_file():
        raise PfileError("Upload not found. It may have expired.", "not_found", 404)
    with _lock_for(upload_id):
        meta = read_json(meta_path)
        if not isinstance(meta, dict) or meta.get("id") != upload_id:
            raise PfileError("Upload not found. It may have expired.", "not_found", 404)
        return meta


def _save_meta(meta: dict) -> None:
    atomic_write_json(_meta_path(meta["id"]), meta)


def _delete_stored_file(upload_id: str, stored: str) -> None:
    """Remove a stored input and any cached previews that belong to it."""
    stored_name = Path(stored).name
    try:
        (_files_dir(upload_id) / stored_name).unlink(missing_ok=True)
    except OSError:
        pass
    previews = _upload_dir(upload_id) / "previews"
    try:
        if previews.is_dir():
            for cached in previews.glob(f"{Path(stored_name).stem}_p*_w*.png"):
                cached.unlink(missing_ok=True)
    except OSError:
        pass


async def _store_one(upload_file: UploadFile, upload_id: str, tool_id: str, temp_dir: Path) -> dict:
    """Validate and persist one uploaded file. Raises PfileError on any problem."""
    tool = TOOLS[tool_id]
    original_raw = upload_file.filename or "file"
    display_name = sanitize_filename(original_raw, "file")
    if "." not in display_name:
        raise PfileError(
            f"'{display_name}' has no file extension. Supported: {', '.join('.' + e for e in tool.extensions)}.",
            "unsupported_type",
            415,
        )
    ext = display_name.rsplit(".", 1)[-1].lower()
    if ext not in tool.extensions:
        raise PfileError(
            f"'{display_name}' is not supported by {tool.name}. Supported types: {', '.join('.' + e for e in tool.extensions)}.",
            "unsupported_type",
            415,
        )
    file_id = uuid.uuid4().hex
    stored = f"{uuid.uuid4().hex}.{ext}"
    temp_path = temp_dir / f"{file_id}.part"
    size = 0
    try:
        with open(temp_path, "wb") as out:
            while True:
                chunk = await upload_file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > config.MAX_FILE_SIZE:
                    raise PfileError(
                        f"'{display_name}' is larger than the {config.MAX_FILE_SIZE // (1024 * 1024)} MB limit.",
                        "file_too_large",
                        413,
                    )
                out.write(chunk)
        if size == 0:
            raise PfileError(f"'{display_name}' is empty.", "empty_file", 400)
        # Signature and structure validation on the complete file.
        kind, width, height = validate_file(temp_path, ext)
        page_count = None
        page_sizes: List[List[float]] = []
        encrypted = False
        if kind == "pdf":
            page_count, page_sizes, encrypted = _pdf_info(temp_path)
            if not page_count and not encrypted:
                raise PfileError(f"'{display_name}' is damaged and has no readable pages.", "invalid_file", 415)
        entry = {
            "id": file_id,
            "name": display_name,
            "stored": stored,
            "ext": ext,
            "size": size,
            "kind": kind,
            "mime": MIME.get(ext, "application/octet-stream"),
            "page_count": page_count,
            "page_sizes": page_sizes,
            "encrypted": encrypted,
        }
        if width:
            entry["width"] = width
            entry["height"] = height
        files_dir = _files_dir(upload_id)
        files_dir.mkdir(parents=True, exist_ok=True)
        os.replace(temp_path, files_dir / stored)
        return entry
    finally:
        try:
            if temp_path.exists():
                temp_path.unlink()
        except OSError:
            pass
        try:
            await upload_file.close()
        except Exception:
            pass


async def create_upload(files: List[UploadFile], tool_id: str) -> dict:
    tool = TOOLS.get(tool_id)
    if not tool:
        raise PfileError("That conversion tool does not exist.", "unknown_tool", 404)
    if not files:
        raise PfileError("Choose at least one file to upload.", "no_files", 400)
    if len(files) > tool.max_files:
        raise PfileError(
            f"{tool.name} accepts at most {tool.max_files} file(s) at a time.", "too_many_files", 400
        )
    upload_id = uuid.uuid4().hex
    upload_dir = config.UPLOAD_DIR / upload_id
    temp_dir = upload_dir / "tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(upload_dir, 0o700)
    except OSError:
        pass
    entries: List[dict] = []
    try:
        for item in files:
            entries.append(await _store_one(item, upload_id, tool_id, temp_dir))
    except Exception:
        shutil.rmtree(upload_dir, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
    meta = {"id": upload_id, "tool": tool_id, "created_at": time.time(), "files": entries}
    try:
        _save_meta(meta)
    except Exception:
        shutil.rmtree(upload_dir, ignore_errors=True)
        raise
    return public_upload(meta)


async def append_files(upload_id: str, files: List[UploadFile]) -> dict:
    with _lock_existing(upload_id):
        meta = get_upload(upload_id)
    tool = TOOLS[meta["tool"]]
    if not files:
        raise PfileError("Choose at least one file to upload.", "no_files", 400)
    if len(meta["files"]) + len(files) > tool.max_files:
        raise PfileError(
            f"{tool.name} accepts at most {tool.max_files} file(s) at a time.", "too_many_files", 400
        )
    upload_dir = _upload_dir(upload_id)
    temp_dir = upload_dir / "tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    added: List[dict] = []
    try:
        try:
            for item in files:
                added.append(await _store_one(item, upload_id, meta["tool"], temp_dir))
        except Exception:
            # A failed batch must not leave already-stored files behind.
            for entry in added:
                _delete_stored_file(upload_id, entry["stored"])
            raise
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
    try:
        with _lock_existing(upload_id):
            # Re-read under the lock: the upload may have changed or expired while uploading.
            meta = get_upload(upload_id)
            if len(meta["files"]) + len(added) > tool.max_files:
                raise PfileError(
                    f"{tool.name} accepts at most {tool.max_files} file(s) at a time.", "too_many_files", 400
                )
            meta["files"].extend(added)
            _save_meta(meta)
    except Exception:
        for entry in added:
            _delete_stored_file(upload_id, entry["stored"])
        raise
    return public_upload(meta)


def remove_file(upload_id: str, file_id: str) -> dict:
    if not is_safe_id(file_id):
        raise PfileError("File not found in this upload.", "not_found", 404)
    with _lock_existing(upload_id):
        meta = get_upload(upload_id)
        target = next((f for f in meta["files"] if f["id"] == file_id), None)
        if target is None:
            raise PfileError("File not found in this upload.", "not_found", 404)
        meta["files"] = [f for f in meta["files"] if f["id"] != file_id]
        _save_meta(meta)
        _delete_stored_file(upload_id, target["stored"])
    return public_upload(meta)


def reorder_files(upload_id: str, file_ids: List[str]) -> dict:
    if not isinstance(file_ids, list) or not all(isinstance(x, str) for x in file_ids):
        raise PfileError("The new file order is not valid.", "invalid_order", 400)
    with _lock_existing(upload_id):
        meta = get_upload(upload_id)
        by_id = {f["id"]: f for f in meta["files"]}
        if len(file_ids) != len(by_id) or set(file_ids) != set(by_id.keys()):
            raise PfileError("The new file order does not match the uploaded files.", "invalid_order", 400)
        meta["files"] = [by_id[fid] for fid in file_ids]
        _save_meta(meta)
    return public_upload(meta)


def delete_upload(upload_id: str) -> None:
    if not is_safe_id(upload_id):
        return
    with _lock_for(upload_id):
        shutil.rmtree(config.UPLOAD_DIR / upload_id, ignore_errors=True)
    with _locks_guard:
        _upload_locks.pop(upload_id, None)


def file_path_for(upload_id: str, file_id: str) -> Tuple[dict, dict, Path]:
    meta = get_upload(upload_id)
    target = next((f for f in meta["files"] if f["id"] == file_id), None)
    if target is None:
        raise PfileError("File not found in this upload.", "not_found", 404)
    path = _files_dir(upload_id) / Path(target["stored"]).name
    if not path.is_file():
        raise PfileError("The uploaded file is no longer available. Upload it again.", "not_found", 404)
    return meta, target, path


def generate_preview(upload_id: str, file_id: str, page: int = 1, width: int = 460) -> Tuple[Path, str]:
    """Return (path, media_type) for a safe, cached preview image."""
    page = max(1, min(int(page), 5000))
    width = max(120, min(int(width), 1400))
    meta, target, source = file_path_for(upload_id, file_id)
    kind = target.get("kind")
    if kind == "image":
        return source, target.get("mime") or "image/png"
    if kind != "pdf":
        raise PfileError("Inline previews are available for PDF and image files.", "preview_unsupported", 415)
    if target.get("encrypted"):
        raise PfileError("This PDF is password protected, so no preview can be shown.", "pdf_encrypted", 422)
    page_count = int(target.get("page_count") or 0)
    if page < 1 or page > page_count:
        raise PfileError(f"Page {page} is outside this document (1-{page_count}).", "invalid_pages", 400)
    cache = _preview_file(upload_id, target["stored"], page, width)
    if cache.is_file():
        return cache, "image/png"
    cache.parent.mkdir(parents=True, exist_ok=True)
    try:
        import pymupdf as fitz
        from .services.office import page_preview

        doc = fitz.open(str(source), filetype="pdf")
        try:
            data = page_preview(doc, page - 1, width=width)
        finally:
            doc.close()
    except PfileError:
        raise
    except Exception as exc:
        raise PfileError("The preview could not be rendered for this PDF.", "preview_failed", 422) from exc
    tmp = cache.with_name(f".{cache.name}.{uuid.uuid4().hex}.tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, cache)
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
    return cache, "image/png"


def cleanup_expired_uploads(active_ids: Optional[set] = None) -> int:
    """Delete upload directories older than the upload TTL."""
    removed = 0
    now = time.time()
    if not config.UPLOAD_DIR.is_dir():
        return 0
    for entry in config.UPLOAD_DIR.iterdir():
        if not entry.is_dir() or not is_safe_id(entry.name):
            continue
        if active_ids and entry.name in active_ids:
            continue
        try:
            age = now - entry.stat().st_mtime
        except OSError:
            continue
        if age > config.UPLOAD_TTL_SECONDS:
            with _lock_for(entry.name):
                shutil.rmtree(entry, ignore_errors=True)
            with _locks_guard:
                _upload_locks.pop(entry.name, None)
            removed += 1
    return removed
