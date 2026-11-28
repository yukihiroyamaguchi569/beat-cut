import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from beat_cut_server.app import (
    DEFAULT_ALLOWED_ORIGINS,
    MULTIPART_OVERHEAD_BYTES,
    create_app,
    parse_allowed_origins,
)
from beat_cut_server.beats import AudioDecodeError, BeatResult, detect_beats

GOOD_ORIGIN = "http://localhost:5173"
FAKE_RESULT = BeatResult(beats=[0.5, 1.0], tempo=120.0, duration=2.0)


class FakeDetector:
    """Records calls and checks the temp file exists while detection runs."""

    def __init__(self, result: BeatResult | None = FAKE_RESULT, error: Exception | None = None):
        self.result = result
        self.error = error
        self.paths: list[Path] = []
        self.existed: list[bool] = []

    def __call__(self, path: Path) -> BeatResult:
        self.paths.append(path)
        self.existed.append(path.exists())
        if self.error is not None:
            raise self.error
        assert self.result is not None
        return self.result


@pytest.fixture
def temp_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Route the app's temp files into a fresh directory we can inspect."""
    directory = tmp_path / "server-tmp"
    directory.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(directory))
    return directory


def make_client(detector, **kwargs) -> TestClient:
    return TestClient(
        create_app(detect=detector, allowed_origins=DEFAULT_ALLOWED_ORIGINS, **kwargs),
        raise_server_exceptions=False,
    )


def post_audio(client: TestClient, data: bytes, origin: str | None = GOOD_ORIGIN):
    headers = {"Origin": origin} if origin is not None else {}
    return client.post("/api/beats", files={"audio": ("song.wav", data)}, headers=headers)


# --- happy path -----------------------------------------------------------


def test_real_detection_returns_beats_json(click_wav: Path, temp_dir: Path) -> None:
    client = make_client(detect_beats)

    response = post_audio(client, click_wav.read_bytes())

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"beats", "tempo", "duration"}
    assert all(isinstance(t, float) for t in body["beats"])
    assert body["tempo"] == pytest.approx(120, rel=0.03)
    assert body["duration"] == pytest.approx(20.0, abs=0.05)
    assert list(temp_dir.iterdir()) == []


def test_temp_file_exists_during_detection_and_is_removed(temp_dir: Path) -> None:
    detector = FakeDetector()
    client = make_client(detector)

    response = post_audio(client, b"some bytes")

    assert response.status_code == 200
    assert response.json() == {"beats": [0.5, 1.0], "tempo": 120.0, "duration": 2.0}
    assert detector.existed == [True]
    assert detector.paths[0].parent == temp_dir
    assert not detector.paths[0].exists()
    assert list(temp_dir.iterdir()) == []


@pytest.mark.parametrize("origin", sorted(DEFAULT_ALLOWED_ORIGINS))
def test_each_default_origin_is_allowed(origin: str, temp_dir: Path) -> None:
    detector = FakeDetector()

    response = post_audio(make_client(detector), b"x", origin=origin)

    assert response.status_code == 200
    assert len(detector.paths) == 1


# --- Origin check ----------------------------------------------------------


@pytest.mark.parametrize(
    "origin",
    [
        None,
        "",
        "http://evil.example",
        "http://localhost:5174",
        "https://localhost:5173",
        "http://localhost:5173/",
        "null",
    ],
)
def test_bad_origin_is_rejected_before_detection(origin: str | None, temp_dir: Path) -> None:
    detector = FakeDetector()

    response = post_audio(make_client(detector), b"x", origin=origin)

    assert response.status_code == 403
    assert detector.paths == []
    assert list(temp_dir.iterdir()) == []


def test_bad_origin_is_rejected_even_for_unknown_api_paths() -> None:
    response = make_client(FakeDetector()).get("/api/anything")

    assert response.status_code == 403


def test_bad_origin_is_rejected_even_when_upload_is_too_large() -> None:
    detector = FakeDetector()
    client = make_client(detector, max_upload_bytes=10)

    response = post_audio(client, b"x" * 1000, origin="http://evil.example")

    assert response.status_code == 403
    assert detector.paths == []


def test_env_var_overrides_allowed_origins(monkeypatch: pytest.MonkeyPatch, temp_dir: Path) -> None:
    monkeypatch.setenv("BEAT_CUT_ALLOWED_ORIGINS", "http://a.test, http://b.test")
    detector = FakeDetector()
    client = TestClient(create_app(detect=detector))

    assert post_audio(client, b"x", origin="http://b.test").status_code == 200
    assert post_audio(client, b"x", origin=GOOD_ORIGIN).status_code == 403
    assert len(detector.paths) == 1


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, DEFAULT_ALLOWED_ORIGINS),
        ("", DEFAULT_ALLOWED_ORIGINS),
        (" , ", DEFAULT_ALLOWED_ORIGINS),
        ("http://a.test", frozenset({"http://a.test"})),
        (" http://a.test ,http://b.test,", frozenset({"http://a.test", "http://b.test"})),
    ],
)
def test_parse_allowed_origins(raw: str | None, expected: frozenset[str]) -> None:
    assert parse_allowed_origins(raw) == expected


# --- bad input ---------------------------------------------------------------


def test_non_audio_file_is_400_with_reason(temp_dir: Path) -> None:
    response = post_audio(make_client(detect_beats), b"this is not audio" * 100)

    assert response.status_code == 400
    assert response.json()["detail"] == "音声として読めないファイルです"
    assert list(temp_dir.iterdir()) == []


def test_decode_error_message_is_returned(temp_dir: Path) -> None:
    detector = FakeDetector(error=AudioDecodeError("reason here"))

    response = post_audio(make_client(detector), b"x")

    assert response.status_code == 400
    assert response.json() == {"detail": "reason here"}
    assert list(temp_dir.iterdir()) == []


def test_empty_file_is_400_without_detection(temp_dir: Path) -> None:
    detector = FakeDetector()

    response = post_audio(make_client(detector), b"")

    assert response.status_code == 400
    assert response.json() == {"detail": "ファイルが空です"}
    assert detector.paths == []
    assert list(temp_dir.iterdir()) == []


def test_missing_audio_field_is_400(temp_dir: Path) -> None:
    detector = FakeDetector()
    client = make_client(detector)

    response = client.post(
        "/api/beats", files={"other": ("a.wav", b"x")}, headers={"Origin": GOOD_ORIGIN}
    )

    assert response.status_code == 400
    assert detector.paths == []


def test_audio_as_text_field_is_400(temp_dir: Path) -> None:
    detector = FakeDetector()
    client = make_client(detector)

    response = client.post("/api/beats", data={"audio": "abc"}, headers={"Origin": GOOD_ORIGIN})

    assert response.status_code == 400
    assert detector.paths == []


def test_unexpected_detector_failure_still_removes_temp_file(temp_dir: Path) -> None:
    detector = FakeDetector(error=RuntimeError("boom"))

    response = post_audio(make_client(detector), b"x")

    assert response.status_code == 500
    assert detector.existed == [True]
    assert list(temp_dir.iterdir()) == []


# --- size limit -----------------------------------------------------------------


def test_file_at_size_limit_is_accepted(temp_dir: Path) -> None:
    detector = FakeDetector()

    response = post_audio(make_client(detector, max_upload_bytes=1000), b"x" * 1000)

    assert response.status_code == 200
    assert len(detector.paths) == 1


def test_file_over_size_limit_is_413(temp_dir: Path) -> None:
    detector = FakeDetector()

    response = post_audio(make_client(detector, max_upload_bytes=1000), b"x" * 1001)

    assert response.status_code == 413
    assert detector.paths == []
    assert list(temp_dir.iterdir()) == []


def test_chunked_body_without_content_length_is_411(temp_dir: Path) -> None:
    detector = FakeDetector()
    client = make_client(detector, max_upload_bytes=1000)
    boundary = "testboundary"
    body = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="audio"; filename="a.wav"\r\n\r\n'
        f"{'x' * 10}\r\n--{boundary}--\r\n"
    ).encode()

    response = client.post(
        "/api/beats",
        content=iter([body]),
        headers={
            "Origin": GOOD_ORIGIN,
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
    )

    assert "content-length" not in {k.lower() for k in response.request.headers}
    assert response.status_code == 411
    assert detector.paths == []
    assert list(temp_dir.iterdir()) == []


def test_body_far_over_limit_is_413_from_content_length(temp_dir: Path) -> None:
    detector = FakeDetector()
    client = make_client(detector, max_upload_bytes=1000)

    response = post_audio(client, b"x" * (1000 + MULTIPART_OVERHEAD_BYTES + 1))

    assert response.status_code == 413
    assert detector.paths == []
    assert list(temp_dir.iterdir()) == []
