"""Font inventory, missing-font detection and bundled font paths.

LibreOffice substitutes fonts that are not installed. Pfile detects those
substitutions before converting and tells the user instead of hiding the risk.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
import zipfile
from functools import lru_cache
from pathlib import Path
from typing import List, Set

from fontTools.ttLib import TTCollection, TTFont

from . import config

FONT_REGULAR = config.FONT_DIR / "NotoSans-Regular.ttf"
FONT_BOLD = config.FONT_DIR / "NotoSans-Bold.ttf"
FONT_DEVA = config.FONT_DIR / "NotoSansDevanagari-Regular.ttf"
FONT_DEVA_BOLD = config.FONT_DIR / "NotoSansDevanagari-Bold.ttf"

# Office font names that map to freely available metric-compatible fonts.
_ALIASES = {
    "calibri": {"carlito"},
    "cambria": {"caladea"},
    "arial": {"liberation sans", "arial"},
    "times new roman": {"liberation serif", "times new roman"},
    "courier new": {"liberation mono", "courier new"},
    "helvetica": {"helvetica", "arial", "liberation sans"},
}

_FONT_DIRS = [
    "/System/Library/Fonts",
    "/Library/Fonts",
    os.path.expanduser("~/Library/Fonts"),
    "/usr/share/fonts",
    "/usr/local/share/fonts",
    os.path.expanduser("~/.fonts"),
    "/opt/homebrew/share/fonts",
]


def _fc_list_families() -> Set[str]:
    if not shutil.which("fc-list"):
        return set()
    try:
        proc = subprocess.run(["fc-list", ":", "family"], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return set()
    families: Set[str] = set()
    for line in proc.stdout.splitlines():
        for part in line.split(","):
            name = part.strip()
            if name:
                families.add(name.lower())
    return families


def _font_names_from_file(path: Path) -> Set[str]:
    names: Set[str] = set()
    collection = None
    single = None
    try:
        if path.suffix.lower() in (".ttc", ".otc"):
            collection = TTCollection(str(path), lazy=True)
            fonts = collection.fonts
        else:
            single = TTFont(str(path), lazy=True, fontNumber=0)
            fonts = [single]
        for font in fonts[:24]:
            name_table = font["name"]
            for record in name_table.names:
                if record.nameID in (1, 4, 16):
                    try:
                        value = record.toUnicode().strip()
                    except Exception:
                        continue
                    if value:
                        names.add(value.lower())
                        # "Arial Bold" style full names also add the family prefix.
                        for suffix in (" bold", " italic", " regular", " light", " medium", " semibold", " black"):
                            if value.lower().endswith(suffix):
                                names.add(value[: -len(suffix)].strip().lower())
    except Exception:
        return set()
    finally:
        try:
            if collection is not None:
                collection.close()
            elif single is not None:
                single.close()
        except Exception:
            pass
    return names


def _scan_directories() -> Set[str]:
    families: Set[str] = set()
    seen = 0
    for root in _FONT_DIRS:
        if not os.path.isdir(root):
            continue
        for base, _dirs, files in os.walk(root):
            for filename in files:
                if not filename.lower().endswith((".ttf", ".otf", ".ttc", ".otc")):
                    continue
                seen += 1
                if seen > 4000:
                    return families
                families |= _font_names_from_file(Path(base) / filename)
    return families


@lru_cache(maxsize=1)
def installed_font_families() -> Set[str]:
    cached = _read_cache()
    if cached is not None:
        return cached
    families = _fc_list_families()
    if len(families) < 20:
        families |= _scan_directories()
    _write_cache(families)
    return families


def _cache_path() -> Path:
    return config.DATA_DIR / "font_cache.json"


def _read_cache() -> Set[str] | None:
    try:
        data = json.loads(_cache_path().read_text(encoding="utf-8"))
        if time.time() - float(data.get("created", 0)) < 7 * 86400:
            return set(data.get("families", []))
    except (OSError, ValueError, TypeError):
        pass
    return None


def _write_cache(families: Set[str]) -> None:
    try:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        _cache_path().write_text(
            json.dumps({"created": time.time(), "families": sorted(families)}), encoding="utf-8"
        )
    except OSError:
        pass


def is_available(font: str, families: Set[str]) -> bool:
    key = font.strip().lower()
    if not key:
        return True
    if key in families:
        return True
    aliases = _ALIASES.get(key, set())
    if any(alias in families for alias in aliases):
        return True
    # Accept a family if any installed name starts with "family " (e.g. weights).
    return any(name.startswith(key + " ") for name in families)


def _referenced_fonts(path: Path, ext: str) -> Set[str]:
    fonts: Set[str] = set()
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            if ext == "docx":
                targets = [n for n in names if n == "word/document.xml" or n == "word/styles.xml" or re.match(r"word/(header|footer|footnotes|endnotes)\d*\.xml$", n)]
                pattern = re.compile(r'w:(?:ascii|hAnsi|eastAsia|cs)="([^"]+)"')
            elif ext == "pptx":
                targets = [n for n in names if n == "ppt/theme/theme1.xml" or re.match(r"ppt/(slides|slideMasters|slideLayouts|notesSlides)/[^/]+\.xml$", n)]
                pattern = re.compile(r'typeface="([^"]+)"')
            elif ext == "xlsx":
                targets = [n for n in names if n == "xl/styles.xml" or n == "xl/theme/theme1.xml"]
                pattern = re.compile(r'<a:latin typeface="([^"]+)"|<name val="([^"]+)"')
            elif ext in ("odt", "odp", "ods"):
                targets = [n for n in names if n == "styles.xml" or n == "content.xml"]
                pattern = re.compile(r'fo:font-family="([^"]+)"|style:font-name(?:-asian|-complex)?="([^"]+)"')
            else:
                return fonts
            for target in targets:
                text = archive.read(target).decode("utf-8", errors="ignore")
                for match in pattern.finditer(text):
                    value = next((g for g in match.groups() if g), "")
                    value = value.strip().strip("'\"")
                    if not value or value.startswith("+") or value.startswith("-"):
                        continue
                    if ext in ("odt", "odp", "ods") and value in ("Normal", "Heading", "Index", "Footer", "Header"):
                        continue
                    fonts.add(value)
    except (OSError, zipfile.BadZipFile, KeyError):
        return set()
    return fonts


def missing_fonts(path: Path, ext: str) -> List[str]:
    """Return font families referenced by an Office file that are not installed."""
    ext = ext.lower().lstrip(".")
    if ext in ("doc", "xls", "ppt"):
        # Legacy binary formats are not introspected. The engine still substitutes.
        return []
    referenced = _referenced_fonts(path, ext)
    if not referenced:
        return []
    families = installed_font_families()
    missing = sorted({font for font in referenced if not is_available(font, families)}, key=str.lower)
    return missing


def warn_missing_fonts(ctx, path: Path, ext: str) -> List[str]:
    missing = missing_fonts(path, ext)
    if missing:
        shown = ", ".join(missing[:8]) + ("…" if len(missing) > 8 else "")
        ctx.warn(
            "fonts_substituted",
            f"These fonts are not installed on the server: {shown}. LibreOffice will substitute "
            "them, so glyph shapes, spacing and line breaks can move slightly. Install the fonts "
            "or embed them for exact fidelity.",
        )
    return missing

