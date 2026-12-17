"""Word → PowerPoint: a structural, editable conversion.

Headings become slide titles, paragraphs become editable bullet/body text,
tables become native PowerPoint tables and inline pictures become slides.
Original Word page geometry is not carried over; the deck uses Pfile's
widescreen template. The limitation is reported as a warning.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import List, Optional

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph
from PIL import Image
from pptx import Presentation
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from ..errors import ConversionError
from ..fonts import warn_missing_fonts
from ..utils import safe_stem
from .base import Context
from .office_shared import (
    ALIGN_MAP,
    BLUE,
    BORDER,
    FONT,
    MUTED,
    NAVY,
    SURFACE,
    WHITE,
    fit_image_size,
    normalize_with_office,
    pptx_add_footer,
    pptx_add_rect,
    pptx_add_text,
    pptx_blank_slide,
    pptx_set_background,
)

SLIDE_W, SLIDE_H = 13.333, 7.5
LEFT = 0.72
CONTENT_W = 11.89


def _paragraph_has_image(paragraph: Paragraph) -> bool:
    try:
        return bool(paragraph._p.xpath(".//a:blip"))
    except Exception:
        return False


def _paragraph_images(doc, paragraph: Paragraph) -> List[bytes]:
    blobs: List[bytes] = []
    try:
        blips = paragraph._p.xpath(".//a:blip")
    except Exception:
        return blobs
    for blip in blips:
        rid = blip.get(qn("r:embed"))
        if not rid:
            continue
        try:
            part = doc.part.related_parts[rid]
            if hasattr(part, "blob"):
                blobs.append(part.blob)
        except Exception:
            continue
    return blobs


@dataclass
class SlideSpec:
    title: str
    kind: str = "text"  # text | table | image
    items: List[dict] = field(default_factory=list)
    table: Optional[List[List[str]]] = None
    image_blob: Optional[bytes] = None
    subtitle: str = ""


class DeckBuilder:
    def __init__(self) -> None:
        self.prs = Presentation()
        self.prs.slide_width = Inches(SLIDE_W)
        self.prs.slide_height = Inches(SLIDE_H)
        self.cover_title: Optional[str] = None
        self.cover_subtitle = ""
        self.specs: List[SlideSpec] = []
        self.current: Optional[SlideSpec] = None
        self.default_title = "Overview"
        self._overflow_index = 0
        self.stats = {"paragraphs": 0, "tables": 0, "images": 0, "tables_truncated": 0}

    def set_cover(self, title: str, subtitle: str) -> None:
        self.cover_title = title
        self.cover_subtitle = subtitle

    def flush(self) -> None:
        if self.current and self.current.items:
            self.specs.append(self.current)
        self.current = None

    def _new_current(self, title: str) -> SlideSpec:
        self.current = SlideSpec(title=title)
        return self.current

    def add_section(self, title: str, subtitle: str = "") -> None:
        self.flush()
        self.default_title = title or self.default_title
        self._new_current(title[:120])
        self.current.subtitle = subtitle

    def _estimated_lines(self, spec: SlideSpec, extra: dict) -> int:
        # Rough geometric estimate: body has room for about 15 single-spaced lines.
        existing = 0
        for item in spec.items:
            text = item.get("text", "")
            chars_per_line = max(20, int(74 / max(1.0, 1.0 + 0.15 * item.get("level", 0))))
            lines = sum(max(1, (len(part) + chars_per_line - 1) // chars_per_line) for part in text.split("\n"))
            existing += lines
        chars_per_line = max(20, int(74 / max(1.0, 1.0 + 0.15 * extra.get("level", 0))))
        added = sum(max(1, (len(part) + chars_per_line - 1) // chars_per_line) for part in extra.get("text", "").split("\n"))
        return existing + added + (1 if extra.get("space_before") else 0)

    def add_paragraph(self, text: str, *, level: int = 0, bold: bool = False, italic: bool = False,
                      bullet: bool = False, align: str = "left", size: float = 16.0,
                      color: str = "NAVY", space_before: bool = True) -> None:
        text = (text or "").strip()
        if not text:
            return
        if self.current is None:
            self._new_current(self.default_title)
        item = {"text": text, "level": level, "bold": bold, "italic": italic, "bullet": bullet,
                "align": align, "size": size, "color": color, "space_before": space_before}
        if self._estimated_lines(self.current, item) > 15:
            base_title = self.current.title if self.current.title != self.default_title else self.default_title
            self.flush()
            self._overflow_index += 1
            self.current = SlideSpec(title=f"{base_title} (continued)")
        self.current.items.append(item)
        self.stats["paragraphs"] += 1

    def add_table_slide(self, rows: List[List[str]], heading: str) -> None:
        self.flush()
        if not rows:
            return
        header = rows[0]
        body_rows = rows[1:]
        cols = len(header)
        if cols == 0:
            return
        # Tables that are too tall are split with a repeated header row.
        max_body = 9 if cols > 6 else 11
        if cols > 12:
            self.stats["tables_truncated"] += 1
            cols = 12
            header = header[:cols]
            body_rows = [r[:cols] for r in body_rows]
        chunks = [body_rows[i:i + max_body] for i in range(0, len(body_rows), max_body)] or [[]]
        for n, chunk in enumerate(chunks):
            title = heading[:110] if n == 0 else f"{heading[:95]} (continued)"
            self.specs.append(SlideSpec(title=title, kind="table", table=[header] + chunk))
        self.stats["tables"] += 1

    def add_image_slide(self, blob: bytes, heading: str, index: int) -> None:
        self.flush()
        data = blob
        try:
            with Image.open(io.BytesIO(blob)) as img:
                img.load()
                if img.mode not in ("RGB", "RGBA"):
                    img = img.convert("RGBA")
                buf = io.BytesIO()
                img.save(buf, "PNG")
                data = buf.getvalue()
        except Exception:
            return
        self.specs.append(SlideSpec(title=f"{heading} — image {index}"[:110], kind="image", image_blob=data))
        self.stats["images"] += 1

    def add_free_text_slide(self, title: str, text: str) -> None:
        self.flush()
        spec = SlideSpec(title=title[:110])
        for line in text.split("\n")[:12]:
            if line.strip():
                clean = line.strip()
                # Strip common bullet glyphs from extracted bullet characters.
                if clean.startswith(("•", "●", "▪", "◦")):
                    clean = clean[1:].strip()
                spec.items.append({"text": clean, "level": 0, "bold": False, "italic": False, "bullet": True,
                                   "align": "left", "size": 16.0, "color": "NAVY", "space_before": True})
        if spec.items:
            self.specs.append(spec)

    # ── rendering ────────────────────────────────────────────────────────────
    def _footer(self, slide, index: int, total: int) -> None:
        pptx_add_footer(slide, index, total, "Word to PowerPoint · structural conversion by Pfile")

    def _render_text_slide(self, spec: SlideSpec) -> None:
        slide = pptx_blank_slide(self.prs)
        pptx_set_background(slide, SURFACE)
        pptx_add_rect(slide, 0, 0, SLIDE_W, 0.09, BLUE)
        pptx_add_text(slide, LEFT, 0.46, CONTENT_W, 0.82, spec.title, size=30, bold=True, color=NAVY)
        pptx_add_rect(slide, LEFT, 1.36, 1.0, 0.055, BLUE)
        if spec.subtitle:
            pptx_add_text(slide, LEFT, 1.5, CONTENT_W, 0.34, spec.subtitle, size=12, color=MUTED)
        body_top = 1.64 if not spec.subtitle else 1.95
        body = slide.shapes.add_textbox(Inches(LEFT), Inches(body_top), Inches(CONTENT_W), Inches(6.86 - body_top))
        frame = body.text_frame
        frame.clear()
        frame.word_wrap = True
        frame.margin_left = 0
        frame.margin_right = 0
        frame.margin_top = 0
        frame.margin_bottom = 0
        first = True
        for item in spec.items:
            paragraph = frame.paragraphs[0] if first else frame.add_paragraph()
            first = False
            paragraph.level = min(4, max(0, int(item.get("level", 0))))
            paragraph.alignment = ALIGN_MAP.get(item.get("align", "left"), PP_ALIGN.LEFT)
            if not paragraph.alignment:
                paragraph.alignment = PP_ALIGN.LEFT
            paragraph.space_before = Pt(9 if item.get("space_before") else 3)
            paragraph.space_after = Pt(2)
            paragraph.line_spacing = 1.08
            prefix = ""
            if item.get("bullet"):
                prefix = "•  " if paragraph.level == 0 else ("–  " if paragraph.level == 1 else "·  ")
            run = paragraph.add_run()
            run.text = prefix + item["text"]
            run.font.name = FONT
            run.font.size = Pt(float(item.get("size", 16)))
            run.font.bold = bool(item.get("bold", False))
            run.font.italic = bool(item.get("italic", False))
            run.font.color.rgb = NAVY if item.get("color", "NAVY") == "NAVY" else MUTED
        self._footer(slide, len(self.prs.slides), 0)  # total fixed later

    def _render_table_slide(self, spec: SlideSpec) -> None:
        rows = spec.table or []
        slide = pptx_blank_slide(self.prs)
        pptx_set_background(slide, SURFACE)
        pptx_add_rect(slide, 0, 0, SLIDE_W, 0.09, BLUE)
        pptx_add_text(slide, LEFT, 0.44, CONTENT_W, 0.72, spec.title, size=26, bold=True, color=NAVY)
        n_rows, n_cols = len(rows), len(rows[0])
        top = 1.35
        avail_h = 6.8 - top
        row_h = min(0.56, max(0.28, avail_h / max(n_rows, 1)))
        font_size = 12 if n_cols <= 5 and n_rows <= 7 else (10.5 if n_cols <= 8 else 8.5)
        shape = slide.shapes.add_table(n_rows, n_cols, Inches(LEFT), Inches(top), Inches(CONTENT_W), Inches(row_h * n_rows))
        table = shape.table
        # python-pptx tables include a default style; override fills and text explicitly.
        for r, row in enumerate(rows):
            for c in range(n_cols):
                value = str(row[c]) if c < len(row) else ""
                cell = table.cell(r, c)
                cell.margin_left = Inches(0.08)
                cell.margin_right = Inches(0.08)
                cell.margin_top = Inches(0.035)
                cell.margin_bottom = Inches(0.035)
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                cell.fill.solid()
                if r == 0:
                    cell.fill.fore_color.rgb = NAVY
                else:
                    cell.fill.fore_color.rgb = WHITE if r % 2 == 1 else SURFACE
                frame = cell.text_frame
                frame.word_wrap = True
                frame.clear()
                paragraph = frame.paragraphs[0]
                paragraph.alignment = PP_ALIGN.LEFT
                run = paragraph.add_run()
                run.text = value
                run.font.name = FONT
                run.font.size = Pt(font_size)
                run.font.bold = r == 0
                run.font.color.rgb = WHITE if r == 0 else NAVY
        self._footer(slide, len(self.prs.slides), 0)

    def _render_image_slide(self, spec: SlideSpec) -> None:
        slide = pptx_blank_slide(self.prs)
        pptx_set_background(slide, SURFACE)
        pptx_add_rect(slide, 0, 0, SLIDE_W, 0.09, BLUE)
        pptx_add_text(slide, LEFT, 0.42, CONTENT_W, 0.62, spec.title, size=22, bold=True, color=NAVY)
        try:
            with Image.open(io.BytesIO(spec.image_blob or b"")) as img:
                px_w, px_h = img.size
            w_in, h_in = fit_image_size(px_w, px_h, CONTENT_W, 5.25)
            x = LEFT + (CONTENT_W - w_in) / 2
            slide.shapes.add_picture(io.BytesIO(spec.image_blob or b""), Inches(x), Inches(1.25), width=Inches(w_in), height=Inches(h_in))
        except Exception:
            pptx_add_text(slide, LEFT, 2.0, CONTENT_W, 1.0, "This image format could not be placed on the slide.", size=16, color=MUTED)
        self._footer(slide, len(self.prs.slides), 0)

    def render(self) -> None:
        specs = list(self.specs)
        # Cover slide from the document's Title paragraph or first heading.
        title_text = self.cover_title or (specs[0].title if specs else "Untitled document")
        cover = pptx_blank_slide(self.prs)
        pptx_set_background(cover, NAVY)
        pptx_add_rect(cover, 0, 0, 0.16, SLIDE_H, BLUE)
        pptx_add_text(cover, 1.0, 2.15, 11.2, 0.4, "PFILE  ·  WORD TO POWERPOINT", size=12, bold=True, color=WHITE)
        pptx_add_text(cover, 1.0, 2.72, 11.2, 1.7, title_text[:110], size=40, bold=True, color=WHITE)
        pptx_add_rect(cover, 1.0, 4.62, 1.2, 0.06, BLUE)
        pptx_add_text(cover, 1.0, 4.86, 10.6, 0.9, self.cover_subtitle or "Editable slides generated from your Word document", size=15, color=WHITE)
        pptx_add_text(cover, 1.0, 6.75, 10.8, 0.3, "Structural conversion: review layout, spacing and complex objects.", size=9.5, color=WHITE)
        total = len(specs) + 1
        for spec in specs:
            if spec.kind == "table":
                self._render_table_slide(spec)
            elif spec.kind == "image":
                self._render_image_slide(spec)
            else:
                self._render_text_slide(spec)
        # Re-stamp page counters now that the total is known.
        for i, slide in enumerate(self.prs.slides):
            if i == 0:
                continue
            for shape in slide.shapes:
                if shape.has_text_frame and "/" in shape.text_frame.text and shape.left > Inches(10.8) and shape.top > Inches(6.9):
                    p = shape.text_frame.paragraphs[0]
                    if p.runs:
                        p.runs[0].text = f"{i} / {total - 1}"



def _classify_paragraph(paragraph: Paragraph) -> tuple:
    """Return (kind, level, is_bullet)."""
    name = (paragraph.style.name if paragraph.style is not None else "") or ""
    lower = name.lower()
    if lower in ("title", "subtitle"):
        return ("title" if lower == "title" else "subtitle"), 0, False
    if lower.startswith("heading"):
        digits = "".join(ch for ch in lower if ch.isdigit())
        level = int(digits) if digits else 1
        return "heading", max(1, min(level, 6)), False
    bullet = "list bullet" in lower or "list paragraph" in lower
    numbered = "list number" in lower
    return ("para", 0, bullet or numbered)


def docx_to_pptx(ctx: Context) -> None:
    source = ctx.inputs[0]
    warn_missing_fonts(ctx, source.path, source.ext.lower().lstrip("."))
    path = normalize_with_office(ctx, source, "docx")
    try:
        doc = Document(str(path))
    except Exception as exc:
        raise ConversionError("This Word document could not be opened. It may be damaged.", "invalid_docx") from exc

    builder = DeckBuilder()
    doc_title = ""
    doc_subtitle = ""
    heading_buffer: List[tuple] = []
    seen_heading = False
    blocks = list(doc.iter_inner_content())
    for index, block in enumerate(blocks):
        ctx.progress(5 + 75 * index / max(len(blocks), 1), "Reading Word content")
        if isinstance(block, Paragraph):
            kind, level, bullet = _classify_paragraph(block)
            text = block.text.strip()
            if kind == "title" and not doc_title:
                doc_title = text
                builder.default_title = text or "Overview"
            elif kind == "subtitle" and not doc_subtitle and text:
                doc_subtitle = text
            elif kind in ("heading", "title") and text:
                seen_heading = True
                builder.add_section(text)
            elif text:
                first_run = next((r for r in block.runs if r.text.strip()), None)
                bold = bool(first_run.bold) if first_run is not None and first_run.bold is not None else False
                italic = bool(first_run.italic) if first_run is not None and first_run.italic is not None else False
                src_pt = None
                try:
                    if block.style is not None and block.style.font.size is not None:
                        src_pt = float(block.style.font.size.pt)
                except Exception:
                    src_pt = None
                size = 16.0
                if kind == "subtitle":
                    size = 14.0
                elif src_pt:
                    size = max(11.0, min(18.0, src_pt * 1.15))
                align = "left"
                if block.alignment == WD_ALIGN_PARAGRAPH.CENTER:
                    align = "center"
                elif block.alignment == WD_ALIGN_PARAGRAPH.RIGHT:
                    align = "right"
                builder.add_paragraph(
                    text, level=min(2, max(0, (block.style.name.lower().count("2") if bullet else 0))),
                    bold=bold, italic=italic, bullet=bullet, align=align, size=size,
                )
            # Inline pictures are pulled onto their own slides.
            if _paragraph_has_image(block):
                heading = builder.current.title if builder.current else (doc_title or "Document")
                for n, blob in enumerate(_paragraph_images(doc, block), start=1):
                    builder.add_image_slide(blob, heading, n)
        elif isinstance(block, Table):
            rows: List[List[str]] = []
            for row in block.rows:
                cells = [cell.text.replace("\n", " / ").strip() for cell in row.cells]
                rows.append(cells)
            if rows:
                heading = builder.current.title if builder.current else "Table"
                if not seen_heading and heading == builder.default_title:
                    heading = "Document table"
                builder.add_table_slide(rows, heading)

    builder.flush()
    if not builder.specs:
        if (doc_title or doc_subtitle):
            builder.add_paragraph(doc_subtitle or doc_title, level=0, bullet=False)
            builder.flush()
        else:
            raise ConversionError(
                "This Word document has no readable text, tables or images to put on slides.", "empty_document"
            )
    builder.set_cover((doc_title or builder.specs[0].title or "Untitled document").strip(), doc_subtitle)

    ctx.progress(85, "Building editable PowerPoint slides")
    builder.render()
    out = ctx.out_dir / f"{safe_stem(source.name, 'document')}.pptx"
    try:
        builder.prs.save(str(out))
    except Exception as exc:
        raise ConversionError("The PowerPoint file could not be written.", "write_failed") from exc

    ctx.summary.update(
        {
            "slides": len(builder.prs.slides),
            "paragraphs": builder.stats["paragraphs"],
            "tables": builder.stats["tables"],
            "images": builder.stats["images"],
            "slide_size": "16:9 widescreen",
        }
    )
    ctx.warn(
        "structural_conversion",
        "Word to PowerPoint is a structural conversion. Headings, paragraphs, tables and pictures "
        "become editable slide objects in a Pfile widescreen deck. Word page breaks, columns, exact "
        "positions, headers/footers and complex vector shapes are not preserved. Review the deck before sharing.",
    )
    if builder.stats["tables_truncated"]:
        ctx.warn("wide_tables_trimmed", "Some very wide tables were trimmed to 12 columns, or images in an unsupported format were skipped.")
    if not seen_heading:
        ctx.warn("no_headings", "No heading styles were found, so content was grouped into an 'Overview' slide.", "info")
    ctx.add_output(out, out.name, "application/vnd.openxmlformats-officedocument.presentationml.presentation", f"{len(builder.prs.slides)} editable slides")
    ctx.progress(100, "Done")
