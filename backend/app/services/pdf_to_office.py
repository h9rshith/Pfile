"""PDF → Word / PowerPoint / Excel.

* PDF → Word uses pdf2docx, a layout-aware PDF reconstruction engine.
* PDF → PowerPoint rebuilds editable text boxes, tables and pictures with
  PyMuPDF + python-pptx. Pages with no extractable text (scans, chart-only
  pages) are placed as a full-slide visual so nothing is lost.
* PDF → Excel detects ruled and whitespace tables, writes them as worksheets
  with numeric/percent/currency parsing, and keeps stray text on another sheet.
"""
from __future__ import annotations

import io
import re
from typing import Dict, List, Optional, Tuple

import pymupdf as fitz
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor as PptxRGB
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Emu, Inches, Pt

from ..errors import ConversionError
from ..utils import clamp, safe_stem
from .base import Context
from .office import open_pdf, parse_hex_color, save_pdf

EMU_PER_PT = 12700


# ═════════════════════════════════════════════════════════════════════════════
# PDF → Word
# ═════════════════════════════════════════════════════════════════════════════
def pdf_to_word(ctx: Context) -> None:
    src = ctx.inputs[0]
    doc = open_pdf(src.path)
    pages = doc.page_count
    doc.close()
    out = ctx.out_dir / f"{safe_stem(src.name, 'document')}.docx"
    ctx.progress(8, f"Rebuilding {pages} page(s) as editable Word content")
    try:
        from pdf2docx import Converter
    except Exception as exc:  # pragma: no cover - dependency guard
        raise ConversionError("The PDF-to-Word engine is not installed on this server.", "engine_missing") from exc
    converter = None
    try:
        converter = Converter(str(src.path))
        ctx.progress(20, "Analysing layout, text, tables and images")
        converter.convert(str(out), start=0, end=None, multi_processing=False)
    except Exception as exc:
        message = str(exc).strip().splitlines()[-1][:200] if str(exc).strip() else "unknown error"
        raise ConversionError(
            f"PDF to Word could not rebuild this document ({message}). The PDF may use an unusual "
            "layout or damaged content. Try Repair PDF first, or convert to PDF/A and retry.",
            "pdf_to_word_failed",
        ) from exc
    finally:
        if converter is not None:
            try:
                converter.close()
            except Exception:
                pass
    if not out.is_file() or out.stat().st_size == 0:
        raise ConversionError("The PDF-to-Word engine did not produce an output file.", "pdf_to_word_failed")

    ctx.progress(90, "Verifying the Word document")
    try:
        from docx import Document

        word = Document(str(out))
        paragraphs = sum(1 for p in word.paragraphs if p.text.strip())
        tables = len(word.tables)
        shapes = len(word.inline_shapes)
    except Exception as exc:
        raise ConversionError("The generated Word file could not be verified.", "invalid_output") from exc
    if paragraphs == 0 and tables == 0 and shapes == 0:
        ctx.warn(
            "empty_word_output",
            "No text, tables or images could be recovered. This PDF may be scanned. Run OCR PDF first, then convert the OCR result to Word.",
        )
    ctx.summary.update({"pages": pages, "paragraphs": paragraphs, "tables": tables, "images": shapes, "engine": "pdf2docx"})
    ctx.warn(
        "layout_reconstruction",
        "PDF stores drawing instructions, not Word paragraphs. Pfile rebuilds editable paragraphs, tables and images "
        "as closely as it can, but multi-column layouts, text boxes, unusual fonts and complex tables can shift. "
        "Review the Word file before sharing.",
    )
    ctx.add_output(out, out.name, "application/vnd.openxmlformats-officedocument.wordprocessingml.document", f"{pages} page(s) rebuilt")
    ctx.progress(100, "Done")


# ═════════════════════════════════════════════════════════════════════════════
# PDF → PowerPoint
# ═════════════════════════════════════════════════════════════════════════════
def _hex_to_pptx_rgb(value: int) -> PptxRGB:
    return PptxRGB((value >> 16) & 255, (value >> 8) & 255, value & 255)


def _clean_font_name(pdf_name: str, flags: int) -> Tuple[str, bool, bool]:
    raw = re.sub(r"^[A-Z]{6}\+", "", pdf_name or "")
    raw = raw.split("+")[-1]
    bold = bool(flags & 16) or bool(re.search(r"bold|black|heavy|semibold|demibold", raw, re.I))
    italic = bool(flags & 2) or bool(re.search(r"italic|oblique", raw, re.I))
    # Drop style suffixes such as "-BoldMT", ",BoldItalic", "PSMT".
    base = re.split(r"[-,]", raw)[0]
    base = re.sub(r"(PSMT|MT|Std|Pro|Regular|Roman|Book)$", "", base, flags=re.I)
    base = re.sub(r"(Bold|Italic|Oblique|Light|Medium|Semibold|Black|Heavy|Condensed|Narrow)$", "", base, flags=re.I)
    base = base.replace("_", " ").strip() or "Arial"
    lower = base.lower()
    if "courier" in lower or "mono" in lower or (flags & 8):
        return "Courier New", bold, italic
    if "times" in lower or "roman" in lower or "serif" in lower and "sans" not in lower:
        return "Times New Roman", bold, italic
    if "garamond" in lower:
        return "Garamond", bold, italic
    if "georgia" in lower:
        return "Georgia", bold, italic
    if "cambria" in lower:
        return "Cambria", bold, italic
    if "calibri" in lower:
        return "Calibri", bold, italic
    if "verdana" in lower:
        return "Verdana", bold, italic
    if "arial" in lower or "helvetica" in lower or "liberation sans" in lower or "nimbus sans" in lower or "noto sans" in lower or "dejavu" in lower:
        return "Arial", bold, italic
    return base[:40], bold, italic


def _rect_area(rect: fitz.Rect) -> float:
    return max(0.0, rect.width) * max(0.0, rect.height)


def _extract_tables(page: fitz.Page) -> List[Dict]:
    """Find ruled tables first; fall back to whitespace tables."""
    for strategy, min_rows, min_cols in (("lines_strict", 2, 2), ("text", 3, 2)):
        try:
            finder = page.find_tables(strategy=strategy)
        except Exception:
            continue
        tables: List[Dict] = []
        for table in getattr(finder, "tables", []) or []:
            try:
                rows = table.extract()
            except Exception:
                continue
            if not rows:
                continue
            n_cols = max((len(r) for r in rows), default=0)
            if len(rows) < min_rows or n_cols < min_cols:
                continue
            cleaned = [[re.sub(r"\s+", " ", str(v)).strip() if v is not None else "" for v in row] for row in rows]
            # Remove fully empty rows and columns at the edges.
            cleaned = [row for row in cleaned if any(cell for cell in row)]
            if len(cleaned) < 2:
                continue
            width = max(len(r) for r in cleaned)
            cleaned = [r + [""] * (width - len(r)) for r in cleaned]
            nonempty = sum(1 for r in cleaned for c in r if c)
            if nonempty < 2:
                continue
            bbox = fitz.Rect(table.bbox)
            if bbox.width < 12 or bbox.height < 8:
                continue
            tables.append({"bbox": bbox, "rows": cleaned})
        if tables:
            return tables
    return []


def _inside_any(rect: fitz.Rect, boxes: List[fitz.Rect]) -> bool:
    center = fitz.Point((rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2)
    return any(box.contains(center) for box in boxes)


def _image_blob(doc: fitz.Document, xref: int, smask: int) -> Optional[bytes]:
    try:
        if smask:
            pix = fitz.Pixmap(doc, xref)
            if pix.colorspace and pix.colorspace.n > 3:
                pix = fitz.Pixmap(fitz.csRGB, pix)
            mask = fitz.Pixmap(doc, smask)
            pix = fitz.Pixmap(pix, mask)
            return pix.tobytes("png")
        info = doc.extract_image(xref)
        return info.get("image")
    except Exception:
        return None


def _add_table_to_slide(slide, spec: Dict, scale_x: float, scale_y: float, width_emu: int, height_emu: int) -> int:
    rows: List[List[str]] = spec["rows"]
    bbox: fitz.Rect = spec["bbox"]
    n_rows, n_cols = len(rows), len(rows[0])
    # Keep tables usable on the slide.
    if n_rows > 30:
        rows = rows[:30]
        n_rows = 30
    if n_cols > 15:
        rows = [r[:15] for r in rows]
        n_cols = 15
    left = Emu(int(round(bbox.x0 * scale_x)))
    top = Emu(int(round(bbox.y0 * scale_y)))
    width = Emu(int(round(max(bbox.width * scale_x, n_cols * 3))))
    height = Emu(int(round(max(bbox.height * scale_y, n_rows * 2))))
    shape = slide.shapes.add_table(n_rows, n_cols, left, top, width, height)
    table = shape.table
    avg_w = bbox.width / max(n_cols, 1)
    avg_h = bbox.height / max(n_rows, 1)
    # Approximate column widths from text length.
    weights = []
    for c in range(n_cols):
        longest = max((len(rows[r][c]) for r in range(n_rows)), default=1)
        weights.append(max(3.0, min(40.0, float(longest))))
    total_w = sum(weights)
    for c in range(n_cols):
        try:
            table.columns[c].width = Emu(int(width * weights[c] / total_w))
        except Exception:
            pass
    for r in range(n_rows):
        try:
            table.rows[r].height = Emu(int(height * avg_h / max(bbox.height, 1)))
        except Exception:
            pass
    font_size = 10.0 if n_cols <= 5 and n_rows <= 8 else (8.5 if n_cols <= 8 else 7.0)
    for r in range(n_rows):
        for c in range(n_cols):
            cell = table.cell(r, c)
            cell.margin_left = Inches(0.04)
            cell.margin_right = Inches(0.04)
            cell.margin_top = Inches(0.02)
            cell.margin_bottom = Inches(0.02)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            if r == 0:
                cell.fill.fore_color.rgb = PptxRGB(0x0B, 0x1B, 0x3F)
            else:
                cell.fill.fore_color.rgb = PptxRGB(0xFF, 0xFF, 0xFF) if r % 2 else PptxRGB(0xF1, 0xF5, 0xF9)
            frame = cell.text_frame
            frame.word_wrap = True
            frame.clear()
            paragraph = frame.paragraphs[0]
            run = paragraph.add_run()
            run.text = rows[r][c]
            run.font.name = "Arial"
            run.font.size = Pt(font_size)
            run.font.bold = r == 0
            run.font.color.rgb = PptxRGB(0xFF, 0xFF, 0xFF) if r == 0 else PptxRGB(0x0F, 0x17, 0x2A)
    return 1


def _build_visual_page(doc: fitz.Document, prs, index: int, slide_w_emu: int, slide_h_emu: int) -> None:
    """Place a page as a full-slide picture (used only when no editable text exists)."""
    page = doc[index]
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    zoom = 150 / 72.0
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
    blob = _pix_png_with_target_dpi(pix)
    slide.shapes.add_picture(io.BytesIO(blob), 0, 0, width=Emu(slide_w_emu), height=Emu(slide_h_emu))


def _pix_png_with_target_dpi(pix) -> bytes:
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def _page_has_visible_text(page: fitz.Page) -> bool:
    for block in page.get_text("dict").get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                if str(span.get("text", "")).strip() and span.get("alpha", 255) != 0:
                    return True
    return False


def pdf_to_powerpoint(ctx: Context) -> None:
    src = ctx.inputs[0]
    doc = open_pdf(src.path)
    pages = doc.page_count
    try:
        first = doc[0].rect
        slide_w_pt, slide_h_pt = float(first.width), float(first.height)
        # PowerPoint caps slide dimensions at 56 inches; clamp unusually large PDFs.
        max_pt = 56 * 72.0
        scale = min(1.0, max_pt / max(slide_w_pt, slide_h_pt, 1.0))
        slide_w_emu = int(round(slide_w_pt * scale * EMU_PER_PT))
        slide_h_emu = int(round(slide_h_pt * scale * EMU_PER_PT))
        # Recover the actual EMU per PDF point after integer rounding.
        emu_x_per_pt = slide_w_emu / max(slide_w_pt, 1e-6)
        emu_y_per_pt = slide_h_emu / max(slide_h_pt, 1e-6)
        if abs(emu_x_per_pt - emu_y_per_pt) / max(emu_x_per_pt, emu_y_per_pt) > 0.001:
            # Non-uniform page sizes: keep width ratio and letterbox later pages is unnecessary for typical docs.
            emu_y_per_pt = emu_x_per_pt

        prs = Presentation()
        prs.slide_width = Emu(slide_w_emu)
        prs.slide_height = Emu(slide_h_emu)
        blank = prs.slide_layouts[6]
        stats = {"slides": 0, "text_lines": 0, "tables": 0, "images": 0, "visual_fallbacks": 0}
        warnings_vector = False
        warnings_scaled = False
        mixed_sizes = False

        for index in range(pages):
            ctx.progress(3 + 90 * index / pages, f"Rebuilding slide {index + 1} of {pages}")
            page = doc[index]
            if abs(page.rect.width - slide_w_pt) > 1 or abs(page.rect.height - slide_h_pt) > 1:
                mixed_sizes = True
            visible_text = _page_has_visible_text(page)
            tables = _extract_tables(page) if visible_text or True else []
            images = page.get_images(full=True)

            # Pages with rotation, or pages with no visible text and no tables, are kept as pictures.
            if page.rotation % 360 != 0 or (not visible_text and not tables):
                _build_visual_page(doc, prs, index, slide_w_emu, slide_h_emu)
                stats["visual_fallbacks"] += 1
                stats["slides"] += 1
                continue

            slide = prs.slides.add_slide(blank)
            stats["slides"] += 1
            page_area = max(_rect_area(page.rect), 1.0)
            value_scale = (emu_x_per_pt / EMU_PER_PT)

            # Raster pictures: placed at their real positions, except full-page scans.
            for image in images:
                xref, smask = image[0], image[1]
                try:
                    rects = page.get_image_rects(xref)
                except Exception:
                    rects = []
                blob = None
                for rect in rects:
                    rect = fitz.Rect(rect) & page.rect
                    if rect.is_empty or rect.width < 6 or rect.height < 6:
                        continue
                    if _rect_area(rect) / page_area >= 0.8 and not visible_text:
                        continue
                    if blob is None:
                        blob = _image_blob(doc, xref, smask)
                    if not blob:
                        break
                    prepared = _ensure_pptx_image(blob)
                    if prepared is None:
                        continue
                    try:
                        slide.shapes.add_picture(
                            io.BytesIO(prepared),
                            Emu(int(round(rect.x0 * emu_x_per_pt))),
                            Emu(int(round(rect.y0 * emu_y_per_pt))),
                            width=Emu(int(round(rect.width * emu_x_per_pt))),
                            height=Emu(int(round(rect.height * emu_y_per_pt))),
                        )
                        stats["images"] += 1
                    except Exception:
                        continue

            # Native tables first, so text inside them can be skipped.
            table_boxes = [t["bbox"] for t in tables]
            for table_spec in tables:
                try:
                    stats["tables"] += _add_table_to_slide(
                        slide, table_spec, emu_x_per_pt, emu_y_per_pt, slide_w_emu, slide_h_emu
                    )
                except Exception:
                    continue

            # Editable text: one text box per visible line, runs keep colour / size / weight.
            page_dict = page.get_text("dict")
            for block in page_dict.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    line_rect = fitz.Rect(line.get("bbox", (0, 0, 0, 0))) & page.rect
                    if line_rect.is_empty or not line.get("spans"):
                        continue
                    if _inside_any(line_rect, table_boxes):
                        continue
                    spans = [
                        s for s in line["spans"]
                        if str(s.get("text", "")) and s.get("alpha", 255) != 0
                    ]
                    if not spans:
                        continue
                    direction = line.get("dir", (1.0, 0.0))
                    if abs(direction[1]) > 0.15:
                        # Rotated text needs a different geometry; keep it as text but warn.
                        warnings_vector = True
                    width_pt = max(line_rect.width + 6.0, 4.0)
                    height_pt = max(line_rect.height + 4.0, 4.0)
                    box = slide.shapes.add_textbox(
                        Emu(int(round(max(line_rect.x0 - 0.5, 0) * emu_x_per_pt))),
                        Emu(int(round(max(line_rect.y0 - 1.0, 0) * emu_y_per_pt))),
                        Emu(int(round(width_pt * emu_x_per_pt))),
                        Emu(int(round(height_pt * emu_y_per_pt))),
                    )
                    frame = box.text_frame
                    frame.word_wrap = False
                    frame.auto_size = MSO_AUTO_SIZE.NONE
                    frame.margin_left = 0
                    frame.margin_right = 0
                    frame.margin_top = 0
                    frame.margin_bottom = 0
                    frame.vertical_anchor = MSO_ANCHOR.TOP
                    paragraph = frame.paragraphs[0]
                    paragraph.alignment = PP_ALIGN.LEFT
                    paragraph.space_before = Pt(0)
                    paragraph.space_after = Pt(0)
                    paragraph.line_spacing = 1.0
                    for span in spans:
                        text = str(span.get("text", ""))
                        if not text:
                            continue
                        run = paragraph.add_run()
                        run.text = text
                        font_name, bold, italic = _clean_font_name(str(span.get("font", "")), int(span.get("flags", 0)))
                        run.font.name = font_name
                        run.font.size = Pt(clamp(float(span.get("size", 12.0) * value_scale), 4.0, 200.0))
                        run.font.bold = bold
                        run.font.italic = italic
                        run.font.color.rgb = _hex_to_pptx_rgb(int(span.get("color", 0)))
                    stats["text_lines"] += 1

            try:
                drawings = page.get_drawings()
            except Exception:
                drawings = []
            if len(drawings) > 3:
                warnings_vector = True

        if stats["text_lines"] == 0 and stats["tables"] == 0 and stats["visual_fallbacks"] == 0:
            # Fully empty document fallback: keep the page count with blank white slides.
            for _ in range(pages):
                prs.slides.add_slide(blank)
                stats["visual_fallbacks"] += 1

        if abs((emu_y_per_pt / EMU_PER_PT) - 1.0) > 0.001:
            # All coordinates assumed 1 PDF point = 1 EMU_PER_PT; rebuild is needed only for very large pages.
            warnings_scaled = True
        prs.core_properties.title = safe_stem(src.name, "Presentation")
        prs.core_properties.author = "Pfile"
        prs.core_properties.comments = "Rebuilt from PDF by Pfile (PyMuPDF + python-pptx)"
        out = ctx.out_dir / f"{safe_stem(src.name, 'document')}.pptx"
        prs.save(str(out))
    finally:
        doc.close()

    # Verify the file opens.
    ctx.progress(95, "Verifying the PowerPoint file")
    try:
        check = Presentation(str(out))
        slide_count = len(check.slides)
    except Exception as exc:
        raise ConversionError("The generated PowerPoint file could not be verified.", "invalid_output") from exc
    ctx.summary.update(
        {
            "pages": pages,
            "slides": slide_count,
            "editable_text_lines": stats["text_lines"],
            "tables": stats["tables"],
            "images": stats["images"],
            "visual_page_fallbacks": stats["visual_fallbacks"],
            "slide_size_inches": [round(slide_w_emu / 914400, 2), round(slide_h_emu / 914400, 2)],
        }
    )
    ctx.warn(
        "reconstruction",
        "PDF to PowerPoint reconstructs each page with native text boxes, tables and pictures at their original "
        "positions. Pages that contain no extractable text (scans, chart-only pages, rotated pages) are placed "
        "as a full-slide picture. Complex vector artwork, gradients and exact font metrics can differ slightly. "
        "PowerPoint substitutes fonts that are not installed on the viewing computer.",
    )
    if warnings_vector and stats["text_lines"] > 0:
        ctx.warn(
            "vector_graphics",
            "This PDF contains vector drawings, charts or decorative shapes that are not rebuilt as editable shapes. "
            "Use PDF to Image if you need an exact visual copy of those pages.",
        )
    if warnings_scaled:
        ctx.warn(
            "slide_scaled",
            "The PDF page is larger than PowerPoint's 56-inch slide limit, so the slide was scaled to fit. Text positions are approximate at this extreme size.",
        )
    if mixed_sizes:
        ctx.warn("mixed_page_sizes", "Pages in this PDF have different sizes. PowerPoint supports one slide size, so later pages were scaled to the first page's dimensions.", "info")
    if stats["visual_fallbacks"]:
        ctx.warn(
            "scanned_pages_as_images",
            f"{stats['visual_fallbacks']} page(s) had no extractable text and were placed as full-slide pictures. Run OCR PDF first if you need editable text from scans.",
            "info",
        )
    ctx.add_output(out, out.name, "application/vnd.openxmlformats-officedocument.presentationml.presentation", f"{slide_count} editable slide(s)")
    ctx.progress(100, "Done")


def _ensure_pptx_image(blob: bytes) -> Optional[bytes]:
    """Keep JPEG/PNG/GIF/BMP as-is; convert other formats via Pillow."""
    try:
        with Image.open(io.BytesIO(blob)) as img:
            if img.format in ("JPEG", "PNG", "GIF", "BMP", "TIFF"):
                return blob
            img.load()
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGBA")
            buf = io.BytesIO()
            img.save(buf, "PNG")
            return buf.getvalue()
    except Exception:
        return None


# ═════════════════════════════════════════════════════════════════════════════
# PDF → Excel
# ═════════════════════════════════════════════════════════════════════════════
_CURRENCY_RE = re.compile(r"^\s*([₹$€£¥])\s*([+-]?[\d,]+(?:\.\d+)?)\s*$")
_PERCENT_RE = re.compile(r"^\s*([+-]?[\d,]+(?:\.\d+)?)\s*%\s*$")
_NUMBER_RE = re.compile(r"^\s*([+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s*$")

_CURRENCY_FORMATS = {"₹": '"₹"#,##0.00', "$": '"$"#,##0.00', "€": '"€"#,##0.00', "£": '"£"#,##0.00', "¥": '"¥"#,##0.00'}


def _coerce_cell(text: str):
    """Turn numeric-looking table text into real numbers with number formats."""
    value = (text or "").strip()
    if not value:
        return None, None
    match = _CURRENCY_RE.match(value)
    if match:
        symbol, number = match.groups()
        try:
            return float(number.replace(",", "")), _CURRENCY_FORMATS.get(symbol, "#,##0.00")
        except ValueError:
            return value, None
    match = _PERCENT_RE.match(value)
    if match:
        try:
            return float(match.group(1).replace(",", "")) / 100.0, "0.00%"
        except ValueError:
            return value, None
    if _NUMBER_RE.match(value):
        cleaned = value.replace(",", "")
        try:
            number = float(cleaned)
            if "." in cleaned:
                decimals = len(cleaned.split(".")[1])
                return number, "#,##0." + "0" * max(1, min(decimals, 6))
            return int(cleaned), "#,##0"
        except ValueError:
            return value, None
    return value, None


def pdf_to_excel(ctx: Context) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    src = ctx.inputs[0]
    doc = open_pdf(src.path)
    wb = Workbook()
    wb.remove(wb.active)
    header_fill = PatternFill("solid", fgColor="0B1B3F")
    header_font = Font(name="Arial", bold=True, color="FFFFFF", size=10)
    body_font = Font(name="Arial", size=10)
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    stats = {"pages": doc.page_count, "tables": 0, "sheets": 0, "scanned_pages": 0, "text_rows": 0}
    scanned_pages: List[int] = []
    try:
        for p_index in range(doc.page_count):
            ctx.progress(4 + 90 * p_index / doc.page_count, f"Detecting tables on page {p_index + 1}")
            page = doc[p_index]
            tables = _extract_tables(page)
            page_text = page.get_text("text").strip()
            if not tables and not page_text:
                stats["scanned_pages"] += 1
                scanned_pages.append(p_index + 1)
                continue
            table_boxes = [t["bbox"] for t in tables]
            for t_index, spec in enumerate(tables, start=1):
                title = f"P{p_index + 1} T{t_index}"[:31]
                ws = wb.create_sheet(title=title)
                rows = spec["rows"]
                n_rows, n_cols = len(rows), len(rows[0])
                col_widths = [10] * n_cols
                for r, row in enumerate(rows):
                    for c, text in enumerate(row):
                        cell = ws.cell(row=r + 1, column=c + 1)
                        if r == 0:
                            cell.value = text
                            cell.font = header_font
                            cell.fill = header_fill
                        else:
                            value, number_format = _coerce_cell(text)
                            cell.value = value
                            cell.font = body_font
                            if number_format and isinstance(value, (int, float)):
                                cell.number_format = number_format
                        cell.alignment = Alignment(wrap_text=True, vertical="top")
                        cell.border = border
                        col_widths[c] = max(col_widths[c], min(54, max(len(line) for line in str(text).split("\n")) + 2) if text else 6)
                for c, width in enumerate(col_widths):
                    ws.column_dimensions[get_column_letter(c + 1)].width = width
                ws.freeze_panes = "A2"
                ws.sheet_view.showGridLines = False
                stats["tables"] += 1
                stats["sheets"] += 1

            # Text outside detected tables is kept so nothing silently disappears.
            stray_lines: List[str] = []
            try:
                blocks = page.get_text("blocks", sort=True)
            except Exception:
                blocks = []
            for block in blocks:
                if len(block) < 7 or block[6] != 0:
                    continue
                rect = fitz.Rect(block[:4])
                if _inside_any(rect, table_boxes):
                    continue
                text = str(block[4]).strip()
                if text:
                    stray_lines.extend(line.strip() for line in text.split("\n") if line.strip())
            if stray_lines:
                title = f"P{p_index + 1} text"[:31]
                ws = wb.create_sheet(title=title)
                ws["A1"], ws["B1"] = "Page", "Text outside tables"
                for cell in ws[1]:
                    cell.fill = header_fill
                    cell.font = header_font
                for r, line in enumerate(stray_lines, start=2):
                    ws.cell(row=r, column=1, value=p_index + 1).font = body_font
                    ws.cell(row=r, column=2, value=line).font = body_font
                    ws.cell(row=r, column=2).alignment = Alignment(wrap_text=True, vertical="top")
                ws.column_dimensions["A"].width = 7
                ws.column_dimensions["B"].width = 110
                ws.freeze_panes = "A2"
                stats["text_rows"] += len(stray_lines)
                stats["sheets"] += 1

        if scanned_pages:
            ws = wb.create_sheet(title="Scanned pages")
            ws["A1"] = "Page"
            ws["B1"] = "Status"
            for cell in ws[1]:
                cell.fill = header_fill
                cell.font = header_font
            for r, page_no in enumerate(scanned_pages, start=2):
                ws.cell(row=r, column=1, value=page_no).font = body_font
                ws.cell(row=r, column=2, value="No text layer. Run OCR PDF first, then convert again.").font = body_font
            ws.column_dimensions["A"].width = 8
            ws.column_dimensions["B"].width = 64
            stats["sheets"] += 1

        if stats["tables"] == 0 and stats["text_rows"] == 0:
            raise ConversionError(
                "No extractable text or tables were found. This PDF looks scanned; run OCR PDF first, then convert the searchable PDF to Excel.",
                "no_extractable_data",
            )
    finally:
        doc.close()

    wb.properties.title = f"{safe_stem(src.name, 'document')} — converted from PDF"
    wb.properties.creator = "Pfile"
    out = ctx.out_dir / f"{safe_stem(src.name, 'document')}.xlsx"
    try:
        wb.save(str(out))
        from openpyxl import load_workbook

        load_workbook(str(out), read_only=True).close()
    except Exception as exc:
        raise ConversionError("The Excel workbook could not be written.", "write_failed") from exc

    ctx.summary.update(stats)
    ctx.warn(
        "table_reconstruction",
        "Tables are detected from ruled lines first and whitespace alignment second. Decorative or nested tables "
        "may split differently, merged cells are not recreated, and charts or images are not included. "
        "Numbers, percentages and currency values are converted to real Excel numbers where recognised.",
    )
    if stats["tables"] == 0:
        ctx.warn("no_tables", "No table structure was detected. Text was placed on per-page text sheets.")
    if scanned_pages:
        ctx.warn(
            "ocr_needed",
            f"{len(scanned_pages)} page(s) had no text layer and were not converted. Run OCR PDF first for those pages.",
        )
    ctx.add_output(out, out.name, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", f"{stats['tables']} table(s) on {stats['sheets']} sheet(s)")
    ctx.progress(100, "Done")
