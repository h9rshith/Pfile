"""Generate realistic test documents for Pfile's conversion tests."""
from __future__ import annotations

import io
import math
from pathlib import Path

import pymupdf as fitz
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor as PptxRGB
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches as PInches
from pptx.util import Pt as PPt


def make_gradient_image(path: Path, width: int = 480, height: int = 270, label: str = "PFILE") -> Path:
    img = Image.new("RGB", (width, height), (15, 23, 42))
    draw = ImageDraw.Draw(img)
    for y in range(height):
        for x in range(0, width, 4):
            r = int(37 + 180 * x / width)
            g = int(99 + 80 * y / height)
            b = int(235 - 120 * y / height)
            draw.rectangle([x, y, x + 4, y + 1], fill=(r, g, b))
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", int(height * 0.18))
    except Exception:
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", int(height * 0.18))
        except Exception:
            font = ImageFont.load_default()
    draw.text((width * 0.08, height * 0.38), label, fill=(255, 255, 255), font=font)
    draw.ellipse([width * 0.72, height * 0.2, width * 0.9, height * 0.38], fill=(253, 224, 71))
    img.save(path, "PNG")
    return path


def _add_page_field(paragraph) -> None:
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = "1"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for element in (begin, instr, separate, text, end):
        run._r.append(element)


def make_docx(path: Path, *, missing_font: bool = False) -> Path:
    doc = Document()
    section = doc.sections[0]
    section.left_margin = section.right_margin = Inches(0.85)
    section.top_margin = section.bottom_margin = Inches(0.8)
    normal = doc.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(11)
    header = section.header.paragraphs[0]
    header.text = "Pfile Internal — Confidential"
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer.add_run("Page ")
    _add_page_field(footer)

    title = doc.add_heading("Quarterly Report", level=1)
    for run in title.runs:
        run.font.name = "Georgia"
        run.font.size = Pt(24)
        run.font.color.rgb = RGBColor(0x0B, 0x1B, 0x3F)
    p = doc.add_paragraph()
    r = p.add_run("Prepared by the Strategy Office")
    r.font.name = "Arial"
    r.font.size = Pt(11)
    r.italic = True
    r.font.color.rgb = RGBColor(0x47, 0x55, 0x69)

    p = doc.add_paragraph()
    r = p.add_run("Bold Arial statement. ")
    r.bold = True
    r.font.name = "Arial"
    r.font.size = Pt(11)
    r = p.add_run("Georgia italic sentence. ")
    r.italic = True
    r.font.name = "Georgia"
    r.font.size = Pt(12)
    r.font.color.rgb = RGBColor(0x1D, 0x4E, 0xD8)
    r = p.add_run("Final regular segment with a hyperlink-style colour.")
    r.font.name = "Arial"
    r.font.size = Pt(11)
    if missing_font:
        p = doc.add_paragraph()
        r = p.add_run("This sentence uses a font that is not installed to test missing-font warnings.")
        r.font.name = "FakeFontXYZ"
        r.font.size = Pt(11)

    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(12)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.add_run(
        "This paragraph checks paragraph spacing, line height and justification. "
        "The quick brown fox jumps over the lazy dog while the layout engine keeps "
        "the margins, header and footer intact across pages."
    )

    p = doc.add_paragraph()
    r = p.add_run("बहुभाषी दस्तावेज़ परीक्षण — हिन्दी पाठ सही ढंग से दिखना चाहिए।")
    r.font.name = "Arial Unicode MS"
    r.font.size = Pt(12)

    img = make_gradient_image(path.parent / "doc_image.png")
    doc.add_picture(str(img), width=Inches(4.6))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER

    table = doc.add_table(rows=4, cols=3)
    table.style = "Table Grid"
    data = [
        ["Region", "Revenue", "Growth"],
        ["North", "₹1,25,000", "12%"],
        ["South", "$48,500", "8.5%"],
        ["Total", "₹1,73,500", "10.2%"],
    ]
    for r_idx, row in enumerate(data):
        for c_idx, value in enumerate(row):
            cell = table.cell(r_idx, c_idx)
            cell.text = value
            for paragraph in cell.paragraphs:
                for run in paragraph.runs:
                    run.font.name = "Arial"
                    run.font.size = Pt(10)
                    if r_idx == 0:
                        run.bold = True
                        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            if r_idx == 0:
                shading = OxmlElement("w:shd")
                shading.set(qn("w:val"), "clear")
                shading.set(qn("w:fill"), "0B1B3F")
                cell._tc.get_or_add_tcPr().append(shading)

    doc.add_page_break()
    doc.add_heading("Appendix: Method", level=2)
    doc.add_paragraph(
        "The second page verifies page breaks, heading levels and footer numbering. "
        "It also gives the document enough content for multi-page conversions."
    )
    doc.add_paragraph("Item one — first numbered detail", style="List Number")
    doc.add_paragraph("Item two — second numbered detail", style="List Number")
    doc.add_paragraph("A bullet point for structural conversions", style="List Bullet")
    doc.core_properties.title = "Quarterly Report"
    doc.core_properties.author = "Pfile QA"
    doc.save(path)
    return path


def make_pptx(path: Path) -> Path:
    prs = Presentation()
    prs.slide_width = PInches(13.333)
    prs.slide_height = PInches(7.5)
    blank = prs.slide_layouts[6]
    accent = PptxRGB(0x25, 0x63, 0xEB)
    navy = PptxRGB(0x0B, 0x1B, 0x3F)

    # Slide 1: title
    s = prs.slides.add_slide(blank)
    bg = s.background.fill
    bg.solid()
    bg.fore_color.rgb = navy
    box = s.shapes.add_textbox(PInches(0.9), PInches(2.2), PInches(11.5), PInches(1.2))
    p = box.text_frame.paragraphs[0]
    run = p.add_run()
    run.text = "Pfile Market Review"
    run.font.size = PPt(44)
    run.font.bold = True
    run.font.name = "Arial"
    run.font.color.rgb = PptxRGB(0xFF, 0xFF, 0xFF)
    box2 = s.shapes.add_textbox(PInches(0.9), PInches(3.6), PInches(10.5), PInches(0.6))
    r2 = box2.text_frame.paragraphs[0].add_run()
    r2.text = "Q4 2026 · Strategy Team"
    r2.font.size = PPt(20)
    r2.font.color.rgb = PptxRGB(0xBF, 0xDB, 0xFE)
    s.notes_slide.notes_text_frame.text = "Welcome everyone and introduce the Q4 review."

    # Slide 2: bullets + table
    s = prs.slides.add_slide(blank)
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = PptxRGB(0xF8, 0xFA, 0xFC)
    tb = s.shapes.add_textbox(PInches(0.7), PInches(0.5), PInches(11.5), PInches(0.8))
    tr = tb.text_frame.paragraphs[0].add_run()
    tr.text = "Highlights"
    tr.font.size = PPt(32)
    tr.font.bold = True
    tr.font.color.rgb = navy
    tb2 = s.shapes.add_textbox(PInches(0.7), PInches(1.5), PInches(5.7), PInches(4.5))
    tf = tb2.text_frame
    tf.word_wrap = True
    lines = [
        ("Revenue grew 18% year over year", 0, True),
        ("North region led with 12% growth", 1, False),
        ("New document tools launched", 0, False),
        ("Customer satisfaction at 4.8 / 5", 1, False),
    ]
    for i, (text, level, bold) in enumerate(lines):
        paragraph = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        paragraph.level = level
        run = paragraph.add_run()
        run.text = ("• " if level == 0 else "– ") + text
        run.font.size = PPt(18)
        run.font.bold = bold
        run.font.name = "Arial"
        run.font.color.rgb = navy
    rows, cols = 4, 3
    table_shape = s.shapes.add_table(rows, cols, PInches(6.7), PInches(1.6), PInches(6.0), PInches(2.8))
    table = table_shape.table
    table_data = [["Region", "Revenue", "Growth"], ["North", "₹1,25,000", "12%"], ["South", "$48,500", "8.5%"], ["West", "€31,000", "6.1%"]]
    for r_i, row in enumerate(table_data):
        for c_i, value in enumerate(row):
            cell = table.cell(r_i, c_i)
            cell.text = value
            for paragraph in cell.text_frame.paragraphs:
                for run in paragraph.runs:
                    run.font.size = PPt(14)
                    run.font.name = "Arial"
                    if r_i == 0:
                        run.font.bold = True
            cell.fill.solid()
            cell.fill.fore_color.rgb = navy if r_i == 0 else PptxRGB(0xE2, 0xE8, 0xF0)
    s.notes_slide.notes_text_frame.text = "Highlight the regional performance; North is the strongest."

    # Slide 3: chart + picture
    s = prs.slides.add_slide(blank)
    tb = s.shapes.add_textbox(PInches(0.7), PInches(0.5), PInches(11.5), PInches(0.8))
    tr = tb.text_frame.paragraphs[0].add_run()
    tr.text = "Revenue by Quarter"
    tr.font.size = PPt(32)
    tr.font.bold = True
    tr.font.color.rgb = navy
    chart_data = CategoryChartData()
    chart_data.categories = ["Q1", "Q2", "Q3", "Q4"]
    chart_data.add_series("Revenue (₹ lakh)", (42, 51, 58, 69))
    chart_data.add_series("Costs (₹ lakh)", (30, 33, 36, 39))
    chart = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, PInches(0.7), PInches(1.5), PInches(6.6), PInches(4.6), chart_data).chart
    chart.has_title = True
    chart.chart_title.text_frame.text = "Revenue vs Costs"
    chart.has_legend = True
    img = make_gradient_image(path.parent / "slide_image.png", label="GROWTH")
    pic = s.shapes.add_picture(str(img), PInches(7.7), PInches(1.6), width=PInches(4.8))
    pic.line.color.rgb = accent

    # Slide 4: simple closing
    s = prs.slides.add_slide(blank)
    s.background.fill.solid()
    s.background.fill.fore_color.rgb = navy
    tb = s.shapes.add_textbox(PInches(0.9), PInches(2.8), PInches(11.5), PInches(1.2))
    r = tb.text_frame.paragraphs[0].add_run()
    r.text = "Thank you"
    r.font.size = PPt(44)
    r.font.bold = True
    r.font.color.rgb = PptxRGB(0xFF, 0xFF, 0xFF)
    prs.core_properties.title = "Pfile Market Review"
    prs.core_properties.author = "Pfile QA"
    prs.save(path)
    return path


def make_xlsx(path: Path) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "Sales"
    ws.merge_cells("A1:D1")
    ws["A1"] = "Regional Sales — Q4 2026"
    ws["A1"].font = Font(name="Arial", bold=True, size=16, color="FFFFFF")
    ws["A1"].fill = PatternFill("solid", fgColor="0B1B3F")
    ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 26
    headers = ["Region", "Units", "Price", "Revenue"]
    for c, text in enumerate(headers, start=1):
        cell = ws.cell(row=3, column=c, value=text)
        cell.font = Font(name="Arial", bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="2563EB")
        cell.alignment = Alignment(horizontal="center")
    thin = Side(style="thin", color="94A3B8")
    rows = [("North", 120, 1250.5), ("South", 90, 980.0), ("East", 75, 1100.25), ("West", 60, 870.0)]
    for i, (region, units, price) in enumerate(rows, start=4):
        ws.cell(row=i, column=1, value=region).font = Font(name="Arial", size=11)
        ws.cell(row=i, column=2, value=units).number_format = "#,##0"
        ws.cell(row=i, column=3, value=price).number_format = '"₹"#,##0.00'
        ws.cell(row=i, column=4, value=f"=B{i}*C{i}").number_format = '"₹"#,##0.00'
        for c in range(1, 5):
            ws.cell(row=i, column=c).border = Border(left=thin, right=thin, top=thin, bottom=thin)
    ws["A8"] = "Total"
    ws["A8"].font = Font(name="Arial", bold=True)
    ws["B8"] = "=SUM(B4:B7)"
    ws["D8"] = "=SUM(D4:D7)"
    ws["D8"].font = Font(name="Arial", bold=True)
    ws["D8"].fill = PatternFill("solid", fgColor="FDE68A")
    ws["A10"] = "Share of top region"
    ws["B10"] = "=B4/B8"
    ws["B10"].number_format = "0.0%"
    ws["A11"] = "Last updated"
    ws["B11"] = "2026-12-17"
    for col, width in zip("ABCD", (18, 12, 16, 18)):
        ws.column_dimensions[col].width = width

    ws2 = wb.create_sheet("Notes")
    ws2["A1"] = "Method"
    ws2["A1"].font = Font(name="Arial", bold=True, size=13)
    ws2["A2"] = "Revenue is calculated as Units × Price."
    ws2["A3"] = "Prices are in Indian rupees."
    ws2["A4"] = "Formulas are not calculated until opened in a spreadsheet."
    ws2.column_dimensions["A"].width = 52
    wb.properties.title = "Regional Sales Q4"
    wb.properties.creator = "Pfile QA"
    wb.save(path)
    return path


def make_pdf(path: Path, pages: int = 3, *, with_hindi: bool = False) -> Path:
    doc = fitz.open()
    img = make_gradient_image(path.parent / "pdf_image.png", 420, 200, "PDF IMAGE")
    for index in range(pages):
        page = doc.new_page(width=595, height=842)
        page.insert_text((56, 70), f"Pfile Test Document — Page {index + 1}", fontsize=22, fontname="hebo", color=(0.04, 0.1, 0.23))
        page.draw_line((56, 82), (539, 82), color=(0.145, 0.388, 0.922), width=2)
        body = (
            "This PDF was generated to test layout-aware conversion. It contains headings, body text, "
            "a ruled table, a raster image and a clickable hyperlink. The quick brown fox jumps over the lazy dog. "
            "Pack my box with five dozen liquor jugs. Sphinx of black quartz, judge my vow."
        )
        rect = fitz.Rect(56, 100, 539, 210)
        page.insert_textbox(rect, body, fontsize=11.5, fontname="helv", color=(0.1, 0.12, 0.16), lineheight=1.4)
        if with_hindi:
            page.insert_text((56, 235), "हिन्दी परीक्षण: कृपया सभी अक्षर ध्यान से देखें।", fontsize=13, fontname="china-s", color=(0.1, 0.1, 0.1))
        # Ruled table
        x0, y0, col_w, row_h = 56, 260, 160, 28
        rows = [
            ["Region", "Revenue", "Growth"],
            ["North", "₹1,25,000", "12%"],
            ["South", "$48,500", "8.5%"],
            ["West", "€31,000", "6.1%"],
        ]
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                cell = fitz.Rect(x0 + c * col_w, y0 + r * row_h, x0 + (c + 1) * col_w, y0 + (r + 1) * row_h)
                page.draw_rect(cell, color=(0.2, 0.25, 0.33), width=0.8, fill=(0.06, 0.1, 0.25) if r == 0 else ((0.96, 0.97, 0.99) if r % 2 == 0 else (1, 1, 1)))
                page.insert_text((cell.x0 + 6, cell.y0 + 18), value, fontsize=10.5, fontname="hebo" if r == 0 else "helv", color=(1, 1, 1) if r == 0 else (0.08, 0.1, 0.15))
        if index == 0:
            page.insert_image(fitz.Rect(56, 395, 300, 520), filename=str(img))
            page.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(56, 540, 300, 560), "uri": "https://example.com/pfile"})
            page.insert_text((56, 554), "Visit example.com/pfile", fontsize=11, fontname="helv", color=(0.1, 0.3, 0.85))
        else:
            page.insert_textbox(fitz.Rect(56, 400, 539, 760), "Second section text on this page. " * 12, fontsize=11, fontname="helv", lineheight=1.35)
        page.insert_text((56, 810), f"{index + 1}", fontsize=9, fontname="helv", color=(0.4, 0.4, 0.45))
    doc.set_metadata({"title": "Pfile Test PDF", "author": "Pfile QA", "subject": "Conversion testing", "keywords": "pfile,test"})
    doc.save(str(path), garbage=3, deflate=True)
    doc.close()
    return path


def make_scanned_pdf(path: Path) -> Path:
    """An image-only PDF with no text layer (to test OCR and scanned-page handling)."""
    pages = []
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 54)
    except Exception:
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 54)
        except Exception:
            font = ImageFont.load_default()
    for text in ("PFILE OCR TEST 2026", "INVOICE NUMBER 4821"):
        img = Image.new("RGB", (1240, 1754), "white")
        draw = ImageDraw.Draw(img)
        draw.text((160, 300), text, fill="black", font=font)
        draw.text((160, 420), "The quick brown fox jumps over the lazy dog.", fill="black", font=font)
        draw.rectangle([150, 250, 1080, 540], outline="black", width=4)
        buf = io.BytesIO()
        img.save(buf, "PDF", resolution=150)
        pages.append(buf.getvalue())
    out = fitz.open()
    for data in pages:
        src = fitz.open("pdf", data)
        out.insert_pdf(src)
        src.close()
    out.save(str(path), garbage=3, deflate=True)
    out.close()
    return path


def make_txt(path: Path) -> Path:
    path.write_text(
        "Pfile Field Notes\n\n"
        "Line one of the plain text document.\n"
        "Line two stays on its own line.\n\n"
        "A second paragraph with enough words to wrap across the page and prove that real typesetting "
        "is happening instead of a screenshot of text.\n\n"
        "Unicode: café — naïve résumé — ₹1,25,000 — 日本語 — हिन्दी पाठ।\n",
        encoding="utf-8",
    )
    return path


def make_html(path: Path) -> Path:
    img = make_gradient_image(path.parent / "html_image.png", 520, 200, "INLINE")
    import base64

    data = base64.b64encode(img.read_bytes()).decode()
    path.write_text(
        f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Pfile HTML Test</title>
<style>
  @page {{ size: A4; margin: 16mm; }}
  body {{ font-family: Georgia, 'Times New Roman', serif; color: #0f172a; line-height: 1.55; }}
  h1 {{ font-family: Arial, sans-serif; color: #0b1b3f; font-size: 32px; margin: 0 0 6px; }}
  .kicker {{ font-family: Arial, sans-serif; letter-spacing: .14em; text-transform: uppercase; font-size: 11px; color: #2563eb; font-weight: 700; }}
  .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 18px; margin-top: 22px; }}
  .card {{ border: 1px solid #dbe3ee; border-radius: 10px; padding: 14px 16px; background: #f8fafc; }}
  .card h2 {{ font-family: Arial, sans-serif; font-size: 16px; margin: 0 0 6px; color: #0b1b3f; }}
  table {{ border-collapse: collapse; width: 100%; margin-top: 18px; font-family: Arial, sans-serif; font-size: 12px; }}
  th {{ background: #0b1b3f; color: white; text-align: left; }} td, th {{ border: 1px solid #cbd5e1; padding: 8px; }}
  img {{ width: 100%; border-radius: 10px; margin-top: 18px; }}
  .accent {{ color: #2563eb; font-weight: 700; }}
</style></head>
<body>
  <div class="kicker">Pfile · HTML rendering check</div>
  <h1>Browser-grade layout, printed to PDF</h1>
  <p>This page checks <span class="accent">CSS Grid</span>, custom fonts, tables, colours, rounded corners and an inline image. All resources are embedded, so nothing is blocked.</p>
  <div class="grid">
    <div class="card"><h2>Editable source</h2><p>Text stays selectable in the PDF. Fonts are embedded from the rendering browser.</p></div>
    <div class="card"><h2>Safe rendering</h2><p>External URLs and local file paths are blocked by the HTML engine.</p></div>
  </div>
  <table><tr><th>Region</th><th>Revenue</th><th>Growth</th></tr>
  <tr><td>North</td><td>₹1,25,000</td><td>12%</td></tr><tr><td>South</td><td>$48,500</td><td>8.5%</td></tr></table>
  <img src="data:image/png;base64,{data}" alt="Inline gradient">
  <p style="margin-top:18px;font-size:12px;color:#64748b">End of HTML test document.</p>
</body></html>""",
        encoding="utf-8",
    )
    return path
