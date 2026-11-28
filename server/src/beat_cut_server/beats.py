"""Beat detection, independent of the HTTP layer."""

from dataclasses import dataclass
from pathlib import Path

import librosa
import numpy as np
import soundfile


class AudioDecodeError(Exception):
    """The file could not be read as audio."""


@dataclass(frozen=True)
class BeatResult:
    beats: list[float]  # detected beat times in seconds
    tempo: float  # estimated tempo in BPM
    duration: float  # length of the audio in seconds


def detect_beats(path: Path) -> BeatResult:
    try:
        y, sr = librosa.load(path)
    except soundfile.SoundFileError as error:
        raise AudioDecodeError("音声として読めないファイルです") from error
    if y.size == 0:
        raise AudioDecodeError("音声のデータが入っていません")

    tempo, beat_times = librosa.beat.beat_track(y=y, sr=sr, units="time")
    return BeatResult(
        beats=[float(t) for t in beat_times],
        # beat_track may return the tempo as a 1-element array
        tempo=float(np.atleast_1d(tempo)[0]),
        duration=float(librosa.get_duration(y=y, sr=sr)),
    )
