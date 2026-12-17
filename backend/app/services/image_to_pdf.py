"""Images → PDF using PyMuPDF page objects."""
from __future__ import annotations

from pathlib import Path
from typing import Tuple

import pymupdf as fitz
from PIL import Image, ImageOps

from ..errors import ConversionError
from ..utils import as_float, as_int, safe_stem
from .base import Context

Image.MAX_IMAGE_PIXELS = 90_000_000

_PAGE_SIZES = {"a4": (595.28, 841.89), "letter": (612.0, 792.0), "legal": (612.0, 1008.0)}


def _prepare_image(path: Path) -> Tuple[Path, int, int, float]:
    """Return a PDF-friendly copy, pixel size and DPI hint."""
    try:
        with Image.open(path) as img:
            img.load()
            dpi_hint = float(img.info.get("dpi", (96, 96))[0] or 96)
            img = ImageOps.exif_transpose(img)
            # Flatten transparency on white so PDF pages never show black boxes.
            if img.mode in ("RGBA", "LA", "P"):
                rgba = img.convert("RGBA")
                background = Image.new("RGB", rgba.size, "white")
                background.paste(rgba, mask=rgba.split()[-1])
                img = background
            elif img.mode != "RGB":
                img = img.convert("RGB")
            work = path.with_name(path.stem + "-flat.jpg")
            img.save(work, "JPEG", quality=94, optimize=True, subsampling=0, dpi=(dpi_hint, dpi_hint))
            return work, img.width, img.height, dpi_hint
    except ConversionError:
        raise
    except Exception as exc:
        raise ConversionError(f"'{path.name}' could not be read as an image.", "invalid_image") from exc


def images_to_pdf(ctx: Context) -> None:
    page_size = str(ctx.options.get("page_size") or "fit").lower()
    if page_size not in {"fit", "a4", "letter", "legal"}:
        page_size = "fit"
    orientation = str(ctx.options.get("orientation") or "auto").lower()
    if orientation not in {"auto", "portrait", "landscape"}:
        orientation = "auto"
    margin_mm = as_float(ctx.options.get("margin"), 0 if page_size == "fit" else 10, 0, 30)
    margin = margin_mm * 72.0 / 25.4
    fit_dpi = as_float(ctx.options.get("dpi"), 96, 48, 300)

    doc = fitz.open()
    try:
        for i, source in enumerate(ctx.inputs):
            ctx.progress(4 + 88 * i / len(ctx.inputs), f"Placing {source.name}")
            flat_path, px_w, px_h, dpi_hint = _prepare_image(source.path)
            if page_size == "fit":
                # 96 DPI keeps phone photos at a sensible physical page size.
                scale = 72.0 / fit_dpi
                # Clamp to PDF's 200-inch limit.
                max_pt = 14400.0 - 2 * margin
                width_pt = min(px_w * scale, max_pt)
                height_pt = min(px_h * scale, max_pt)
                page_w = width_pt + 2 * margin
                page_h = height_pt + 2 * margin
                page = doc.new_page(width=page_w, height=page_h)
                page.insert_image(
                    fitz.Rect(margin, margin, page_w - margin, page_h - margin),
                    filename=str(flat_path),
                    keep_proportion=True,
                )
            else:
                base_w, base_h = _PAGE_SIZES[page_size]
                landscape = orientation == "landscape" or (orientation == "auto" and px_w > px_h)
                page_w, page_h = (base_h, base_w) if landscape else (base_w, base_h)
                page = doc.new_page(width=page_w, height=page_h)
                avail_w, avail_h = page_w - 2 * margin, page_h - 2 * margin
                if avail_w <= 4 or avail_h <= 4:
                    raise ConversionError("The margin is too large for this page size.", "invalid_margin")
                ratio = min(avail_w / px_w, avail_h / px_h)
                draw_w, draw_h = px_w * ratio, px_h * ratio
                x0 = margin + (avail_w - draw_w) / 2
                y0 = margin + (avail_h - draw_h) / 2
                page.insert_image(
                    fitz.Rect(x0, y0, x0 + draw_w, y0 + draw_h),
                    filename=str(flat_path),
                    keep_proportion=True,
                )
            ctx.progress(4 + 88 * (i + 1) / len(ctx.inputs), f"Placed image {i + 1} of {len(ctx.inputs)}")

        doc.set_metadata(
            {
                "title": safe_stem(ctx.inputs[0].name, "images"),
                "creator": "Pfile",
                "producer": "Pfile / PyMuPDF",
            }
        )
        base = safe_stem(ctx.inputs[0].name, "images")
        out = ctx.out_dir / f"{base}{'-images' if len(ctx.inputs) > 1 else ''}.pdf"
        doc.save(str(out), garbage=3, deflate=True)
        ctx.summary.update(
            {
                "pages": doc.page_count,
                "images": len(ctx.inputs),
                "page_size": page_size,
                "orientation": orientation,
                "margin_mm": margin_mm,
            }
        )
        ctx.add_output(out, out.name, "application/pdf", f"{doc.page_count} image(s) · {page_size.upper()} pages")
    finally:
        doc.close()
    ctx.progress(100, "Done")
