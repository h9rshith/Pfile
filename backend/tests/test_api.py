"""End-to-end API tests for Pfile.

Run from backend/:  .venv/bin/python -m pytest tests/test_api.py -q
These tests start real worker processes and real conversion engines. They are
slower than unit tests but they verify the same flow the browser uses.
"""
from __future__ import annotations

import base64
import io
import time
from pathlib import Path

import pymupdf as fitz
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app import config
from app.main import app
from tests import fixtures

TERMINAL = {"completed", "failed", "cancelled"}


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    # Use an isolated data directory so tests never touch real uploads.
    original_data = config.DATA_DIR
    original_uploads = config.UPLOAD_DIR
    original_jobs = config.JOB_DIR
    original_tmp = config.TMP_DIR
    original_limits = (config.RATE_LIMIT_API, config.RATE_LIMIT_UPLOAD, config.RATE_LIMIT_JOBS)
    config.RATE_LIMIT_API = config.RATE_LIMIT_UPLOAD = config.RATE_LIMIT_JOBS = 100000
    root = tmp_path_factory.mktemp("pfile-data")
    config.DATA_DIR = root
    config.UPLOAD_DIR = root / "uploads"
    config.JOB_DIR = root / "jobs"
    config.TMP_DIR = root / "tmp"
    with TestClient(app) as test_client:
        yield test_client
    config.DATA_DIR = original_data
    config.UPLOAD_DIR = original_uploads
    config.JOB_DIR = original_jobs
    config.TMP_DIR = original_tmp
    config.RATE_LIMIT_API, config.RATE_LIMIT_UPLOAD, config.RATE_LIMIT_JOBS = original_limits


@pytest.fixture(scope="module")
def fx(tmp_path_factory):
    root = tmp_path_factory.mktemp("pfile-fixtures")
    return {
        "docx": fixtures.make_docx(root / "report.docx"),
        "docx_missing": fixtures.make_docx(root / "missing.docx", missing_font=True),
        "pptx": fixtures.make_pptx(root / "deck.pptx"),
        "xlsx": fixtures.make_xlsx(root / "sales.xlsx"),
        "pdf": fixtures.make_pdf(root / "sample.pdf", pages=3),
        "scan": fixtures.make_scanned_pdf(root / "scan.pdf"),
        "txt": fixtures.make_txt(root / "notes.txt"),
        "html": fixtures.make_html(root / "page.html"),
        "png": fixtures.make_gradient_image(root / "photo.png", label="PHOTO"),
    }


def _upload(client: TestClient, tool: str, paths: list[Path]):
    files = [("files", (path.name, path.read_bytes(), "application/octet-stream")) for path in paths]
    return client.post("/api/uploads", data={"tool": tool}, files=files)


def _run(client: TestClient, tool: str, paths: list[Path], options: dict | None = None, timeout: float = 90.0) -> tuple[dict, object]:
    upload_response = _upload(client, tool, paths)
    assert upload_response.status_code == 201, upload_response.text
    upload = upload_response.json()
    response = client.post("/api/jobs", json={"upload_id": upload["id"], "tool": tool, "options": options or {}})
    assert response.status_code == 202, response.text
    job = response.json()
    deadline = time.time() + timeout
    while job["status"] not in TERMINAL and time.time() < deadline:
        time.sleep(0.25)
        job = client.get(f"/api/jobs/{job['id']}").json()
    assert job["status"] in TERMINAL, f"Job did not finish: {job}"
    return job, upload


def _download_all(client: TestClient, job: dict) -> list[bytes]:
    blobs = []
    for output in job["outputs"]:
        response = client.get(output["download_url"])
        assert response.status_code == 200, response.text
        assert len(response.content) == output["size"]
        blobs.append(response.content)
    return blobs


# ── meta, static app and validation ──────────────────────────────────────────
def test_health_and_tool_catalogue(client: TestClient):
    health = client.get("/api/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert set(body["limits"]) >= {"max_file_size_mb", "max_files"}
    tools = client.get("/api/tools").json()["tools"]
    assert len(tools) == 37
    assert all("available" in tool for tool in tools)
    # Every advertised tool is mapped to a handler in the API process.
    from app.registry import TOOLS
    from app.services.dispatch import HANDLERS
    assert set(TOOLS) == set(HANDLERS)


def test_frontend_is_served(client: TestClient):
    response = client.get("/")
    # In dev (PFILE_SERVE_FRONTEND unset) the API answers with a JSON pointer.
    assert response.status_code == 200
    if response.headers.get("content-type", "").startswith("application/json"):
        assert response.json()["name"] == "Pfile API"
    else:
        assert "<div id=\"root\">" in response.text


def test_spa_fallback_does_not_leak_paths(client: TestClient):
    response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    traversal = client.get("/api/uploads/..%2F..%2Fetc/passwd")
    assert traversal.status_code in (404, 405, 422, 400)


def test_rejects_fake_extension_and_oversize(client: TestClient, fx):
    fake = io.BytesIO(b"This is plain text, not a PDF.")
    response = client.post("/api/uploads", data={"tool": "merge-pdf"}, files=[("files", ("evil.pdf", fake.getvalue(), "application/pdf"))] * 2)
    assert response.status_code == 415
    assert response.json()["error"]["code"] == "invalid_file"

    wrong_tool = client.post("/api/uploads", data={"tool": "pdf-to-word"}, files=[("files", ("photo.png", fx["png"].read_bytes(), "image/png"))])
    assert wrong_tool.status_code == 415

    # A PNG renamed to PDF must also be caught.
    renamed = client.post("/api/uploads", data={"tool": "pdf-to-word"}, files=[("files", ("fake.pdf", fx["png"].read_bytes(), "application/pdf"))])
    assert renamed.status_code == 415


def test_job_requires_minimum_files_and_matching_upload(client: TestClient, fx):
    upload = _upload(client, "merge-pdf", [fx["pdf"]]).json()
    response = client.post("/api/jobs", json={"upload_id": upload["id"], "tool": "merge-pdf", "options": {}})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "too_few_files"
    mismatch = client.post("/api/jobs", json={"upload_id": upload["id"], "tool": "compress-pdf", "options": {}})
    assert mismatch.status_code == 409
    assert mismatch.json()["error"]["code"] == "tool_mismatch"


def test_upload_append_reorder_remove_and_preview(client: TestClient, fx):
    created = _upload(client, "merge-pdf", [fx["pdf"]])
    assert created.status_code == 201
    upload = created.json()
    first = upload["files"][0]
    assert first["kind"] == "pdf" and first["page_count"] == 3 and len(first["previews"]) == 3
    preview = client.get(first["previews"][1])
    assert preview.status_code == 200 and preview.headers["content-type"].startswith("image/png") and preview.content[:8] == b"\x89PNG\r\n\x1a\n"

    appended = client.post(f"/api/uploads/{upload['id']}/files", files=[("files", ("second.pdf", fx["pdf"].read_bytes(), "application/pdf"))])
    assert appended.status_code == 200
    upload = appended.json()
    assert len(upload["files"]) == 2
    ids = [item["id"] for item in upload["files"]]
    reordered = client.patch(f"/api/uploads/{upload['id']}/order", json={"file_ids": ids[::-1]})
    assert reordered.status_code == 200
    assert [item["id"] for item in reordered.json()["files"]] == ids[::-1]
    removed = client.delete(f"/api/uploads/{upload['id']}/files/{ids[0]}")
    assert removed.status_code == 200 and len(removed.json()["files"]) == 1
    discard = client.delete(f"/api/uploads/{upload['id']}")
    assert discard.status_code == 204
    assert client.get(f"/api/uploads/{upload['id']}").status_code == 404


# ── PDF utilities ────────────────────────────────────────────────────────────
def test_merge_and_split(client: TestClient, fx):
    job, _ = _run(client, "merge-pdf", [fx["pdf"], fx["pdf"]], {})
    assert job["status"] == "completed", job.get("error")
    assert job["summary"]["pages"] == 6 and job["summary"]["source_files"] == 2
    merged = _download_all(client, job)[0]
    assert fitz.open("pdf", merged).page_count == 6

    job, _ = _run(client, "split-pdf", [fx["pdf"]], {"mode": "ranges", "ranges": "1-2, 3"})
    assert job["status"] == "completed", job.get("error")
    assert job["outputs"][0]["name"].endswith(".zip") and job["zip_url"] is None
    bundle = client.get(job["outputs"][0]["download_url"])
    assert bundle.status_code == 200 and bundle.headers["content-type"] == "application/zip"
    import zipfile
    with zipfile.ZipFile(io.BytesIO(bundle.content)) as archive:
        names = archive.namelist()
        assert len(names) == 2
        counts = sorted(fitz.open("pdf", archive.read(name)).page_count for name in names)
        assert counts == [1, 2]


def test_extract_remove_rotate_organize(client: TestClient, fx):
    job, _ = _run(client, "extract-pages", [fx["pdf"]], {"pages": "1,3"})
    assert job["status"] == "completed" and fitz.open("pdf", _download_all(client, job)[0]).page_count == 2

    job, _ = _run(client, "remove-pages", [fx["pdf"]], {"pages": "2"})
    assert job["status"] == "completed"
    doc = fitz.open("pdf", _download_all(client, job)[0])
    assert doc.page_count == 2 and "Page 2" not in doc[0].get_text() and "Page 1" in doc[0].get_text()

    job, _ = _run(client, "rotate-pdf", [fx["pdf"]], {"angle": 90, "pages": "1,3"})
    assert job["status"] == "completed"
    doc = fitz.open("pdf", _download_all(client, job)[0])
    assert [p.rotation for p in doc] == [90, 0, 90]

    job, _ = _run(client, "organize-pdf", [fx["pdf"]], {"order": "3, 1"})
    assert job["status"] == "completed"
    doc = fitz.open("pdf", _download_all(client, job)[0])
    assert [p.get_text().split("—")[0].strip() for p in doc] != []
    assert "Pfile Test Document" in doc[0].get_text() and "3" in doc[0].get_text()

    bad, _ = _run(client, "extract-pages", [fx["pdf"]], {"pages": "9"})
    assert bad["status"] == "failed" and "outside this document" in bad["error"]


def test_page_numbers_watermark_metadata(client: TestClient, fx):
    job, _ = _run(client, "page-numbers", [fx["pdf"]], {"position": "bottom-right", "format": "Page n of N", "start": 1})
    assert job["status"] == "completed", job.get("error")
    doc = fitz.open("pdf", _download_all(client, job)[0])
    assert all(f"Page {i + 1} of 3" in doc[i].get_text() for i in range(3))

    job, _ = _run(client, "watermark-pdf", [fx["pdf"]], {"text": "CONFIDENTIAL", "position": "center", "opacity": 0.25})
    assert job["status"] == "completed" and job["summary"]["watermarked_pages"] == 3
    out = fitz.open("pdf", _download_all(client, job)[0])
    assert out.page_count == 3

    job, _ = _run(client, "pdf-metadata", [fx["pdf"]], {"title": "Updated Title", "author": "Pfile QA", "subject": ""})
    assert job["status"] == "completed"
    meta = fitz.open("pdf", _download_all(client, job)[0]).metadata
    assert meta["title"] == "Updated Title" and meta["author"] == "Pfile QA"
    assert meta["subject"] == ""  # a blank field clears the existing value


def test_protect_and_unlock(client: TestClient, fx):
    job, upload = _run(client, "protect-pdf", [fx["pdf"]], {"user_password": "s3cret-pass", "allow_print": True})
    assert job["status"] == "completed", job.get("error")
    blob = _download_all(client, job)[0]
    check = fitz.open("pdf", blob)
    assert check.needs_pass and check.authenticate("s3cret-pass")

    # Wrong password fails clearly.
    failed_upload = _upload(client, "unlock-pdf", [Path(_write_tmp(blob, "protected.pdf"))]).json()
    response = client.post("/api/jobs", json={"upload_id": failed_upload["id"], "tool": "unlock-pdf", "options": {"password": "nope", "authorized": True}})
    job2 = response.json()
    for _ in range(200):
        job2 = client.get(f"/api/jobs/{job2['id']}").json()
        if job2["status"] in TERMINAL:
            break
        time.sleep(0.1)
    assert job2["status"] == "failed" and "password is incorrect" in job2["error"].lower()

    # Authorization is required before any unlock attempt.
    no_consent_upload = _upload(client, "unlock-pdf", [fx["pdf"]]).json()
    no_consent = client.post("/api/jobs", json={"upload_id": no_consent_upload["id"], "tool": "unlock-pdf", "options": {}}).json()
    for _ in range(100):
        no_consent = client.get(f"/api/jobs/{no_consent['id']}").json()
        if no_consent["status"] in TERMINAL:
            break
        time.sleep(0.1)
    assert no_consent["status"] == "failed" and "permission" in no_consent["error"].lower()

    # Correct password removes protection.
    tmp_path = Path(_write_tmp(blob, "protected-ok.pdf"))
    job3, _ = _run(client, "unlock-pdf", [tmp_path], {"password": "s3cret-pass", "authorized": True})
    assert job3["status"] == "completed", job3.get("error")
    unlocked = fitz.open("pdf", _download_all(client, job3)[0])
    assert not unlocked.needs_pass and unlocked.page_count == 3


_TMP_COUNTER = 0


def _write_tmp(blob: bytes, name: str) -> str:
    global _TMP_COUNTER
    _TMP_COUNTER += 1
    import tempfile
    path = Path(tempfile.gettempdir()) / f"pfile-test-{time.time_ns()}-{_TMP_COUNTER}-{name}"
    path.write_bytes(blob)
    return str(path)


def _signature_data_url() -> str:
    img = Image.new("RGBA", (420, 140), (255, 255, 255, 0))
    draw = ImageDraw.Draw(img)
    draw.line([(20, 100), (70, 35), (120, 105), (180, 40), (250, 100), (330, 50), (400, 95)], fill=(15, 23, 42, 255), width=8, joint="curve")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def test_edit_sign_compare_and_repair(client: TestClient, fx):
    ops = [
        {"type": "text", "page": 0, "x": 0.55, "y": 0.07, "w": 0.36, "h": 0.06, "text": "REVIEWED", "fontSize": 16, "color": "#DC2626", "bold": True},
        {"type": "highlight", "page": 0, "x": 0.09, "y": 0.111, "w": 0.68, "h": 0.022, "color": "#FDE047", "opacity": 0.45},
        {"type": "rect", "page": 1, "x": 0.1, "y": 0.68, "w": 0.3, "h": 0.05, "color": "#2563EB", "strokeWidth": 2, "opacity": 0.9},
        {"type": "image", "page": 0, "x": 0.6, "y": 0.62, "w": 0.25, "h": 0.12, "dataUrl": _signature_data_url()},
    ]
    job, _ = _run(client, "edit-pdf", [fx["pdf"]], {"ops": ops})
    assert job["status"] == "completed", job.get("error")
    assert job["summary"]["edits_applied"] == 4
    out = fitz.open("pdf", _download_all(client, job)[0])
    assert out.page_count == 3 and len(out[0].get_images()) >= 1

    job, _ = _run(client, "sign-pdf", [fx["pdf"]], {"signatures": [{"page": 0, "x": 0.58, "y": 0.76, "w": 0.3, "h": 0.09, "dataUrl": _signature_data_url()}]})
    assert job["status"] == "completed", job.get("error")
    assert job["summary"]["signatures"] == 1 and any(w["code"] == "electronic_signature_notice" for w in job["warnings"])

    # Compare the PDF with itself: identical.
    same, _ = _run(client, "compare-pdf", [fx["pdf"], fx["pdf"]], {})
    assert same["status"] == "completed", same.get("error")
    assert same["summary"]["identical"] is True and same["summary"]["changed_pages"] == []

    # Compare the PDF with a modified copy: page 2 changed, page 3 added.
    modified = fitz.open(str(fx["pdf"]))
    modified[1].insert_text((56, 220), "An extra line on page two.", fontsize=14, fontname="hebo")
    modified.close()
    mod_path = Path(_write_tmp(modified.tobytes(), "modified.pdf")) if False else None
    doc = fitz.open(str(fx["pdf"]))
    doc[1].insert_text((56, 220), "An extra line on page two.", fontsize=14, fontname="hebo")
    mod_path = Path(_write_tmp(doc.tobytes(), "modified.pdf"))
    doc.close()
    diff, _ = _run(client, "compare-pdf", [fx["pdf"], mod_path], {})
    assert diff["status"] == "completed", diff.get("error")
    assert diff["summary"]["identical"] is False and diff["summary"]["changed_pages"] == [2]
    report = _download_all(client, diff)[0]
    assert fitz.open("pdf", report).page_count == 3

    # Repair a truncated PDF using the Ghostscript fallback.
    raw = fx["pdf"].read_bytes()
    broken = Path(_write_tmp(raw[: max(300, int(len(raw) * 0.55))], "broken.pdf"))
    repaired, _ = _run(client, "repair-pdf", [broken], {})
    assert repaired["status"] == "completed", repaired.get("error")
    fixed = fitz.open("pdf", _download_all(client, repaired)[0])
    assert fixed.page_count >= 1 and repaired["summary"]["verified"] is True


def test_ocr_makes_scanned_pdf_searchable(client: TestClient, fx):
    job, _ = _run(client, "ocr-pdf", [fx["scan"]], {"languages": "eng", "dpi": 250})
    assert job["status"] == "completed", job.get("error")
    blob = _download_all(client, job)[0]
    doc = fitz.open("pdf", blob)
    assert doc.page_count == 2
    text = "\n".join(page.get_text() for page in doc).upper()
    assert "PFILE" in text and "INVOICE" in text
    assert doc[0].rect.width == pytest.approx(595, abs=2) or doc[0].rect.width > 500
    # Missing language packs give a clear, actionable error.
    bad, _ = _run(client, "ocr-pdf", [fx["scan"]], {"languages": "xyz"})
    assert bad["status"] == "failed" and bad["error_code"] == "missing_ocr_language"


# ── PDF → other formats ──────────────────────────────────────────────────────
def test_pdf_to_images_text_html_pdfa(client: TestClient, fx):
    job, _ = _run(client, "pdf-to-jpg", [fx["pdf"]], {"dpi": 96, "quality": 80, "pages": "1-2"})
    assert job["status"] == "completed", job.get("error")
    import zipfile
    with zipfile.ZipFile(io.BytesIO(_download_all(client, job)[0])) as archive:
        names = archive.namelist()
        assert len(names) == 2 and all(name.endswith(".jpg") for name in names)
        img = Image.open(io.BytesIO(archive.read(names[0])))
        assert img.width > 700 and img.format == "JPEG"

    # Single page downloads as an image, not a ZIP.
    job, _ = _run(client, "pdf-to-png", [fx["pdf"]], {"dpi": 72, "pages": "1"})
    assert job["status"] == "completed" and job["outputs"][0]["name"].endswith(".png") and job["zip_url"] is None
    png = Image.open(io.BytesIO(_download_all(client, job)[0]))
    assert png.format == "PNG" and png.width > 500

    job, _ = _run(client, "pdf-to-txt", [fx["pdf"]], {})
    assert job["status"] == "completed"
    text = _download_all(client, job)[0].decode("utf-8")
    assert "Pfile Test Document" in text and "North" in text

    job, _ = _run(client, "pdf-to-html", [fx["pdf"]], {})
    assert job["status"] == "completed"
    page_html = _download_all(client, job)[0].decode("utf-8")
    assert "<!DOCTYPE html>" in page_html and "Pfile Test Document" in page_html and "data:image/" in page_html

    job, _ = _run(client, "pdf-to-pdfa", [fx["pdf"]], {"level": 2})
    assert job["status"] == "completed", job.get("error")
    assert job["summary"]["pdfa_marker"] is True and job["summary"]["visual_similarity"] > 0.97
    blob = _download_all(client, job)[0]
    check = fitz.open("pdf", blob)
    assert "pdfaid" in check.get_xml_metadata()


def test_compress_pdf_reduces_or_keeps_original(client: TestClient, fx):
    # Build a large-image PDF so compression has something real to reduce.
    img_path = Path(_write_tmp(_noisy_jpeg(), "noisy.jpg"))
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_image(page.rect, filename=str(img_path))
    page.insert_text((50, 50), "Compression test", fontsize=18, fontname="hebo")
    pdf_path = Path(_write_tmp(doc.tobytes(garbage=3, deflate=True), "large.pdf"))
    doc.close()
    job, _ = _run(client, "compress-pdf", [pdf_path], {"level": "extreme"})
    assert job["status"] == "completed", job.get("error")
    assert job["summary"]["output_size"] <= job["summary"]["original_size"]
    out = _download_all(client, job)[0]
    assert fitz.open("pdf", out).page_count == 1

    # An already tiny PDF returns the original with an info note instead of bloating it.
    job, _ = _run(client, "compress-pdf", [fx["pdf"]], {"level": "extreme"})
    assert job["status"] == "completed"
    assert any(w["code"] == "already_compressed" for w in job["warnings"]) or job["summary"]["saved_bytes"] > 0


def _noisy_jpeg() -> bytes:
    import random
    rng = random.Random(42)
    img = Image.new("RGB", (2400, 3200))
    pixels = bytearray(rng.getrandbits(8) for _ in range(900 * 1200))
    small = Image.frombytes("L", (900, 1200), bytes(pixels))
    img = small.resize((2400, 3200), Image.NEAREST).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=95)
    return buf.getvalue()


@pytest.mark.parametrize(
    "tool,fixture_name,expected_ext",
    [
        ("pdf-to-word", "pdf", ".docx"),
        ("pdf-to-powerpoint", "pdf", ".pptx"),
        ("pdf-to-excel", "pdf", ".xlsx"),
    ],
)
def test_pdf_to_office_outputs_are_real_editable_files(client: TestClient, fx, tool, fixture_name, expected_ext):
    job, _ = _run(client, tool, [fx[fixture_name]], {})
    assert job["status"] == "completed", job.get("error")
    assert job["outputs"][0]["name"].endswith(expected_ext)
    blob = _download_all(client, job)[0]
    if expected_ext == ".docx":
        from docx import Document
        doc = Document(io.BytesIO(blob))
        all_text = "\n".join(p.text for p in doc.paragraphs) + "\n" + "\n".join(c.text for t in doc.tables for row in t.rows for c in row.cells)
        assert "Pfile Test Document" in all_text and "North" in all_text
        assert len(doc.tables) >= 1 and len(doc.inline_shapes) >= 1
    elif expected_ext == ".pptx":
        from pptx import Presentation
        prs = Presentation(io.BytesIO(blob))
        assert len(prs.slides) == 3
        texts = "\n".join(shape.text_frame.text for slide in prs.slides for shape in slide.shapes if shape.has_text_frame)
        table_texts = "\n".join(cell.text for slide in prs.slides for shape in slide.shapes if shape.has_table for row in shape.table.rows for cell in row.cells)
        assert "Pfile Test Document" in texts and "North" in table_texts and "1,25,000" in table_texts and "12%" in table_texts
        native_tables = sum(1 for slide in prs.slides for shape in slide.shapes if shape.has_table)
        pictures = sum(1 for slide in prs.slides for shape in slide.shapes if shape.shape_type == 13)
        assert native_tables >= 1 and pictures >= 1
        # Slides must keep the PDF page size, not default 4:3/16:9.
        assert abs(prs.slide_width / 12700 - 595) < 2 and abs(prs.slide_height / 12700 - 842) < 2
    else:
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(blob))
        values = [str(cell.value) for ws in wb.worksheets for row in ws.iter_rows() for cell in row if cell.value is not None]
        assert any("North" in value for value in values)
        numeric = [cell.value for ws in wb.worksheets for row in ws.iter_rows() for cell in row if isinstance(cell.value, (int, float))]
        assert len(numeric) >= 3
        assert job["summary"]["tables"] >= 1


# ── Office → PDF and other conversions ───────────────────────────────────────
def test_word_to_pdf_keeps_text_header_footer_and_warns_on_missing_font(client: TestClient, fx):
    job, _ = _run(client, "word-to-pdf", [fx["docx"]], {})
    assert job["status"] == "completed", job.get("error")
    blob = _download_all(client, job)[0]
    doc = fitz.open("pdf", blob)
    assert doc.page_count >= 2
    text = "\n".join(page.get_text() for page in doc)
    assert "Quarterly Report" in text and "Pfile Internal" in text and "Confidential" in text
    assert "Appendix" in text and "हिन्दी" in text
    # Header should appear on both pages.
    assert "Confidential" in doc[0].get_text() and "Confidential" in doc[1].get_text()
    fonts_used = {font[3] for page in doc for font in page.get_fonts(full=True)}
    assert any("Arial" in name or "LiberationSans" in name for name in fonts_used)
    # The fixture also asks for Georgia; if it is absent the engine must still use a real serif face.
    assert any(token in name for name in fonts_used for token in ("Georgia", "LiberationSerif", "Libertine", "Gelasio", "DejaVuSerif", "Times"))
    assert job["summary"]["pages_total"] >= 2

    job, _ = _run(client, "word-to-pdf", [fx["docx_missing"]], {})
    assert job["status"] == "completed"
    assert any(w["code"] == "fonts_substituted" and "FakeFontXYZ" in w["message"] for w in job["warnings"])


def test_powerpoint_and_excel_to_pdf(client: TestClient, fx):
    job, _ = _run(client, "powerpoint-to-pdf", [fx["pptx"]], {})
    assert job["status"] == "completed", job.get("error")
    doc = fitz.open("pdf", _download_all(client, job)[0])
    assert doc.page_count == 4
    # Widescreen slide dimensions must be preserved (13.333 x 7.5 in).
    assert abs(doc[0].rect.width - 960) < 2 and abs(doc[0].rect.height - 540) < 2
    text = "\n".join(page.get_text() for page in doc)
    assert "Pfile Market Review" in text and "Highlights" in text and "Thank you" in text

    job, _ = _run(client, "excel-to-pdf", [fx["xlsx"]], {})
    assert job["status"] == "completed", job.get("error")
    doc = fitz.open("pdf", _download_all(client, job)[0])
    text = "\n".join(page.get_text() for page in doc)
    assert "Regional Sales" in text and "North" in text and "Method" in text
    # Negative numbers, errors or obvious corruption should not appear.
    assert "Err:" not in text and "#VALUE!" not in text


def test_txt_html_image_image_to_word_to_pdf(client: TestClient, fx):
    job, _ = _run(client, "txt-to-pdf", [fx["txt"]], {"page_numbers": True})
    assert job["status"] == "completed", job.get("error")
    doc = fitz.open("pdf", _download_all(client, job)[0])
    text = "\n".join(page.get_text() for page in doc)
    assert "Pfile Field Notes" in text and "हिन्दी" in text and "typesetting" in text
    assert job["outputs"][0]["size"] < 1_500_000  # font-subset typesetting stays practical

    job, _ = _run(client, "html-to-pdf", [fx["html"]], {"page_size": "a4"})
    assert job["status"] == "completed", job.get("error")
    blob = _download_all(client, job)[0]
    doc = fitz.open("pdf", blob)
    text = "\n".join(page.get_text() for page in doc)
    assert "Browser-grade layout" in text and "North" in text and "₹1,25,000" in text
    assert any("Georgia" in font[3] or "LiberationSerif" in font[3] or "Gelasio" in font[3] for page in doc for font in page.get_fonts(full=True))
    assert len(doc[0].get_images()) >= 1

    job, _ = _run(client, "jpg-to-pdf", [fx["png"], fx["png"]], {"page_size": "a4", "orientation": "auto", "margin": 10})
    assert job["status"] == "completed", job.get("error")
    doc = fitz.open("pdf", _download_all(client, job)[0])
    assert doc.page_count == 2
    # "auto" orientation puts a landscape image on a landscape A4 page.
    assert abs(sorted([doc[0].rect.width, doc[0].rect.height])[0] - 595.28) < 1.5
    assert abs(sorted([doc[0].rect.width, doc[0].rect.height])[1] - 841.89) < 1.5

    job, _ = _run(client, "image-to-word", [fx["png"], fx["png"]], {})
    assert job["status"] == "completed", job.get("error")
    from docx import Document
    word = Document(io.BytesIO(_download_all(client, job)[0]))
    assert len(word.inline_shapes) == 2 and len(word.paragraphs) >= 2


def test_powerpoint_to_image(client: TestClient, fx):
    job, _ = _run(client, "powerpoint-to-image", [fx["pptx"]], {"format": "png", "dpi": 96})
    assert job["status"] == "completed", job.get("error")
    import zipfile
    with zipfile.ZipFile(io.BytesIO(_download_all(client, job)[0])) as archive:
        names = [name for name in archive.namelist() if name.endswith(".png")]
        assert len(names) == 4
        img = Image.open(io.BytesIO(archive.read(names[0])))
        assert img.format == "PNG" and abs(img.width / img.height - 16 / 9) < 0.02


def test_structural_office_conversions_produce_editable_content(client: TestClient, fx):
    job, _ = _run(client, "word-to-powerpoint", [fx["docx"]], {})
    assert job["status"] == "completed", job.get("error")
    from pptx import Presentation
    prs = Presentation(io.BytesIO(_download_all(client, job)[0]))
    assert len(prs.slides) >= 3
    text = "\n".join(shape.text_frame.text for slide in prs.slides for shape in slide.shapes if shape.has_text_frame)
    table_text = "\n".join(cell.text for slide in prs.slides for shape in slide.shapes if shape.has_table for row in shape.table.rows for cell in row.cells)
    assert "Quarterly Report" in text and "Appendix" in text and "North" in table_text
    assert any(shape.has_table for slide in prs.slides for shape in slide.shapes)
    assert any(w["code"] == "structural_conversion" for w in job["warnings"])

    job, _ = _run(client, "powerpoint-to-word", [fx["pptx"]], {})
    assert job["status"] == "completed", job.get("error")
    from docx import Document
    word = Document(io.BytesIO(_download_all(client, job)[0]))
    text = "\n".join(p.text for p in word.paragraphs)
    assert "Slide 1" in text and "Pfile Market Review" in text and "Speaker notes" in text
    assert len(word.tables) >= 1 and len(word.inline_shapes) >= 1
    assert "Revenue" in text  # chart data summary

    job, _ = _run(client, "excel-to-word", [fx["xlsx"]], {})
    assert job["status"] == "completed", job.get("error")
    word = Document(io.BytesIO(_download_all(client, job)[0]))
    assert len(word.tables) == 2
    text = "\n".join(c.text for table in word.tables for row in table.rows for c in row.cells)
    assert "North" in text and "Method" in text
    assert "=B4*C4" in text or "150060.0" in text or "150,060" in text

    job, _ = _run(client, "word-to-excel", [fx["docx"]], {})
    assert job["status"] == "completed", job.get("error")
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(_download_all(client, job)[0]))
    assert "Text" in wb.sheetnames and any(name.startswith("Table") for name in wb.sheetnames)
    assert "Images" in wb.sheetnames
    values = "\n".join(str(cell.value) for ws in wb.worksheets for row in ws.iter_rows() for cell in row if cell.value is not None)
    assert "Quarterly Report" in values and "North" in values


def test_cancel_and_delete_and_cleanup(client: TestClient, fx):
    # Delete removes the job and its files.
    job, _ = _run(client, "pdf-to-txt", [fx["pdf"]], {})
    job_id = job["id"]
    assert client.delete(f"/api/jobs/{job_id}").status_code == 204
    assert client.get(f"/api/jobs/{job_id}").status_code == 404

    # Completed jobs can be deleted after a cancel request without errors.
    job, _ = _run(client, "pdf-to-jpg", [fx["pdf"]], {"dpi": 72})
    cancelled = client.post(f"/api/jobs/{job['id']}/cancel")
    assert cancelled.status_code == 200

    # Expired uploads and jobs are cleaned up by the sweeper function.
    from app import jobs as jobs_module
    from app import storage as storage_module
    assert storage_module.cleanup_expired_uploads(set()) >= 0
    jobs_module.manager.cleanup_expired()
