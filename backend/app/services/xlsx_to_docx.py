"""Excel → Word: renders each sheet as a formatted Word table.

Values, formulas without cached results, merged cells, fonts, fills,
alignment, number formats and cell borders are carried into editable Word
tables. Very large sheets are capped and reported.
"""
from __future__ import annotations

import datetime as _dt
from typing import List, Optional, Tuple

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from openpyxl import load_workbook

from ..errors import ConversionError
from ..fonts import warn_missing_fonts
from ..utils import safe_stem
from .base import Context
from .office_shared import normalize_with_office

MAX_ROWS = 1500
MAX_COLS = 40
MAX_CELLS_PER_SHEET = 20000
MAX_TOTAL_CELLS = 45000

_H_ALIGN = {
    "left": WD_ALIGN_PARAGRAPH.LEFT,
    "center": WD_ALIGN_PARAGRAPH.CENTER,
    "right": WD_ALIGN_PARAGRAPH.RIGHT,
    "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
}
_V_ALIGN = {
    "top": WD_CELL_VERTICAL_ALIGNMENT.TOP,
    "center": WD_CELL_VERTICAL_ALIGNMENT.CENTER,
    "bottom": WD_CELL_VERTICAL_ALIGNMENT.BOTTOM,
}
_BORDER_MAP = {
    "hair": "single", "thin": "single", "medium": "single", "thick": "thick",
    "double": "double", "dotted": "dotted", "dashed": "dashed", "dashDot": "dashDot",
    "dashDotDot": "dashDotDot", "mediumDashed": "dashed", "mediumDashDot": "dashDot",
    "mediumDashDotDot": "dashDotDot", "slantDashDot": "dashDot",
}


def _hex_color(color, default: Optional[str] = None) -> Optional[str]:
    if color is None:
        return default
    try:
        if getattr(color, "type", None) == "rgb" and color.rgb:
            rgb = str(color.rgb)
            if len(rgb) == 8:
                rgb = rgb[2:]
            if len(rgb) == 6 and rgb.upper() not in ("000000",):
                return rgb.upper()
            if rgb.upper() == "000000":
                return "000000"
        if getattr(color, "type", None) == "indexed" and color.indexed in (8, 64):
            return "000000"  # standard indexed black
    except Exception:
        return default
    return default


def _format_value(cell, formula_cell, number_format: str) -> str:
    value = cell.value
    if value is None:
        raw_formula = formula_cell.value if formula_cell is not None else None
        if isinstance(raw_formula, str) and raw_formula.startswith("="):
            return raw_formula
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (_dt.datetime, _dt.date, _dt.time)):
        if isinstance(value, _dt.datetime):
            if "h" in number_format.lower() or ":" in number_format:
                return value.strftime("%Y-%m-%d %H:%M").strip()
            return value.strftime("%Y-%m-%d")
        if isinstance(value, _dt.date):
            return value.strftime("%Y-%m-%d")
        return value.strftime("%H:%M:%S")
    if isinstance(value, (int, float)):
        fmt = number_format or "General"
        if "%" in fmt:
            decimals = len(fmt.split(".")[1].split("%")[0]) if "." in fmt else 0
            return f"{value * 100:.{min(decimals, 6)}f}%"
        if fmt == "General":
            if isinstance(value, float) and value.is_integer():
                return str(int(value))
            return str(value)
        if any(ch in fmt for ch in ("0", "#")):
            decimals = 0
            if "." in fmt:
                decimals = len([c for c in fmt.split(".")[1] if c in "0#"])
            use_commas = "," in fmt.split(".")[0]
            prefix = "₹" if "₹" in fmt or "[$₹" in fmt else ("$" if "$" in fmt else "")
            number = f"{value:,.{min(decimals, 6)}f}" if use_commas else f"{value:.{min(decimals, 6)}f}"
            return prefix + number
        return str(value)
    text = str(value)
    return text


def _set_cell_shading(cell, hex_color: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def _set_cell_borders(cell, border) -> None:
    if border is None:
        return
    sides = {"top": border.top, "left": border.left, "bottom": border.bottom, "right": border.right}
    tc_pr = cell._tc.get_or_add_tcPr()
    borders_el = OxmlElement("w:tcBorders")
    any_set = False
    for side, edge in sides.items():
        if edge is None or not getattr(edge, "style", None):
            continue
        val = _BORDER_MAP.get(str(edge.style), "single")
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), val)
        size_map = {"thin": "4", "medium": "8", "thick": "16", "double": "6"}
        el.set(qn("w:sz"), size_map.get(str(edge.style), "4"))
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), _hex_color(getattr(edge, "color", None), "B0B8C4") or "B0B8C4")
        borders_el.append(el)
        any_set = True
    if any_set:
        tc_pr.append(borders_el)


def _apply_cell_text(doc_cell, text: str, src_cell, *, font_scale: float) -> None:
    paragraph = doc_cell.paragraphs[0]
    paragraph.text = ""
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)
    paragraph.paragraph_format.line_spacing = 1.0
    alignment = getattr(src_cell.alignment, "horizontal", None)
    if alignment in _H_ALIGN:
        paragraph.alignment = _H_ALIGN[alignment]
    vertical = getattr(src_cell.alignment, "vertical", None)
    if vertical in _V_ALIGN:
        doc_cell.vertical_alignment = _V_ALIGN[vertical]
    try:
        if src_cell.alignment and src_cell.alignment.wrap_text:
            paragraph.paragraph_format.keep_together = True
    except Exception:
        pass
    run = paragraph.add_run(text)
    font = src_cell.font
    if font is not None:
        run.font.name = font.name or "Arial"
        rpr = run._element.get_or_add_rPr()
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = OxmlElement("w:rFonts")
            rpr.append(rfonts)
        rfonts.set(qn("w:eastAsia"), font.name or "Arial")
        size = font.sz if font.sz else 11
        run.font.size = Pt(max(6.0, min(28.0, float(size) * font_scale)))
        run.font.bold = bool(font.b)
        run.font.italic = bool(font.i)
        if font.u and str(font.u) != "none":
            run.font.underline = True
        color = _hex_color(font.color)
        if color and color != "000000":
            run.font.color.rgb = RGBColor.from_string(color)
    else:
        run.font.name = "Arial"
        run.font.size = Pt(10 * font_scale)
    fill = src_cell.fill
    if fill is not None and getattr(fill, "fill_type", None) == "solid":
        color = _hex_color(fill.fgColor)
        if color and color != "FFFFFF":
            _set_cell_shading(doc_cell, color)
    if src_cell.border is not None:
        _set_cell_borders(doc_cell, src_cell.border)


def xlsx_to_docx(ctx: Context) -> None:
    source = ctx.inputs[0]
    if source.ext.lower() != "xlsx":
        warn_missing_fonts(ctx, source.path, source.ext.lower().lstrip("."))
    path = normalize_with_office(ctx, source, "xlsx")
    warn_missing_fonts(ctx, path, "xlsx")
    try:
        wb_values = load_workbook(str(path), data_only=True)
        wb_formulas = load_workbook(str(path), data_only=False)
    except Exception as exc:
        raise ConversionError("This spreadsheet could not be opened. It may be damaged or password protected.", "invalid_xlsx") from exc

    try:
        doc = Document()
        section = doc.sections[0]
        section.orientation = WD_ORIENT.LANDSCAPE
        section.page_width, section.page_height = Inches(11.69), Inches(8.27)
        section.left_margin = section.right_margin = Inches(0.45)
        section.top_margin = section.bottom_margin = Inches(0.45)
        usable_width = 11.69 - 0.9

        try:
            doc.styles["Normal"].font.name = "Arial"
            doc.styles["Normal"].font.size = Pt(9)
            for name in ("Title", "Heading 1"):
                doc.styles[name].font.name = "Arial"
                doc.styles[name].font.color.rgb = RGBColor(0x0B, 0x1B, 0x3F)
        except Exception:
            pass
        doc.core_properties.title = f"{safe_stem(source.name, 'Workbook')} — converted from Excel"
        doc.core_properties.author = "Pfile"
        doc.add_heading(safe_stem(source.name, "Workbook"), level=0)

        sheet_names = wb_values.sheetnames
        stats = {"sheets": 0, "tables": 0, "rows": 0, "cells": 0, "formulas_without_cache": 0, "truncated": False, "empty_sheets": 0}
        total_cells = 0
        nonempty_sheets = 0
        for s_index, name in enumerate(sheet_names):
            ws = wb_values[name]
            ws_formula = wb_formulas[name]
            ctx.progress(5 + 88 * s_index / max(len(sheet_names), 1), f"Building table for sheet '{name}'")
            max_row = min(ws.max_row or 0, MAX_ROWS)
            max_col = min(ws.max_column or 0, MAX_COLS)
            if max_row == 0 or max_col == 0:
                stats["empty_sheets"] += 1
                continue
            # Skip fully empty leading/trailing rows/columns when possible.
            has_any = False
            for r in range(1, max_row + 1):
                for c in range(1, max_col + 1):
                    if ws.cell(row=r, column=c).value is not None or ws_formula.cell(row=r, column=c).value is not None:
                        has_any = True
                        break
                if has_any:
                    break
            if not has_any:
                stats["empty_sheets"] += 1
                continue

            # Trim trailing empty columns within the cap.
            while max_col > 1 and all(
                ws.cell(row=r, column=max_col).value is None and ws_formula.cell(row=r, column=max_col).value is None
                for r in range(1, max_row + 1)
            ):
                max_col -= 1
            if ws.max_row > MAX_ROWS or ws.max_column > MAX_COLS:
                stats["truncated"] = True
            if max_row * max_col > MAX_CELLS_PER_SHEET or total_cells + max_row * max_col > MAX_TOTAL_CELLS:
                # Trim rows to stay within the cell budget.
                allowed = min(MAX_CELLS_PER_SHEET, MAX_TOTAL_CELLS - total_cells)
                max_row = max(1, allowed // max(1, max_col))
                stats["truncated"] = True

            if nonempty_sheets > 0:
                doc.add_page_break()
            nonempty_sheets += 1
            heading = doc.add_heading(name[:120], level=1)
            notes: List[str] = []
            if stats["truncated"]:
                notes.append("Large sheet: view is limited to the first rows/columns.")
            if notes:
                p = doc.add_paragraph()
                run = p.add_run(" ".join(notes))
                run.italic = True
                run.font.size = Pt(8)
                run.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

            table = doc.add_table(rows=max_row, cols=max_col)
            table.style = "Table Grid"
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            table.autofit = False
            font_scale = 1.0 if max_row * max_col <= 300 else (0.85 if max_row * max_col <= 1500 else 0.75)

            # Column widths derived from content length, then scaled to the page.
            widths: List[float] = []
            for c in range(1, max_col + 1):
                longest = 6.0
                for r in range(1, max_row + 1):
                    val = ws.cell(row=r, column=c).value
                    if val is not None:
                        longest = max(longest, min(44.0, max(len(line) for line in str(val).split("\n")) + 2.0))
                widths.append(longest)
            scale = usable_width / max(sum(widths), 1.0)
            width_inches = [max(0.32, w * scale) for w in widths]

            for r in range(1, max_row + 1):
                for c in range(1, max_col + 1):
                    src_cell = ws.cell(row=r, column=c)
                    formula_cell = ws_formula.cell(row=r, column=c)
                    text = _format_value(src_cell, formula_cell, src_cell.number_format or "General")
                    if isinstance(formula_cell.value, str) and formula_cell.value.startswith("=") and src_cell.value is None:
                        stats["formulas_without_cache"] += 1
                    doc_cell = table.cell(r - 1, c - 1)
                    if text:
                        _apply_cell_text(doc_cell, text, src_cell, font_scale=font_scale)
                    else:
                        # Keep empty cells compact, but still honour fill/border formatting.
                        if src_cell.border is not None:
                            _set_cell_borders(doc_cell, src_cell.border)
                        if src_cell.fill is not None and getattr(src_cell.fill, "fill_type", None) == "solid":
                            color = _hex_color(src_cell.fill.fgColor)
                            if color and color != "FFFFFF":
                                _set_cell_shading(doc_cell, color)
                stats["rows"] += 1

            # Merged ranges that fit inside the cap.
            try:
                for merged in ws.merged_cells.ranges:
                    if merged.min_row <= max_row and merged.max_row <= max_row and merged.max_col <= max_col:
                        table.cell(merged.min_row - 1, merged.min_col - 1).merge(
                            table.cell(merged.max_row - 1, merged.max_col - 1)
                        )
            except Exception:
                pass

            for c in range(max_col):
                for cell in table.columns[c].cells:
                    cell.width = Inches(width_inches[c])

            stats["sheets"] += 1
            stats["tables"] += 1
            stats["cells"] += max_row * max_col
            total_cells += max_row * max_col

        if stats["tables"] == 0:
            raise ConversionError("This workbook has no data in any sheet.", "empty_document")

        out = ctx.out_dir / f"{safe_stem(source.name, 'workbook')}.docx"
        try:
            doc.save(str(out))
        except Exception as exc:
            raise ConversionError("The Word document could not be written.", "write_failed") from exc

        ctx.summary.update(stats)
        ctx.warn(
            "structural_conversion",
            "Excel to Word is a structural conversion. Each non-empty sheet becomes a landscape Word table "
            "with values, fills, fonts, alignment, borders and merged cells where they fit the page. "
            "Charts, images, comments, conditional formatting and exact column widths are not reproduced.",
        )
        if stats["formulas_without_cache"]:
            ctx.warn(
                "formulas_not_cached",
                f"{stats['formulas_without_cache']} formula cell(s) had no saved result, so their formula text "
                "(for example =SUM(A1:A5)) is shown. Open and save the workbook in Excel/LibreOffice first to store results.",
            )
        if stats["truncated"]:
            ctx.warn(
                "large_sheet_trimmed",
                f"Very large sheets were limited to {MAX_ROWS} rows and {MAX_COLS} columns so the Word file stays usable. "
                "Split the workbook to convert the remaining data.",
            )
        if stats["empty_sheets"]:
            ctx.warn("empty_sheets", f"{stats['empty_sheets']} empty sheet(s) were skipped.", "info")
        ctx.add_output(out, out.name, "application/vnd.openxmlformats-officedocument.wordprocessingml.document", f"{stats['sheets']} sheet table(s)")
        ctx.progress(100, "Done")
    finally:
        wb_values.close()
        wb_formulas.close()

