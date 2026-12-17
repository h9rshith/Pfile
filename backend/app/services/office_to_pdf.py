"""Office → PDF using LibreOffice headless as the layout engine.

LibreOffice performs real document layout (fonts, margins, headers, footers,
tables, sheet print settings and slide dimensions). The service adds font
checks and verifies that every PDF it produces opens and has pages.
"""
from __future__ import annotations

import pymupdf as fitz

from .. import config
from ..engines import libreoffice_convert, require_engines
from ..errors import ConversionError
from ..fonts import warn_missing_fonts
from ..registry import TOOLS
from ..utils import safe_stem, unique_filename
from .base import Context

_OFFICE_FAMILY = {
    "doc": "word",
    "docx": "word",
    "odt": "word",
    "ppt": "slides",
    "pptx": "slides",
    "odp": "slides",
    "xls": "sheets",
    "xlsx": "sheets",
    "ods": "sheets",
}


def office_to_pdf(ctx: Context) -> None:
    require_engines(["soffice"])
    tool = TOOLS[ctx.tool]
    converted = 0
    total_pages = 0
    source_pages_missing = 0
    for i, source in enumerate(ctx.inputs):
        ext = source.ext.lower().lstrip(".")
        ctx.progress(4 + 90 * i / len(ctx.inputs), f"Laying out {source.name} with LibreOffice")
        missing = warn_missing_fonts(ctx, source.path, ext)
        work = ctx.temp_dir(f"lo_{i}")
        out_dir = ctx.temp_dir(f"lo_out_{i}")
        produced = libreoffice_convert(
            source.path,
            out_dir,
            target="pdf",
            timeout=min(tool.timeout, config.SOFFICE_TIMEOUT_SECONDS),
            work_dir=work,
        )
        # Verify the produced PDF before handing it to the user.
        try:
            check = fitz.open(str(produced), filetype="pdf")
            try:
                pages = check.page_count
                if pages == 0:
                    raise ConversionError(
                        f"LibreOffice produced an empty PDF for '{source.name}'.", "empty_output"
                    )
                # Quick render check of the first page catches blank or broken output.
                first = check[0]
                pix = first.get_pixmap(matrix=fitz.Matrix(0.25, 0.25), alpha=False)
                if pix.width == 0 or pix.height == 0:
                    raise ConversionError(f"The PDF produced for '{source.name}' is not readable.", "invalid_output")
            finally:
                check.close()
        except ConversionError:
            raise
        except Exception as exc:
            raise ConversionError(
                f"The PDF produced for '{source.name}' could not be verified.", "invalid_output"
            ) from exc

        final_name = unique_filename(
            [entry["name"] for entry in ctx.outputs], f"{safe_stem(source.name, 'document')}.pdf"
        )
        final_path = ctx.out_dir / final_name
        produced.replace(final_path)
        total_pages += pages
        converted += 1
        note = f"{pages} page(s)"
        if missing:
            note += f" · {len(missing)} font(s) substituted"
        ctx.add_output(final_path, final_name, "application/pdf", note)
        ctx.progress(4 + 90 * (i + 1) / len(ctx.inputs), f"Converted {source.name} ({pages} pages)")

    ctx.summary.update(
        {
            "files_converted": converted,
            "pages_total": total_pages,
            "engine": "LibreOffice headless",
            "source_type": _OFFICE_FAMILY.get(ctx.inputs[0].ext.lower().lstrip("."), "office"),
        }
    )
    if converted > 1:
        ctx.warn("multiple_pdfs", f"{converted} separate PDFs were created. Use Download all to get them as a ZIP.", "info")
    ctx.progress(100, "Done")
