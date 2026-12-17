"""Shared helpers for opening PDFs, saving them safely and drawing with fonts."""
from __future__ import annotations

import base64
import io
import re
from pathlib import Path
from typing import Optional, Tuple

import pymupdf as fitz
from PIL import Image, ImageOps

from ..errors import ConversionError
from ..fonts import FONT_BOLD, FONT_DEVA, FONT_DEVA_BOLD, FONT_REGULAR
from ..utils import clamp

# Uploaded images are validated, but rendering still gets a sensible ceiling.
Image.MAX_IMAGE_PIXELS = 90_000_000


def open_pdf(path: Path, *, password: Optional[str] = None) -> fitz.Document:
    """Open a PDF or raise a clear, user-facing error."""
    try:
        doc = fitz.open(str(path), filetype="pdf")
    except Exception as exc:
        raise ConversionError(
            "This file could not be opened as a PDF. It may be damaged. Try Repair PDF.",
            "invalid_pdf",
        ) from exc
    if doc.needs_pass:
        if password is not None and doc.authenticate(password):
            return doc
        doc.close()
        raise ConversionError(
            "This PDF is password protected. Remove the password with Unlock PDF first.",
            "pdf_encrypted",
        )
    if doc.page_count == 0:
        doc.close()
        raise ConversionError("This PDF has no pages.", "empty_pdf")
    return doc


def open_pdf_unlocked(path: Path, password: Optional[str]) -> fitz.Document:
    try:
        doc = fitz.open(str(path), filetype="pdf")
    except Exception as exc:
        raise ConversionError(
            "This file could not be opened as a PDF. It may be damaged.",
            "invalid_pdf",
        ) from exc
    if doc.needs_pass:
        if not password or not doc.authenticate(password):
            doc.close()
            raise ConversionError(
                "The password is incorrect. Check it and try again.", "wrong_password"
            )
    elif password:
        # The file is already open; authenticating with an owner password is optional.
        doc.authenticate(password)
    return doc


def save_pdf(doc: fitz.Document, path: Path, **kwargs) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    options = {"garbage": 4, "deflate": True, "clean": False}
    options.update(kwargs)
    doc.save(str(path), **options)


def parse_hex_color(value: str, default: Tuple[float, float, float] = (0.0, 0.0, 0.0)) -> Tuple[float, float, float]:
    text = str(value or "").strip().lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", text):
        return default
    return tuple(int(text[i : i + 2], 16) / 255.0 for i in (0, 2, 4))


def rgb255(color: Tuple[float, float, float]) -> Tuple[int, int, int]:
    return tuple(int(round(clamp(c, 0.0, 1.0) * 255)) for c in color)


def register_text_font(page: fitz.Page, *, bold: bool = False, unicode_font: bool = True) -> str:
    """Register a bundled Noto font on a page and return its resource name.

    Noto Sans covers Latin, Greek, Cyrillic and Vietnamese; Devanagari has its
    own file. PyMuPDF selects one font per text box, so callers that may contain
    Devanagari pass ``devanagari=True`` via ``pick_font``.
    """
    name = "pfile_bold" if bold else "pfile_regular"
    if not unicode_font:
        return "hebo" if bold else "helv"
    page.insert_font(fontname=name, fontfile=str(FONT_BOLD if bold else FONT_REGULAR))
    return name


def contains_devanagari(text: str) -> bool:
    return any("\u0900" <= ch <= "\u097f" for ch in text or "")


def pick_font_file(text: str, bold: bool = False) -> Path:
    if contains_devanagari(text):
        return FONT_DEVA_BOLD if bold else FONT_DEVA
    return FONT_BOLD if bold else FONT_REGULAR


def insert_unicode_text(
    page: fitz.Page,
    rect: fitz.Rect,
    text: str,
    *,
    fontsize: float = 12,
    color: Tuple[float, float, float] = (0.06, 0.09, 0.16),
    bold: bool = False,
    align: int = 0,
    fontname: Optional[str] = None,
    render_mode: int = 0,
    opacity: Optional[float] = None,
    rotate: int = 0,
) -> int:
    """Insert wrapped text with a bundled Unicode font.

    PyMuPDF's ``insert_textbox`` returns the unused height (>= 0) on success and
    a negative value when the text did not fit. This wrapper normalises that to
    ``0`` on success and a positive number on overflow, so callers can simply
    check ``if result != 0``.
    """
    bold = bool(bold)
    chosen = fontname or ("pfile_deva" if contains_devanagari(text) else ("pfile_bold" if bold else "pfile_regular"))
    font_file = FONT_DEVA_BOLD if chosen == "pfile_deva_bold" else FONT_DEVA if chosen == "pfile_deva" else FONT_BOLD if bold else FONT_REGULAR
    page.insert_font(fontname=chosen, fontfile=str(font_file))
    kwargs = dict(
        fontsize=fontsize,
        fontname=chosen,
        color=color,
        align=align,
        render_mode=render_mode,
        rotate=rotate,
    )
    if opacity is not None:
        kwargs["fill_opacity"] = clamp(opacity, 0.0, 1.0)
    result = page.insert_textbox(rect, text, **kwargs)
    if result >= 0:
        return 0
    return max(1, int(round(-result)))


def decode_data_url(data_url: str, *, max_bytes: int = 8 * 1024 * 1024) -> Tuple[bytes, str]:
    """Decode a base64 data URL (signature or annotation image) safely."""
    if not isinstance(data_url, str) or not data_url.startswith("data:image/"):
        raise ConversionError("The attached image is not valid.", "invalid_image")
    match = re.match(r"^data:image/(png|jpeg|jpg|webp|gif);base64,(.+)$", data_url, re.S)
    if not match:
        raise ConversionError("Only PNG, JPG, WebP and GIF images are accepted here.", "invalid_image")
    try:
        raw = base64.b64decode(match.group(2), validate=False)
    except Exception as exc:
        raise ConversionError("The attached image could not be decoded.", "invalid_image") from exc
    if len(raw) > max_bytes:
        raise ConversionError("The attached image is too large (maximum 8 MB).", "image_too_large")
    try:
        with Image.open(io.BytesIO(raw)) as probe:
            probe.verify()
    except Exception as exc:
        raise ConversionError("The attached image is damaged or unsupported.", "invalid_image") from exc
    return raw, match.group(1)


def image_to_png_bytes(raw: bytes, *, max_side: Optional[int] = None) -> bytes:
    """Normalise any uploaded image to PNG for embedding in PDFs."""
    with Image.open(io.BytesIO(raw)) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode not in ("RGB", "RGBA", "L"):
            img = img.convert("RGBA" if "A" in img.getbands() or img.mode == "P" else "RGB")
        if max_side:
            img.thumbnail((max_side, max_side), Image.LANCZOS)
        buffer = io.BytesIO()
        img.save(buffer, format="PNG", optimize=True)
        return buffer.getvalue()


def page_preview(doc: fitz.Document, index: int, width: int = 480) -> bytes:
    page = doc[index]
    zoom = width / max(page.rect.width, 1)
    matrix = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=matrix, alpha=False)
    return pix.tobytes("png")

