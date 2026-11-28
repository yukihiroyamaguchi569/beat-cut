"""HTTP layer: Origin check, upload handling, and the /api/beats endpoint."""

import os
import tempfile
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from starlette.datastructures import UploadFile

from .beats import AudioDecodeError, BeatResult, detect_beats

DEFAULT_ALLOWED_ORIGINS = frozenset({"http://localhost:5173", "http://127.0.0.1:5173"})
DEFAULT_MAX_UPLOAD_BYTES = 100 * 1024 * 1024
# Room for multipart boundaries and part headers on top of the file itself.
MULTIPART_OVERHEAD_BYTES = 64 * 1024
CHUNK_BYTES = 1024 * 1024
TOO_LARGE_MESSAGE = "ファイルが大きすぎます"

Detector = Callable[[Path], BeatResult]


def parse_allowed_origins(raw: str | None) -> frozenset[str]:
    """Parse a comma-separated origin list; fall back to the defaults when unset or blank."""
    if raw is None:
        return DEFAULT_ALLOWED_ORIGINS
    origins = frozenset(part.strip() for part in raw.split(",") if part.strip())
    return origins or DEFAULT_ALLOWED_ORIGINS


def _check_declared_length(request: Request, max_bytes: int) -> None:
    """Reject oversized bodies before the multipart form is parsed.

    Content-Length is required so the body size is bounded up front: the server
    enforces the declared length, and browsers always send it for FormData.
    """
    declared = request.headers.get("content-length")
    if declared is None:
        raise HTTPException(411, "Content-Length が必要です")
    if int(declared) > max_bytes + MULTIPART_OVERHEAD_BYTES:
        raise HTTPException(413, TOO_LARGE_MESSAGE)


async def _save_upload(upload: UploadFile, max_bytes: int) -> Path:
    """Copy the upload to a named temp file and return its path. The caller deletes it."""
    fd, name = tempfile.mkstemp(prefix="beat-cut-")
    path = Path(name)
    try:
        total = 0
        with os.fdopen(fd, "wb") as out:
            while chunk := await upload.read(CHUNK_BYTES):
                total += len(chunk)
                if total > max_bytes:
                    raise HTTPException(413, TOO_LARGE_MESSAGE)
                out.write(chunk)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return path


def create_app(
    detect: Detector = detect_beats,
    allowed_origins: frozenset[str] | None = None,
    max_upload_bytes: int = DEFAULT_MAX_UPLOAD_BYTES,
) -> FastAPI:
    origins = (
        allowed_origins
        if allowed_origins is not None
        else parse_allowed_origins(os.environ.get("BEAT_CUT_ALLOWED_ORIGINS"))
    )
    app = FastAPI(title="beat-cut server")

    @app.middleware("http")
    async def check_origin(request: Request, call_next):
        if request.url.path.startswith("/api/") and request.headers.get("origin") not in origins:
            return JSONResponse(status_code=403, content={"detail": "許可されていない Origin です"})
        return await call_next(request)

    @app.post("/api/beats")
    async def beats(request: Request) -> JSONResponse:
        _check_declared_length(request, max_upload_bytes)
        async with request.form() as form:
            upload = form.get("audio")
            if not isinstance(upload, UploadFile):
                raise HTTPException(400, "audio フィールドに曲のファイルを入れてください")
            path = await _save_upload(upload, max_upload_bytes)

        try:
            if path.stat().st_size == 0:
                raise HTTPException(400, "ファイルが空です")
            result = await run_in_threadpool(detect, path)
        except AudioDecodeError as error:
            raise HTTPException(400, str(error)) from error
        finally:
            path.unlink(missing_ok=True)
        return JSONResponse(asdict(result))

    return app
