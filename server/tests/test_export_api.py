import asyncio
import json
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from beat_cut_server.app import (
    DEFAULT_ALLOWED_ORIGINS,
    MULTIPART_OVERHEAD_BYTES,
    TempDirFileResponse,
    create_app,
)
from beat_cut_server.export import MAX_IMAGES, ExportError

GOOD_ORIGIN = "http://localhost:5173"
FAKE_MP4 = b"fake mp4 bytes"
PLAN = {"fps": 30, "leadFrames": 2, "cuts": [{"imageIndex": 1, "frameCount": 3}]}


class FakeRunner:
    """Records FFmpeg calls; writes a fake MP4 or raises, and snapshots the work dir."""

    def __init__(self, error: Exception | None = None, write_output: bool = True):
        self.error = error
        self.write_output = write_output
        self.calls: list[tuple[list[str], float]] = []
        self.work_files: list[str] = []

    def __call__(self, args: list[str], timeout: float) -> None:
        self.calls.append((args, timeout))
        output = Path(args[-1])
        self.work_files = sorted(p.name for p in output.parent.iterdir())
        if self.write_output:
            output.write_bytes(FAKE_MP4)
        if self.error is not None:
            raise self.error


@pytest.fixture
def temp_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    directory = tmp_path / "server-tmp"
    directory.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(directory))
    return directory


def make_client(runner, **kwargs) -> TestClient:
    return TestClient(
        create_app(
            detect=lambda path: pytest.fail("detect must not run"),
            allowed_origins=DEFAULT_ALLOWED_ORIGINS,
            run_export=runner,
            **kwargs,
        ),
        raise_server_exceptions=False,
    )


def post_export(  # noqa: PLR0913 -- test helper with independent overrides
    client: TestClient,
    *,
    plan: object = PLAN,
    images: list[tuple[str, bytes]] | None = None,
    audio: bytes | None = b"audio",
    origin: str | None = GOOD_ORIGIN,
    extra_data: dict | None = None,
):
    if images is None:
        images = [("../../etc/a.png", b"img0"), ("b.png", b"img1")]
    files = [("images", (name, data)) for name, data in images]
    if audio is not None:
        files.append(("audio", ("song.mp3", audio)))
    data = {"plan": plan if isinstance(plan, str) else json.dumps(plan)} if plan else {}
    data.update(extra_data or {})
    headers = {"Origin": origin} if origin is not None else {}
    return client.post("/api/export", files=files, data=data, headers=headers)


# --- success -------------------------------------------------------------------


def test_export_returns_mp4_attachment(temp_dir: Path) -> None:
    runner = FakeRunner()

    response = post_export(make_client(runner, export_timeout=42))

    assert response.status_code == 200
    assert response.content == FAKE_MP4
    assert response.headers["content-type"] == "video/mp4"
    assert response.headers["content-disposition"] == 'attachment; filename="beat-cut.mp4"'
    assert len(runner.calls) == 1
    assert runner.calls[0][1] == 42
    assert list(temp_dir.iterdir()) == []


def test_export_renames_uploads_and_never_uses_client_filenames(temp_dir: Path) -> None:
    runner = FakeRunner()

    post_export(make_client(runner))

    args = runner.calls[0][0]
    assert runner.work_files == ["audio", "image-000", "image-001"]
    inputs = [Path(args[i + 1]) for i, arg in enumerate(args) if arg == "-i"]
    # plan uses image 1 only
    assert [p.name for p in inputs] == ["audio", "image-001"]
    assert all(p.parent.parent == temp_dir for p in inputs)
    assert not any("a.png" in arg or "song.mp3" in arg for arg in args)


def test_export_saves_upload_contents(temp_dir: Path) -> None:
    contents = {}

    def runner(args: list[str], timeout: float) -> None:
        work = Path(args[-1]).parent
        contents.update({p.name: p.read_bytes() for p in work.iterdir()})
        Path(args[-1]).write_bytes(FAKE_MP4)

    post_export(make_client(runner))

    assert contents == {"audio": b"audio", "image-000": b"img0", "image-001": b"img1"}


def test_export_accepts_max_images(temp_dir: Path) -> None:
    runner = FakeRunner()
    images = [(f"{i}.png", b"x") for i in range(MAX_IMAGES)]

    response = post_export(make_client(runner), images=images)

    assert response.status_code == 200
    assert len(runner.calls) == 1


def test_export_accepts_upload_at_size_limit(temp_dir: Path) -> None:
    runner = FakeRunner()
    # audio 5 + images 4 + 4 = 13 bytes
    response = post_export(make_client(runner, max_export_bytes=13))

    assert response.status_code == 200
    assert len(runner.calls) == 1


# --- failures from FFmpeg ------------------------------------------------------------


@pytest.mark.parametrize(
    "error",
    [
        ExportError("FFmpeg が見つかりません。FFmpeg をインストールしてください"),
        ExportError("FFmpeg が失敗しました:\nboom"),
        ExportError("書き出しが 600 秒以内に終わりませんでした"),
    ],
)
def test_export_error_is_500_with_message_and_cleans_up(error: Exception, temp_dir: Path) -> None:
    runner = FakeRunner(error=error)

    response = post_export(make_client(runner))

    assert response.status_code == 500
    assert response.json() == {"detail": str(error)}
    assert len(runner.calls) == 1
    assert list(temp_dir.iterdir()) == []


def test_unexpected_runner_crash_still_cleans_up(temp_dir: Path) -> None:
    runner = FakeRunner(error=RuntimeError("boom"))

    response = post_export(make_client(runner))

    assert response.status_code == 500
    assert list(temp_dir.iterdir()) == []


def test_runner_that_writes_nothing_still_cleans_up(temp_dir: Path) -> None:
    runner = FakeRunner(write_output=False)

    response = post_export(make_client(runner))

    assert response.status_code == 500
    assert list(temp_dir.iterdir()) == []


# --- validation: nothing runs -----------------------------------------------------------


def bad_plan(**changes) -> dict:
    return {**PLAN, **changes}


@pytest.mark.parametrize(
    ("kwargs", "status"),
    [
        ({"plan": "not json"}, 400),
        ({"plan": "[]"}, 400),
        ({"plan": None}, 400),
        ({"plan": bad_plan(fps=0)}, 400),
        ({"plan": bad_plan(fps=61)}, 400),
        ({"plan": bad_plan(leadFrames=-1)}, 400),
        ({"plan": bad_plan(leadFrames=1.5)}, 400),
        ({"plan": bad_plan(cuts=[])}, 400),
        ({"plan": bad_plan(cuts=[{"imageIndex": 0, "frameCount": 0}])}, 400),
        ({"plan": bad_plan(cuts=[{"imageIndex": 2, "frameCount": 1}])}, 400),
        ({"plan": bad_plan(cuts=[{"imageIndex": -1, "frameCount": 1}])}, 400),
        ({"plan": bad_plan(leadFrames=30 * 60 * 30)}, 400),
        ({"audio": None}, 400),
        ({"audio": b""}, 400),
        ({"images": []}, 400),
        ({"images": [("a.png", b"x"), ("b.png", b"")]}, 400),
        ({"images": [(f"{i}.png", b"x") for i in range(MAX_IMAGES + 1)]}, 400),
        ({"extra_data": {"images": "not a file"}}, 400),
    ],
)
def test_invalid_request_is_rejected_without_running(kwargs: dict, status: int, temp_dir: Path):
    runner = FakeRunner()

    response = post_export(make_client(runner), **kwargs)

    assert response.status_code == status
    assert isinstance(response.json()["detail"], str)
    assert runner.calls == []
    assert list(temp_dir.iterdir()) == []


def test_plan_error_message_is_returned(temp_dir: Path) -> None:
    runner = FakeRunner()

    response = post_export(make_client(runner), plan=bad_plan(fps=0))

    assert response.json() == {"detail": "fps は 1〜60 の整数にしてください"}


def test_upload_over_total_limit_is_413(temp_dir: Path) -> None:
    runner = FakeRunner()

    response = post_export(make_client(runner, max_export_bytes=12))

    assert response.status_code == 413
    assert runner.calls == []
    assert list(temp_dir.iterdir()) == []


def test_body_far_over_limit_is_413_from_content_length(temp_dir: Path) -> None:
    runner = FakeRunner()
    client = make_client(runner, max_export_bytes=1000)

    response = post_export(client, audio=b"x" * (1000 + MULTIPART_OVERHEAD_BYTES + 1))

    assert response.status_code == 413
    assert runner.calls == []
    assert list(temp_dir.iterdir()) == []


def test_export_limit_is_separate_from_beats_limit(temp_dir: Path) -> None:
    runner = FakeRunner()
    client = make_client(runner, max_upload_bytes=1, max_export_bytes=1000)

    response = post_export(client)

    assert response.status_code == 200


# --- Origin ---------------------------------------------------------------------------


@pytest.mark.parametrize("origin", [None, "http://evil.example", "null", ""])
def test_bad_origin_is_403_without_running(origin: str | None, temp_dir: Path) -> None:
    runner = FakeRunner()

    response = post_export(make_client(runner), origin=origin)

    assert response.status_code == 403
    assert runner.calls == []
    assert list(temp_dir.iterdir()) == []


def test_duplicate_audio_is_400_without_running(temp_dir: Path) -> None:
    runner = FakeRunner()
    files = [
        ("images", ("a.png", b"x")),
        ("images", ("b.png", b"y")),
        ("audio", ("1.mp3", b"one")),
        ("audio", ("2.mp3", b"two")),
    ]

    response = make_client(runner).post(
        "/api/export",
        files=files,
        data={"plan": json.dumps(PLAN)},
        headers={"Origin": GOOD_ORIGIN},
    )

    assert response.status_code == 400
    assert runner.calls == []
    assert list(temp_dir.iterdir()) == []


# --- streaming response -------------------------------------------------------------


def run_response(response: TempDirFileResponse, send) -> None:
    scope = {"type": "http", "method": "GET", "headers": [], "asgi": {"spec_version": "2.4"}}

    async def receive():
        return {"type": "http.disconnect"}

    asyncio.run(response(scope, receive, send))


def test_temp_dir_response_streams_file_then_removes_dir(tmp_path: Path) -> None:
    work = tmp_path / "work"
    work.mkdir()
    (work / "out.mp4").write_bytes(FAKE_MP4)
    sent = []

    async def send(message):
        sent.append(message)

    run_response(TempDirFileResponse(work / "out.mp4", work, media_type="video/mp4"), send)

    assert b"".join(m.get("body", b"") for m in sent) == FAKE_MP4
    assert not work.exists()


def test_temp_dir_response_removes_dir_when_client_disconnects(tmp_path: Path) -> None:
    work = tmp_path / "work"
    work.mkdir()
    (work / "out.mp4").write_bytes(FAKE_MP4)

    async def send(message):
        if message["type"] == "http.response.body":
            raise OSError("client went away")

    with pytest.raises(OSError, match="client went away"):
        run_response(TempDirFileResponse(work / "out.mp4", work, media_type="video/mp4"), send)
    assert not work.exists()


def test_deeply_nested_plan_is_400_without_running(temp_dir: Path) -> None:
    runner = FakeRunner()

    response = post_export(make_client(runner), plan="[" * 100_000 + "]" * 100_000)

    assert response.status_code == 400
    assert runner.calls == []
