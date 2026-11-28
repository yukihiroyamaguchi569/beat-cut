from pathlib import Path

import librosa
import numpy as np
import pytest
import soundfile

from beat_cut_server.beats import AudioDecodeError, detect_beats

from .conftest import SAMPLE_RATE, write_click_track


@pytest.mark.parametrize("bpm", [120, 151])
def test_detects_click_track_beats(tmp_path: Path, bpm: float) -> None:
    path = write_click_track(tmp_path / f"click{bpm}.wav", bpm=bpm, seconds=20)

    result = detect_beats(path)

    intervals = np.diff(result.beats)
    assert float(np.median(intervals)) == pytest.approx(60.0 / bpm, abs=0.03)
    assert result.tempo == pytest.approx(bpm, rel=0.03)
    assert result.duration == pytest.approx(20.0, abs=0.05)
    # Beats are detected times, not a grid: sorted, inside the audio, roughly one per click.
    assert result.beats == sorted(result.beats)
    assert result.beats[0] >= 0.0 and result.beats[-1] <= result.duration
    assert len(result.beats) >= int(20 * bpm / 60) - 4
    assert all(isinstance(t, float) for t in result.beats)
    assert isinstance(result.tempo, float)


def test_beats_follow_clicks_after_phase_shift(tmp_path: Path) -> None:
    # 120 BPM clicks, then the same tempo shifted by a quarter period at 10 s.
    # A grid computed from the BPM would miss the second half by 0.25 s.
    clicks = np.concatenate([np.arange(0.0, 10.0, 0.5), np.arange(10.25, 20.0, 0.5)])
    y = librosa.clicks(times=clicks, sr=SAMPLE_RATE, length=20 * SAMPLE_RATE)
    path = tmp_path / "phase.wav"
    soundfile.write(path, y, SAMPLE_RATE)

    beats = np.array(detect_beats(path).beats)

    # Allow the tracker to settle around the shift.
    steady = beats[(beats < 9.0) | (beats > 11.0)]
    distance_to_click = np.array([np.min(np.abs(clicks - t)) for t in steady])
    assert distance_to_click.max() < 0.05
    assert np.count_nonzero(beats > 11.0) >= 15


def test_silence_has_no_beats(tmp_path: Path) -> None:
    path = tmp_path / "silence.wav"
    soundfile.write(path, np.zeros(SAMPLE_RATE * 3, dtype=np.float32), SAMPLE_RATE)

    result = detect_beats(path)

    assert result.beats == []
    assert result.duration == pytest.approx(3.0, abs=0.05)


def test_non_audio_raises_decode_error(tmp_path: Path) -> None:
    path = tmp_path / "notes.txt"
    path.write_bytes(b"this is not audio" * 100)

    with pytest.raises(AudioDecodeError):
        detect_beats(path)


def test_audio_without_samples_raises_decode_error(tmp_path: Path) -> None:
    path = tmp_path / "zero.wav"
    soundfile.write(path, np.zeros(0, dtype=np.float32), SAMPLE_RATE)

    with pytest.raises(AudioDecodeError):
        detect_beats(path)
