"""End-to-end export through the real FFmpeg. Skipped when FFmpeg is not installed."""

import json
import shutil
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path

import numpy as np
import pytest
import soundfile
from fastapi.testclient import TestClient

from beat_cut_server.app import DEFAULT_ALLOWED_ORIGINS, create_app

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="FFmpeg is not installed",
)

RED = (255, 0, 0)
GREEN = (0, 255, 0)
BLUE = (0, 0, 255)
BLACK = (0, 0, 0)
FPS = 30
LEAD = 7
# (image index, frame count): primes and odd counts, image 0 used twice
CUTS = [(0, 5), (1, 13), (2, 1), (0, 11)]
TOTAL = LEAD + sum(n for _, n in CUTS)


def write_png(path: Path, color: tuple[int, int, int], width: int, height: int) -> None:
    """Write a solid-colour RGB PNG with only the standard library."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    row = b"\x00" + bytes(color) * width
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(row * height))
        + chunk(b"IEND", b"")
    )


def ffprobe_json(path: Path, *args: str) -> dict:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-of", "json", *args, str(path)],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return json.loads(result.stdout)


def frame_colors(path: Path) -> list[tuple[int, int, int]]:
    """Decode every frame scaled to 16x9 and return the centre pixel of each."""
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-vf", "scale=16:9"]
        + ["-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True,
        check=True,
        timeout=60,
    )
    frames = np.frombuffer(result.stdout, dtype=np.uint8).reshape(-1, 9, 16, 3)
    return [tuple(int(c) for c in frame[4, 8]) for frame in frames]


def nearest(color: tuple[int, int, int]) -> tuple[int, int, int]:
    palette = [RED, GREEN, BLUE, BLACK]
    return min(palette, key=lambda p: sum((a - b) ** 2 for a, b in zip(p, color, strict=True)))


@pytest.fixture
def exported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    server_tmp = tmp_path / "server-tmp"
    server_tmp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(server_tmp))

    # different sizes and aspect ratios to exercise letterboxing
    sizes = [(64, 48), (40, 80), (300, 100)]
    images = []
    for index, (color, (w, h)) in enumerate(zip([RED, GREEN, BLUE], sizes, strict=True)):
        path = tmp_path / f"{index}.png"
        write_png(path, color, w, h)
        images.append(("images", (f"{index}.png", path.read_bytes())))
    audio = tmp_path / "tone.wav"
    rate = 22050
    t = np.arange(int(rate * 0.5)) / rate  # shorter than the video, so it is padded
    soundfile.write(audio, 0.2 * np.sin(2 * np.pi * 440 * t), rate)

    plan = {
        "fps": FPS,
        "leadFrames": LEAD,
        "cuts": [{"imageIndex": i, "frameCount": n} for i, n in CUTS],
    }
    client = TestClient(create_app(allowed_origins=DEFAULT_ALLOWED_ORIGINS))
    response = client.post(
        "/api/export",
        files=[*images, ("audio", ("tone.wav", audio.read_bytes()))],
        data={"plan": json.dumps(plan)},
        headers={"Origin": "http://localhost:5173"},
    )
    assert response.status_code == 200, response.text
    output = tmp_path / "out.mp4"
    output.write_bytes(response.content)
    return output, server_tmp


def test_export_has_exact_frames_size_rate_and_audio(exported: tuple[Path, Path]) -> None:
    output, server_tmp = exported

    info = ffprobe_json(output, "-count_frames", "-show_streams", "-show_format")
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    audio = [s for s in info["streams"] if s["codec_type"] == "audio"]

    assert int(video["nb_read_frames"]) == TOTAL
    assert (video["width"], video["height"]) == (1920, 1080)
    assert video["r_frame_rate"] == f"{FPS}/1"
    assert video["avg_frame_rate"] == f"{FPS}/1"
    assert video["codec_name"] == "h264"
    assert video["pix_fmt"] == "yuv420p"
    assert len(audio) == 1
    assert audio[0]["codec_name"] == "aac"
    assert float(audio[0]["duration"]) == pytest.approx(TOTAL / FPS, abs=0.05)
    assert list(server_tmp.iterdir()) == []


def test_export_switches_images_on_the_exact_frames(exported: tuple[Path, Path]) -> None:
    output, _ = exported
    colors = {0: RED, 1: GREEN, 2: BLUE}
    expected = [BLACK] * LEAD
    for image_index, count in CUTS:
        expected += [colors[image_index]] * count

    actual = [nearest(c) for c in frame_colors(output)]

    assert actual == expected


def test_export_cuts_audio_longer_than_video(tmp_path: Path) -> None:
    image = tmp_path / "r.png"
    write_png(image, RED, 8, 8)
    audio = tmp_path / "long.wav"
    soundfile.write(audio, np.zeros(22050 * 3), 22050)
    plan = {"fps": 24, "leadFrames": 0, "cuts": [{"imageIndex": 0, "frameCount": 17}]}

    response = TestClient(create_app(allowed_origins=DEFAULT_ALLOWED_ORIGINS)).post(
        "/api/export",
        files=[("images", ("r.png", image.read_bytes())), ("audio", ("a.wav", audio.read_bytes()))],
        data={"plan": json.dumps(plan)},
        headers={"Origin": "http://localhost:5173"},
    )
    assert response.status_code == 200, response.text
    output = tmp_path / "out.mp4"
    output.write_bytes(response.content)

    info = ffprobe_json(output, "-count_frames", "-show_streams")
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    audio_stream = next(s for s in info["streams"] if s["codec_type"] == "audio")
    assert int(video["nb_read_frames"]) == 17
    assert video["r_frame_rate"] == "24/1"
    assert float(audio_stream["duration"]) == pytest.approx(17 / 24, abs=0.05)


def test_broken_image_is_500_with_short_reason(tmp_path: Path) -> None:
    plan = {"fps": 30, "leadFrames": 0, "cuts": [{"imageIndex": 0, "frameCount": 3}]}
    audio = tmp_path / "a.wav"
    soundfile.write(audio, np.zeros(2205), 22050)

    response = TestClient(create_app(allowed_origins=DEFAULT_ALLOWED_ORIGINS)).post(
        "/api/export",
        files=[("images", ("x.png", b"not an image")), ("audio", ("a.wav", audio.read_bytes()))],
        data={"plan": json.dumps(plan)},
        headers={"Origin": "http://localhost:5173"},
    )

    assert response.status_code == 500
    detail = response.json()["detail"]
    assert detail.startswith("FFmpeg が失敗しました")
    assert len(detail.splitlines()) <= 6
