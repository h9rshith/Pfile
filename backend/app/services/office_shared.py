"""Small helpers shared by the structural Office converters."""
from __future__ import annotations

import io
from pathlib import Path
from typing import Optional, Tuple

from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

from ..engines import libreoffice_convert, require_engines
from ..errors import ConversionError

# Pfile palette used in generated documents
NAVY = RGBColor(0x0B, 0x1B, 0x3F)
BLUE = RGBColor(0x25, 0x63, 0xEB)
SLATE = RGBColor(0x47, 0x55, 0x69)
MUTED = RGBColor(0x64, 0x74, 0x8B)
SURFACE = RGBColor(0xF7, 0xF9, 0xFC)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
BORDER = RGBColor(0xDD, 0xE3, 0xEC)
FONT = "Arial"

ALIGN_MAP = {
    "left": PP_ALIGN.LEFT,
    "center": PP_ALIGN.CENTER,
    "right": PP_ALIGN.RIGHT,
    "justify": PP_ALIGN.JUSTIFY,
}


def normalize_with_office(ctx, source, target_ext: str) -> Path:
    """Convert a legacy/ODF file to its OOXML equivalent with LibreOffice.

    ``source.ext == target_ext`` is returned untouched so modern files never
    make a round trip through another engine.
    """
    if source.ext.lower().lstrip(".") == target_ext:
        return source.path
    require_engines(["soffice"])
    work = ctx.temp_dir(f"normalize_{source.ext}_{target_ext}")
    out_dir = ctx.temp_dir(f"normalize_out_{source.ext}_{target_ext}")
    produced = libreoffice_convert(source.path, out_dir, target=target_ext, work_dir=work)
    if not produced.is_file():
        raise ConversionError(
            f"'{source.name}' could not be prepared for this conversion.", "normalize_failed"
        )
    return produced


def pptx_set_background(slide, rgb: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = rgb


def pptx_add_text(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    text: str,
    *,
    size: float = 16,
    bold: bool = False,
    italic: bool = False,
    color: RGBColor = NAVY,
    align=PP_ALIGN.LEFT,
    font: str = FONT,
    anchor=None,
    line_spacing: Optional[float] = None,
):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    frame = box.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.margin_left = 0
    frame.margin_right = 0
    frame.margin_top = 0
    frame.margin_bottom = 0
    if anchor is not None:
        frame.vertical_anchor = anchor
    for index, line in enumerate(str(text).split("\n")):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.alignment = align
        if line_spacing:
            paragraph.line_spacing = line_spacing
        run = paragraph.add_run()
        run.text = line
        run.font.name = font
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.italic = italic
        run.font.color.rgb = color
    return box


def pptx_add_rect(slide, left: float, top: float, width: float, height: float, rgb: RGBColor):
    from pptx.enum.shapes import MSO_SHAPE

    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height))
    shape.fill.solid()
    shape.fill.fore_color.rgb = rgb
    shape.line.fill.background()
    shape.shadow.inherit = False
    return shape


def pptx_add_footer(slide, index: int, total: int, note: str = "Converted with Pfile") -> None:
    pptx_add_rect(slide, 0.7, 6.98, 11.93, 0.011, BORDER)
    pptx_add_text(slide, 0.7, 7.07, 9.2, 0.25, note, size=8.5, color=MUTED)
    pptx_add_text(slide, 11.1, 7.07, 1.53, 0.25, f"{index} / {total}", size=8.5, color=MUTED, align=PP_ALIGN.RIGHT)


def pptx_blank_slide(prs):
    layout = prs.slide_layouts[6] if len(prs.slide_layouts) > 6 else prs.slide_layouts[-1]
    return prs.slides.add_slide(layout)


def fit_image_size(px_w: int, px_h: int, max_w_in: float, max_h_in: float) -> Tuple[float, float]:
    if px_w <= 0 or px_h <= 0:
        return max_w_in, max_h_in
    ratio = min(max_w_in / px_w, max_h_in / px_h)
    return px_w * ratio, px_h * ratio


def rgb_to_hex(rgb: RGBColor) -> str:
    return f"{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"


def image_dimensions(blob: bytes) -> Optional[Tuple[int, int]]:
    try:
        from PIL import Image

        with Image.open(io.BytesIO(blob)) as img:
            return img.size
    except Exception:
        return None
