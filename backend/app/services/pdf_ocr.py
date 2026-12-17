"""OCR PDF: make scanned pages searchable with Tesseract.

Every selected page is rendered at the requested DPI, recognised by Tesseract
into a PDF page with an invisible text layer, and placed back at the original
page size so the document keeps its dimensions.
"""
from __future__ import annotations

import io
import re

import pymupdf as fitz
import pytesseract
from PIL import Image

from ..engines import find_tesseract
from ..errors import ConversionError, EngineMissingError
from ..utils import as_int, parse_page_spec, safe_stem
from .base import Context
from .office import open_pdf, save_pdf


def _available_languages(tesseract: str) -> set:
    import subprocess

    try:
        proc = subprocess.run([tesseract, "--list-langs"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return set()
    langs = set()
    for line in (proc.stdout + "\n" + proc.stderr).splitlines():
        line = line.strip()
        if line and " " not in line and "List" not in line:
            langs.add(line)
    return langs


def ocr_pdf(ctx: Context) -> None:
    src = ctx.inputs[0]
    tesseract = find_tesseract()
    if not tesseract:
        raise EngineMissingError("Tesseract OCR")
    pytesseract.pytesseract.tesseract_cmd = tesseract

    languages = str(ctx.options.get("languages") or ctx.options.get("language") or "eng").strip().lower()
    if not re.fullmatch(r"[a-z]{3}(\+[a-z]{3}){0,5}", languages):
        raise ConversionError("Choose a valid OCR language such as English or English + Hindi.", "invalid_language")
    requested = languages.split("+")
    available = _available_languages(tesseract)
    missing = [code for code in requested if code not in available]
    if missing:
        raise ConversionError(
            "Tesseract language data is not installed for: "
            + ", ".join(missing)
            + ". Install the language pack (for example tesseract-lang) and try again.",
            "missing_ocr_language",
        )

    dpi = as_int(ctx.options.get("dpi"), 300, 150, 400)
    doc = open_pdf(src.path)
    merged = fitz.open()
    try:
        pages = parse_page_spec(ctx.options.get("pages"), doc.page_count)
        total_chars = 0
        empty_pages = 0
        for n, index in enumerate(pages):
            page = doc[index]
            ctx.progress(4 + 90 * n / len(pages), f"Recognising page {index + 1} of {doc.page_count}")
            zoom = dpi / 72.0
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
            image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            width_pt, height_pt = page.rect.width, page.rect.height
            try:
                pdf_bytes = pytesseract.image_to_pdf_or_hocr(
                    image, extension="pdf", lang=languages, config="--psm 3", timeout=150
                )
            except pytesseract.TesseractNotFoundError as exc:
                raise EngineMissingError("Tesseract OCR") from exc
            except RuntimeError as exc:
                raise ConversionError(
                    f"OCR failed on page {index + 1}. {str(exc)[:160]}", "ocr_failed"
                ) from exc
            except Exception as exc:
                raise ConversionError(
                    f"OCR failed on page {index + 1}. The page may be too large or damaged.", "ocr_failed"
                ) from exc

            ocr_doc = fitz.open("pdf", pdf_bytes)
            try:
                if ocr_doc.page_count < 1:
                    raise ConversionError(f"OCR produced no page for page {index + 1}.", "ocr_failed")
                text = ocr_doc[0].get_text("text").strip()
                total_chars += len(text)
                if not text:
                    empty_pages += 1
                # Rebuild at the original page size (tesseract uses its own unit scale).
                new_page = merged.new_page(width=width_pt, height=height_pt)
                new_page.show_pdf_page(new_page.rect, ocr_doc, 0)
            finally:
                ocr_doc.close()
            ctx.progress(4 + 90 * (n + 1) / len(pages), f"Recognised page {index + 1} of {doc.page_count}")

        if merged.page_count == 0:
            raise ConversionError("OCR produced no pages.", "ocr_failed")
        out = ctx.out_dir / f"{safe_stem(src.name, 'document')}-ocr.pdf"
        save_pdf(merged, out, garbage=3, deflate=True)
        ctx.summary.update(
            {
                "pages_processed": len(pages),
                "languages": languages,
                "dpi": dpi,
                "characters_recognised": total_chars,
                "empty_pages": empty_pages,
                "searchable": True,
            }
        )
        ctx.warn(
            "ocr_accuracy_notice",
            "OCR is a best-effort reading of page images. Handwriting, stamps, very small text and "
            "skewed scans may be misread. Check important names and numbers.",
        )
        if empty_pages:
            ctx.warn("ocr_empty_pages", f"No text was recognised on {empty_pages} page(s).")
        ctx.add_output(out, out.name, "application/pdf", f"{len(pages)} searchable page(s)")
    finally:
        merged.close()
        doc.close()
    ctx.progress(100, "Done")
