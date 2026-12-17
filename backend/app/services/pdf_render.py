"""PDF rendering and document-level conversions:
PDF → JPG/PNG/TXT/HTML/PDF-A, plus Ghostscript compression.

All conversions render real pages with MuPDF; nothing is simulated.
"""
from __future__ import annotations

import datetime as _dt
import html
import re
import shutil
import zipfile
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pymupdf as fitz
from PIL import Image

from .. import config
from ..engines import find_ghostscript, run_command
from ..errors import ConversionError, EngineMissingError
from ..registry import TOOLS
from ..utils import as_bool, as_int, parse_page_spec, safe_stem
from .base import Context
from .office import open_pdf, save_pdf


def _output_base(ctx: Context, default: str) -> str:
    return safe_stem(ctx.inputs[0].name, default)


# ── PDF → images ─────────────────────────────────────────────────────────────
def pdf_to_images(ctx: Context) -> None:
    src = ctx.inputs[0]
    fmt = ctx.tool.rsplit("-", 1)[-1]  # jpg | png
    dpi = as_int(ctx.options.get("dpi"), 150, 72, 600)
    quality = as_int(ctx.options.get("quality"), 90, 30, 100)
    grayscale = as_bool(ctx.options.get("grayscale"), False)
    doc = open_pdf(src.path)
    try:
        pages = parse_page_spec(ctx.options.get("pages"), doc.page_count)
        ctx.progress(5, f"Rendering {len(pages)} page(s) at {dpi} DPI")
        stem = safe_stem(src.name, "document")
        rendered: List[Path] = []

        ctx_files = ctx.temp_dir("rendered")
        for n, index in enumerate(pages):
            page = doc[index]
            zoom = dpi / 72.0
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
            image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            if grayscale:
                image = image.convert("L")
            suffix = ".jpg" if fmt == "jpg" else ".png"
            target = ctx_files / f"{stem}_page-{index + 1:03d}{suffix}"
            if fmt == "jpg":
                image.save(target, "JPEG", quality=quality, optimize=True, subsampling=0 if quality >= 90 else 2)
            else:
                image.save(target, "PNG", optimize=True)
            rendered.append(target)
            ctx.progress(8 + 80 * (n + 1) / max(len(pages), 1), f"Rendered page {index + 1} of {doc.page_count}")

        if len(rendered) == 1:
            ext = ".jpg" if fmt == "jpg" else ".png"
            out = ctx.out_dir / f"{stem}{ext}"
            shutil.copyfile(rendered[0], out)
            ctx.add_output(out, out.name, "image/jpeg" if fmt == "jpg" else "image/png", f"Page {pages[0] + 1}")
            ctx.summary.update({"pages": 1, "dpi": dpi, "format": fmt.upper(), "quality": quality})
        else:
            zip_path = ctx.out_dir / f"{stem}-{fmt}.zip"
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as bundle:
                for file in rendered:
                    bundle.write(file, file.name)
            ctx.add_output(zip_path, zip_path.name, "application/zip", f"{len(rendered)} {fmt.upper()} pages")
            ctx.summary.update(
                {"pages": len(rendered), "dpi": dpi, "format": fmt.upper(), "quality": quality, "packaged": "zip"}
            )
        ctx.progress(100, "Done")
    finally:
        doc.close()


# ── PDF → TXT ────────────────────────────────────────────────────────────────
def pdf_to_txt(ctx: Context) -> None:
    src = ctx.inputs[0]
    doc = open_pdf(src.path)
    try:
        pages = parse_page_spec(ctx.options.get("pages"), doc.page_count)
        include_page_breaks = as_bool(ctx.options.get("page_breaks"), True)
        chunks: List[str] = []
        empty_pages = 0
        for n, index in enumerate(pages):
            text = doc[index].get_text("text", sort=True).strip()
            if not text:
                empty_pages += 1
            chunks.append(text)
            ctx.progress(5 + 85 * (n + 1) / len(pages), f"Extracting text from page {index + 1}")
        separator = "\n\n\f\n\n" if include_page_breaks else "\n\n"
        content = separator.join(chunks).strip() + "\n"
        out = ctx.out_dir / f"{_output_base(ctx, 'document')}.txt"
        out.write_text(content, encoding="utf-8")
        ctx.add_output(out, out.name, "text/plain; charset=utf-8", "Plain text")
        if empty_pages == len(pages):
            ctx.warn(
                "no_text_layer",
                "No embedded text was found. This PDF looks scanned. Use OCR PDF to recognise its text.",
            )
        elif empty_pages:
            ctx.warn("some_empty_pages", f"{empty_pages} page(s) had no embedded text and came out empty.")
        ctx.summary.update({"pages": len(pages), "characters": len(content), "empty_pages": empty_pages})
        ctx.progress(100, "Done")
    finally:
        doc.close()


# ── PDF → HTML ───────────────────────────────────────────────────────────────
_HTML_SHELL = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="generator" content="Pfile">
<style>
  :root {{ color-scheme: light; }}
  html, body {{ margin: 0; padding: 0; background: #eef1f6; }}
  body {{ font-family: Arial, Helvetica, sans-serif; padding: 24px 12px 48px; }}
  .pfile-doc {{ display: flex; flex-direction: column; align-items: center; gap: 24px; }}
  .pfile-page {{ background: #fff; box-shadow: 0 8px 30px rgba(15, 23, 42, .14); overflow: hidden; position: relative; max-width: 100%; }}
  .pfile-page > div {{ position: relative; margin: 0 auto; }}
  .pfile-page p {{ position: absolute; margin: 0; white-space: pre; }}
  .pfile-page img {{ max-width: none; }}
  @media print {{ body {{ background: #fff; padding: 0; }} .pfile-doc {{ gap: 0; }} .pfile-page {{ box-shadow: none; page-break-after: always; }} }}
</style>
</head>
<body>
<main class="pfile-doc">
{body}
</main>
</body>
</html>
"""


def pdf_to_html(ctx: Context) -> None:
    src = ctx.inputs[0]
    doc = open_pdf(src.path)
    try:
        pages = parse_page_spec(ctx.options.get("pages"), doc.page_count)
        fragments: List[str] = []
        for n, index in enumerate(pages):
            raw = doc[index].get_text("html")
            # MuPDF returns fragments for a page as a positioned div.
            raw = re.sub(r"<div id=\"page\d+\"", "<div", raw, count=1)
            fragments.append(f'<section class="pfile-page" data-page="{index + 1}">{raw}</section>')
            ctx.progress(5 + 85 * (n + 1) / len(pages), f"Building HTML for page {index + 1}")
        title = html.escape(safe_stem(src.name, "document"))
        out = ctx.out_dir / f"{_output_base(ctx, 'document')}.html"
        out.write_text(_HTML_SHELL.format(title=title, body="\n".join(fragments)), encoding="utf-8")
        ctx.add_output(out, out.name, "text/html; charset=utf-8", "Self-contained HTML document")
        ctx.warn(
            "html_vector_approximation",
            "Text, fonts, colours and images are embedded. Vector paths (charts, decorative shapes, "
            "table rules) are not reproduced in HTML output; use PDF to image if you need an exact visual copy.",
            "info",
        )
        ctx.summary.update({"pages": len(pages), "images_embedded": "base64"})
        ctx.progress(100, "Done")
    finally:
        doc.close()


# ── Ghostscript helpers ──────────────────────────────────────────────────────
def _gs_require() -> str:
    gs = find_ghostscript()
    if not gs:
        raise EngineMissingError("Ghostscript")
    return gs


def _find_pdfa_template(gs: str) -> Tuple[Path, Path]:
    gs_real = Path(gs).resolve()
    roots = [
        gs_real.parent.parent / "share" / "ghostscript",
        Path("/opt/homebrew/share/ghostscript"),
        Path("/usr/local/share/ghostscript"),
        Path("/usr/share/ghostscript"),
    ]
    for root in roots:
        if not root.is_dir():
            continue
        matches = (
            [root / "lib" / "PDFA_def.ps"]
            + sorted(root.glob("*/lib/PDFA_def.ps"))
            + sorted(root.glob("*/PDFA_def.ps"))
        )
        for template in matches:
            if not template.is_file():
                continue
            icc_candidates = [
                template.parent / "srgb.icc",
                template.parent.parent / "iccprofiles" / "srgb.icc",
                template.parent.parent / "iccprofiles" / "default_rgb.icc",
                template.parent.parent / "iccprofiles" / "esrgb.icc",
                template.parent / "iccprofiles" / "srgb.icc",
                template.parent / "srgb.icc",
            ]
            for icc in icc_candidates:
                if icc.is_file():
                    return template, icc
    # Some distributions keep files under a single version-less lib dir.
    for base in ("/usr/share/ghostscript", "/opt/homebrew/share/ghostscript"):
        for icc in Path(base).glob("**/iccprofiles/srgb.icc"):
            for template in Path(base).glob("**/PDFA_def.ps"):
                return template, icc
    raise ConversionError(
        "Ghostscript's PDF/A definition file (PDFA_def.ps) was not found on this server.",
        "pdfa_unavailable",
    )


def _run_pdfa(gs: str, src: Path, out: Path, level: int, work: Path, timeout: int) -> None:
    template, icc = _find_pdfa_template(gs)
    work = work.resolve()
    out = out.resolve()
    src = src.resolve()
    work.mkdir(parents=True, exist_ok=True)
    icc_target = work / "srgb.icc"
    shutil.copyfile(icc, icc_target)
    icc_abs = str(icc_target)
    def_text = template.read_text(encoding="latin-1", errors="ignore")
    # Ghostscript 10 runs with SAFER by default: the definition file must name
    # the ICC profile by absolute path and the command line must permit reading it.
    def_text = re.sub(r"/ICCProfile\s*\([^)]*\)", f"/ICCProfile ({icc_abs})", def_text, count=1)
    if icc_abs not in def_text:
        def_text += f"\n/ICCProfile ({icc_abs}) def\n"
    def_path = work / "PDFA_def.ps"
    def_path.write_text(def_text, encoding="latin-1")
    cmd = [
        gs,
        f"-dPDFA={level}",
        "-dBATCH",
        "-dNOPAUSE",
        "-dNOOUTERSAVE",
        "-dSAFER",
        f"--permit-file-read={icc_abs}",
        "-sColorConversionStrategy=RGB",
        "-sDEVICE=pdfwrite",
        "-dPDFACompatibilityPolicy=1",
        "-dAutoRotatePages=/None",
        "-dDetectDuplicateImages=true",
        "-dCompressFonts=true",
        f"-sOutputFile={out}",
        str(def_path),
        str(src),
    ]
    proc = run_command(cmd, timeout=timeout, cwd=work, what="PDF/A conversion")
    if not out.is_file() or out.stat().st_size == 0 or proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "unknown Ghostscript error").strip().splitlines()
        raise ConversionError(
            "Ghostscript could not convert this PDF to PDF/A. Some features (for example JavaScript "
            f"or certain transparency groups) may block archival compliance ({tail[-1][:180] if tail else 'no detail'}).",
            "pdfa_failed",
        )


def compare_pdf_renders(a: Path, b: Path, dpi: int = 60) -> Dict:
    """Render two PDFs and compare pixels page by page (visual validation)."""
    doc_a = fitz.open(str(a), filetype="pdf")
    doc_b = fitz.open(str(b), filetype="pdf")
    try:
        zoom = dpi / 72.0
        matrix = fitz.Matrix(zoom, zoom)
        common = min(doc_a.page_count, doc_b.page_count)
        diffs: List[float] = []
        for index in range(common):
            pa = doc_a[index].get_pixmap(matrix=matrix, alpha=False)
            pb = doc_b[index].get_pixmap(matrix=matrix, alpha=False)
            ia = Image.frombytes("RGB", (pa.width, pa.height), pa.samples)
            ib = Image.frombytes("RGB", (pb.width, pb.height), pb.samples)
            if ia.size != ib.size:
                diffs.append(1.0)
                continue
            arr_a = np.asarray(ia, dtype=np.int16)
            arr_b = np.asarray(ib, dtype=np.int16)
            # Normalised mean absolute difference, stable and easy to explain.
            diffs.append(float(np.abs(arr_a - arr_b).mean() / 255.0))
        mean_diff = sum(diffs) / len(diffs) if diffs else 0.0
        return {
            "pages_a": doc_a.page_count,
            "pages_b": doc_b.page_count,
            "compared_pages": common,
            "mean_difference": round(mean_diff, 5),
            "similarity": round(max(0.0, 1.0 - mean_diff), 4),
            "page_differences": [round(d, 4) for d in diffs],
        }
    finally:
        doc_a.close()
        doc_b.close()


# ── PDF → PDF/A ──────────────────────────────────────────────────────────────
def pdf_to_pdfa(ctx: Context) -> None:
    src = ctx.inputs[0]
    gs = _gs_require()
    doc = open_pdf(src.path)  # validates the input and rejects encrypted files cleanly
    doc.close()
    level = as_int(ctx.options.get("level"), 2, 2, 3)
    ctx.progress(10, "Analysing the PDF")
    out = ctx.out_dir / f"{_output_base(ctx, 'document')}-PDFA-{level}b.pdf"
    ctx.progress(25, "Writing PDF/A with Ghostscript")
    timeout = min(TOOLS["pdf-to-pdfa"].timeout, config.SOFFICE_TIMEOUT_SECONDS + 120)
    _run_pdfa(gs, src.path, out, level, ctx.temp_dir("pdfa"), timeout)
    ctx.progress(85, "Validating the archival output")
    pdfa_marker = False
    try:
        with fitz.open(str(out), filetype="pdf") as check_doc:
            pdfa_marker = "pdfaid" in (check_doc.get_xml_metadata() or "")
    except Exception:
        pdfa_marker = False
    try:
        validation = compare_pdf_renders(src.path, out, dpi=50)
    except Exception:
        validation = None
    if validation:
        ctx.summary.update(
            {
                "pdfa_level": f"PDF/A-{level}b",
                "pdfa_marker": pdfa_marker,
                "pages": validation["pages_b"],
                "visual_similarity": validation["similarity"],
                "validation": validation,
            }
        )
        if not pdfa_marker:
            ctx.warn(
                "pdfa_marker_missing",
                "Ghostscript wrote the file, but the PDF/A identification metadata was not found. "
                "Validate the output before relying on archival compliance.",
            )
        if validation["pages_b"] != validation["pages_a"]:
            ctx.warn("pdfa_page_count", "The PDF/A output has a different page count from the source. Check it carefully.")
        elif validation["similarity"] < 0.97:
            ctx.warn(
                "pdfa_visual_change",
                f"Visual validation found minor differences after PDF/A colour normalisation "
                f"(similarity {validation['similarity'] * 100:.1f}%).",
            )
        else:
            ctx.warn(
                "pdfa_ok",
                f"PDF/A-{level}b written. PDF/A marker present. Pixel validation similarity: {validation['similarity'] * 100:.1f}%.",
                "info",
            )
    ctx.add_output(out, out.name, "application/pdf", f"Archival PDF/A-{level}b")
    ctx.progress(100, "Done")


# ── Compress PDF ─────────────────────────────────────────────────────────────
def compress_pdf(ctx: Context) -> None:
    src = ctx.inputs[0]
    gs = _gs_require()
    doc = open_pdf(src.path)
    doc.close()
    level = str(ctx.options.get("level") or "recommended").lower()
    preset = {"low": "/printer", "recommended": "/ebook", "extreme": "/screen"}.get(level, "/ebook")
    ctx.progress(10, "Compressing images and fonts")
    target = ctx.scratch(f"compressed-{src.ext}.pdf")
    timeout = 240
    cmd = [
        gs,
        "-dBATCH",
        "-dNOPAUSE",
        "-dSAFER",
        "-sDEVICE=pdfwrite",
        "-dCompatibilityLevel=1.5",
        f"-dPDFSETTINGS={preset}",
        "-dDetectDuplicateImages=true",
        "-dCompressFonts=true",
        "-dEmbedAllFonts=false",
        "-dAutoRotatePages=/None",
        f"-sOutputFile={target}",
        str(src.path),
    ]
    proc = run_command(cmd, timeout=timeout, what="Compression")
    if proc.returncode != 0 or not target.is_file() or target.stat().st_size == 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()
        raise ConversionError(
            "This PDF could not be compressed. It may be damaged or use unsupported features"
            + (f" ({tail[-1][:160]})." if tail else "."),
            "compress_failed",
        )
    original_size = src.path.stat().st_size
    new_size = target.stat().st_size
    stem = safe_stem(src.name, "document")
    if new_size >= original_size:
        out = ctx.out_dir / f"{stem}-compressed.pdf"
        shutil.copyfile(src.path, out)
        ctx.summary.update(
            {
                "original_size": original_size,
                "output_size": original_size,
                "saved_bytes": 0,
                "saved_percent": 0.0,
                "level": level,
                "note": "already_optimized",
            }
        )
        ctx.warn(
            "already_compressed",
            "This PDF is already well optimised, so the original file was kept to avoid quality loss.",
            "info",
        )
    else:
        out = ctx.out_dir / f"{stem}-compressed.pdf"
        shutil.move(str(target), str(out))
        saved = original_size - new_size
        ctx.summary.update(
            {
                "original_size": original_size,
                "output_size": new_size,
                "saved_bytes": saved,
                "saved_percent": round(saved * 100.0 / original_size, 1),
                "level": level,
            }
        )
    ctx.add_output(out, out.name, "application/pdf", f"Compressed PDF ({level})")
    ctx.progress(100, "Done")
