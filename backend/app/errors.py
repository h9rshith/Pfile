"""Shared error types used by the API and the conversion worker."""
from __future__ import annotations

from typing import Any, Optional


class PfileError(Exception):
    """An error that is safe to show to the API client."""

    def __init__(
        self,
        message: str,
        code: str = "bad_request",
        status_code: int = 400,
        details: Optional[Any] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details


class ConversionError(Exception):
    """A conversion failed for a reason the user can act on."""

    def __init__(self, message: str, code: str = "conversion_failed") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class EngineMissingError(ConversionError):
    """A required external engine is not installed."""

    def __init__(self, engine: str) -> None:
        super().__init__(
            f"The {engine} engine is not installed on this server. "
            "Install it and restart Pfile to use this tool.",
            code="engine_missing",
        )
        self.engine = engine
