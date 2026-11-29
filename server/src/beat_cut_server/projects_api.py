"""HTTP endpoints for projects. Handlers stay thin: the work is in projects.Projects,
which touches the disk or detects beats, so it runs in the thread pool."""

import json
import mimetypes
import os

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response
from starlette.types import Receive, Scope, Send

from .projects import (
    Conflict,
    InvalidRequest,
    OpenedFile,
    ProjectNotFound,
    Projects,
    WriteFailed,
)
from .safe_text import unencodable_message

MAX_JSON_BYTES = 1024 * 1024
TOO_LARGE_MESSAGE = "リクエストが大きすぎます"
NOT_FOUND_MESSAGE = "見つかりません"
NO_CACHE = {"Cache-Control": "no-cache"}
CHUNK_BYTES = 256 * 1024
ERROR_STATUS: dict[type[Exception], int] = {
    ProjectNotFound: 404,
    InvalidRequest: 400,
    Conflict: 409,
    WriteFailed: 500,
}

router = APIRouter(prefix="/api/projects")


class DescriptorResponse(Response):
    """Stream an already opened, already checked file, then close its descriptor.

    Sends at most `size` bytes (the declared Content-Length). A file that shrinks while it
    is sent ends the response early and the client sees a short download.
    No Range support on purpose: the web client downloads the whole file and plays it
    from a blob URL.
    """

    def __init__(self, fd: int, size: int, media_type: str) -> None:
        super().__init__(media_type=media_type, headers={**NO_CACHE, "Content-Length": str(size)})
        self.fd = fd
        self.size = size

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await send({"type": "http.response.start", "status": 200, "headers": self.raw_headers})
            remaining = self.size
            while remaining > 0:
                chunk = await run_in_threadpool(os.read, self.fd, min(CHUNK_BYTES, remaining))
                if not chunk:
                    break  # shrank meanwhile
                remaining -= len(chunk)
                await send({"type": "http.response.body", "body": chunk, "more_body": True})
            await send({"type": "http.response.body", "body": b""})
        finally:
            os.close(self.fd)


def _respond(opened: OpenedFile) -> DescriptorResponse:
    media_type = mimetypes.guess_type(opened.name)[0] or "application/octet-stream"
    return DescriptorResponse(opened.fd, opened.size, media_type=media_type)


def _projects(request: Request) -> Projects:
    projects: Projects = request.app.state.projects
    return projects


async def _read_json_body(request: Request) -> dict[str, object]:
    """The request's JSON object, read with a size cap."""
    declared = request.headers.get("content-length")
    if declared is not None and (not declared.isdigit() or int(declared) > MAX_JSON_BYTES):
        raise HTTPException(413, TOO_LARGE_MESSAGE)
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_JSON_BYTES:
            raise HTTPException(413, TOO_LARGE_MESSAGE)
    try:
        data = json.loads(body)
    except (ValueError, RecursionError) as error:
        raise HTTPException(400, "リクエストが JSON として読めません") from error
    if not isinstance(data, dict):
        raise HTTPException(400, "リクエストは JSON のオブジェクトにしてください")
    unencodable = unencodable_message(data)
    if unencodable is not None:
        raise HTTPException(400, unencodable)
    return data


async def _project_error(_: Request, error: Exception) -> JSONResponse:
    status = ERROR_STATUS[type(error)]
    detail = NOT_FOUND_MESSAGE if isinstance(error, ProjectNotFound) else str(error)
    return JSONResponse(status_code=status, content={"detail": detail})


def add_project_routes(app: FastAPI, projects: Projects) -> None:
    app.state.projects = projects
    for error_type in ERROR_STATUS:
        app.add_exception_handler(error_type, _project_error)
    app.include_router(router)


@router.post("/open")
async def open_project(request: Request) -> dict[str, object]:
    body = await _read_json_body(request)
    return await run_in_threadpool(_projects(request).open, body.get("path"))


@router.post("")
async def create_project(request: Request) -> dict[str, object]:
    body = await _read_json_body(request)
    id_ = await run_in_threadpool(
        _projects(request).create, body.get("path"), body.get("audio"), body.get("images")
    )
    return {"id": id_}


@router.get("")
async def recent_projects(request: Request) -> list[dict[str, object]]:
    return await run_in_threadpool(_projects(request).recent)


@router.get("/{project_id}")
async def project_detail(project_id: str, request: Request) -> dict[str, object]:
    return await run_in_threadpool(_projects(request).detail, project_id)


@router.get("/{project_id}/version")
async def project_version(project_id: str, request: Request) -> dict[str, object]:
    return {"version": await run_in_threadpool(_projects(request).version, project_id)}


@router.get("/{project_id}/audio")
async def project_audio(project_id: str, request: Request) -> Response:
    return _respond(await run_in_threadpool(_projects(request).open_audio, project_id))


@router.get("/{project_id}/images/{name}")
async def project_image(project_id: str, name: str, request: Request) -> Response:
    return _respond(await run_in_threadpool(_projects(request).open_image, project_id, name))


@router.put("/{project_id}/script")
async def save_script(project_id: str, request: Request) -> dict[str, object]:
    body = await _read_json_body(request)
    version = await run_in_threadpool(
        _projects(request).save_script, project_id, body.get("script"), body.get("baseVersion")
    )
    return {"version": version}
