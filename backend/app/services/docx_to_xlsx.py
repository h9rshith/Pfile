"""Word → Excel: paragraphs go to a Text sheet, each table to its own sheet,
and inline images are placed on an Images sheet.
"""
from __future__ import annotations

import io
from typing import List, Set

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph
from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from PIL import Image

from ..errors import ConversionError
from ..fonts import warn_missing_fonts
from ..utils import safe_stem
from .base import Context
from .office_shared import normalize_with_office

MAX_TABLE_ROWS = 3000
MAX_TABLE_COLS = 60

_HEADER_FILL = PatternFill("solid", fgColor="0B1B3F")
_HEADER_FONT = Font(name="Arial", bold=True, color="FFFFFF", size=10)
_BODY_FONT = Font(name="Arial", size=10)
_THIN = Side(style="thin", color="CBD5E1")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)


def _append_table_sheet(wb: Workbook, table: Table, number: int, stats: dict, ctx: Context) -> None:
    title = f"Table {number}"
    ws = wb.create_sheet(title=title)
    seen: Set[int] = set()
    n_rows = min(len(table.rows), MAX_TABLE_ROWS)
    all_cols = len(table.columns)
    n_cols = min(all_cols, MAX_TABLE_COLS)
    if n_rows < len(table.rows) or n_cols < all_cols:
        stats["truncated_tables"] += 1
    col_widths = [8] * n_cols
    for r in range(n_rows):
        row_cells = table.rows[r].cells
        for c in range(min(n_cols, len(row_cells))):
            cell = row_cells[c]
            key = id(cell._tc)
            if key in seen:
                continue
            seen.add(key)
            # Find the horizontal and vertical span of this merged cell.
            end_c = c
            while end_c + 1 < min(n_cols, len(row_cells)) and id(row_cells[end_c + 1]._tc) == key:
                end_c += 1
            end_r = r
            while end_r + 1 < n_rows:
                next_cells = table.rows[end_r + 1].cells
                if c < len(next_cells) and id(next_cells[c]._tc) == key:
                    end_r += 1
                else:
                    break
            value = cell.text
            # Word uses \n inside cells; Excel wants real line breaks.
            target = ws.cell(row=r + 1, column=c + 1, value=value if value != "" else None)
            target.alignment = Alignment(wrap_text=True, vertical="top")
            if r == 0:
                target.font = _HEADER_FONT
                target.fill = _HEADER_FILL
            else:
                target.font = _BODY_FONT
            target.border = _BORDER
            if end_r > r or end_c > c:
                try:
                    ws.merge_cells(start_row=r + 1, start_column=c + 1, end_row=end_r + 1, end_column=end_c + 1)
                    if r == 0:
                        for rr in range(r + 1, end_r + 2):
                            for cc in range(c + 1, end_c + 2):
                                ws.cell(row=rr, column=cc).border = _BORDER
                                ws.cell(row=rr, column=cc).fill = _HEADER_FILL
                except Exception:
                    pass
    for c in range(n_cols):
        longest = 8
        for r in range(min(n_rows, 400)):
            val = ws.cell(row=r + 1, column=c + 1).value
            if val is not None:
                longest = max(longest, min(60, max(len(line) for line in str(val).split("\n")) + 2))
        col_widths[c] = longest
        ws.column_dimensions[get_column_letter(c + 1)].width = longest
    ws.freeze_panes = "A2" if n_rows > 1 else None
    if n_cols > 1 and n_rows > 1:
        ws.auto_filter.ref = f"A1:{get_column_letter(n_cols)}{n_rows}"
    stats["tables"] += 1
    stats["table_rows"] += n_rows
    stats["table_cells"] += n_rows * n_cols


def _collect_images(doc) -> List[bytes]:
    blobs: List[bytes] = []
    try:
        blips = doc.element.body.xpath(".//a:blip")
    except Exception:
        return blobs
    seen: Set[str] = set()
    for blip in blips:
        rid = blip.get(qn("r:embed"))
        if not rid or rid in seen:
            continue
        seen.add(rid)
        try:
            part = doc.part.related_parts[rid]
            blobs.append(part.blob)
        except Exception:
            continue
    return blobs


def _prepare_xl_image(blob: bytes) -> io.BytesIO | None:
    try:
        with Image.open(io.BytesIO(blob)) as img:
            img.load()
            if img.mode in ("RGBA", "LA", "P"):
                rgba = img.convert("RGBA")
                bg = Image.new("RGB", rgba.size, "white")
                bg.paste(rgba, mask=rgba.split()[-1])
                img = bg
            elif img.mode != "RGB":
                img = img.convert("RGB")
            # Keep the embedded workbook a reasonable size.
            img.thumbnail((900, 900), Image.LANCZOS)
            out = io.BytesIO()
            img.save(out, "PNG")
            out.seek(0)
            return out
    except Exception:
        return None


def docx_to_xlsx(ctx: Context) -> None:
    source = ctx.inputs[0]
    warn_missing_fonts(ctx, source.path, source.ext.lower().lstrip("."))
    path = normalize_with_office(ctx, source, "docx")
    try:
        doc = Document(str(path))
    except Exception as exc:
        raise ConversionError("This Word document could not be opened. It may be damaged.", "invalid_docx") from exc

    wb = Workbook()
    ws = wb.active
    ws.title = "Text"
    ws.sheet_view.showGridLines = False
    ws["A1"], ws["B1"], ws["C1"] = "#", "Style", "Text"
    for cell in ws[1]:
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(vertical="center")
    ws.column_dimensions["A"].width = 6
    ws.column_dimensions["B"].width = 22
    ws.column_dimensions["C"].width = 110
    ws.freeze_panes = "A2"

    stats = {"paragraphs": 0, "tables": 0, "images": 0, "truncated_tables": 0, "table_rows": 0, "table_cells": 0, "paragraphs_skipped": 0}
    row = 2
    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style_name = para.style.name if para.style is not None else "Normal"
        if stats["paragraphs"] >= 20000:
            stats["paragraphs_skipped"] += 1
            continue
        ws.cell(row=row, column=1, value=stats["paragraphs"] + 1).font = _BODY_FONT
        style_cell = ws.cell(row=row, column=2, value=style_name)
        text_cell = ws.cell(row=row, column=3, value=para.text)
        style_cell.font = _BODY_FONT
        text_cell.font = _BODY_FONT
        text_cell.alignment = Alignment(wrap_text=True, vertical="top")
        lower = style_name.lower()
        if lower.startswith("heading") or lower == "title":
            text_cell.font = Font(name="Arial", bold=True, size=12 if lower == "title" else 11, color="0B1B3F")
            style_cell.font = Font(name="Arial", bold=True, size=10, color="2563EB")
        row += 1
        stats["paragraphs"] += 1
    ws.freeze_panes = "A2"

    for number, table in enumerate(doc.tables, start=1):
        ctx.progress(10 + 70 * number / max(len(doc.tables), 1), f"Writing table {number} of {len(doc.tables)}")
        _append_table_sheet(wb, table, number, stats, ctx)
    if "Text" in wb.sheetnames and stats["paragraphs"] == 0:
        # No body paragraphs: drop the empty Text sheet to keep the workbook clean.
        wb.remove(wb["Text"])

    # Inline images go to an Images sheet, anchored in a single column.
    images = _collect_images(doc)
    if images:
        img_ws = wb.create_sheet(title="Images")
        img_ws.sheet_view.showGridLines = False
        img_ws["A1"] = "Images from the Word document"
        img_ws["A1"].font = Font(name="Arial", bold=True, size=12, color="0B1B3F")
        anchor_row = 3
        for blob in images:
            prepared = _prepare_xl_image(blob)
            if prepared is None:
                continue
            try:
                xl_img = XLImage(prepared)
                img_ws.add_image(xl_img, f"A{anchor_row}")
                anchor_row += int(xl_img.height / 20) + 3
                stats["images"] += 1
            except Exception:
                continue
        if stats["images"] == 0:
            wb.remove(img_ws)

    if stats["paragraphs"] == 0 and stats["tables"] == 0 and stats["images"] == 0:
        raise ConversionError("This Word document has no readable text, tables or images.", "empty_document")

    wb.properties.title = f"{safe_stem(source.name, 'Document')} — converted from Word"
    wb.properties.creator = "Pfile"
    out = ctx.out_dir / f"{safe_stem(source.name, 'document')}.xlsx"
    try:
        wb.save(str(out))
    except Exception as exc:
        raise ConversionError("The Excel workbook could not be written.", "write_failed") from exc

    ctx.summary.update({"sheets": len(wb.sheetnames), **stats})
    ctx.warn(
        "structural_conversion",
        "Word to Excel is a structural conversion. Paragraphs are listed on the Text sheet, each Word table "
        "becomes its own worksheet, and inline images are placed on an Images sheet. Character-level styling, "
        "columns, text boxes, headers/footers and drawing shapes are not reproduced.",
    )
    if stats["truncated_tables"]:
        ctx.warn("large_table_trimmed", f"Tables larger than {MAX_TABLE_ROWS} rows or {MAX_TABLE_COLS} columns were trimmed.")
    if stats["paragraphs_skipped"]:
        ctx.warn("too_many_paragraphs", f"{stats['paragraphs_skipped']} paragraph(s) were skipped after the 20,000-paragraph limit.")
    ctx.add_output(out, out.name, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", f"{len(wb.sheetnames)} sheet(s)")
    ctx.progress(100, "Done")
