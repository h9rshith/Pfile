"""PowerPoint → JPG/PNG: lay out with LibreOffice, render each slide with MuPDF."""
from __future__ import annotations

import shutil
import zipfile

import pymupdf as fitz
from PIL import Image

from .. import config
from ..engines import libreoffice_convert, require_engines
from ..errors import ConversionError
from ..fonts import warn_missing_fonts
from ..registry import TOOLS
from ..utils import as_int, safe_stem
from .base import Context
from .office_shared import normalize_with_office


def powerpoint_to_image(ctx: Context) -> None:
    require_engines(["soffice"])
    source = ctx.inputs[0]
    tool = TOOLS[ctx.tool]
    ext = source.ext.lower().lstrip(".")
    warn_missing_fonts(ctx, source.path, ext)
    ctx.progress(6, "Preparing slides")
    pptx_path = normalize_with_office(ctx, source, "pptx")
    if ext != "pptx":
        warn_missing_fonts(ctx, pptx_path, "pptx")

    fmt = str(ctx.options.get("format") or "jpg").lower()
    if fmt not in {"jpg", "png"}:
        fmt = "jpg"
    dpi = as_int(ctx.options.get("dpi"), 150, 72, 600)
    quality = as_int(ctx.options.get("quality"), 90, 30, 100)

    ctx.progress(15, "Laying out slides with LibreOffice")
    pdf_path = libreoffice_convert(
        pptx_path,
        ctx.temp_dir("lo_pdf"),
        target="pdf",
        timeout=min(tool.timeout, config.SOFFICE_TIMEOUT_SECONDS),
        work_dir=ctx.temp_dir("lo_work"),
    )
    rendered_dir = ctx.temp_dir("slides")
    doc = fitz.open(str(pdf_path), filetype="pdf")
    try:
        if doc.page_count == 0:
            raise ConversionError("The presentation has no slides to render.", "empty_document")
        stem = safe_stem(source.name, "presentation")
        rendered = []
        for index in range(doc.page_count):
            ctx.progress(25 + 65 * index / doc.page_count, f"Rendering slide {index + 1} of {doc.page_count}")
            pix = doc[index].get_pixmap(matrix=fitz.Matrix(dpi / 72.0, dpi / 72.0), alpha=False)
            image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            suffix = ".jpg" if fmt == "jpg" else ".png"
            target = rendered_dir / f"{stem}_slide-{index + 1:02d}{suffix}"
            if fmt == "jpg":
                image.save(target, "JPEG", quality=quality, optimize=True, subsampling=0 if quality >= 90 else 2)
            else:
                image.save(target, "PNG", optimize=True)
            rendered.append((target, image.size))
        if len(rendered) == 1:
            suffix = ".jpg" if fmt == "jpg" else ".png"
            out = ctx.out_dir / f"{stem}{suffix}"
            shutil.copyfile(rendered[0][0], out)
            ctx.add_output(out, out.name, "image/jpeg" if fmt == "jpg" else "image/png", f"Slide 1 · {rendered[0][1][0]}×{rendered[0][1][1]} px")
            ctx.summary["packaged"] = "single image"
        else:
            out = ctx.out_dir / f"{stem}-slides-{fmt}.zip"
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as bundle:
                for path, _size in rendered:
                    bundle.write(path, path.name)
            ctx.add_output(out, out.name, "application/zip", f"{len(rendered)} {fmt.upper()} slides")
            ctx.summary["packaged"] = "zip"
        ctx.summary.update({"slides": len(rendered), "format": fmt.upper(), "dpi": dpi, "quality": quality, "size_px": list(rendered[0][1])})
    finally:
        doc.close()
    ctx.progress(100, "Done")
