"""Pfile FastAPI application entry point."""
from __future__ import annotations

import logging
import sys
import traceback
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import __version__, config
from .api import jobs as jobs_api
from .api import tools as tools_api
from .api import uploads as uploads_api
from .errors import PfileError
from .jobs import manager
from .middleware import SecurityMiddleware

logger = logging.getLogger("pfile")


@asynccontextmanager
async def lifespan(app: FastAPI):
    manager.startup_cleanup()
    logger.info("Pfile %s ready. Data dir: %s", __version__, config.DATA_DIR)
    try:
        yield
    finally:
        manager.shutdown()


def _error_response(status: int, code: str, message: str, details=None) -> JSONResponse:
    body = {"error": {"code": code, "message": message}}
    if details is not None:
        body["error"]["details"] = details
    return JSONResponse(status_code=status, content=body)


def create_app() -> FastAPI:
    app = FastAPI(
        title="Pfile API",
        description="Pfile — every file, every format, one powerful workspace.",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    # CORS is added last so it wraps the security middleware and error responses.
    app.add_middleware(SecurityMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.CORS_ORIGINS,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
        expose_headers=["Content-Disposition", "Retry-After"],
        max_age=600,
    )

    @app.exception_handler(PfileError)
    async def _pfile_error(_request: Request, exc: PfileError) -> JSONResponse:
        return _error_response(exc.status_code, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            {"field": ".".join(str(p) for p in err.get("loc", []) if p != "body"), "problem": err.get("msg", "")}
            for err in exc.errors()[:8]
        ]
        return _error_response(422, "invalid_request", "Some request details are missing or not valid.", details)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        messages = {404: "The requested resource was not found.", 405: "That method is not allowed here.", 413: "The request is too large."}
        codes = {404: "not_found", 405: "method_not_allowed", 413: "too_large"}
        message = messages.get(exc.status_code) or (exc.detail if isinstance(exc.detail, str) else "Request failed.")
        return _error_response(exc.status_code, codes.get(exc.status_code, "http_error"), message)

    @app.exception_handler(Exception)
    async def _unhandled(_request: Request, exc: Exception) -> JSONResponse:
        traceback.print_exc(file=sys.stderr)
        logger.error("Unhandled API error: %r", exc)
        return _error_response(500, "internal_error", "The server hit an unexpected problem. Try again in a moment.")

    app.include_router(tools_api.router)
    app.include_router(uploads_api.router)
    app.include_router(jobs_api.router)

    @app.get("/", include_in_schema=False)
    def root():
        if config.SERVE_FRONTEND and (config.FRONTEND_DIST / "index.html").is_file():
            return FileResponse(config.FRONTEND_DIST / "index.html", headers={"Cache-Control": "no-cache"})
        return {
            "name": "Pfile API",
            "version": __version__,
            "docs": "/api/docs",
            "frontend": "Run the Vite dev server on http://localhost:5173 or build it and set PFILE_SERVE_FRONTEND=1.",
        }

    if config.SERVE_FRONTEND and config.FRONTEND_DIST.is_dir():
        dist = config.FRONTEND_DIST.resolve()
        assets = dist / "assets"
        if assets.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def spa_fallback(full_path: str):
            if full_path.startswith("api/") or full_path == "api":
                return JSONResponse(status_code=404, content={"error": {"code": "not_found", "message": "API route not found."}})
            candidate = (dist / full_path).resolve()
            try:
                candidate.relative_to(dist)
                if full_path and candidate.is_file():
                    return FileResponse(candidate, headers={"Cache-Control": "public, max-age=3600"})
            except (ValueError, OSError):
                pass
            index = dist / "index.html"
            if index.is_file():
                return FileResponse(index, headers={"Cache-Control": "no-cache"})
            return JSONResponse(status_code=404, content={"error": {"code": "not_found", "message": "Frontend is not built."}})

    return app


app = create_app()
