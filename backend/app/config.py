"""Central configuration for Pfile.

All values can be overridden with environment variables (see .env.example).
Paths are resolved from the repository layout so the app works from any cwd.
"""
from __future__ import annotations

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent


def _load_dotenv() -> None:
    """Load simple KEY=VALUE pairs from the project .env without overriding env."""
    env_file = PROJECT_ROOT / ".env"
    if not env_file.is_file():
        return
    try:
        for raw in env_file.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    except OSError:
        pass


_load_dotenv()


def _int_env(name: str, default: int, minimum: int = 1) -> int:
    try:
        return max(minimum, int(os.getenv(name, str(default))))
    except (TypeError, ValueError):
        return default


APP_DIR = Path(__file__).resolve().parent
ASSETS_DIR = APP_DIR / "assets"
FONT_DIR = ASSETS_DIR / "fonts"

DATA_DIR = Path(os.getenv("PFILE_DATA_DIR", str(BACKEND_DIR / "data"))).resolve()
UPLOAD_DIR = DATA_DIR / "uploads"
JOB_DIR = DATA_DIR / "jobs"
TMP_DIR = DATA_DIR / "tmp"

FRONTEND_DIST = Path(
    os.getenv("PFILE_FRONTEND_DIST", str(PROJECT_ROOT / "frontend" / "dist"))
).resolve()
SERVE_FRONTEND = os.getenv("PFILE_SERVE_FRONTEND", "0").lower() in ("1", "true", "yes")

MAX_FILE_SIZE = _int_env("PFILE_MAX_FILE_SIZE_MB", 100) * 1024 * 1024
MAX_FILES = _int_env("PFILE_MAX_FILES", 20)
MAX_FILES = min(MAX_FILES, 50)

MAX_CONCURRENT_JOBS = _int_env("PFILE_MAX_CONCURRENT_JOBS", 2)
JOB_TTL_SECONDS = _int_env("PFILE_JOB_TTL_SECONDS", 3600, 60)
UPLOAD_TTL_SECONDS = _int_env("PFILE_UPLOAD_TTL_SECONDS", 7200, 60)
JOB_TIMEOUT_SECONDS = _int_env("PFILE_JOB_TIMEOUT_SECONDS", 900, 30)
SOFFICE_TIMEOUT_SECONDS = _int_env("PFILE_SOFFICE_TIMEOUT_SECONDS", 180, 30)

RATE_LIMIT_API = _int_env("PFILE_RATE_LIMIT_API", 240)
RATE_LIMIT_UPLOAD = _int_env("PFILE_RATE_LIMIT_UPLOAD", 60)
RATE_LIMIT_JOBS = _int_env("PFILE_RATE_LIMIT_JOBS", 30)
TRUST_PROXY = os.getenv("PFILE_TRUST_PROXY", "0").lower() in ("1", "true", "yes")

CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "PFILE_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]

# Options (annotation image data, signatures) may contain base64 assets.
MAX_OPTIONS_BYTES = _int_env("PFILE_MAX_OPTIONS_KB", 12 * 1024) * 1024

INPUT_DIRNAME = "input"
OUTPUT_DIRNAME = "output"
WORK_DIRNAME = "work"
