"""Images → Word: every image occupies one page, scaled to fit while keeping
its aspect ratio and orientation metadata (EXIF).
"""
from __future__ import annotations

import io

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt
from PIL import Image, ImageOps

from ..errors import ConversionError
from ..utils import safe_stem
from .base import Context

Image.MAX_IMAGE_PIXELS = 90_000_000


def images_to_docx(ctx: Context) -> None:
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Inches(8.27), Inches(11.69)
    section.left_margin = section.right_margin = Inches(0.6)
    section.top_margin = section.bottom_margin = Inches(0.6)
    usable_w = 8.27 - 1.2
    usable_h = 11.29  # keep a little slack for line height
    try:
        doc.styles["Normal"].font.name = "Arial"
        doc.styles["Normal"].font.size = Pt(1)
        doc.styles["Normal"].paragraph_format.space_before = Pt(0)
        doc.styles["Normal"].paragraph_format.space_after = Pt(0)
    except Exception:
        pass
    used = 0
    for index, source in enumerate(ctx.inputs):
        ctx.progress(5 + 88 * index / len(ctx.inputs), f"Placing image {index + 1} of {len(ctx.inputs)}")
        try:
            with Image.open(source.path) as img:
                img.load()
                img = ImageOps.exif_transpose(img)
                px_w, px_h = img.size
                if px_w < 1 or px_h < 1:
                    raise ValueError("zero size")
                # Downscale very large photos so the .docx stays practical.
                longest = max(px_w, px_h)
                if longest > 3200:
                    ratio = 3200.0 / longest
                    img = img.resize((max(1, int(px_w * ratio)), max(1, int(px_h * ratio))), Image.LANCZOS)
                    px_w, px_h = img.size
                has_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
                buffer = io.BytesIO()
                if has_alpha:
                    img.convert("RGBA").save(buffer, "PNG", optimize=True)
                else:
                    img.convert("RGB").save(buffer, "JPEG", quality=93, optimize=True, subsampling=0)
                buffer.seek(0)
        except Exception as exc:
            raise ConversionError(f"'{source.name}' could not be read as an image.", "invalid_image") from exc

        width_in = usable_w
        height_in = width_in * px_h / px_w
        if height_in > usable_h:
            height_in = usable_h
            width_in = height_in * px_w / px_h
        paragraph = doc.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.space_before = Pt(0)
        paragraph.paragraph_format.space_after = Pt(0)
        paragraph.paragraph_format.line_spacing = 1.0
        try:
            paragraph.add_run().add_picture(buffer, width=Inches(width_in), height=Inches(height_in))
        except Exception as exc:
            raise ConversionError(f"'{source.name}' could not be embedded in the Word document.", "invalid_image") from exc
        if index < len(ctx.inputs) - 1:
            doc.add_page_break()
        used += 1

    doc.core_properties.title = f"{safe_stem(ctx.inputs[0].name, 'Images')} — images"
    doc.core_properties.author = "Pfile"
    out = ctx.out_dir / f"{safe_stem(ctx.inputs[0].name, 'images')}{'-images' if len(ctx.inputs) > 1 else ''}.docx"
    try:
        doc.save(str(out))
    except Exception as exc:
        raise ConversionError("The Word document could not be written.", "write_failed") from exc
    ctx.summary.update({"pages": used, "images": used, "page_size": "A4 portrait"})
    ctx.add_output(out, out.name, "application/vnd.openxmlformats-officedocument.wordprocessingml.document", f"{used} image(s) · one per page")
    ctx.progress(100, "Done")
