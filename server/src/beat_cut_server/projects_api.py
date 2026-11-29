"""HTTP endpoints for projects. Handlers stay thin: the work is in projects.Projects,
which touches the disk or detects beats, so it runs in the thread pool."""

import json

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse

from .projects import Conflict, InvalidRequest, ProjectNotFound, Projects

MAX_JSON_BYTES = 1024 * 1024
TOO_LARGE_MESSAGE = "リクエストが大きすぎます"
NOT_FOUND_MESSAGE = "見つかりません"
NO_CACHE = {"Cache-Control": "no-cache"}
ERROR_STATUS: dict[type[Exception], int] = {
    ProjectNotFound: 404,
    InvalidRequest: 400,
    Conflict: 409,
}

router = APIRouter(prefix="/api/projects")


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
async def project_audio(project_id: str, request: Request) -> FileResponse:
    path = await run_in_threadpool(_projects(request).audio_file, project_id)
    return FileResponse(path, headers=NO_CACHE)


@router.get("/{project_id}/images/{name}")
async def project_image(project_id: str, name: str, request: Request) -> FileResponse:
    path = await run_in_threadpool(_projects(request).image_file, project_id, name)
    return FileResponse(path, headers=NO_CACHE)


@router.put("/{project_id}/script")
async def save_script(project_id: str, request: Request) -> dict[str, object]:
    body = await _read_json_body(request)
    version = await run_in_threadpool(
        _projects(request).save_script, project_id, body.get("script"), body.get("baseVersion")
    )
    return {"version": version}
