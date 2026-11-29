"""HTTP layer: Origin check, upload handling, and the /api/beats, /api/export and
/api/projects endpoints."""

import os
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse
from starlette.datastructures import FormData, UploadFile
from starlette.types import Receive, Scope, Send

from .beats import AudioDecodeError, BeatResult, detect_beats
from .export import (
    MAX_IMAGES,
    ExportError,
    ExportPlan,
    PlanError,
    Runner,
    build_ffmpeg_args,
    parse_plan,
    run_ffmpeg,
)
from .projects import Clock, Projects, default_data_dir, utc_now
from .projects_api import add_project_routes

DEFAULT_ALLOWED_ORIGINS = frozenset({"http://localhost:5173", "http://127.0.0.1:5173"})
DEFAULT_MAX_UPLOAD_BYTES = 100 * 1024 * 1024
# Room for multipart boundaries and part headers on top of the file itself.
MULTIPART_OVERHEAD_BYTES = 64 * 1024
CHUNK_BYTES = 1024 * 1024
DEFAULT_MAX_EXPORT_BYTES = 500 * 1024 * 1024
DEFAULT_EXPORT_TIMEOUT_SECONDS = 600.0
TOO_LARGE_MESSAGE = "ファイルが大きすぎます"
EXPORT_FILENAME = "beat-cut.mp4"

Detector = Callable[[Path], BeatResult]


class TempDirFileResponse(FileResponse):
    """Stream a file, then remove its temp directory even if sending fails midway."""

    def __init__(self, path: Path, work_dir: Path, **kwargs) -> None:
        super().__init__(path, **kwargs)
        self.work_dir = work_dir

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            shutil.rmtree(self.work_dir, ignore_errors=True)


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


async def _copy_upload(upload: UploadFile, dest: Path, budget: int, label: str) -> int:
    """Copy the upload to dest and return its size. Raises 413 once budget is exceeded."""
    total = 0
    with dest.open("wb") as out:
        while chunk := await upload.read(CHUNK_BYTES):
            total += len(chunk)
            if total > budget:
                raise HTTPException(413, TOO_LARGE_MESSAGE)
            out.write(chunk)
    if total == 0:
        raise HTTPException(400, f"{label}が空です")
    return total


def _read_export_form(form: FormData) -> tuple[UploadFile, list[UploadFile], ExportPlan]:
    """Check the export form's fields and the plan, without touching the disk."""
    audios = form.getlist("audio")
    audio = audios[0] if len(audios) == 1 else None
    if not isinstance(audio, UploadFile):
        raise HTTPException(400, "audio フィールドに曲のファイルを 1 つ入れてください")
    fields = form.getlist("images")
    images = [field for field in fields if isinstance(field, UploadFile)]
    if not images or len(images) != len(fields):
        raise HTTPException(400, "images フィールドに画像のファイルを入れてください")
    if len(images) > MAX_IMAGES:
        raise HTTPException(400, f"画像は {MAX_IMAGES} 枚までです")
    raw_plan = form.get("plan")
    if not isinstance(raw_plan, str):
        raise HTTPException(400, "plan フィールドにカット表の JSON を入れてください")
    try:
        plan = parse_plan(raw_plan, image_count=len(images))
    except PlanError as error:
        raise HTTPException(400, str(error)) from error
    return audio, images, plan


async def _save_export_inputs(
    audio: UploadFile, images: list[UploadFile], work_dir: Path, max_bytes: int
) -> tuple[Path, list[Path]]:
    """Save uploads under generated names; the client's filenames never reach a path."""
    audio_path = work_dir / "audio"
    budget = max_bytes - await _copy_upload(audio, audio_path, max_bytes, "曲のファイル")
    image_paths = []
    for index, image in enumerate(images):
        path = work_dir / f"image-{index:03d}"
        budget -= await _copy_upload(image, path, budget, f"{index + 1} 枚目の画像")
        image_paths.append(path)
    return audio_path, image_paths


def create_app(  # noqa: PLR0913 -- each argument is an injectable boundary or limit
    detect: Detector = detect_beats,
    allowed_origins: frozenset[str] | None = None,
    max_upload_bytes: int = DEFAULT_MAX_UPLOAD_BYTES,
    *,
    run_export: Runner = run_ffmpeg,
    max_export_bytes: int = DEFAULT_MAX_EXPORT_BYTES,
    export_timeout: float = DEFAULT_EXPORT_TIMEOUT_SECONDS,
    data_dir: Path | None = None,
    clock: Clock = utc_now,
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

    @app.post("/api/export")
    async def export(request: Request) -> FileResponse:
        _check_declared_length(request, max_export_bytes)
        work_dir = Path(tempfile.mkdtemp(prefix="beat-cut-export-"))
        try:
            # audio + MAX_IMAGES + 1, so one image too many gets our own message
            async with request.form(max_files=MAX_IMAGES + 2) as form:
                audio, images, plan = _read_export_form(form)
                audio_path, image_paths = await _save_export_inputs(
                    audio, images, work_dir, max_export_bytes
                )
            output_path = work_dir / "output.mp4"
            args = build_ffmpeg_args(plan, audio_path, image_paths, output_path)
            try:
                await run_in_threadpool(run_export, args, export_timeout)
            except ExportError as error:
                raise HTTPException(500, str(error)) from error
        except BaseException:
            shutil.rmtree(work_dir, ignore_errors=True)
            raise
        # streamed from disk so a long video is never held in memory; the
        # response removes work_dir once it is sent
        return TempDirFileResponse(
            output_path, work_dir, media_type="video/mp4", filename=EXPORT_FILENAME
        )

    add_project_routes(app, Projects(data_dir or default_data_dir(), detect, clock))
    return app
