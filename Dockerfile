# syntax=docker/dockerfile:1.7
# Pfile — production image: built React frontend served by FastAPI, with real
# conversion engines (LibreOffice, MuPDF/pdf2docx, Tesseract OCR, Ghostscript,
# Chromium through Playwright and qpdf).

# ── Stage 1: build the frontend ──────────────────────────────────────────────
FROM node:20-bookworm-slim AS frontend-build
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ── Stage 2: runtime with all conversion engines ─────────────────────────────
FROM python:3.11-slim-bookworm AS runtime

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    PFILE_CHROMIUM_BIN=/usr/local/bin/pfile-chromium \
    PFILE_DATA_DIR=/data \
    PFILE_SERVE_FRONTEND=1

# LibreOffice (Office → PDF and structural conversions), Tesseract + language
# packs for OCR, Ghostscript + qpdf for compression/PDF-A/repair, CJK and
# metric-compatible fonts for faithful Office/HTML rendering.
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates \
        libreoffice-writer \
        libreoffice-calc \
        libreoffice-impress \
        tesseract-ocr \
        tesseract-ocr-eng \
        tesseract-ocr-hin \
        tesseract-ocr-spa \
        tesseract-ocr-fra \
        tesseract-ocr-deu \
        tesseract-ocr-ara \
        tesseract-ocr-rus \
        tesseract-ocr-por \
        tesseract-ocr-osd \
        ghostscript \
        qpdf \
        fontconfig \
        fonts-liberation \
        fonts-dejavu-core \
        fonts-crosextra-caladea \
        fonts-crosextra-carlito \
        fonts-noto-core \
        fonts-noto-cjk \
        fonts-noto-color-emoji \
    && rm -rf /var/lib/apt/lists/* \
    && fc-cache -f

WORKDIR /app/backend

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && python -m playwright install --with-deps chromium \
    && chmod -R a+rX /ms-playwright \
    && CHROME_BIN="$(find /ms-playwright -path '*/chrome-linux*/chrome' -type f | head -n 1)" \
    && test -n "$CHROME_BIN" \
    && ln -sf "$CHROME_BIN" /usr/local/bin/pfile-chromium

COPY backend/ ./
COPY --from=frontend-build /build/frontend/dist /app/frontend/dist

RUN useradd --create-home --shell /usr/sbin/nologin pfile \
    && mkdir -p /data \
    && chown -R pfile:pfile /data /app

USER pfile
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
    CMD ["sh", "-c", "PORT=${PORT:-8000} exec python -c \"import os, sys, urllib.request; port = os.environ.get('PORT', '8000'); sys.exit(0 if urllib.request.urlopen(f'http://127.0.0.1:{port}/api/health', timeout=4).status == 200 else 1)\""]

# Job state and the worker supervisor live in this process, so run one worker.
# Scale by running more containers/replicas, each with its own /data volume.
# The port defaults to 8000 locally and uses Render's PORT variable when set.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --proxy-headers"]
