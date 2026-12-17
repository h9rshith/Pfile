"""PowerPoint → Word: each slide becomes a Word section with editable text,
native Word tables, embedded pictures, chart data summaries and speaker notes.
"""
from __future__ import annotations

import io
from typing import Iterator, List

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor as DocxRGB
from PIL import Image
from pptx import Presentation
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.enum.text import PP_ALIGN

from ..errors import ConversionError
from ..fonts import warn_missing_fonts
from ..utils import safe_stem
from .base import Context
from .office_shared import normalize_with_office

PAGE_WIDTH = 6.6  # inches of usable width (A4 with 0.9" margins)

_ALIGN = {
    PP_ALIGN.LEFT: WD_ALIGN_PARAGRAPH.LEFT,
    PP_ALIGN.CENTER: WD_ALIGN_PARAGRAPH.CENTER,
    PP_ALIGN.RIGHT: WD_ALIGN_PARAGRAPH.RIGHT,
    PP_ALIGN.JUSTIFY: WD_ALIGN_PARAGRAPH.JUSTIFY,
}


def _iter_shapes(shapes) -> Iterator:
    for shape in shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            try:
                yield from _iter_shapes(shape.shapes)
            except Exception:
                continue
        else:
            yield shape


def _color_from_font(font):
    try:
        rgb = font.color.rgb
        if rgb is not None:
            return DocxRGB(int(rgb[0]), int(rgb[1]), int(rgb[2]))
    except Exception:
        return None
    return None


def _add_text_frame(doc, shape, skip: bool = False) -> int:
    if not getattr(shape, "has_text_frame", False) or skip:
        return 0
    added = 0
    for p in shape.text_frame.paragraphs:
        text = "".join(run.text for run in p.runs) or p.text
        if not text.strip():
            continue
        level = int(getattr(p, "level", 0) or 0)
        style_name = "List Bullet 2" if level >= 2 else ("List Bullet" if level == 1 else None)
        paragraph = doc.add_paragraph(style=style_name) if style_name else doc.add_paragraph()
        try:
            paragraph.alignment = _ALIGN.get(p.alignment, WD_ALIGN_PARAGRAPH.LEFT)
        except Exception:
            pass
        for run in p.runs:
            if not run.text:
                continue
            r = paragraph.add_run(run.text)
            r.bold = bool(run.font.bold) if run.font.bold is not None else None
            r.italic = bool(run.font.italic) if run.font.italic is not None else None
            underline = run.font.underline
            if underline is not None:
                r.underline = bool(underline)
            size = getattr(run.font, "size", None)
            if size is not None:
                try:
                    r.font.size = Pt(max(7.0, min(36.0, float(size.pt) * 0.85)))
                except Exception:
                    pass
            color = _color_from_font(run.font)
            if color is not None:
                r.font.color.rgb = color
        # Preserve explicit line breaks inside a paragraph.
        added += 1
    return added


def _add_picture(doc, blob: bytes) -> bool:
    try:
        with Image.open(io.BytesIO(blob)) as img:
            img.load()
            px_w, px_h = img.size
            if px_w <= 0 or px_h <= 0:
                return False
            usable_h = 8.6
            width_in = PAGE_WIDTH
            height_in = width_in * px_h / px_w
            if height_in > usable_h:
                width_in = usable_h * px_w / px_h
                height_in = usable_h
            prepared = blob
            if img.format not in ("PNG", "JPEG", "GIF", "BMP", "TIFF"):
                buf = io.BytesIO()
                img.convert("RGBA").save(buf, "PNG")
                prepared = buf.getvalue()
        paragraph = doc.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.add_run().add_picture(io.BytesIO(prepared), width=Inches(width_in), height=Inches(height_in))
        return True
    except Exception:
        return False


def _add_table(doc, shape) -> bool:
    try:
        rows = len(shape.table.rows)
        cols = len(shape.table.columns)
    except Exception:
        return False
    if rows == 0 or cols == 0:
        return False
    table = doc.add_table(rows=rows, cols=cols)
    table.style = "Table Grid"
    table.autofit = True
    for r in range(rows):
        for c in range(cols):
            cell = shape.table.cell(r, c)
            target = table.cell(r, c)
            target.text = ""
            paragraph = target.paragraphs[0]
            for run in cell.text_frame.paragraphs[0].runs if cell.text_frame.paragraphs else []:
                tr = paragraph.add_run(run.text)
                tr.bold = True if r == 0 else tr.bold
                size = getattr(run.font, "size", None)
                if size is not None:
                    try:
                        tr.font.size = Pt(max(7.0, min(14.0, float(size.pt) * 0.75)))
                    except Exception:
                        pass
            if not paragraph.runs:
                paragraph.add_run(cell.text)
            if r == 0:
                for run in paragraph.runs:
                    run.bold = True
            try:
                if cell.vertical_anchor is not None:
                    from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT

                    mapping = {1: WD_CELL_VERTICAL_ALIGNMENT.TOP, 2: WD_CELL_VERTICAL_ALIGNMENT.CENTER, 3: WD_CELL_VERTICAL_ALIGNMENT.BOTTOM}
                    target.vertical_alignment = mapping.get(int(cell.vertical_anchor), WD_CELL_VERTICAL_ALIGNMENT.TOP)
            except Exception:
                pass
    # Scale table columns toward usable width when PowerPoint specifies widths.
    try:
        total = sum(col.width for col in shape.table.columns)
        if total > 0:
            for c, col in enumerate(table.columns):
                col.width = Inches(PAGE_WIDTH * shape.table.columns[c].width / total)
    except Exception:
        pass
    doc.add_paragraph()
    return True


def _add_chart(doc, shape) -> bool:
    try:
        chart = shape.chart
        caption = doc.add_paragraph()
        run = caption.add_run(f"[Chart: {str(chart.chart_type).replace('XL_CHART_TYPE.', '').replace('_', ' ').title()}]")
        run.bold = True
        try:
            title = chart.chart_title.text_frame.text.strip()
            if title:
                run.text = f"[Chart: {title}]"
        except Exception:
            pass
        try:
            plot = chart.plots[0]
            categories = [str(c) for c in plot.categories]
            for series in plot.series:
                values = list(series.values)
                label = series.name or "Series"
                pairs: List[str] = []
                for idx, value in enumerate(values):
                    cat = categories[idx] if idx < len(categories) else str(idx + 1)
                    if isinstance(value, float):
                        value_text = f"{value:,.2f}".rstrip("0").rstrip(".")
                    else:
                        value_text = str(value)
                    pairs.append(f"{cat}: {value_text}")
                item = doc.add_paragraph("; ".join(pairs), style="List Bullet")
                item.runs[0].text = f"{label} — " + item.runs[0].text if item.runs else f"{label}"
        except Exception:
            doc.add_paragraph("Chart data could not be read from this slide.", style="List Bullet")
        return True
    except Exception:
        return False


def pptx_to_docx(ctx: Context) -> None:
    source = ctx.inputs[0]
    warn_missing_fonts(ctx, source.path, source.ext.lower().lstrip("."))
    path = normalize_with_office(ctx, source, "pptx")
    try:
        prs = Presentation(str(path))
    except Exception as exc:
        raise ConversionError("This presentation could not be opened. It may be damaged.", "invalid_pptx") from exc

    doc = Document()
    section = doc.sections[0]
    from docx.enum.section import WD_ORIENT

    section.orientation = WD_ORIENT.PORTRAIT
    section.page_width, section.page_height = Inches(8.27), Inches(11.69)
    section.left_margin = section.right_margin = Inches(0.85)
    section.top_margin = section.bottom_margin = Inches(0.8)

    styles = doc.styles
    try:
        styles["Normal"].font.name = "Arial"
        styles["Normal"].font.size = Pt(10.5)
        for name in ("Heading 1", "Heading 2", "Heading 3"):
            styles[name].font.name = "Arial"
            styles[name].font.color.rgb = DocxRGB(0x0B, 0x1B, 0x3F)
    except Exception:
        pass

    title = (prs.core_properties.title or "").strip() or safe_stem(source.name, "Presentation")
    doc.core_properties.title = f"{title} — converted from PowerPoint"
    doc.core_properties.author = prs.core_properties.author or "Pfile"
    heading = doc.add_heading(title, level=0)
    for run in heading.runs:
        run.font.name = "Arial"
        run.font.color.rgb = DocxRGB(0x0B, 0x1B, 0x3F)

    slides = list(prs.slides)
    if not slides:
        raise ConversionError("This presentation has no slides to convert.", "empty_document")
    stats = {"text_blocks": 0, "tables": 0, "images": 0, "charts": 0, "skipped_images": 0, "slides_with_notes": 0}

    for index, slide in enumerate(slides):
        ctx.progress(5 + 85 * index / len(slides), f"Converting slide {index + 1} of {len(slides)}")
        if index > 0:
            doc.add_page_break()
        title_shape = slide.shapes.title if slide.shapes.title is not None else None
        slide_title = ""
        try:
            if title_shape is not None and title_shape.has_text_frame:
                slide_title = title_shape.text_frame.text.strip().replace("\n", " ")
        except Exception:
            slide_title = ""
        heading_text = f"Slide {index + 1}" + (f" — {slide_title}" if slide_title else "")
        doc.add_heading(heading_text, level=1)

        shapes = sorted(
            _iter_shapes(slide.shapes),
            key=lambda s: ((s.top or 0), (s.left or 0)),
        )
        for shape in shapes:
            if title_shape is not None and shape.shape_id == title_shape.shape_id:
                continue
            if getattr(shape, "has_table", False) and shape.has_table:
                if _add_table(doc, shape):
                    stats["tables"] += 1
                continue
            if getattr(shape, "has_chart", False) and shape.has_chart:
                if _add_chart(doc, shape):
                    stats["charts"] += 1
                continue
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                try:
                    blob = shape.image.blob
                except Exception:
                    blob = b""
                if blob and _add_picture(doc, blob):
                    stats["images"] += 1
                else:
                    doc.add_paragraph("[A picture in this slide used a format that Word could not embed.]")
                    stats["skipped_images"] += 1
                continue
            added = _add_text_frame(doc, shape)
            stats["text_blocks"] += added

        # Speaker notes are often where the real detail lives.
        try:
            if slide.has_notes_slide:
                notes = slide.notes_slide.notes_text_frame.text.strip()
                if notes:
                    doc.add_heading("Speaker notes", level=3)
                    for line in notes.split("\n"):
                        if line.strip():
                            doc.add_paragraph(line.strip())
                    stats["slides_with_notes"] += 1
        except Exception:
            pass

    out = ctx.out_dir / f"{safe_stem(source.name, 'presentation')}.docx"
    try:
        doc.save(str(out))
    except Exception as exc:
        raise ConversionError("The Word file could not be written.", "write_failed") from exc

    total_text = stats["text_blocks"] + stats["tables"] + stats["charts"] + stats["images"]
    if total_text == 0:
        ctx.warn(
            "mostly_graphical_slides",
            "These slides contain almost no text, tables, charts or pictures Pfile can extract. "
            "Decorative shapes are not copied. Convert the presentation to PDF or images to keep its visual design.",
        )
    ctx.summary.update({"slides": len(slides), **stats})
    ctx.warn(
        "structural_conversion",
        "PowerPoint to Word is a structural conversion. Text, native tables, pictures, charts (as data) "
        "and notes are copied as editable Word content. Slide design, exact positions, decorative shapes "
        "and animations are not reproduced. Convert to PDF or images for an exact visual copy.",
    )
    if stats["charts"]:
        ctx.warn("charts_as_data", "Charts were written as a title and data series list, not as images.")
    if stats["skipped_images"]:
        ctx.warn("images_skipped", f"{stats['skipped_images']} picture(s) could not be embedded (unsupported format).")
    ctx.add_output(out, out.name, "application/vnd.openxmlformats-officedocument.wordprocessingml.document", f"{len(slides)} slide(s)")
    ctx.progress(100, "Done")
