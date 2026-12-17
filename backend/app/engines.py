"""Detection and wrappers for the external conversion engines.

Pfile never fakes a conversion. Each tool declares the engines it needs and the
API reports clearly when an engine is missing on the host.
"""
from __future__ import annotations

import glob
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from . import config
from .errors import ConversionError, EngineMissingError


def _first_existing(candidates: Iterable[Optional[str]]) -> Optional[str]:
    for candidate in candidates:
        if not candidate:
            continue
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def find_soffice() -> Optional[str]:
    return _first_existing(
        [
            os.getenv("SOFFICE_BIN"),
            shutil.which("soffice"),
            shutil.which("libreoffice"),
            "/Applications/LibreOffice.app/Contents/MacOS/soffice",
            str(config.PROJECT_ROOT / ".tools" / "LibreOffice.app" / "Contents" / "MacOS" / "soffice"),
            "/opt/homebrew/bin/soffice",
            "/usr/local/bin/soffice",
            "/usr/bin/libreoffice",
            "/usr/bin/soffice",
            "/snap/bin/libreoffice",
        ]
    )


def find_tesseract() -> Optional[str]:
    return _first_existing(
        [
            os.getenv("TESSERACT_BIN"),
            shutil.which("tesseract"),
            "/opt/homebrew/bin/tesseract",
            "/usr/local/bin/tesseract",
            "/usr/bin/tesseract",
        ]
    )


def find_ghostscript() -> Optional[str]:
    return _first_existing(
        [
            os.getenv("GHOSTSCRIPT_BIN"),
            shutil.which("gs"),
            "/opt/homebrew/bin/gs",
            "/usr/local/bin/gs",
            "/usr/bin/gs",
        ]
    )


def _chromium_executables() -> List[str]:
    patterns = [
        os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux/chrome"),
        os.path.expanduser("~/.cache/ms-playwright/chromium-*/chrome-linux64/chrome"),
        os.path.expanduser("~/Library/Caches/ms-playwright/chromium-*/chrome-mac*/Chromium.app/Contents/MacOS/Chromium"),
        os.path.expanduser("~/Library/Caches/ms-playwright/chromium-*/chrome-mac*/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
    ]
    env_path = os.getenv("PFILE_CHROMIUM_BIN")
    if env_path:
        patterns.insert(0, env_path)
    found: List[str] = []
    for pattern in patterns:
        found.extend(sorted(glob.glob(pattern)))
    return found


def find_chromium() -> Optional[str]:
    for path in _chromium_executables():
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


def find_engine(name: str) -> Optional[str]:
    return {
        "soffice": find_soffice,
        "tesseract": find_tesseract,
        "ghostscript": find_ghostscript,
        "chromium": find_chromium,
    }[name]()


def require_engines(names: Iterable[str]) -> None:
    for name in names:
        if not find_engine(name):
            raise EngineMissingError(
                {
                    "soffice": "LibreOffice",
                    "tesseract": "Tesseract OCR",
                    "ghostscript": "Ghostscript",
                    "chromium": "Chromium (Playwright)",
                }.get(name, name)
            )


def _version_line(cmd: List[str], timeout: int = 12) -> str:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        text = (proc.stdout or proc.stderr or "").strip()
        return text.splitlines()[0][:160] if text else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def engine_status() -> Dict[str, dict]:
    result: Dict[str, dict] = {}
    lo = find_soffice()
    result["soffice"] = {
        "label": "LibreOffice",
        "available": bool(lo),
        "path": lo,
        "version": _version_line([lo, "--version"]) if lo else "",
        "needed_for": "Office to PDF and slide rendering",
    }
    tess = find_tesseract()
    tess_langs: List[str] = []
    if tess:
        try:
            proc = subprocess.run([tess, "--list-langs"], capture_output=True, text=True, timeout=10)
            tess_langs = [
                line.strip()
                for line in (proc.stdout + "\n" + proc.stderr).splitlines()
                if line.strip() and "List of available" not in line and " " not in line.strip()
            ]
        except (OSError, subprocess.SubprocessError):
            pass
    result["tesseract"] = {
        "label": "Tesseract OCR",
        "available": bool(tess),
        "path": tess,
        "version": _version_line([tess, "--version"]) if tess else "",
        "languages": tess_langs,
        "needed_for": "OCR PDF",
    }
    gs = find_ghostscript()
    result["ghostscript"] = {
        "label": "Ghostscript",
        "available": bool(gs),
        "path": gs,
        "version": _version_line([gs, "--version"]) if gs else "",
        "needed_for": "Compress PDF and PDF/A",
    }
    chromium = find_chromium()
    playwright_ok = False
    try:
        import playwright  # noqa: F401

        playwright_ok = True
    except Exception:
        playwright_ok = False
    result["chromium"] = {
        "label": "Chromium",
        "available": bool(chromium and playwright_ok),
        "path": chromium,
        "version": "Playwright Chromium" if chromium else "",
        "needed_for": "HTML and TXT to PDF",
    }
    return result


def run_command(
    cmd: List[str],
    *,
    timeout: int = 120,
    cwd: Optional[Path] = None,
    env: Optional[dict] = None,
    what: str = "Conversion",
) -> subprocess.CompletedProcess:
    """Run an external engine and turn failures into clear ConversionErrors."""
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise ConversionError(
            f"{what} took longer than {timeout} seconds and was stopped. "
            "Try a smaller file or a lower quality setting.",
            "timeout",
        ) from exc
    except OSError as exc:
        raise ConversionError(f"Could not start {what}: {exc.strerror or exc}.", "engine_error") from exc
    return proc


def libreoffice_convert(
    input_path: Path,
    out_dir: Path,
    *,
    target: str = "pdf",
    convert_to: Optional[str] = None,
    timeout: Optional[int] = None,
    work_dir: Optional[Path] = None,
) -> Path:
    """Convert one file with a private LibreOffice profile and return the output."""
    soffice = find_soffice()
    if not soffice:
        raise EngineMissingError("LibreOffice")
    # Absolute paths are required: LibreOffice profiles are passed as file:// URIs.
    input_path = Path(input_path).resolve()
    out_dir = Path(out_dir).resolve()
    profile_parent = Path(work_dir).resolve() if work_dir else out_dir.parent.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    profile_parent.mkdir(parents=True, exist_ok=True)
    profile = Path(tempfile.mkdtemp(prefix="lo_profile_", dir=str(profile_parent)))
    try:
        cmd = [
            soffice,
            f"-env:UserInstallation={profile.as_uri()}",
            "--headless",
            "--nologo",
            "--nodefault",
            "--nofirststartwizard",
            "--norestore",
            "--nolockcheck",
            "--convert-to",
            convert_to or target,
            "--outdir",
            str(out_dir),
            str(input_path),
        ]
        proc = run_command(
            cmd,
            timeout=timeout or config.SOFFICE_TIMEOUT_SECONDS,
            what="LibreOffice",
        )
        expected = out_dir / f"{input_path.stem}.{target}"
        if not expected.is_file() or expected.stat().st_size == 0:
            detail = (proc.stderr or proc.stdout or "").strip().splitlines()
            tail = detail[-1][:200] if detail else "no output file was created"
            raise ConversionError(
                f"LibreOffice could not convert '{input_path.name}'. The file may be damaged, "
                f"password protected or use an unsupported feature ({tail}).",
                "engine_conversion_failed",
            )
        return expected
    finally:
        shutil.rmtree(profile, ignore_errors=True)
