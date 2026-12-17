"""Everyday PDF utilities: merge, split, rotate, organise, number, watermark,
protect, unlock, metadata and repair. Each function works on real PDF objects."""
from __future__ import annotations

import io
import random
import shutil
import string
import zipfile
from pathlib import Path
from typing import List, Optional, Tuple

import pymupdf as fitz
from PIL import Image, ImageDraw, ImageFont

from ..engines import find_ghostscript, run_command
from ..errors import ConversionError
from ..utils import (
    as_bool,
    as_float,
    as_int,
    parse_order,
    parse_page_spec,
    safe_stem,
    sanitize_filename,
)
from .base import Context
from .office import (
    decode_data_url,
    image_to_png_bytes,
    insert_unicode_text,
    open_pdf,
    open_pdf_unlocked,
    page_preview,
    parse_hex_color,
    save_pdf,
)
from .pdf_render import compress_pdf  # re-exported for dispatch

__all__ = [
    "merge_pdf", "split_pdf", "compress_pdf", "rotate_pdf", "organize_pdf",
    "extract_pages", "remove_pages", "add_page_numbers", "add_watermark",
    "protect_pdf", "unlock_pdf", "edit_metadata", "repair_pdf",
]


# ── Merge ────────────────────────────────────────────────────────────────────
def merge_pdf(ctx: Context) -> None:
    merged = fitz.open()
    total_sources = len(ctx.inputs)
    try:
        for i, source in enumerate(ctx.inputs):
            doc = open_pdf(source.path)
            try:
                merged.insert_pdf(doc)
            finally:
                doc.close()
            ctx.progress(5 + 85 * (i + 1) / total_sources, f"Merged {source.name}")
        try:
            meta_doc = fitz.open(str(ctx.inputs[0].path), filetype="pdf")
            try:
                first_meta = meta_doc.metadata or {}
            finally:
                meta_doc.close()
        except Exception:
            first_meta = {}
        merged.set_metadata(
            {
                "title": first_meta.get("title") or f"{safe_stem(ctx.inputs[0].name)} (merged)",
                "author": first_meta.get("author") or "",
                "subject": first_meta.get("subject") or "",
                "keywords": first_meta.get("keywords") or "",
                "creator": "Pfile",
                "producer": "Pfile / PyMuPDF",
            }
        )
        out = ctx.out_dir / f"{safe_stem(ctx.inputs[0].name, 'merged')}-merged.pdf"
        save_pdf(merged, out)
        ctx.summary.update({"source_files": total_sources, "pages": merged.page_count})
        ctx.add_output(out, out.name, "application/pdf", f"{merged.page_count} pages from {total_sources} files")
    finally:
        merged.close()
    ctx.progress(100, "Done")


# ── Split ────────────────────────────────────────────────────────────────────
def _copy_pages(src: fitz.Document, indices: List[int], target: Path) -> None:
    new = fitz.open()
    try:
        for index in indices:
            new.insert_pdf(src, from_page=index, to_page=index)
        new.set_metadata({**(src.metadata or {}), "creator": "Pfile", "producer": "Pfile / PyMuPDF"})
        save_pdf(new, target)
    finally:
        new.close()


def split_pdf(ctx: Context) -> None:
    src_file = ctx.inputs[0]
    doc = open_pdf(src_file.path)
    try:
        mode = str(ctx.options.get("mode") or "ranges")
        stem = safe_stem(src_file.name, "document")
        parts: List[Tuple[str, Path]] = []
        split_dir = ctx.temp_dir("split")
        if mode == "each":
            pages = parse_page_spec(ctx.options.get("pages"), doc.page_count)
            for n, index in enumerate(pages):
                target = split_dir / f"{stem}_page-{index + 1:03d}.pdf"
                _copy_pages(doc, [index], target)
                parts.append((target.name, target))
                ctx.progress(5 + 80 * (n + 1) / len(pages), f"Split page {index + 1}")
        else:
            raw = str(ctx.options.get("ranges") or ctx.options.get("pages") or "").strip()
            if not raw:
                raise ConversionError(
                    "Enter page ranges to split by, for example 1-3, 4-6, 7.", "invalid_pages"
                )
            tokens = [t.strip() for t in raw.split(",") if t.strip()]
            if not tokens:
                raise ConversionError("Enter at least one page range.", "invalid_pages")
            for n, token in enumerate(tokens):
                indices = parse_page_spec(token, doc.page_count)
                label = sanitize_filename(token.replace(" ", "").replace("-", "_"), f"part{n + 1}", 40)
                target = split_dir / f"{stem}_pages-{label}.pdf"
                # Avoid duplicate labels overwriting each other.
                counter = 2
                while target.exists():
                    target = split_dir / f"{stem}_pages-{label}-{counter}.pdf"
                    counter += 1
                _copy_pages(doc, indices, target)
                parts.append((target.name, target))
                ctx.progress(5 + 80 * (n + 1) / len(tokens), f"Created part {n + 1} of {len(tokens)}")

        ctx.summary.update({"source_pages": doc.page_count, "parts": len(parts)})
        if len(parts) == 1:
            out = ctx.out_dir / parts[0][0]
            shutil.copyfile(parts[0][1], out)
            ctx.add_output(out, out.name, "application/pdf", f"{ctx.summary['parts']} part")
        else:
            zip_path = ctx.out_dir / f"{stem}-split.zip"
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as bundle:
                for name, path in parts:
                    bundle.write(path, name)
            ctx.add_output(zip_path, zip_path.name, "application/zip", f"{len(parts)} separate PDFs")
        ctx.progress(100, "Done")
    finally:
        doc.close()


# ── Rotate ───────────────────────────────────────────────────────────────────
def rotate_pdf(ctx: Context) -> None:
    src = ctx.inputs[0]
    doc = open_pdf(src.path)
    try:
        pages = parse_page_spec(ctx.options.get("pages"), doc.page_count)
        raw_angle = as_int(ctx.options.get("angle"), 90)
        angle = raw_angle % 360
        if angle % 90 != 0:
            raise ConversionError("Choose a rotation of 90, 180 or 270 degrees.", "invalid_angle")
        if angle == 0:
            raise ConversionError("Choose a rotation of 90, 180 or 270 degrees.", "invalid_angle")
        for n, index in enumerate(pages):
            page = doc[index]
            page.set_rotation((page.rotation + angle) % 360)
            ctx.progress(10 + 75 * (n + 1) / len(pages), f"Rotated page {index + 1} by {angle}°")
        out = ctx.out_dir / f"{safe_stem(src.name, 'document')}-rotated.pdf"
        save_pdf(doc, out)
        ctx.summary.update({"pages_rotated": len(pages), "angle": angle})
        ctx.add_output(out, out.name, "application/pdf", f"{len(pages)} page(s) rotated {angle}°")
    finally:
        doc.close()
    ctx.progress(100, "Done")


# ── Organize ─────────────────────────────────────────────────────────────────
def organize_pdf(ctx: Context) -> None:
    src = ctx.inputs[0]
    doc = open_pdf(src.path)
    try:
        order = parse_order(ctx.options.get("order"), doc.page_count)
        new = fitz.open()
        try:
            for n, index in enumerate(order):
                new.insert_pdf(doc, from_page=index, to_page=index)
                ctx.progress(5 + 80 * (n + 1) / len(order), f"Placed page {index + 1}")
            new.set_metadata({**(doc.metadata or {}), "creator": "Pfile", "producer": "Pfile / PyMuPDF"})
            out = ctx.out_dir / f"{safe_stem(src.name, 'document')}-organized.pdf"
            save_pdf(new, out)
            removed = doc.page_count - len(set(order))
            ctx.summary.update({"source_pages": doc.page_count, "output_pages": len(order), "removed": max(removed, 0)})
            ctx.add_output(out, out.name, "application/pdf", f"{len(order)} pages in the new order")
        finally:
            new.close()
    finally:
        doc.close()
    ctx.progress(100, "Done")


# ── Extract / Remove ─────────────────────────────────────────────────────────
def extract_pages(ctx: Context) -> None:
    src = ctx.inputs[0]
    doc = open_pdf(src.path)
    try:
        pages = parse_page_spec(ctx.options.get("pages"), doc.page_count, allow_empty=False)
        ctx.progress(15, f"Extracting {len(pages)} page(s)")
        out = ctx.out_dir / f"{safe_stem(src.name, 'document')}-pages.pdf"
        _copy_pages(doc, pages, out)
        ctx.summary.update({"extracted": len(pages), "output_pages": len(pages), "pages": pages})
        ctx.add_output(out, out.name, "application/pdf", f"{len(pages)} extracted page(s)")
    finally:
        doc.close()
    ctx.progress(100, "Done")


def remove_pages(ctx: Context) -> None:
    src = ctx.inputs[0]
    doc = open_pdf(src.path)
    try:
        remove = set(parse_page_spec(ctx.options.get("pages"), doc.page_count, allow_empty=False))
        keep = [i for i in range(doc.page_count) if i not in remove]
        if not keep:
            raise ConversionError("You cannot remove every page. Leave at least one page.", "all_pages_removed")
        new = fitz.open()
        try:
            for n, index in enumerate(keep):
                new.insert_pdf(doc, from_page=index, to_page=index)
                ctx.progress(5 + 80 * (n + 1) / len(keep), f"Kept page {index + 1}")
            new.set_metadata({**(doc.metadata or {}), "creator": "Pfile", "producer": "Pfile / PyMuPDF"})
            out = ctx.out_dir / f"{safe_stem(src.name, 'document')}-removed.pdf"
            save_pdf(new, out)
            ctx.summary.update({"removed": len(remove), "output_pages": len(keep)})
            ctx.add_output(out, out.name, "application/pdf", f"{len(remove)} page(s) removed")
        finally:
            new.close()
    finally:
        doc.close()
    ctx.progress(100, "Done")


# ── Page numbers ─────────────────────────────────────────────────────────────
_ALIGN = {"left": 0, "center": 1, "right": 2}


def add_page_numbers(ctx: Context) -> None:
    src = ctx.inputs[0]
    doc = open_pdf(src.path)
    try:
        pages = parse_page_spec(ctx.options.get("pages"), doc.page_count)
        position = str(ctx.options.get("position") or "bottom-center").lower()
        if position not in {"top-left", "top-center", "top-right", "bottom-left", "bottom-center", "bottom-right"}:
            position = "bottom-center"
        vertical, horizontal = position.split("-")
        fmt = str(ctx.options.get("format") or "n")
        if fmt not in {"n", "Page n", "Page n of N", "n / N", "- n -", "n of N"}:
            fmt = "n"
        start = as_int(ctx.options.get("start"), 1, 0, 100000)
        font_size = as_float(ctx.options.get("font_size"), 10, 6, 48)
        margin = as_float(ctx.options.get("margin"), 28, 8, 120)
        color = parse_hex_color(str(ctx.options.get("color") or "#334155"), (0.2, 0.25, 0.33))
        total = doc.page_count
        for n, index in enumerate(pages):
            page = doc[index]
            number = start + n
            text = fmt.replace("N", str(total)).replace("n", str(number))
            width = page.rect.width - margin * 2
            height = font_size * 1.9
            y = margin if vertical == "top" else page.rect.height - margin - height
            rect = fitz.Rect(margin, y, margin + width, y + height)
            result = insert_unicode_text(
                page, rect, text, fontsize=font_size, color=color, align=_ALIGN[horizontal]
            )
            if result != 0:
                # Tiny pages: shrink once rather than dropping the number.
                rect = fitz.Rect(margin, y, margin + width, y + height * 1.6)
                insert_unicode_text(page, rect, text, fontsize=max(5, font_size * 0.7), color=color, align=_ALIGN[horizontal])
            ctx.progress(5 + 85 * (n + 1) / len(pages), f"Numbered page {index + 1}")
        out = ctx.out_dir / f"{safe_stem(src.name, 'document')}-numbered.pdf"
        save_pdf(doc, out)
        ctx.summary.update({"numbered_pages": len(pages), "start": start, "position": position, "format": fmt})
        ctx.add_output(out, out.name, "application/pdf", f"Page numbers on {len(pages)} page(s)")
    finally:
        doc.close()
    ctx.progress(100, "Done")


# ── Watermark ────────────────────────────────────────────────────────────────
def _text_layer(text: str, font_size: float, color_hex: str, opacity: float, rotation: float, bold: bool) -> Image.Image:
    """Render text on transparent RGBA at 3x for crisp results."""
    from ..fonts import FONT_BOLD, FONT_DEVA_BOLD, FONT_REGULAR, FONT_DEVA
    from .office import contains_devanagari

    scale = 3
    px = max(8, int(font_size * scale))
    if contains_devanagari(text):
        font_path = FONT_DEVA_BOLD if bold else FONT_DEVA
    else:
        font_path = FONT_BOLD if bold else FONT_REGULAR
    font = ImageFont.truetype(str(font_path), px)
    bbox = font.getbbox(text)
    pad = int(px * 0.35)
    width = max(2, bbox[2] - bbox[0] + pad * 2)
    height = max(2, bbox[3] - bbox[1] + pad * 2)
    rgb = tuple(int(round(c * 255)) for c in parse_hex_color(color_hex, (0.45, 0.48, 0.55)))
    alpha = int(round(max(0.0, min(1.0, opacity)) * 255))
    layer = Image.new("RGBA", (width, height), rgb + (0,))
    draw = ImageDraw.Draw(layer)
    draw.text((pad - bbox[0], pad - bbox[1]), text, font=font, fill=rgb + (alpha,))
    if rotation % 360:
        layer = layer.rotate(-rotation, expand=True, resample=Image.BICUBIC)
    return layer


def _png_bytes(img: Image.Image) -> bytes:
    buffer = io.BytesIO()
    img.save(buffer, "PNG", optimize=True)
    return buffer.getvalue()


def add_watermark(ctx: Context) -> None:
    src = ctx.inputs[0]
    doc = open_pdf(src.path)
    try:
        pages = parse_page_spec(ctx.options.get("pages"), doc.page_count)
        text = str(ctx.options.get("text") or "").strip()[:180]
        image_data = ctx.options.get("image")
        if not text and not image_data:
            raise ConversionError("Enter the watermark text or choose an image.", "missing_watermark")
        position = str(ctx.options.get("position") or "center").lower()
        if position not in {"center", "tile", "top-left", "top-right", "bottom-left", "bottom-right"}:
            position = "center"
        opacity = as_float(ctx.options.get("opacity"), 0.22, 0.03, 1.0)
        rotation = as_float(ctx.options.get("rotation"), -35, -180, 180)
        font_size = as_float(ctx.options.get("font_size"), 64, 10, 220)
        color_hex = str(ctx.options.get("color") or "#64748B")
        bold = as_bool(ctx.options.get("bold"), True)

        content_img: Image.Image | None = None
        if image_data:
            raw, _kind = decode_data_url(str(image_data))
            png = image_to_png_bytes(raw, max_side=1400)
            content_img = Image.open(io.BytesIO(png)).convert("RGBA")
            if rotation % 360:
                content_img = content_img.rotate(-rotation, expand=True, resample=Image.BICUBIC)
        if not image_data:
            content_img = _text_layer(text, font_size, color_hex, opacity, rotation, bold)
        assert content_img is not None

        for n, index in enumerate(pages):
            page = doc[index]
            pw, ph = page.rect.width, page.rect.height
            if position == "tile":
                tile = content_img.copy()
                # Keep tiles readable but never let one tile cover the whole page.
                max_w, max_h = pw * 0.55, ph * 0.3
                ratio = min(1.0, max_w / tile.width, max_h / tile.height)
                if ratio < 1.0:
                    tile = tile.resize((max(2, int(tile.width * ratio)), max(2, int(tile.height * ratio))), Image.LANCZOS)
                # Tiles already carry alpha = opacity; reduce per-tile opacity for the pattern.
                tile = _scale_alpha(tile, 0.7)
                stream = _png_bytes(tile)
                step_x = tile.width + max(48.0, tile.width * 0.35)
                step_y = tile.height + max(60.0, tile.height * 0.9)
                offset_x = -tile.width / 2
                offset_y = -tile.height / 4
                placed = 0
                y = offset_y
                while y < ph and placed < 240:
                    x = offset_x
                    while x < pw and placed < 240:
                        rect = fitz.Rect(x, y, x + tile.width, y + tile.height)
                        page.insert_image(rect, stream=stream, overlay=True)
                        placed += 1
                        x += step_x
                    y += step_y
            else:
                layer = content_img.copy()
                # Fit to 72% of page width for centre, 38% for corners.
                max_w = pw * (0.72 if position == "center" else 0.4)
                max_h = ph * (0.5 if position == "center" else 0.22)
                ratio = min(1.0, max_w / layer.width, max_h / layer.height)
                if ratio < 1.0:
                    layer = layer.resize((max(2, int(layer.width * ratio)), max(2, int(layer.height * ratio))), Image.LANCZOS)
                if position == "center":
                    x0, y0 = (pw - layer.width) / 2, (ph - layer.height) / 2
                else:
                    v, h = position.split("-")
                    mx, my = pw * 0.05, ph * 0.045
                    x0 = mx if h == "left" else pw - mx - layer.width
                    y0 = my if v == "top" else ph - my - layer.height
                page.insert_image(fitz.Rect(x0, y0, x0 + layer.width, y0 + layer.height), stream=_png_bytes(layer), overlay=True)
            ctx.progress(5 + 85 * (n + 1) / len(pages), f"Watermarked page {index + 1}")
        out = ctx.out_dir / f"{safe_stem(src.name, 'document')}-watermarked.pdf"
        save_pdf(doc, out)
        ctx.summary.update(
            {
                "watermarked_pages": len(pages),
                "position": position,
                "opacity": round(opacity, 2),
                "type": "image" if image_data else "text",
            }
        )
        ctx.add_output(out, out.name, "application/pdf", f"Watermark on {len(pages)} page(s)")
    finally:
        doc.close()
    ctx.progress(100, "Done")


def _scale_alpha(img: Image.Image, factor: float) -> Image.Image:
    r, g, b, a = img.split()
    a = a.point(lambda value: int(value * factor))
    return Image.merge("RGBA", (r, g, b, a))


# ── Protect / Unlock ─────────────────────────────────────────────────────────
def protect_pdf(ctx: Context) -> None:
    src = ctx.inputs[0]
    doc = open_pdf(src.path)
    try:
        user_pw = str(ctx.options.get("user_password") or "")
        owner_pw = str(ctx.options.get("owner_password") or "")
        if not user_pw:
            raise ConversionError("Enter a password to open the protected PDF.", "missing_password")
        if len(user_pw) > 256:
            raise ConversionError("The password is too long (maximum 256 characters).", "invalid_password")
        if not owner_pw:
            owner_pw = "".join(random.SystemRandom().choice(string.ascii_letters + string.digits) for _ in range(32))
        allow_print = as_bool(ctx.options.get("allow_print"), True)
        allow_copy = as_bool(ctx.options.get("allow_copy"), False)
        perms = fitz.PDF_PERM_ACCESSIBILITY
        if allow_print:
            perms |= fitz.PDF_PERM_PRINT | fitz.PDF_PERM_PRINT_HQ
        if allow_copy:
            perms |= fitz.PDF_PERM_COPY
        ctx.progress(20, "Encrypting with AES-256")
        new = fitz.open()
        try:
            new.insert_pdf(doc)
            new.set_metadata({**(doc.metadata or {}), "creator": "Pfile", "producer": "Pfile / PyMuPDF"})
            out = ctx.out_dir / f"{safe_stem(src.name, 'document')}-protected.pdf"
            new.save(
                str(out),
                encryption=fitz.PDF_ENCRYPT_AES_256,
                owner_pw=owner_pw,
                user_pw=user_pw,
                permissions=perms,
                garbage=4,
                deflate=True,
            )
        finally:
            new.close()
        # Verify that the output really is encrypted and opens with the password.
        check = fitz.open(str(out))
        try:
            if not check.needs_pass:
                raise ConversionError("Encryption verification failed. The output was not protected.", "protect_failed")
            if not check.authenticate(user_pw):
                raise ConversionError("Encryption verification failed. The password did not open the file.", "protect_failed")
        finally:
            check.close()
        ctx.summary.update(
            {"encryption": "AES-256", "allow_print": allow_print, "allow_copy": allow_copy, "pages": doc.page_count}
        )
        ctx.add_output(out, out.name, "application/pdf", "AES-256 password protected")
    finally:
        doc.close()
    ctx.progress(100, "Done")


def unlock_pdf(ctx: Context) -> None:
    src = ctx.inputs[0]
    if not as_bool(ctx.options.get("authorized"), False):
        raise ConversionError(
            "Confirm that you own this document or have permission to remove its password.",
            "authorization_required",
        )
    password = str(ctx.options.get("password") or "")
    doc = open_pdf_unlocked(src.path, password or None)
    try:
        was_encrypted = doc.is_encrypted
        out = ctx.out_dir / f"{safe_stem(src.name, 'document')}-unlocked.pdf"
        # Save without any encryption dictionary.
        doc.save(str(out), encryption=fitz.PDF_ENCRYPT_NONE, garbage=4, deflate=True)
        check = fitz.open(str(out))
        try:
            if check.needs_pass:
                raise ConversionError("The PDF is still encrypted after unlocking. The password may be an owner password Pfile cannot remove.", "unlock_failed")
        finally:
            check.close()
        if not was_encrypted:
            ctx.warn("not_encrypted", "This PDF was not password protected. A clean copy was saved.", "info")
        ctx.summary.update({"was_encrypted": bool(was_encrypted), "pages": doc.page_count})
        ctx.add_output(out, out.name, "application/pdf", "Password removed" if was_encrypted else "Clean copy")
    finally:
        doc.close()
    ctx.progress(100, "Done")


# ── Metadata ─────────────────────────────────────────────────────────────────
_META_KEYS = ("title", "author", "subject", "keywords", "creator", "producer")


def edit_metadata(ctx: Context) -> None:
    src = ctx.inputs[0]
    doc = open_pdf(src.path)
    try:
        current = {k: (v or "") for k, v in (doc.metadata or {}).items()}
        updated = dict(current)
        for key in _META_KEYS:
            if key in ctx.options and ctx.options[key] is not None:
                value = str(ctx.options[key])
                updated[key] = value[:600]
        if "creation_date" in ctx.options and ctx.options["creation_date"]:
            updated["creationDate"] = str(ctx.options["creation_date"])
        if "mod_date" in ctx.options and ctx.options["mod_date"]:
            updated["modDate"] = str(ctx.options["mod_date"])
        ctx.progress(35, "Writing document properties")
        doc.set_metadata(updated)
        out = ctx.out_dir / f"{safe_stem(src.name, 'document')}-metadata.pdf"
        save_pdf(doc, out)
        ctx.summary.update({"metadata": {k: updated.get(k, "") for k in _META_KEYS + ("creationDate", "modDate")}})
        ctx.add_output(out, out.name, "application/pdf", "Metadata updated")
    finally:
        doc.close()
    ctx.progress(100, "Done")


# ── Repair ───────────────────────────────────────────────────────────────────
def _verify_repaired(path: Path) -> int:
    """Open a repaired PDF and render every page. Returns the page count."""
    check = fitz.open(str(path), filetype="pdf")
    try:
        if check.needs_pass:
            raise ConversionError("The repaired file came out password protected.", "repair_failed")
        pages = check.page_count
        if pages == 0:
            raise ConversionError("The repaired file has no pages.", "repair_failed")
        for index in range(pages):
            page = check[index]
            pix = page.get_pixmap(matrix=fitz.Matrix(0.2, 0.2), alpha=False)
            if pix.width < 1 or pix.height < 1:
                raise ConversionError(f"Page {index + 1} could not be rendered after repair.", "repair_failed")
        return pages
    finally:
        check.close()


def repair_pdf(ctx: Context) -> None:
    src = ctx.inputs[0]
    out = ctx.out_dir / f"{safe_stem(src.name, 'document')}-repaired.pdf"
    claimed_pages: Optional[int] = None
    mupdf_repaired = False
    opened = False
    try:
        doc = fitz.open(str(src.path), filetype="pdf")
    except Exception:
        doc = None

    # Stage 1: MuPDF rebuild (cleans xref, object streams and page content).
    if doc is not None:
        try:
            if doc.needs_pass:
                raise ConversionError("This PDF is password protected. Unlock it before repairing it.", "pdf_encrypted")
            try:
                claimed_pages = doc.page_count
            except Exception:
                claimed_pages = None
            mupdf_repaired = bool(getattr(doc, "is_repaired", False))
            ctx.progress(25, "Rebuilding the PDF structure with MuPDF")
            candidate = ctx.scratch("mupdf-repaired.pdf")
            saved = False
            for clean in (True, False):
                try:
                    doc.save(str(candidate), garbage=4, deflate=True, clean=clean)
                    saved = True
                    break
                except Exception:
                    continue
            if saved:
                try:
                    pages = _verify_repaired(candidate)
                    shutil.copyfile(candidate, out)
                    opened = True
                except Exception:
                    opened = False
        except ConversionError:
            raise
        except Exception:
            opened = False
        finally:
            try:
                doc.close()
            except Exception:
                pass

    engine_used = "MuPDF"
    pages = 0
    if opened:
        pages = _verify_repaired(out)
    else:
        # Stage 2: Ghostscript's tolerant PDF interpreter can often rebuild files
        # whose page tree is too broken for a structural save.
        gs = find_ghostscript()
        if not gs:
            raise ConversionError(
                "This file is too damaged to recover with the installed engines. Its PDF structure could not be rebuilt.",
                "repair_failed",
            )
        ctx.progress(45, "Rebuilding the page tree with Ghostscript recovery")
        candidate = ctx.scratch("gs-repaired.pdf")
        cmd = [
            gs, "-dBATCH", "-dNOPAUSE", "-dSAFER", "-sDEVICE=pdfwrite",
            "-dPDFSTOPONERROR=false", "-dCompatibilityLevel=1.5",
            f"-sOutputFile={candidate}", str(src.path),
        ]
        try:
            run_command(cmd, timeout=150, what="PDF repair")
        except ConversionError:
            pass
        if candidate.is_file() and candidate.stat().st_size > 0:
            try:
                pages = _verify_repaired(candidate)
                shutil.copyfile(candidate, out)
                opened = True
                engine_used = "Ghostscript recovery"
            except Exception:
                opened = False
        if not opened:
            raise ConversionError(
                "This file is too damaged to recover. No readable pages could be rebuilt from it.",
                "repair_failed",
            )

    lost = 0
    if claimed_pages and claimed_pages > pages:
        lost = claimed_pages - pages
    ctx.summary.update(
        {
            "pages_recovered": pages,
            "pages_missing": lost,
            "repaired_structure": bool(mupdf_repaired or not opened or engine_used != "MuPDF"),
            "engine": engine_used,
            "size_before": src.size,
            "size_after": out.stat().st_size,
            "verified": True,
        }
    )
    ctx.warn(
        "repair_best_effort",
        "Repair rebuilds the PDF structure and renders every page to verify it."
        + (f" {lost} page(s) that were already missing or unreadable could not be recovered." if lost else " Objects that were already missing from the damaged file cannot be recovered."),
        "warning" if lost else "info",
    )
    ctx.add_output(out, out.name, "application/pdf", f"{pages} page(s) recovered and verified · {engine_used}")
    ctx.progress(100, "Done")
