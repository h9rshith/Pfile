"""Small, dependency-free helpers shared across Pfile."""
from __future__ import annotations

import json
import os
import re
import unicodedata
from pathlib import Path
from typing import Any, Iterable, List, Optional

from .errors import ConversionError

_UNSAFE_FILENAME = re.compile(r"[\x00-\x1f\x7f<>:\"/\\|?*]+")
_MULTI_SPACE = re.compile(r"\s+")
_SAFE_ID = re.compile(r"^[a-f0-9]{32}$")


def sanitize_filename(name: str, fallback: str = "file", max_length: int = 180) -> str:
    """Return a display-safe base name (no path, no control characters)."""
    name = unicodedata.normalize("NFC", name or "")
    name = name.replace("\\", "/").split("/")[-1]
    name = _UNSAFE_FILENAME.sub("_", name)
    name = _MULTI_SPACE.sub(" ", name).strip(" .")
    if not name or name in {".", ".."}:
        name = fallback
    if len(name) > max_length:
        stem, dot, ext = name.rpartition(".")
        if dot and len(ext) <= 12:
            keep = max_length - len(ext) - 1
            name = f"{stem[:keep]}.{ext}"
        else:
            name = name[:max_length]
    return name


def safe_stem(name: str, fallback: str = "document") -> str:
    stem = Path(sanitize_filename(name, fallback)).stem.strip(" ._-") or fallback
    return stem[:120]


def is_safe_id(value: str) -> bool:
    return bool(_SAFE_ID.fullmatch(value or ""))



def unique_filename(existing: Iterable[str], desired: str) -> str:
    """Return a file name that does not collide with names in *existing*."""
    used = {n.lower() for n in existing}
    candidate = sanitize_filename(desired, "output")
    if candidate.lower() not in used:
        return candidate
    path = Path(candidate)
    counter = 2
    while True:
        trial = f"{path.stem} ({counter}){path.suffix}"
        if trial.lower() not in used:
            return trial
        counter += 1


def atomic_write_json(path: Path, data: Any) -> None:
    """Write JSON through a temp file + rename so readers never see half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False)
    os.replace(tmp, path)


def read_json(path: Path, default: Any = None) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def parse_page_spec(spec: Any, page_count: int, *, allow_empty: bool = True) -> List[int]:
    """Parse a 1-based page selection like ``1-3, 5, 8`` into 0-based indices.

    Raises ConversionError with a clear message for invalid input.
    """
    text = str(spec or "").strip()
    if not text:
        if allow_empty:
            return list(range(page_count))
        raise ConversionError("Enter at least one page or page range.", "invalid_pages")

    if page_count < 1:
        raise ConversionError("The document has no pages.", "empty_document")

    pages: List[int] = []
    for token in re.split(r"\s*,\s*", text):
        if not token:
            continue
        match = re.fullmatch(r"(\d+)\s*-\s*(\d+)", token)
        if match:
            start, end = int(match.group(1)), int(match.group(2))
            if start > end:
                raise ConversionError(
                    f"Page range '{token}' is backwards. Use a smaller number first.",
                    "invalid_pages",
                )
            if start < 1 or end > page_count:
                raise ConversionError(
                    f"Page range '{token}' is outside this document (1-{page_count}).",
                    "invalid_pages",
                )
            pages.extend(range(start - 1, end))
            continue
        if not token.isdigit():
            raise ConversionError(
                f"'{token}' is not a valid page number or range. Use a format like 1-3, 5.",
                "invalid_pages",
            )
        number = int(token)
        if number < 1 or number > page_count:
            raise ConversionError(
                f"Page {number} is outside this document (1-{page_count}).",
                "invalid_pages",
            )
        if number - 1 not in pages:
            pages.append(number - 1)
    if not pages:
        raise ConversionError("Enter at least one page or page range.", "invalid_pages")
    return pages


def parse_order(spec: Any, page_count: int) -> List[int]:
    """Parse the new page order for Organize PDF. Duplicates are allowed."""
    text = str(spec or "").strip()
    if not text:
        raise ConversionError(
            "Enter the new page order, for example 3, 1, 2.", "invalid_order"
        )
    order: List[int] = []
    for token in re.split(r"\s*,\s*", text):
        if not token:
            continue
        if not token.isdigit():
            raise ConversionError(
                f"'{token}' is not a page number. Use a comma-separated order like 3, 1, 2.",
                "invalid_order",
            )
        number = int(token)
        if number < 1 or number > page_count:
            raise ConversionError(
                f"Page {number} is outside this document (1-{page_count}).", "invalid_order"
            )
        order.append(number - 1)
    if not order:
        raise ConversionError("Enter at least one page number.", "invalid_order")
    if len(order) > page_count * 20:
        raise ConversionError("The page order is too long.", "invalid_order")
    return order


def as_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    if isinstance(value, (int, float)):
        return bool(value)
    return default


def as_float(value: Any, default: float, minimum: Optional[float] = None, maximum: Optional[float] = None) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = default
    if minimum is not None:
        number = max(minimum, number)
    if maximum is not None:
        number = min(maximum, number)
    return number


def as_int(value: Any, default: int, minimum: Optional[int] = None, maximum: Optional[int] = None) -> int:
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        number = default
    if minimum is not None:
        number = max(minimum, number)
    if maximum is not None:
        number = min(maximum, number)
    return number



def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))
