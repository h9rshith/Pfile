"""Tool id → conversion service. Every advertised tool has a real handler."""
from __future__ import annotations

from typing import Callable, Dict

from ..errors import ConversionError
from .base import Context
from .docx_to_pptx import docx_to_pptx
from .docx_to_xlsx import docx_to_xlsx
from .html_to_pdf import html_to_pdf
from .image_to_pdf import images_to_pdf
from .images_to_docx import images_to_docx
from .office_to_pdf import office_to_pdf
from .pdf_compare import compare_pdfs
from .pdf_edit import edit_pdf, sign_pdf
from .pdf_ocr import ocr_pdf
from .pdf_render import compress_pdf, pdf_to_html, pdf_to_images, pdf_to_pdfa, pdf_to_txt
from .pdf_to_office import pdf_to_excel, pdf_to_powerpoint, pdf_to_word
from .pdf_tools import (
    add_page_numbers,
    add_watermark,
    edit_metadata,
    extract_pages,
    merge_pdf,
    organize_pdf,
    protect_pdf,
    remove_pages,
    repair_pdf,
    rotate_pdf,
    split_pdf,
    unlock_pdf,
)
from .pptx_to_docx import pptx_to_docx
from .pptx_to_image import powerpoint_to_image
from .text_to_pdf import txt_to_pdf
from .xlsx_to_docx import xlsx_to_docx

HANDLERS: Dict[str, Callable[[Context], None]] = {
    # PDF tools
    "merge-pdf": merge_pdf,
    "split-pdf": split_pdf,
    "compress-pdf": compress_pdf,
    "rotate-pdf": rotate_pdf,
    "organize-pdf": organize_pdf,
    "extract-pages": extract_pages,
    "remove-pages": remove_pages,
    "page-numbers": add_page_numbers,
    "watermark-pdf": add_watermark,
    "protect-pdf": protect_pdf,
    "unlock-pdf": unlock_pdf,
    "edit-pdf": edit_pdf,
    "sign-pdf": sign_pdf,
    "compare-pdf": compare_pdfs,
    "ocr-pdf": ocr_pdf,
    "repair-pdf": repair_pdf,
    "pdf-metadata": edit_metadata,
    # PDF conversions
    "pdf-to-word": pdf_to_word,
    "pdf-to-powerpoint": pdf_to_powerpoint,
    "pdf-to-excel": pdf_to_excel,
    "pdf-to-jpg": pdf_to_images,
    "pdf-to-png": pdf_to_images,
    "pdf-to-txt": pdf_to_txt,
    "pdf-to-html": pdf_to_html,
    "pdf-to-pdfa": pdf_to_pdfa,
    # Office / images / web to PDF
    "word-to-pdf": office_to_pdf,
    "powerpoint-to-pdf": office_to_pdf,
    "excel-to-pdf": office_to_pdf,
    "jpg-to-pdf": images_to_pdf,
    "txt-to-pdf": txt_to_pdf,
    "html-to-pdf": html_to_pdf,
    # Office conversions
    "word-to-powerpoint": docx_to_pptx,
    "powerpoint-to-word": pptx_to_docx,
    "excel-to-word": xlsx_to_docx,
    "word-to-excel": docx_to_xlsx,
    "powerpoint-to-image": powerpoint_to_image,
    "image-to-word": images_to_docx,
}


def run_tool(ctx: Context) -> None:
    handler = HANDLERS.get(ctx.tool)
    if handler is None:
        raise ConversionError(f"The tool '{ctx.tool}' is not available.", "unknown_tool")
    handler(ctx)
    if not ctx.outputs:
        raise ConversionError("The converter finished without producing an output file.", "no_output")
