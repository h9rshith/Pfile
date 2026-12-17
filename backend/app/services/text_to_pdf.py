"""TXT → PDF typeset with headless Chromium and bundled Noto fonts.

Chromium gives correct Unicode shaping (including Devanagari conjuncts),
selectable text, subset font embedding and real CSS page-break layout.
If Chromium/Playwright is not available, the service falls back to MuPDF's
Story engine so the tool still works with the bundled fonts.
"""
from __future__ import annotations

import base64
import html as _html
import re
from functools import lru_cache
from pathlib import Path

import pymupdf as fitz

from .. import config
from ..engines import find_chromium
from ..errors import ConversionError
from ..fonts import FONT_BOLD, FONT_DEVA, FONT_DEVA_BOLD, FONT_REGULAR
from ..utils import as_bool, as_float, safe_stem
from .base import Context
from .office import insert_unicode_text

_PAGE_SIZES = {"a4": "A4", "letter": "Letter", "legal": "Legal"}
_MARGIN_MM = {"a4": (20.0, 20.0), "letter": (20.0, 18.0), "legal": (20.0, 18.0)}


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    if len(raw) > 20 * 1024 * 1024:
        raise ConversionError("This text file is too large (maximum 20 MB).", "file_too_large")
    if b"\x00" in raw[:4096] and not raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise ConversionError("This file looks binary, not like plain text.", "invalid_text")
    for encoding in ("utf-8-sig", "utf-16", "utf-8"):
        try:
            return raw.decode(encoding)
        except (UnicodeDecodeError, UnicodeError):
            continue
    return raw.decode("latin-1", errors="replace")


def _paragraphs(text: str) -> list[list[str]]:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ")
    blocks = []
    for paragraph in text.split("\n\n"):
        lines = paragraph.split("\n")
        blocks.append(lines)
    return blocks


def _text_to_html(text: str) -> str:
    out = []
    for lines in _paragraphs(text):
        rendered = "<br/>".join(_html.escape(line) if line else "&#160;" for line in lines)
        out.append(f"<p>{rendered if rendered else '&#160;'}</p>")
    return "".join(out)


@lru_cache(maxsize=8)
def _font_data_url(path: str) -> str:
    data = Path(path).read_bytes()
    return "data:font/ttf;base64," + base64.b64encode(data).decode("ascii")


@lru_cache(maxsize=4)
def _font_css() -> str:
    deva_range = "U+0900-097F, U+1CD0-1CFF, U+200C-200D, U+25CC"
    return f"""
    @font-face {{
      font-family: 'Pfile Serif Text'; font-style: normal; font-weight: 400;
      src: url({_font_data_url(str(FONT_REGULAR))}) format('truetype');
    }}
    @font-face {{
      font-family: 'Pfile Serif Text'; font-style: normal; font-weight: 700;
      src: url({_font_data_url(str(FONT_BOLD))}) format('truetype');
    }}
    @font-face {{
      font-family: 'Pfile Deva'; font-style: normal; font-weight: 400;
      src: url({_font_data_url(str(FONT_DEVA))}) format('truetype');
      unicode-range: {deva_range};
    }}
    @font-face {{
      font-family: 'Pfile Deva'; font-style: normal; font-weight: 700;
      src: url({_font_data_url(str(FONT_DEVA_BOLD))}) format('truetype');
      unicode-range: {deva_range};
    }}
    """


def _build_html(text: str, *, font_size: float, line_height: float, font_family: str) -> str:
    if font_family == "serif":
        stack = "'Pfile Deva', 'Liberation Serif', Georgia, 'Times New Roman', serif"
        latin = "serif"
    else:
        stack = "'Pfile Serif Text', 'Pfile Deva', 'Noto Sans Devanagari', sans-serif"
        latin = "'Pfile Serif Text'"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Document</title>
<style>
{_font_css()}
html, body {{ margin: 0; padding: 0; }}
body {{
  font-family: {stack};
  font-size: {font_size}pt;
  line-height: {line_height};
  color: #111827;
  overflow-wrap: anywhere;
  -webkit-font-smoothing: antialiased;
}}
p {{ margin: 0 0 {font_size * 0.62:.2f}pt 0; white-space: pre-wrap; }}
@font-face {{
  font-family: 'Pfile Serif Text'; font-style: normal; font-weight: 400;
  src: url({_font_data_url(str(FONT_REGULAR))}) format('truetype');
}}
</style></head>
<body>{_text_to_html(text)}</body></html>"""


def _finish_pdf(ctx: Context, out: Path, title: str, show_numbers: bool, *, pages_hint: int | None = None) -> int:
    doc = fitz.open(str(out), filetype="pdf")
    tmp = out.with_name(out.stem + "-final.pdf")
    try:
        if doc.page_count == 0:
            raise ConversionError("Typesetting produced an empty PDF.", "typeset_failed")
        if show_numbers and pages_hint is None and doc.page_count > 1:
            # Page numbers were already drawn by Chromium when requested.
            pass
        doc.set_metadata(
            {
                "title": title,
                "creator": "Pfile",
                "producer": "Pfile / Chromium" if pages_hint else "Pfile / PyMuPDF Story",
            }
        )
        doc.save(str(tmp), garbage=3, deflate=True)
        pages = doc.page_count
    finally:
        doc.close()
    tmp.replace(out)
    return pages


def _typeset_with_chromium(ctx: Context, text: str, out: Path, *, page_size: str, font_size: float, line_height: float, margin_mm: float, show_numbers: bool, font_family: str) -> int:
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
    from playwright.sync_api import sync_playwright

    chromium_path = find_chromium()
    margin_top = max(12.0, margin_mm)
    margin_bottom = max(16.0, margin_mm)
    margin_side = max(10.0, margin_mm)
    footer_margin = f"{margin_side:.1f}mm"
    html_text = _build_html(text, font_size=font_size, line_height=line_height, font_family=font_family)
    ctx.progress(18, "Typesetting text in Chromium")
    footer_template = (
        '<div style="width:100%;font-size:8px;font-family:Arial,Helvetica,sans-serif;color:#6b7280;'
        f'padding:0 {footer_margin};text-align:right;">'
        '<span class="pageNumber"></span> / <span class="totalPages"></span></div>'
    )
    try:
        with sync_playwright() as p:
            launch_args = ["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"]
            browser = p.chromium.launch(headless=True, executable_path=chromium_path, args=launch_args)
            try:
                context = browser.new_context(viewport={"width": 1024, "height": 1400}, device_scale_factor=1)
                page = context.new_page()
                page.set_default_timeout(30000)
                page.set_content(html_text, wait_until="load", timeout=30000)
                try:
                    page.evaluate("() => document.fonts.ready.then(() => true)")
                except Exception:
                    pass
                ctx.progress(55, "Printing pages")
                page.pdf(
                    path=str(out),
                    format=_PAGE_SIZES[page_size],
                    print_background=True,
                    margin={"top": f"{margin_top:.1f}mm", "right": f"{margin_side:.1f}mm", "bottom": f"{margin_bottom:.1f}mm", "left": f"{margin_side:.1f}mm"},
                    display_header_footer=bool(show_numbers),
                    header_template="<span></span>",
                    footer_template=footer_template if show_numbers else "<span></span>",
                    prefer_css_page_size=False,
                )
            finally:
                browser.close()
    except (PlaywrightError, PlaywrightTimeoutError) as exc:
        message = str(exc).splitlines()[0][:200]
        raise ConversionError(f"Chromium could not typeset this text: {message}", "typeset_failed") from exc
    if not out.is_file() or out.stat().st_size == 0:
        raise ConversionError("Chromium produced no PDF output.", "typeset_failed")
    return _finish_pdf(ctx, out, safe_stem(ctx.inputs[0].name, "document"), show_numbers and True, pages_hint=1)


def _typeset_with_story(ctx: Context, text: str, out: Path, *, page_size: str, font_size: float, line_height: float, margin_mm: float, show_numbers: bool, font_family: str) -> int:
    """Fallback typesetter used only when Chromium/Playwright is unavailable."""
    margin = margin_mm * 72.0 / 25.4
    regular = FONT_REGULAR
    css_family = "PfileSans, PfileDeva" if font_family != "serif" else "tiro, PfileDeva"
    archive = fitz.Archive(str(config.FONT_DIR))
    css = f"""
    @font-face {{ font-family: PfileSans; src: url(NotoSans-Regular.ttf); }}
    @font-face {{ font-family: PfileSansBold; src: url(NotoSans-Bold.ttf); }}
    @font-face {{ font-family: PfileDeva; src: url(NotoSansDevanagari-Regular.ttf); }}
    @font-face {{ font-family: PfileDevaBold; src: url(NotoSansDevanagari-Bold.ttf); }}
    body {{ font-family: {css_family}; font-size: {font_size}pt; line-height: {line_height}; color: #111827; }}
    p {{ margin: 0 0 {font_size * 0.55:.2f}pt 0; }}
    """
    story = fitz.Story(html=_text_to_html(text), user_css=css, archive=archive)
    writer = fitz.DocumentWriter(str(out))
    mediabox = fitz.paper_rect(page_size)
    where = mediabox + (margin, margin, -margin, -margin)
    more = 1
    pages = 0
    try:
        while more:
            device = writer.begin_page(mediabox)
            more, _filled = story.place(where)
            story.draw(device)
            writer.end_page()
            pages += 1
            if pages > 5000:
                raise ConversionError("This document needs more than 5000 pages. Split it and try again.", "too_many_pages")
    except ConversionError:
        writer.close()
        raise
    except Exception as exc:
        writer.close()
        raise ConversionError(f"Typesetting failed: {str(exc)[:160]}", "typeset_failed") from exc
    writer.close()
    doc = fitz.open(str(out), filetype="pdf")
    try:
        pages = doc.page_count
        if show_numbers and pages > 1:
            for i, page in enumerate(doc):
                label = f"{i + 1} / {pages}"
                rect = fitz.Rect(margin, page.rect.height - margin + 8, page.rect.width - margin, page.rect.height - 8)
                insert_unicode_text(page, rect, label, fontsize=8.5, color=(0.42, 0.47, 0.56), align=1)
        doc.set_metadata(
            {
                "title": safe_stem(ctx.inputs[0].name, "document"),
                "creator": "Pfile",
                "producer": "Pfile / PyMuPDF Story",
            }
        )
        tmp = out.with_name(out.stem + "-final.pdf")
        doc.save(str(tmp), garbage=3, deflate=True)
    finally:
        doc.close()
    tmp.replace(out)
    return pages


def txt_to_pdf(ctx: Context) -> None:
    src = ctx.inputs[0]
    text = _read_text(src.path)
    if not text.strip():
        raise ConversionError("This text file is empty. Add some text and try again.", "empty_text")
    page_size = str(ctx.options.get("page_size") or "a4").lower()
    if page_size not in _PAGE_SIZES:
        page_size = "a4"
    font_size = as_float(ctx.options.get("font_size"), 11, 8, 24)
    line_height = as_float(ctx.options.get("line_height"), 1.55, 1.1, 2.4)
    margin_mm = as_float(ctx.options.get("margin"), 20, 10, 45)
    show_numbers = as_bool(ctx.options.get("page_numbers"), False)
    font_family = str(ctx.options.get("font_family") or "sans").lower()
    out = ctx.out_dir / f"{safe_stem(src.name, 'document')}.pdf"

    chromium_available = False
    try:
        if find_chromium():
            import playwright  # noqa: F401
            chromium_available = True
    except Exception:
        chromium_available = False

    ctx.progress(10, "Preparing text")
    if chromium_available:
        pages = _typeset_with_chromium(
            ctx, text, out, page_size=page_size, font_size=font_size, line_height=line_height,
            margin_mm=margin_mm, show_numbers=show_numbers, font_family=font_family,
        )
        engine = "Chromium"
    else:
        pages = _typeset_with_story(
            ctx, text, out, page_size=page_size, font_size=font_size, line_height=line_height,
            margin_mm=margin_mm, show_numbers=show_numbers, font_family=font_family,
        )
        engine = "PyMuPDF Story"

    ctx.summary.update(
        {
            "pages": pages,
            "words": len(re.findall(r"\S+", text)),
            "characters": len(text),
            "page_size": page_size.upper(),
            "font_size": font_size,
            "engine": engine,
        }
    )
    if engine == "PyMuPDF Story" and re.search(r"[\u0900-\u097f]", text):
        ctx.warn(
            "indic_shaping",
            "Devanagari text was shaped with the fallback typesetter. Check conjuncts and matras if exact typography matters.",
            "info",
        )
    ctx.add_output(out, out.name, "application/pdf", f"{pages} typeset page(s) · {engine}")
    ctx.progress(100, "Done")
