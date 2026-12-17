"""Compare two PDFs visually and produce a reviewer-friendly difference report."""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import numpy as np
import pymupdf as fitz
from PIL import Image

from ..utils import safe_stem
from .base import Context
from .office import insert_unicode_text, open_pdf

RENDER_DPI = 100
PIXEL_THRESHOLD = 34  # colour distance (0-255) that counts as a real change
PAGE_CHANGE_THRESHOLD = 0.0012  # 0.12% of pixels must differ for a changed page


def _rendered_image(page: fitz.Page, dpi: int = RENDER_DPI) -> Image.Image:
    zoom = dpi / 72.0
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def _pad_to(image: Image.Image, size: Tuple[int, int]) -> Image.Image:
    if image.size == size:
        return image
    canvas = Image.new("RGB", size, "white")
    canvas.paste(image, (0, 0))
    return canvas


def _diff_maps(a: fitz.Page, b: fitz.Page) -> Tuple[Image.Image, Image.Image, Image.Image, float]:
    """Return original, revised and highlighted diff images at the same canvas size."""
    img_a = _rendered_image(a)
    img_b = _rendered_image(b)
    size = (max(img_a.width, img_b.width), max(img_a.height, img_b.height))
    img_a = _pad_to(img_a, size)
    img_b = _pad_to(img_b, size)
    arr_a = np.asarray(img_a, dtype=np.int16)
    arr_b = np.asarray(img_b, dtype=np.int16)
    distance = np.abs(arr_a - arr_b).max(axis=2)
    changed = distance > PIXEL_THRESHOLD
    ratio = float(changed.mean()) if changed.size else 0.0

    base = (arr_a.astype(np.float32) * 0.28 + 255 * 0.72).astype(np.uint8)
    diff_arr = base.copy()
    # Diff-only mode: unchanged pixels are faded to near-white, changed pixels are highlighted.
    diff_arr[changed] = np.array([225, 29, 72], dtype=np.uint8)
    return img_a, img_b, Image.fromarray(diff_arr, "RGB"), ratio


def _missing_page_diff(page: fitz.Page) -> Tuple[Image.Image, float]:
    img = _rendered_image(page)
    arr = np.asarray(img, dtype=np.int16)
    changed = np.abs(arr - 255).max(axis=2) > PIXEL_THRESHOLD
    ratio = float(changed.mean()) if changed.size else 0.0
    blank = Image.new("RGB", img.size, "white")
    base = (arr.astype(np.float32) * 0.28 + 255 * 0.72).astype(np.uint8)
    diff_arr = base.copy()
    diff_arr[changed] = np.array([225, 29, 72], dtype=np.uint8)
    return Image.fromarray(diff_arr, "RGB"), ratio


def _png(img: Image.Image) -> bytes:
    import io

    buffer = io.BytesIO()
    img.save(buffer, "PNG")
    return buffer.getvalue()


def _panel_rect(x: float, y: float, w: float, h: float, img: Image.Image) -> fitz.Rect:
    """Fit an image inside a panel while keeping its aspect ratio, top aligned."""
    scale = min(w / img.width, h / img.height)
    iw, ih = img.width * scale, img.height * scale
    return fitz.Rect(x + (w - iw) / 2, y, x + (w + iw) / 2, y + ih)


def compare_pdfs(ctx: Context) -> None:
    original, revised = ctx.inputs[0], ctx.inputs[1]
    doc_a = open_pdf(original.path)
    doc_b = open_pdf(revised.path)
    report = fitz.open()
    try:
        total = max(doc_a.page_count, doc_b.page_count)
        details: List[Dict] = []
        changed_pages: List[int] = []
        added: List[int] = []
        removed: List[int] = []
        ratios: List[float] = []
        for i in range(total):
            ctx.progress(3 + 88 * i / max(total, 1), f"Comparing page {i + 1} of {total}")
            if i >= doc_a.page_count:
                diff_img, ratio = _missing_page_diff(doc_b[i])
                left = right = None
                status, kind = "added", "added"
            elif i >= doc_b.page_count:
                diff_img, ratio = _missing_page_diff(doc_a[i])
                left = _rendered_image(doc_a[i])
                right = None
                status, kind = "removed", "removed"
            else:
                left, right, diff_img, ratio = _diff_maps(doc_a[i], doc_b[i])
                status = "changed" if ratio > PAGE_CHANGE_THRESHOLD else "identical"
                kind = "both"
            if status == "changed":
                changed_pages.append(i + 1)
            elif status == "added":
                added.append(i + 1)
            elif status == "removed":
                removed.append(i + 1)
            ratios.append(ratio)
            details.append({"page": i + 1, "status": status, "change_percent": round(ratio * 100, 3)})

            # Build one landscape A4 report page per compared page.
            page = report.new_page(width=842, height=595)
            accent = {"changed": (0.86, 0.15, 0.25), "added": (0.05, 0.55, 0.35), "removed": (0.86, 0.15, 0.25)}.get(
                status, (0.06, 0.45, 0.24)
            )
            insert_unicode_text(
                page, fitz.Rect(36, 24, 806, 54),
                f"Pfile Compare  ·  Page {i + 1}  ·  {status.upper()}",
                fontsize=18, bold=True, color=(0.06, 0.11, 0.25),
            )
            insert_unicode_text(
                page, fitz.Rect(36, 54, 806, 76),
                f"Change on this page: {ratio * 100:.2f}% of pixels"
                + ("" if kind == "both" else "  (page exists in only one document)"),
                fontsize=10.5, color=(0.32, 0.38, 0.48),
            )
            page.draw_rect(fitz.Rect(36, 80, 806, 83), color=None, fill=accent)
            titles = ["ORIGINAL", "REVISED", "DIFFERENCES"]
            images: List[Optional[Image.Image]] = [left, right, diff_img]
            panel_top, panel_bottom, gap = 96, 550, 14
            panel_w = (842 - 72 - gap * 2) / 3
            for col, title in enumerate(titles):
                x = 36 + col * (panel_w + gap)
                insert_unicode_text(
                    page, fitz.Rect(x, panel_top - 18, x + panel_w, panel_top - 2),
                    title, fontsize=8.5, bold=True, color=(0.32, 0.38, 0.48),
                )
                page.draw_rect(
                    fitz.Rect(x, panel_top, x + panel_w, panel_bottom),
                    color=(0.86, 0.89, 0.94), fill=(0.965, 0.972, 0.982), width=0.6,
                )
                img = images[col]
                if img is not None:
                    rect = _panel_rect(x + 6, panel_top + 8, panel_w - 12, panel_bottom - panel_top - 16, img)
                    page.insert_image(rect, stream=_png(img))
                else:
                    insert_unicode_text(
                        page, fitz.Rect(x + 14, panel_top + 26, x + panel_w - 14, panel_top + 120),
                        "No page in this document", fontsize=9, color=(0.55, 0.6, 0.68), align=1,
                    )
            insert_unicode_text(
                page, fitz.Rect(36, 566, 806, 584),
                "Red marks show pixels that differ. Pages are aligned at the top-left corner. "
                "This report is a visual aid, not a legal proof of change.",
                fontsize=7.5, color=(0.5, 0.55, 0.63),
            )

        overall = round(sum(ratios) * 100.0 / max(len(ratios), 1), 3)
        identical = not changed_pages and not added and not removed
        ctx.summary.update(
            {
                "identical": identical,
                "pages_original": doc_a.page_count,
                "pages_revised": doc_b.page_count,
                "pages_compared": total,
                "changed_pages": changed_pages,
                "added_pages": added,
                "removed_pages": removed,
                "unchanged_pages": total - len(changed_pages) - len(added) - len(removed),
                "average_change_percent": overall,
                "page_details": details,
            }
        )
        if identical:
            ctx.warn("identical", "The two PDFs look identical on every page at 100 DPI comparison.", "info")
        else:
            parts = []
            if changed_pages:
                parts.append(f"{len(changed_pages)} changed page(s)")
            if added:
                parts.append(f"{len(added)} added page(s)")
            if removed:
                parts.append(f"{len(removed)} removed page(s)")
            ctx.warn("differences_found", "Differences found: " + ", ".join(parts) + ".")
        out = ctx.out_dir / f"{safe_stem(original.name, 'original')}-vs-{safe_stem(revised.name, 'revised')}-comparison.pdf"
        report.set_metadata(
            {
                "title": "Pfile Compare Report",
                "author": "Pfile",
                "subject": f"Comparison of {original.name} and {revised.name}",
                "creator": "Pfile",
                "producer": "Pfile / PyMuPDF",
            }
        )
        report.save(str(out), garbage=3, deflate=True)
        ctx.add_output(out, out.name, "application/pdf", f"Visual comparison report ({total} pages)")
    finally:
        report.close()
        doc_a.close()
        doc_b.close()
    ctx.progress(100, "Done")
