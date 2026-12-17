"""The single source of truth for tools Pfile advertises.

Every tool here maps to a real service in app.services.dispatch. If a tool is
listed, it works when its required engines are installed.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class ToolDef:
    id: str
    name: str
    category: str
    extensions: Tuple[str, ...]
    min_files: int = 1
    max_files: int = 20
    requires: Tuple[str, ...] = ()
    timeout: int = 300
    popular: bool = False
    output_hint: str = ""
    notes: Tuple[str, ...] = field(default_factory=tuple)

    def public(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "extensions": list(self.extensions),
            "min_files": self.min_files,
            "max_files": self.max_files,
            "requires": list(self.requires),
            "timeout": self.timeout,
            "popular": self.popular,
            "output_hint": self.output_hint,
            "notes": list(self.notes),
        }


PDF = ("pdf",)
WORD = ("doc", "docx", "odt")
SLIDES = ("ppt", "pptx", "odp")
SHEETS = ("xls", "xlsx", "ods")
IMAGES = ("jpg", "jpeg", "png", "webp", "tif", "tiff", "bmp")

TOOL_LIST: List[ToolDef] = [
    # ── PDF tools ────────────────────────────────────────────────────────────
    ToolDef("merge-pdf", "Merge PDF", "pdf-tools", PDF, 2, 50, (), 240, True,
            "One PDF with all files in order",
            ("File order sets page order in the merged PDF.",)),
    ToolDef("split-pdf", "Split PDF", "pdf-tools", PDF, 1, 1, (), 180, True,
            "Separate PDFs, delivered as a ZIP",
            ("Use 'Every page' or enter ranges such as 1-3, 4-6.",)),
    ToolDef("compress-pdf", "Compress PDF", "pdf-tools", PDF, 1, 1, ("ghostscript",), 240, True,
            "A smaller PDF",
            ("Text stays sharp. Images are downsampled according to the level.",)),
    ToolDef("rotate-pdf", "Rotate PDF", "pdf-tools", PDF, 1, 1, (), 120, False,
            "A rotated PDF", ()),
    ToolDef("organize-pdf", "Organize PDF", "pdf-tools", PDF, 1, 1, (), 120, False,
            "A PDF in your new page order",
            ("Leave a page out of the order to delete it.",)),
    ToolDef("extract-pages", "Extract Pages", "pdf-tools", PDF, 1, 1, (), 120, False,
            "One PDF with the selected pages", ()),
    ToolDef("remove-pages", "Remove Pages", "pdf-tools", PDF, 1, 1, (), 120, False,
            "A PDF without the selected pages", ()),
    ToolDef("page-numbers", "Add Page Numbers", "pdf-tools", PDF, 1, 1, (), 120, False,
            "A PDF with page numbers", ()),
    ToolDef("watermark-pdf", "Add Watermark", "pdf-tools", PDF, 1, 1, (), 120, False,
            "A watermarked PDF", ()),
    ToolDef("protect-pdf", "Protect PDF", "pdf-tools", PDF, 1, 1, (), 120, False,
            "A password-protected PDF",
            ("AES-256 encryption. Pfile never stores your password.",)),
    ToolDef("unlock-pdf", "Unlock PDF", "pdf-tools", PDF, 1, 1, (), 120, False,
            "A PDF without password protection",
            ("Use only on files you own or are authorized to modify.",)),
    ToolDef("edit-pdf", "Edit PDF", "pdf-tools", PDF, 1, 1, (), 180, True,
            "An edited PDF",
            ("Add text, shapes, highlights and images directly on the page.",)),
    ToolDef("sign-pdf", "Sign PDF", "pdf-tools", PDF, 1, 1, (), 180, True,
            "A signed PDF", ()),
    ToolDef("compare-pdf", "Compare PDF", "pdf-tools", PDF, 2, 2, (), 240, False,
            "A visual difference report (PDF)",
            ("Upload the original first and the revised file second.",)),
    ToolDef("ocr-pdf", "OCR PDF", "pdf-tools", PDF, 1, 1, ("tesseract",), 600, True,
            "A searchable PDF",
            ("Each page is rendered, recognised and rebuilt with an invisible text layer.",)),
    ToolDef("repair-pdf", "Repair PDF", "pdf-tools", PDF, 1, 1, (), 180, False,
            "A repaired PDF when recovery succeeds", ()),
    ToolDef("pdf-metadata", "PDF Metadata Editor", "pdf-tools", PDF, 1, 1, (), 120, False,
            "A PDF with updated document properties", ()),

    # ── Convert from PDF ─────────────────────────────────────────────────────
    ToolDef("pdf-to-word", "PDF to Word", "from-pdf", PDF, 1, 1, (), 600, True,
            "An editable .docx file",
            ("Layout, text, images and tables are rebuilt as editable Word content.",)),
    ToolDef("pdf-to-powerpoint", "PDF to PowerPoint", "from-pdf", PDF, 1, 1, (), 480, True,
            "An editable .pptx file",
            ("Text, tables and images become native editable slide objects.",)),
    ToolDef("pdf-to-excel", "PDF to Excel", "from-pdf", PDF, 1, 1, (), 480, True,
            "An .xlsx workbook", ()),
    ToolDef("pdf-to-jpg", "PDF to JPG", "from-pdf", PDF, 1, 1, (), 240, True,
            "JPG images, delivered as a ZIP when there are several pages", ()),
    ToolDef("pdf-to-png", "PDF to PNG", "from-pdf", PDF, 1, 1, (), 240, False,
            "PNG images, delivered as a ZIP when there are several pages", ()),
    ToolDef("pdf-to-txt", "PDF to TXT", "from-pdf", PDF, 1, 1, (), 120, False,
            "A plain-text file", ()),
    ToolDef("pdf-to-html", "PDF to HTML", "from-pdf", PDF, 1, 1, (), 180, False,
            "A self-contained HTML file", ()),
    ToolDef("pdf-to-pdfa", "PDF to PDF/A", "from-pdf", PDF, 1, 1, ("ghostscript",), 300, False,
            "An archival PDF/A file", ()),

    # ── Convert to PDF ───────────────────────────────────────────────────────
    ToolDef("word-to-pdf", "Word to PDF", "to-pdf", WORD, 1, 20, ("soffice",), 300, True,
            "PDF files rendered by LibreOffice",
            ("Fonts, headers, footers, margins and tables are kept by the layout engine.",)),
    ToolDef("powerpoint-to-pdf", "PowerPoint to PDF", "to-pdf", SLIDES, 1, 20, ("soffice",), 300, True,
            "PDF files that keep slide dimensions", ()),
    ToolDef("excel-to-pdf", "Excel to PDF", "to-pdf", SHEETS, 1, 20, ("soffice",), 300, True,
            "PDF files that keep sheet layout and print settings", ()),
    ToolDef("jpg-to-pdf", "Image to PDF", "to-pdf", IMAGES, 1, 50, (), 180, True,
            "One PDF with each image on its own page", ()),
    ToolDef("txt-to-pdf", "TXT to PDF", "to-pdf", ("txt",), 1, 1, (), 120, False,
            "A typeset PDF", ()),
    ToolDef("html-to-pdf", "HTML to PDF", "to-pdf", ("html", "htm"), 1, 1, ("chromium",), 180, False,
            "A PDF rendered by headless Chromium",
            ("External network requests are blocked. Inline CSS, images and SVG work.",)),

    # ── Office conversions ───────────────────────────────────────────────────
    ToolDef("word-to-powerpoint", "Word to PowerPoint", "office", WORD, 1, 1, ("soffice",), 240, False,
            "An editable .pptx file",
            ("Structural conversion: headings become slides and content becomes editable text.",)),
    ToolDef("powerpoint-to-word", "PowerPoint to Word", "office", SLIDES, 1, 1, ("soffice",), 240, False,
            "An editable .docx file",
            ("Structural conversion: each slide becomes a section with text, tables, images and notes.",)),
    ToolDef("excel-to-word", "Excel to Word", "office", SHEETS, 1, 1, ("soffice",), 300, False,
            "An editable .docx file",
            ("Each sheet becomes a formatted table. Very large sheets are truncated with a warning.",)),
    ToolDef("word-to-excel", "Word to Excel", "office", WORD, 1, 1, ("soffice",), 240, False,
            "An .xlsx workbook",
            ("Paragraphs and tables become sheets. Styling is simplified.",)),
    ToolDef("powerpoint-to-image", "PowerPoint to Image", "office", SLIDES, 1, 1, ("soffice",), 300, False,
            "JPG or PNG images of each slide (ZIP for several slides)",
            ("Each slide is rendered through LibreOffice at your chosen resolution.",)),
    ToolDef("image-to-word", "Image to Word", "office", IMAGES, 1, 30, (), 180, False,
            "A .docx file with each image on its own page", ()),
]

TOOLS: Dict[str, ToolDef] = {tool.id: tool for tool in TOOL_LIST}


def get_tool(tool_id: str) -> ToolDef | None:
    return TOOLS.get(tool_id)
