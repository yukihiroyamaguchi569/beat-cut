from pathlib import Path

import librosa
import numpy as np
import pytest
import soundfile

SAMPLE_RATE = 22050


def write_click_track(path: Path, bpm: float, seconds: float) -> Path:
    """Write a synthetic click track with one click per beat."""
    interval = 60.0 / bpm
    times = np.arange(0.0, seconds, interval)
    y = librosa.clicks(times=times, sr=SAMPLE_RATE, length=int(seconds * SAMPLE_RATE))
    soundfile.write(path, y, SAMPLE_RATE)
    return path


@pytest.fixture
def click_wav(tmp_path: Path) -> Path:
    return write_click_track(tmp_path / "click120.wav", bpm=120, seconds=20)
