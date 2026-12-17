# Pfile — Every file. Every format.

Pfile is a self-hosted document conversion platform in the spirit of iLovePDF. It has a polished React workspace and a FastAPI backend that runs **real conversion engines** in isolated worker processes — no mock outputs, fake progress bars or hardcoded files.

- **37 working tools**: PDF utilities, PDF ↔ Office/image/text conversions, and Office-to-Office conversions.
- **Fidelity first**: LibreOffice for Office → PDF, pdf2docx for PDF → Word, native editable reconstruction for PDF → PowerPoint/Excel, Chromium for HTML/TXT → PDF, Tesseract for searchable OCR, Ghostscript for compression and PDF/A.
- **Private by design**: files live under random names only long enough to convert and download, then expire and are deleted automatically.
- **Honest UI**: every advertised tool maps to a real handler; if a required engine is missing on the host, the tool is marked unavailable instead of pretending to work.

---

## Tools

| Group | Tools |
| --- | --- |
| PDF tools | Merge PDF, Split PDF, Compress PDF, Rotate PDF, Organize PDF, Extract Pages, Remove Pages, Add Page Numbers, Add Watermark, Protect PDF, Unlock PDF, Edit PDF, Sign PDF, Compare PDF, OCR PDF, Repair PDF, PDF Metadata Editor |
| From PDF | PDF to Word, PDF to PowerPoint, PDF to Excel, PDF to JPG, PDF to PNG, PDF to TXT, PDF to HTML, PDF to PDF/A |
| To PDF | Word to PDF, PowerPoint to PDF, Excel to PDF, Image to PDF, TXT to PDF, HTML to PDF |
| Office conversions | Word to PowerPoint, PowerPoint to Word, Excel to Word, Word to Excel, PowerPoint to Image, Image to Word |

Legacy and ODF formats are supported for Office inputs: `.doc`, `.ppt`, `.xls`, `.odt`, `.odp`, `.ods` are normalised through LibreOffice before structural conversion.

### Fidelity notes

- **Word / PowerPoint / Excel → PDF** uses LibreOffice headless with a private profile per job. Headers, footers, page numbering fields, tables, images, hyperlinks, multilingual text and slide dimensions come from the layout engine. When a font named in the document is not installed, Pfile emits a `fonts_substituted` warning so you know the result may differ from Word.
- **PDF → Word** uses `pdf2docx` and keeps text editable, tables as tables and figures as images.
- **PDF → PowerPoint** rebuilds each page as a slide matching the exact page dimensions, with native editable text, native tables and extracted images (not slide screenshots).
- **PDF → Excel** detects ruled and aligned tables and writes numbers as numbers, with a separate sheet per table.
- **TXT → PDF** is typeset by headless Chromium with bundled Noto Sans and Noto Sans Devanagari fonts, so Devanagari conjuncts, Unicode symbols and selectable text are preserved. Fonts are subset-embedded, keeping files small.
- **HTML → PDF** uses headless Chromium. All network and local-file requests are blocked; inline CSS, data-URI images and SVG work. Page size, margins, scale and background printing follow the options panel.
- **OCR PDF** rasterises pages, recognises text with Tesseract (installed languages are reported by `/api/health`) and rebuilds a PDF with an invisible, selectable text layer. Original visual appearance is kept.
- **Repair PDF** first rebuilds with MuPDF and verifies each page by rendering; if that fails it runs Ghostscript recovery and verifies again.
- **Compare PDF** renders both documents, reports changed pages and produces a visual difference report PDF.
- **Office → Office** conversions are documented structural conversions (headings become slides, sheets become tables, etc.) and always return a warning that complex styling is simplified.
- **Slide/PDF page numbers** are optional on TXT → PDF and configurable for PDF tools.

---

## Architecture

```
frontend/  React 18 + TypeScript + Vite + Tailwind + Framer Motion
           ├─ uploads immediately to /api/uploads for real PDF previews
           ├─ visual PDF editor / signer on backend-rendered page images
           └─ polls job progress, shows warnings + real download sizes

backend/   FastAPI
           ├─ api/      tools, uploads, jobs (validation, downloads, ZIP)
           ├─ jobs.py   supervisor: process queue, timeouts, cancel, TTL sweeper
           ├─ worker.py one isolated Python process per conversion job
           ├─ services/ real conversion handlers (37 tool ids)
           ├─ engines.py detection of LibreOffice, Tesseract, Ghostscript, Chromium
           ├─ fonts.py  system font scan + Office XML missing-font detection
           ├─ storage.py upload signature checks, previews, expiry cleanup
           └─ middleware.py per-IP rate limiting + privacy headers

backend/data/  runtime uploads, job work/output files (deleted automatically)
```

**Job lifecycle**

1. `POST /api/uploads` validates file signatures (not just extensions), stores inputs under random IDs, extracts PDF previews and page counts, and returns upload metadata.
2. `POST /api/jobs` checks file counts, upload ownership/tool match, option size and per-IP rate limits, then queues the job.
3. A supervisor thread starts a separate `python -m app.worker <job_dir>/request.json` process for each job (at most `PFILE_MAX_CONCURRENT_JOBS` at once). The worker writes `progress.json` and `result.json`; stdout/stderr go to a job log.
4. The API reports real progress, warnings, summaries and output metadata. Cancellation terminates the worker process group and cleans its workspace.
5. Finished jobs delete their inputs and workspace immediately. Outputs and unused uploads are removed by the TTL sweeper, and `DELETE` endpoints remove files on demand.

No Redis or Celery is required. State lives in the API process and on local disk, so run **one API worker process** per container/data directory.

---

## Requirements

| Engine | Used for | Install (macOS) | Install (Debian/Ubuntu) |
| --- | --- | --- | --- |
| Python 3.11+ | API and worker services | `brew install python@3.11` | `apt install python3 python3-venv` |
| Node.js 20+ | Frontend build/dev | `brew install node` | NodeSource or distro package |
| LibreOffice | Office → PDF, Office conversions, slide rendering | `brew install --cask libreoffice` | `apt install libreoffice-writer libreoffice-calc libreoffice-impress` |
| Tesseract OCR + languages | OCR PDF | `brew install tesseract tesseract-lang` | `apt install tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin ...` |
| Ghostscript | Compress PDF, PDF/A, repair fallback | `brew install ghostscript` | `apt install ghostscript` |
| Chromium (Playwright) | HTML → PDF, TXT → PDF | `python -m playwright install chromium` | `python -m playwright install --with-deps chromium` |
| Fonts | Faithful rendering | system fonts; LibreOffice installs its own | `fonts-liberation fonts-dejavu-core fonts-noto-core fonts-crosextra-caladea fonts-crosextra-carlito` |

Pfile finds engines on `PATH`, in common install locations and in the project’s `.tools/LibreOffice.app` folder on macOS. Override any binary with `SOFFICE_BIN`, `TESSERACT_BIN`, `GHOSTSCRIPT_BIN` or `PFILE_CHROMIUM_BIN`. `GET /api/health` shows which engines are available and which OCR languages are installed.

Bundled fonts in `backend/app/assets/fonts/` (Noto Sans, Noto Sans Devanagari, regular and bold, SIL Open Font License) guarantee the TXT → PDF path and Unicode fallback text work even without system fonts.

---

## Quick start (local development)

```bash
# 1. Backend
python3 -m venv backend/.venv
source backend/.venv/bin/activate
pip install -r backend/requirements.txt
python -m playwright install chromium        # Chromium for HTML/TXT → PDF
brew install tesseract tesseract-lang ghostscript   # macOS example

# 2. Frontend (in a second terminal)
cd frontend && npm install && npm run dev -- --host 127.0.0.1
# Opens at http://127.0.0.1:5173 and proxies /api to port 8000

# 3. API (with the venv active, from the repo root)
cd backend && uvicorn app.main:app --host 127.0.0.1 --port 8000
```

API documentation: <http://127.0.0.1:8000/api/docs>.

### Single-process production preview (no Docker)

```bash
cd frontend && npm run build && cd ..
cd backend && PFILE_SERVE_FRONTEND=1 .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>. FastAPI serves `frontend/dist` and falls back to `index.html` for client-side routes.

---

## Docker

```bash
cp .env.example .env      # optional; Compose sets its own defaults
docker compose up --build
```

Open <http://localhost:8000>.

The multi-stage `Dockerfile` builds the React app with Node 20, then creates a Python 3.11 runtime with LibreOffice, Tesseract (eng, hin, spa, fra, deu, ara, rus, por, osd), Ghostscript, qpdf, Chromium via Playwright, and Liberation/DejaVu/Noto/Caladea/Carlito fonts. The container runs as a non-root `pfile` user with `/data` as a named volume, serves the SPA from FastAPI, and includes a health check against `/api/health`.

> The repository is self-contained, but Docker is **not installed in the development environment used to build this project**, so `docker build` was not run there. Validate the image on a machine with Docker before production use. Dependencies and paths follow Debian bookworm package names.

### Render

Render can run Pfile as a Docker web service. Vercel is not suitable because Pfile needs native engines (LibreOffice, Tesseract, Ghostscript, Chromium), long-running worker processes and local disk.

1. Push this project to a GitHub, GitLab or Bitbucket repository.
2. In Render, choose **New → Blueprint** and select the repository. Render reads `render.yaml`.
3. Keep **one instance** and the `standard` plan or larger. LibreOffice and Chromium need more than the 512 MB free plan provides.
4. After deploy, health checks use `/api/health` and the app uses Render's `PORT` variable. The default `render.yaml` uses ephemeral `/data`; this is fine because Pfile outputs are temporary and job state is in memory. Add a Render disk at `/data` only if you need storage to survive restarts.

---

## Configuration

Copy `.env.example` to `.env` for local runs. Environment variables override defaults.

| Variable | Default | Meaning |
| --- | --- | --- |
| `PFILE_DATA_DIR` | `backend/data` | Root for uploads, job workspaces and outputs (`/data` in Docker) |
| `PFILE_MAX_FILE_SIZE_MB` | `100` | Maximum size per uploaded file |
| `PFILE_MAX_FILES` | `20` | Global upload cap (clamped to 50; per-tool maxima still apply) |
| `PFILE_MAX_CONCURRENT_JOBS` | `2` | Worker processes allowed at once |
| `PFILE_JOB_TTL_SECONDS` | `3600` | How long finished outputs remain downloadable |
| `PFILE_UPLOAD_TTL_SECONDS` | `7200` | Unused upload expiry |
| `PFILE_JOB_TIMEOUT_SECONDS` | `900` | Hard cap per job (per-tool timeouts may be lower) |
| `PFILE_SOFFICE_TIMEOUT_SECONDS` | `180` | LibreOffice call timeout |
| `PFILE_RATE_LIMIT_API` | `240` | API requests per minute per IP |
| `PFILE_RATE_LIMIT_UPLOAD` | `60` | Upload-scope requests per minute per IP |
| `PFILE_RATE_LIMIT_JOBS` | `30` | Job create/cancel requests per minute per IP |
| `PFILE_TRUST_PROXY` | `0` | Trust `X-Forwarded-For`; enable only behind your own reverse proxy |
| `PFILE_CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed browser origins (comma separated) |
| `PFILE_MAX_OPTIONS_KB` | `12288` | Max JSON options size (signature/annotation images are base64) |
| `PFILE_SERVE_FRONTEND` | `0` | Serve `frontend/dist` from FastAPI |
| `PFILE_FRONTEND_DIST` | `frontend/dist` | Custom frontend build path |
| `SOFFICE_BIN`, `TESSERACT_BIN`, `GHOSTSCRIPT_BIN`, `PFILE_CHROMIUM_BIN` | auto-detect | Engine binary overrides |

---

## API overview

All responses use JSON errors in the shape `{"error": {"code": "...", "message": "...", "details": [...]?}}`.

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Service status, engine availability, OCR languages, limits |
| `GET` | `/api/tools` | Tool catalogue with accepted extensions, file limits, required engines |
| `POST` | `/api/uploads` | Multipart `tool` + `files[]`; validates signatures, returns upload with previews |
| `GET` | `/api/uploads/{upload_id}` | Upload metadata |
| `POST` | `/api/uploads/{upload_id}/files` | Append more files to an upload |
| `DELETE` | `/api/uploads/{upload_id}/files/{file_id}` | Remove one file |
| `PATCH` | `/api/uploads/{upload_id}/order` | Reorder files: `{"file_ids": [...]}` |
| `GET` | `/api/uploads/{upload_id}/files/{file_id}/preview?page=1&width=900` | Real page thumbnail/render (PDF or image) |
| `DELETE` | `/api/uploads/{upload_id}` | Discard upload and its files |
| `POST` | `/api/jobs` | Start conversion: `{"upload_id", "tool", "options"}` |
| `GET` | `/api/jobs/{job_id}` | Status, progress, warnings, summary, outputs |
| `POST` | `/api/jobs/{job_id}/cancel` | Cancel an active job (terminates its worker) |
| `DELETE` | `/api/jobs/{job_id}` | Delete a finished job and its files |
| `GET` | `/api/jobs/{job_id}/download/{file_id}` | Download one output (attachment) |
| `GET` | `/api/jobs/{job_id}/download-zip` | Download all outputs as one ZIP |

Example with `curl`:

```bash
# Upload
curl -s -F tool=merge-pdf -F files=@a.pdf -F files=@b.pdf http://127.0.0.1:8000/api/uploads

# Create job (use the upload id from above)
curl -s -H 'Content-Type: application/json' \
  -d '{"upload_id":"<id>","tool":"merge-pdf","options":{}}' \
  http://127.0.0.1:8000/api/jobs

# Poll, then download
curl -s http://127.0.0.1:8000/api/jobs/<job_id>
curl -OJ http://127.0.0.1:8000/api/jobs/<job_id>/download/<file_id>
```

Tool-specific options are defined in the frontend field schemas (`frontend/src/lib/tools.ts`) and validated again on the backend. Uploads are bound to the tool that created them.

---

## Testing

```bash
# API integration tests: real uploads, worker processes, engines, downloads, ZIPs,
# validation errors, encryption/unlock, edit/sign, compare, OCR, Office round-trips
cd backend
.venv/bin/python -m pytest tests/test_api.py -q

# End-to-end conversion smoke runner (real fixtures, real engines)
.venv/bin/python tests/smoke_all.py

# A subset
.venv/bin/python tests/smoke_all.py merge-pdf pdf-to-word ocr-pdf

# Frontend typecheck and production build
cd frontend && npm run build
```

- `backend/tests/test_api.py` uses FastAPI `TestClient` with an isolated temporary data directory and exercises the complete HTTP workflow (23 tests at the time of writing).
- `backend/tests/smoke_all.py` generates fixtures with `backend/tests/fixtures.py` and runs conversions for every tool family, checking output signatures, page counts and key content.
- Tests expect the engines listed in **Requirements** to be installed on the test host.

---

## Security and privacy

- **File validation**: magic-byte checks for PDF, Office/zip containers, images, text and HTML; extension must match the tool and the real file type. Oversized uploads are rejected before storage.
- **Isolated workers**: each conversion runs in its own process with its own workspace. Worker arguments come from a JSON request file, never from shell strings. Timeouts and cancels kill the process group.
- **HTML/TXT safety**: Chromium runs with all network and local-file subresource requests blocked (`data:` URIs allowed). Uploaded HTML cannot read server files or call internal services.
- **Unlock consent**: Unlock PDF requires an explicit “I own or am authorised to modify this file” confirmation and rejects wrong passwords cleanly.
- **Privacy headers**: API responses send `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` and a restrictive `Permissions-Policy`.
- **Rate limiting**: per-IP token windows on API, upload and job scopes, with `Retry-After` on `429`. Enable `PFILE_TRUST_PROXY=1` only behind a trusted proxy.
- **Data lifecycle**: random storage IDs, no directory listing, path traversal checks, automatic deletion of job inputs/workspaces after processing, TTL sweeping of outputs/uploads, optional `DELETE` endpoints. Nothing is sent to third parties.
- **Signatures are electronic, not cryptographic certificate signatures**; Pfile adds a visible “Electronically signed” notice to the PDF and reports it as a warning.
- For public internet deployment, terminate TLS at a reverse proxy, set request body limits there as well, and keep `PFILE_DATA_DIR` on encrypted storage with a size quota.

---

## Known limits

- 37 tools are implemented. New ideas should be added to `backend/app/registry.py` and `backend/app/services/dispatch.py` at the same time, so the UI never advertises a tool without a handler.
- PDF → Word and PDF → PowerPoint are reconstructions, not pixel-perfect round trips. Scanned PDFs need OCR first (or use OCR PDF), because image-only pages contain no editable text.
- Office structural conversions intentionally simplify complex styling; they are editable rewrites, not clones.
- Charts in PowerPoint are summarised as editable data tables/text in PowerPoint → Word; PowerPoint → PDF and PowerPoint → Image preserve their visual appearance.
- PDF/A conversion uses Ghostscript and is verified for the PDF/A marker and visual similarity, but always validate archival compliance for regulated use.
- `PFILE_MAX_CONCURRENT_JOBS` bounds CPU/RAM use. LibreOffice and Chromium jobs are the heaviest; 2 concurrent jobs per container is a sensible default.
- One API process per data directory; the in-memory job registry is not shared across processes.
- Very large sheets are truncated with a warning in Excel → Word; very long documents are capped at 5000 typeset pages.

---

## Project layout

```
backend/
  app/
    api/            FastAPI routers (tools, uploads, jobs)
    services/       conversion handlers, one module per format family
    assets/fonts/   bundled Noto Sans + Noto Sans Devanagari (OFL)
    config.py errors.py engines.py fonts.py jobs.py middleware.py storage.py worker.py main.py
  tests/            API integration tests, smoke runner, fixture generator
frontend/
  src/
    components/     navbar, upload zone, live editor/signer, progress + result panels, preview modal
    pages/          home, tool workspace, session history, 404
    lib/            API client, tool catalogue + field schemas, theme, history, formatting
    context/        theme and live catalogue/engine availability
Dockerfile  docker-compose.yml  .dockerignore  .env.example  README.md
```

---

## Licences and credits

Pfile uses open-source engines and libraries: LibreOffice (MPL-2.0), PyMuPDF (AGPL-3.0 / commercial), pdf2docx (AGPL-3.0), Tesseract (Apache-2.0), Ghostscript (AGPL-3.0), Chromium/Playwright (BSD/Apache-2.0), qpdf (Apache-2.0), python-docx, python-pptx, openpyxl and Pillow. Review these licences before offering Pfile as a commercial service; in particular PyMuPDF, pdf2docx and Ghostscript are AGPL-licensed.
