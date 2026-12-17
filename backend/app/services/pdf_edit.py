"""Edit PDF and Sign PDF.

Edits arrive as normalised (0..1) page coordinates from the visual editor and
are drawn as real PDF overlay objects with PyMuPDF. Rotated pages are handled
by mapping visible coordinates through the page's derotation matrix.
"""
from __future__ import annotations

from typing import Tuple

import pymupdf as fitz

from ..errors import ConversionError
from ..utils import as_bool, as_float, as_int, clamp, safe_stem
from .base import Context
from .office import (
    decode_data_url,
    image_to_png_bytes,
    insert_unicode_text,
    open_pdf,
    parse_hex_color,
    save_pdf,
)

ALLOWED_OPS = {"text", "rect", "ellipse", "line", "highlight", "image"}
MAX_OPS = 300


def _norm_rect(page: fitz.Page, op: dict, *, pad: float = 0.0) -> fitz.Rect:
    """Convert a normalised top-left rect on the visible page to page space."""
    visible = fitz.Rect(
        (as_float(op.get("x"), 0) - pad) * page.rect.width,
        (as_float(op.get("y"), 0) - pad) * page.rect.height,
        (as_float(op.get("x"), 0) + as_float(op.get("w"), 0) + pad) * page.rect.width,
        (as_float(op.get("y"), 0) + as_float(op.get("h"), 0) + pad) * page.rect.height,
    )
    visible.normalize()
    # Clip to the page.
    visible = visible & page.rect
    unrotated = visible * page.derotation_matrix
    unrotated.normalize()
    return unrotated


def _norm_point(page: fitz.Page, x: float, y: float) -> fitz.Point:
    point = fitz.Point(clamp(x, 0, 1) * page.rect.width, clamp(y, 0, 1) * page.rect.height)
    return point * page.derotation_matrix


def _page_for_op(doc: fitz.Document, op: dict, label: str) -> fitz.Page:
    index = as_int(op.get("page"), 0, 0, doc.page_count - 1)
    return doc[index]


def _draw_op(doc: fitz.Document, op: dict) -> None:
    kind = str(op.get("type") or "").lower()
    if kind not in ALLOWED_OPS:
        raise ConversionError(f"Unknown edit type '{kind}'.", "invalid_edit")
    page = _page_for_op(doc, op, kind)
    if page.rect.width <= 0 or page.rect.height <= 0:
        raise ConversionError("An edit targets a page with no visible area.", "invalid_edit")

    if kind == "text":
        text = str(op.get("text") or "")[:4000]
        if not text.strip():
            return
        rect = _norm_rect(page, op)
        if rect.width < 2 or rect.height < 2:
            raise ConversionError("A text box is too small. Draw a larger box.", "invalid_edit")
        font_size = as_float(op.get("fontSize"), 14, 5, 160)
        color = parse_hex_color(str(op.get("color") or "#111827"))
        bold = as_bool(op.get("bold"), False)
        align = {"left": 0, "center": 1, "right": 2}.get(str(op.get("align") or "left"), 0)
        # Shrink until the text fits, instead of silently clipping it.
        size = font_size
        result = 1
        while size >= 5:
            result = insert_unicode_text(
                page, rect, text, fontsize=size, color=color, bold=bold, align=align
            )
            if result == 0:
                break
            size *= 0.88
        if result != 0:
            # Last resort: place as many lines as fit and flag it.
            insert_unicode_text(page, rect, text, fontsize=5, color=color, bold=bold, align=align)
            raise ConversionError(
                "A text box is too small for its text. Make the box taller and try again.", "text_overflow"
            )
        return

    if kind in ("rect", "ellipse", "highlight"):
        rect = _norm_rect(page, op)
        if rect.width < 1 or rect.height < 1:
            raise ConversionError("A shape has no size. Draw it again.", "invalid_edit")
        color = parse_hex_color(str(op.get("color") or "#2563EB"))
        opacity = as_float(op.get("opacity"), 0.35 if kind == "highlight" else 0.9, 0.02, 1.0)
        stroke_width = as_float(op.get("strokeWidth"), 0, 0, 40) if kind == "highlight" else as_float(op.get("strokeWidth"), 2, 0, 40)
        fill_hex = str(op.get("fill") or "") if kind != "highlight" else str(op.get("color") or "#FDE047")
        fill = parse_hex_color(fill_hex, color) if fill_hex else None
        stroke = None if (kind == "highlight" or stroke_width <= 0) else color
        if kind == "highlight":
            fill, stroke = parse_hex_color(str(op.get("color") or "#FDE047"), (0.99, 0.88, 0.28)), None
        shape = page.new_shape()
        if kind == "ellipse":
            shape.draw_oval(rect)
        else:
            shape.draw_rect(rect)
        shape.finish(color=stroke, fill=fill, width=stroke_width, fill_opacity=opacity, stroke_opacity=opacity)
        shape.commit(overlay=True)
        return

    if kind == "line":
        start = _norm_point(page, as_float(op.get("x1"), 0), as_float(op.get("y1"), 0))
        end = _norm_point(page, as_float(op.get("x2"), 0), as_float(op.get("y2"), 0))
        color = parse_hex_color(str(op.get("color") or "#2563EB"))
        width = as_float(op.get("strokeWidth"), 2, 0.25, 40)
        opacity = as_float(op.get("opacity"), 0.9, 0.02, 1.0)
        shape = page.new_shape()
        shape.draw_line(start, end)
        shape.finish(color=color, width=width, stroke_opacity=opacity, lineCap=1)
        shape.commit(overlay=True)
        return

    if kind == "image":
        data_url = str(op.get("dataUrl") or "")
        if not data_url:
            raise ConversionError("An image annotation has no image data.", "invalid_image")
        raw, _ = decode_data_url(data_url)
        png = image_to_png_bytes(raw, max_side=1800)
        rect = _norm_rect(page, op)
        if rect.width < 2 or rect.height < 2:
            raise ConversionError("An image annotation has no size.", "invalid_edit")
        page.insert_image(rect, stream=png, overlay=True, keep_proportion=False)
        return


def edit_pdf(ctx: Context) -> None:
    src = ctx.inputs[0]
    ops = ctx.options.get("ops")
    if not isinstance(ops, list):
        ops = []
    if not ops:
        raise ConversionError("Add at least one edit (text, shape, highlight or image) before applying.", "no_edits")
    if len(ops) > MAX_OPS:
        raise ConversionError(f"Too many edits in one job (maximum {MAX_OPS}).", "too_many_edits")
    doc = open_pdf(src.path)
    try:
        applied = 0
        for n, op in enumerate(ops):
            if not isinstance(op, dict):
                raise ConversionError("One of the edits is not valid.", "invalid_edit")
            _draw_op(doc, op)
            applied += 1
            ctx.progress(5 + 85 * (n + 1) / len(ops), f"Applied edit {n + 1} of {len(ops)}")
        out = ctx.out_dir / f"{safe_stem(src.name, 'document')}-edited.pdf"
        save_pdf(doc, out)
        ctx.summary.update({"edits_applied": applied, "pages": doc.page_count})
        ctx.add_output(out, out.name, "application/pdf", f"{applied} edit(s) applied")
    finally:
        doc.close()
    ctx.progress(100, "Done")


def sign_pdf(ctx: Context) -> None:
    src = ctx.inputs[0]
    signatures = ctx.options.get("signatures")
    if not isinstance(signatures, list):
        signatures = []
    if not signatures:
        raise ConversionError("Draw your signature and place it on the page first.", "no_signature")
    if len(signatures) > 40:
        raise ConversionError("Too many signature placements (maximum 40).", "too_many_edits")
    doc = open_pdf(src.path)
    try:
        for n, sig in enumerate(signatures):
            if not isinstance(sig, dict):
                raise ConversionError("A signature placement is not valid.", "invalid_signature")
            raw, _ = decode_data_url(str(sig.get("dataUrl") or ""))
            png = image_to_png_bytes(raw, max_side=1800)
            page = _page_for_op(doc, sig, "signature")
            rect = _norm_rect(page, sig)
            if rect.width < 8 or rect.height < 4:
                raise ConversionError("The signature is too small. Place it again with a larger size.", "invalid_signature")
            page.insert_image(rect, stream=png, overlay=True, keep_proportion=False)
            ctx.progress(10 + 80 * (n + 1) / len(signatures), f"Placed signature {n + 1} of {len(signatures)}")
        out = ctx.out_dir / f"{safe_stem(src.name, 'document')}-signed.pdf"
        save_pdf(doc, out)
        ctx.summary.update({"signatures": len(signatures), "pages": doc.page_count})
        ctx.warn(
            "electronic_signature_notice",
            "Your drawn signature image is embedded as a visual electronic signature. "
            "It is not a certificate-based digital signature (PAdES/eIDAS).",
            "info",
        )
        ctx.add_output(out, out.name, "application/pdf", f"{len(signatures)} signature(s) placed")
    finally:
        doc.close()
    ctx.progress(100, "Done")
