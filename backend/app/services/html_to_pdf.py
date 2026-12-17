"""HTML → PDF rendered by headless Chromium through Playwright.

This gives browser-grade CSS layout. All network and local-file subresource
requests are blocked and counted, so an uploaded HTML file cannot make the
server fetch internal URLs or read local files.
"""
from __future__ import annotations

from pathlib import Path

import pymupdf as fitz

from ..engines import find_chromium, require_engines
from ..errors import ConversionError, EngineMissingError
from ..utils import as_bool, as_float, as_int, safe_stem
from .base import Context

_FORMATS = {"a4": "A4", "letter": "Letter", "legal": "Legal", "a3": "A3", "a5": "A5"}


def _read_html(path: Path) -> str:
    raw = path.read_bytes()
    if len(raw) > 20 * 1024 * 1024:
        raise ConversionError("This HTML file is too large (maximum 20 MB).", "file_too_large")
    for encoding in ("utf-8-sig", "utf-16", "utf-8"):
        try:
            return raw.decode(encoding)
        except (UnicodeDecodeError, UnicodeError):
            continue
    return raw.decode("windows-1252", errors="replace")


def html_to_pdf(ctx: Context) -> None:
    require_engines(["chromium"])
    src = ctx.inputs[0]
    html_text = _read_html(src.path)
    if "<" not in html_text:
        raise ConversionError("This file does not contain any HTML markup.", "invalid_html")
    page_format = str(ctx.options.get("page_size") or "a4").lower()
    page_format = _FORMATS.get(page_format, "A4")
    landscape = as_bool(ctx.options.get("landscape"), False)
    margin_mm = as_float(ctx.options.get("margin"), 12, 0, 40)
    scale = as_float(ctx.options.get("scale"), 1.0, 0.5, 2.0)
    print_background = as_bool(ctx.options.get("print_background"), True)
    prefer_css = as_bool(ctx.options.get("prefer_css_page_size"), True)
    wait_ms = as_int(ctx.options.get("wait_ms"), 350, 0, 5000)

    out = ctx.out_dir / f"{safe_stem(src.name, 'page')}.pdf"
    chromium_path = find_chromium()
    ctx.progress(10, "Starting headless Chromium")
    blocked = {"count": 0}

    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        raise EngineMissingError("Chromium (Playwright)") from exc

    try:
        with sync_playwright() as p:
            launch_args = ["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"]
            browser = p.chromium.launch(headless=True, executable_path=chromium_path, args=launch_args)
            try:
                context = browser.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=1)
                page = context.new_page()
                page.set_default_timeout(25000)

                def _route(route):
                    url = route.request.url
                    if url.startswith(("data:", "about:", "blob:")):
                        route.continue_()
                    else:
                        blocked["count"] += 1
                        route.abort()

                page.route("**/*", _route)
                ctx.progress(25, "Rendering HTML and CSS")
                try:
                    page.set_content(html_text, wait_until="load", timeout=25000)
                except PlaywrightTimeoutError:
                    # Slow inline scripts are acceptable; print what has rendered.
                    pass
                if wait_ms:
                    page.wait_for_timeout(wait_ms)
                ctx.progress(60, "Printing to PDF")
                page.emulate_media(media="print")
                page.pdf(
                    path=str(out),
                    format=page_format,
                    landscape=landscape,
                    print_background=print_background,
                    prefer_css_page_size=prefer_css,
                    scale=scale,
                    margin={"top": f"{margin_mm}mm", "right": f"{margin_mm}mm", "bottom": f"{margin_mm}mm", "left": f"{margin_mm}mm"},
                )
                title = ""
                try:
                    title = page.title()
                except Exception:
                    title = ""
            finally:
                browser.close()
    except (PlaywrightError, PlaywrightTimeoutError) as exc:
        message = str(exc).splitlines()[0][:220]
        raise ConversionError(
            f"Chromium could not render this HTML document: {message}", "html_render_failed"
        ) from exc
    except ConversionError:
        raise
    except Exception as exc:
        raise ConversionError(
            f"Chromium could not render this HTML document: {str(exc)[:180]}", "html_render_failed"
        ) from exc

    if not out.is_file() or out.stat().st_size == 0:
        raise ConversionError("Chromium produced no PDF output.", "html_render_failed")
    try:
        check = fitz.open(str(out), filetype="pdf")
        try:
            pages = check.page_count
        finally:
            check.close()
    except Exception as exc:
        raise ConversionError("The generated PDF could not be verified.", "invalid_output") from exc
    ctx.progress(92, "Verified PDF")
    ctx.summary.update(
        {
            "pages": pages,
            "page_size": page_format,
            "landscape": landscape,
            "engine": "Chromium (Playwright)",
            "blocked_external_requests": blocked["count"],
            "title": title,
        }
    )
    if blocked["count"]:
        ctx.warn(
            "resources_blocked",
            f"{blocked['count']} external or linked resource request(s) were blocked for security. "
            "Linked stylesheets, web fonts, local files and remote images are not loaded. "
            "Use inline CSS and data: images for a complete result.",
        )
    ctx.add_output(out, out.name, "application/pdf", f"{pages} page(s) · Chromium")
    ctx.progress(100, "Done")
