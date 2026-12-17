"""Developer smoke test: runs every Pfile tool on generated fixtures.

Usage (from backend/):  .venv/bin/python tests/smoke_all.py [tool-id ...]
Outputs are written to backend/tests/_out/<tool-id>/out for manual inspection.
This is not a substitute for tests/test_api.py; it is a quick full-surface QA run.
"""
from __future__ import annotations

import base64
import io
import shutil
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import fixtures  # noqa: E402
import pymupdf as fitz  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from app.errors import ConversionError  # noqa: E402
from app.services.base import Context, InputFile  # noqa: E402
from app.services.dispatch import run_tool  # noqa: E402

OUT_ROOT = ROOT / "tests" / "_out"
FX = OUT_ROOT / "fixtures"


def data_url_signature() -> str:
    img = Image.new("RGBA", (420, 140), (255, 255, 255, 0))
    draw = ImageDraw.Draw(img)
    draw.line([(20, 100), (70, 35), (120, 105), (180, 40), (250, 100), (330, 50), (400, 95)], fill=(15, 23, 42, 255), width=8, joint="curve")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def build_fixtures() -> dict:
    shutil.rmtree(FX, ignore_errors=True)
    FX.mkdir(parents=True)
    files = {
        "docx": fixtures.make_docx(FX / "report.docx"),
        "docx_missing": fixtures.make_docx(FX / "missing.docx", missing_font=True),
        "pptx": fixtures.make_pptx(FX / "deck.pptx"),
        "xlsx": fixtures.make_xlsx(FX / "sales.xlsx"),
        "pdf": fixtures.make_pdf(FX / "sample.pdf", pages=3),
        "pdf2": fixtures.make_pdf(FX / "sample2.pdf", pages=2),
        "scan": fixtures.make_scanned_pdf(FX / "scan.pdf"),
        "txt": fixtures.make_txt(FX / "notes.txt"),
        "html": fixtures.make_html(FX / "page.html"),
        "png": fixtures.make_gradient_image(FX / "photo.png", label="PHOTO"),
        "jpg": fixtures.make_gradient_image(FX / "photo.jpg", label="JPG").convert("RGB") if False else None,
    }
    Image.open(files["png"]).convert("RGB").save(FX / "photo.jpg", "JPEG", quality=92)
    files["jpg"] = FX / "photo.jpg"
    # Revised PDF: change page 2 and drop page 3 for compare-pdf.
    revised = fitz.open(str(files["pdf"]))
    page = revised[1]
    page.insert_text((56, 220), "REVISED: an extra line was added to page two.", fontsize=13, fontname="hebo", color=(0.8, 0.1, 0.2))
    revised.delete_page(2)
    revised.save(str(FX / "revised.pdf"), garbage=3, deflate=True)
    revised.close()
    files["revised"] = FX / "revised.pdf"
    # Truncated PDF for repair testing.
    raw = files["pdf"].read_bytes()
    (FX / "broken.pdf").write_bytes(raw[: max(200, int(len(raw) * 0.55))])
    files["broken"] = FX / "broken.pdf"
    return files


def run(tool: str, files: list, options: dict | None = None, label: str | None = None) -> Context | None:
    name = label or tool
    job = OUT_ROOT / name
    wd = job / "work"
    od = job / "out"
    wd.mkdir(parents=True, exist_ok=True)
    od.mkdir(parents=True, exist_ok=True)
    inputs = []
    for index, source in enumerate(files):
        dest = job / f"in_{index}_{Path(source).name}"
        shutil.copyfile(source, dest)
        inputs.append(InputFile(dest, Path(source).name, Path(source).suffix.lstrip("."), dest.stat().st_size))
    ctx = Context(tool, inputs, options or {}, od, wd)
    started = time.time()
    try:
        run_tool(ctx)
        print(f"PASS {name:28s} {time.time() - started:5.1f}s  {[(o['name'], o['size']) for o in ctx.outputs]}  warnings={len(ctx.warnings)}", flush=True)
        return ctx
    except Exception as exc:
        print(f"FAIL {name:28s} {time.time() - started:5.1f}s  {type(exc).__name__}: {str(exc)[:280]}", flush=True)
        if "--trace" in sys.argv:
            traceback.print_exc()
        return None


def main() -> int:
    files = build_fixtures()
    only = [a for a in sys.argv[1:] if not a.startswith("--")]
    cases = {}

    def add(name, fn):
        cases[name] = fn

    add("merge-pdf", lambda: run("merge-pdf", [files["pdf"], files["pdf2"]]))
    add("split-pdf", lambda: run("split-pdf", [files["pdf"]], {"mode": "ranges", "ranges": "1-2, 3"}))
    add("split-each", lambda: run("split-pdf", [files["pdf"]], {"mode": "each"}, label="split-each"))
    add("compress-pdf", lambda: run("compress-pdf", [files["pdf"]], {"level": "recommended"}))
    add("rotate-pdf", lambda: run("rotate-pdf", [files["pdf"]], {"angle": 90, "pages": "1,3"}))
    add("organize-pdf", lambda: run("organize-pdf", [files["pdf"]], {"order": "3, 1"}))
    add("extract-pages", lambda: run("extract-pages", [files["pdf"]], {"pages": "1,3"}))
    add("remove-pages", lambda: run("remove-pages", [files["pdf"]], {"pages": "2"}))
    add("page-numbers", lambda: run("page-numbers", [files["pdf"]], {"position": "bottom-right", "format": "Page n of N", "start": 1}))
    add("watermark-pdf", lambda: run("watermark-pdf", [files["pdf"]], {"text": "PFILE CONFIDENTIAL", "position": "tile", "opacity": 0.2, "rotation": -35, "font_size": 42}))
    add("watermark-center", lambda: run("watermark-pdf", [files["pdf"]], {"text": "DRAFT", "position": "center", "opacity": 0.25, "rotation": -30, "font_size": 96}, label="watermark-center"))
    add("protect-pdf", lambda: run("protect-pdf", [files["pdf"]], {"user_password": "pfile-test-123", "allow_print": True}))
    protected = cases["protect-pdf"]() if "protect-pdf" in only or not only else None
    add("unlock-pdf", lambda: run("unlock-pdf", [protected.outputs[0]["path"] if protected else files["pdf"]], {"password": "pfile-test-123", "authorized": True}))
    add("edit-pdf", lambda: run("edit-pdf", [files["pdf"]], {"ops": [
        {"type": "text", "page": 0, "x": 0.55, "y": 0.07, "w": 0.36, "h": 0.06, "text": "REVIEWED — Pfile", "fontSize": 16, "color": "#DC2626", "bold": True},
        {"type": "rect", "page": 0, "x": 0.09, "y": 0.665, "w": 0.5, "h": 0.05, "color": "#2563EB", "fill": "#DBEAFE", "strokeWidth": 3, "opacity": 0.9},
        {"type": "highlight", "page": 0, "x": 0.09, "y": 0.111, "w": 0.68, "h": 0.022, "color": "#FDE047", "opacity": 0.45},
        {"type": "ellipse", "page": 1, "x": 0.07, "y": 0.69, "w": 0.12, "h": 0.06, "color": "#059669", "fill": "", "strokeWidth": 2, "opacity": 0.9},
        {"type": "line", "page": 1, "x1": 0.1, "y1": 0.75, "x2": 0.6, "y2": 0.75, "color": "#DC2626", "strokeWidth": 3, "opacity": 0.9},
        {"type": "image", "page": 0, "x": 0.62, "y": 0.63, "w": 0.24, "h": 0.12, "dataUrl": data_url_signature()},
    ]}))
    add("sign-pdf", lambda: run("sign-pdf", [files["pdf"]], {"signatures": [{"page": 0, "x": 0.58, "y": 0.76, "w": 0.3, "h": 0.09, "dataUrl": data_url_signature()}]}))
    add("compare-pdf", lambda: run("compare-pdf", [files["pdf"], files["revised"]]))
    add("ocr-pdf", lambda: run("ocr-pdf", [files["scan"]], {"languages": "eng", "dpi": 250}))
    add("repair-pdf", lambda: run("repair-pdf", [files["broken"]]))
    add("pdf-metadata", lambda: run("pdf-metadata", [files["pdf"]], {"title": "Updated Title", "author": "Pfile QA", "subject": "Metadata test", "keywords": "one, two"}))
    add("pdf-to-word", lambda: run("pdf-to-word", [files["pdf"]]))
    add("pdf-to-powerpoint", lambda: run("pdf-to-powerpoint", [files["pdf"]]))
    add("pdf-to-excel", lambda: run("pdf-to-excel", [files["pdf"]]))
    add("pdf-to-jpg", lambda: run("pdf-to-jpg", [files["pdf"]], {"dpi": 110, "quality": 82}))
    add("pdf-to-png", lambda: run("pdf-to-png", [files["pdf"]], {"dpi": 96}))
    add("pdf-to-txt", lambda: run("pdf-to-txt", [files["pdf"]]))
    add("pdf-to-html", lambda: run("pdf-to-html", [files["pdf"]]))
    add("pdf-to-pdfa", lambda: run("pdf-to-pdfa", [files["pdf"]], {"level": 2}))
    add("word-to-pdf", lambda: run("word-to-pdf", [files["docx"]]))
    add("word-to-pdf-missing", lambda: run("word-to-pdf", [files["docx_missing"]], label="word-to-pdf-missing"))
    add("powerpoint-to-pdf", lambda: run("powerpoint-to-pdf", [files["pptx"]]))
    add("excel-to-pdf", lambda: run("excel-to-pdf", [files["xlsx"]]))
    add("jpg-to-pdf", lambda: run("jpg-to-pdf", [files["jpg"], files["png"]], {"page_size": "a4", "orientation": "auto", "margin": 10}))
    add("txt-to-pdf", lambda: run("txt-to-pdf", [files["txt"]], {"page_numbers": True}))
    add("html-to-pdf", lambda: run("html-to-pdf", [files["html"]]))
    add("word-to-powerpoint", lambda: run("word-to-powerpoint", [files["docx"]]))
    add("powerpoint-to-word", lambda: run("powerpoint-to-word", [files["pptx"]]))
    add("excel-to-word", lambda: run("excel-to-word", [files["xlsx"]]))
    add("word-to-excel", lambda: run("word-to-excel", [files["docx"]]))
    add("powerpoint-to-image", lambda: run("powerpoint-to-image", [files["pptx"]], {"format": "jpg", "dpi": 110, "quality": 85}))
    add("image-to-word", lambda: run("image-to-word", [files["png"], files["jpg"]]))

    results = {}
    for name, fn in cases.items():
        if only and name not in only:
            continue
        result = fn()
        results[name] = bool(result)
    failed = [name for name, ok in results.items() if not ok]
    print(f"\nSUMMARY: {len(results) - len(failed)}/{len(results)} passed" + (f"; failed: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
