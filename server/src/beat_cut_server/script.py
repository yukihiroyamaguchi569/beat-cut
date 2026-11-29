"""The script file (beat-cut.json): parse, validate, convert positions, build and serialize.

Everything here is pure. Positions are in grid beats: the detected beats with the grid
density applied, keeping only those before the song ends (like the web UI's
applyBeatDensity and beatsBeforeEnd). `origin` is the grid index of the first beat of bar 1.
"""

import json
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, cast, get_args

from .beats import BeatResult
from .safe_text import KEY, UNENCODABLE_MESSAGE, is_encodable, unencodable_message

SCRIPT_NAME = "beat-cut.json"
SCRIPT_VERSION = 1
BEATS_PER_BAR = 4
INITIAL_STEP = 4
MAX_ERRORS = 5

Grid = Literal["half", "normal", "double"]
GRIDS: tuple[str, ...] = get_args(Grid)
REQUIRED_KEYS = ("version", "audio", "images", "barOneAt", "grid", "cuts")
KNOWN_KEYS = frozenset({*REQUIRED_KEYS, "spare"})
CUT_KEYS = frozenset({"at", "image"})
# Digit runs are capped so int() never meets a huge number.
AT_PATTERN = re.compile(r"(-?\d{1,6}):(\d{1,6})")


class ScriptError(Exception):
    """The script is invalid. The message is user-facing and may hold several lines."""

    def __init__(self, messages: Sequence[str]) -> None:
        self.messages = list(messages)[:MAX_ERRORS]
        super().__init__("\n".join(self.messages))


@dataclass(frozen=True)
class Cut:
    index: int  # grid beat index
    image: str | None  # None only in the trailing run of imageless cuts


@dataclass(frozen=True)
class Header:
    """The parts needed to find the materials, readable before the beats are known."""

    audio: str
    images: str


@dataclass(frozen=True)
class Script:
    audio: str
    images: str
    bar_one_at: float
    origin: int
    grid: Grid
    cuts: tuple[Cut, ...]
    spare: tuple[str, ...]


# --- grid and positions -------------------------------------------------------


def apply_grid(beats: Sequence[float], grid: Grid) -> list[float]:
    """`half` keeps every other beat from the first; `double` adds each pair's midpoint."""
    if grid == "half":
        return list(beats[::2])
    if grid == "normal":
        return list(beats)
    doubled: list[float] = []
    for i, beat in enumerate(beats):
        doubled.append(beat)
        if i + 1 < len(beats):
            doubled.append((beat + beats[i + 1]) / 2)
    return doubled


def grid_beats(result: BeatResult, grid: Grid) -> list[float]:
    """The beats a cut may go on: the grid beats before the song ends."""
    return [beat for beat in apply_grid(result.beats, grid) if beat < result.duration]


def snap_index(beats: Sequence[float], time: float) -> int:
    """Index of the beat nearest to `time`; the earlier one on a tie. `beats` is non-empty."""
    return min(range(len(beats)), key=lambda i: abs(beats[i] - time))


def offset_of(bar: int, beat: int) -> int:
    """Beats from the first beat of bar 1 to `bar`:`beat`."""
    return (bar - 1) * BEATS_PER_BAR + (beat - 1)


def index_of(bar: int, beat: int, origin: int) -> int:
    return origin + offset_of(bar, beat)


def at_of(index: int, origin: int) -> str:
    """The "bar:beat" of a grid index; bars are 0 or negative before `origin`."""
    bar, beat = divmod(index - origin, BEATS_PER_BAR)
    return f"{bar + 1}:{beat + 1}"


# --- parsing --------------------------------------------------------------------


def _reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if not is_encodable(key):
            raise ScriptError([UNENCODABLE_MESSAGE.format(place=KEY)])
        if key in result:
            raise ScriptError([f'キー "{key}" が 2 回書かれています'])
        result[key] = value
    return result


def _reject_constant(name: str) -> object:
    raise ScriptError([f"{name} は使えません。数値で書いてください"])


def load_json(text: str) -> object:
    """Parse the file text; syntax errors say where they are."""
    try:
        return json.loads(
            text, object_pairs_hook=_reject_duplicates, parse_constant=_reject_constant
        )
    except json.JSONDecodeError as error:
        raise ScriptError(
            [f"{SCRIPT_NAME} が JSON として読めません（{error.lineno} 行 {error.colno} 列目）"]
        ) from error
    except (ValueError, RecursionError) as error:
        raise ScriptError([f"{SCRIPT_NAME} が JSON として読めません"]) from error


def _as_object(data: object) -> dict[str, object]:
    if not isinstance(data, dict):
        raise ScriptError(["台本は JSON のオブジェクト（{ ... }）にしてください"])
    return cast(dict[str, object], data)


def finite_float(value: object) -> float | None:
    """`value` as a finite float, or None for anything else read from untrusted JSON.

    bool is a subclass of int but never a number here, and an integer too large for a
    float raises OverflowError on conversion, so it counts as not a number.
    """
    if not isinstance(value, int | float) or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _read_relative_path(data: dict[str, object], key: str, errors: list[str]) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value:
        errors.append(f"{key} にはフォルダからの相対パスを文字列で書いてください")
        return ""
    if value.startswith(("/", "\\")) or re.match(r"[A-Za-z]:", value):
        errors.append(
            f'{key}: "{value}" は絶対パスです。台本のフォルダからの相対パスにしてください'
        )
        return ""
    return value


def _check_keys(data: dict[str, object], errors: list[str]) -> None:
    errors.extend(f'"{key}" は台本に書けないキーです' for key in data if key not in KNOWN_KEYS)
    errors.extend(f'"{key}" がありません' for key in REQUIRED_KEYS if key not in data)


def read_header(data: object) -> Header:
    """Check the top level and the material paths, before the beats are known."""
    obj = _as_object(data)
    # first, so that no later message repeats a string that cannot be shown
    unencodable = unencodable_message(obj)
    if unencodable is not None:
        raise ScriptError([unencodable])
    errors: list[str] = []
    _check_keys(obj, errors)
    version = obj.get("version")
    if "version" in obj and (type(version) is not int or version != SCRIPT_VERSION):
        errors.append(f"version は {SCRIPT_VERSION} にしてください")
    audio = _read_relative_path(obj, "audio", errors)
    images = _read_relative_path(obj, "images", errors)
    if errors:
        raise ScriptError(errors)
    return Header(audio=audio, images=images)


def _read_grid(data: dict[str, object], errors: list[str]) -> Grid | None:
    grid = data.get("grid")
    if grid not in GRIDS:
        errors.append(f"grid は {' / '.join(GRIDS)} のどれかにしてください")
        return None
    return cast(Grid, grid)


def _read_origin(
    data: dict[str, object], beats: Sequence[float] | None, errors: list[str]
) -> tuple[float, int] | None:
    """barOneAt snapped to the nearest grid beat, as (time, index). Without beats, index 0."""
    value = finite_float(data.get("barOneAt"))
    if value is None:
        errors.append("barOneAt は 1 小節目の頭の時刻（秒）を数値で書いてください")
        return None
    if beats is None:
        return None
    if not beats:
        return value, 0
    origin = snap_index(beats, value)
    return beats[origin], origin


def _image_name_error(name: object, where: str, names: frozenset[str]) -> str | None:
    if not isinstance(name, str) or not name:
        return f"{where} には画像のファイル名を文字列で書いてください"
    if "/" in name or "\\" in name or name in {".", ".."}:
        return (
            f'{where}: "{name}" はファイル名だけを書いてください（フォルダは images で指定します）'
        )
    if name not in names:
        return f'{where}: "{name}" は画像のフォルダにありません'
    return None


def _parse_at(raw: object, where: str, errors: list[str]) -> int | None:
    """Beats from bar 1 beat 1, or None (with an error) when `raw` is not a valid "bar:beat"."""
    match = AT_PATTERN.fullmatch(raw) if isinstance(raw, str) else None
    if match is None:
        errors.append(f'{where}.at は "小節:拍" の形の文字列にしてください（例: "2:1"）')
        return None
    bar, beat = int(match[1]), int(match[2])
    if not 1 <= beat <= BEATS_PER_BAR:
        errors.append(f'{where}.at: "{raw}" の拍は 1〜{BEATS_PER_BAR} です')
        return None
    return offset_of(bar, beat)


@dataclass
class _CutReader:
    """Reads cuts one by one, checking order and the trailing imageless run."""

    names: frozenset[str]
    origin: int | None
    beat_count: int
    errors: list[str]
    previous: int | None = None
    imageless_at: str | None = None

    def read(self, raw: object, where: str) -> Cut | None:
        if not isinstance(raw, dict):
            self.errors.append(
                f'{where} は {{ "at": "1:1", "image": "01.png" }} の形にしてください'
            )
            return None
        item = cast(dict[str, object], raw)
        self.errors.extend(
            f'{where}: "{key}" は書けないキーです' for key in item if key not in CUT_KEYS
        )
        offset = self._read_offset(item.get("at"), where)
        image = self._read_image(item.get("image"), where)
        if offset is None or self.origin is None:
            return None
        return Cut(index=self.origin + offset, image=image)

    def _read_offset(self, raw: object, where: str) -> int | None:
        offset = _parse_at(raw, where, self.errors)
        if offset is None:
            return None
        if self.previous is not None and offset <= self.previous:
            relation = "と同じ位置です" if offset == self.previous else "より前です"
            self.errors.append(
                f'{where}.at: "{raw}" が前のカット{relation}。カットは時間順に並べてください'
            )
        self.previous = offset
        if self.origin is not None and not 0 <= self.origin + offset < self.beat_count:
            self.errors.append(f'{where}.at: "{raw}" は曲の拍の範囲の外です')
        return offset

    def _read_image(self, raw: object, where: str) -> str | None:
        if raw is None:
            self.imageless_at = self.imageless_at or where
            return None
        error = _image_name_error(raw, f"{where}.image", self.names)
        if error is not None:
            self.errors.append(error)
        elif self.imageless_at is not None:
            self.errors.append(
                f"{self.imageless_at} に image がありません"
                "（画像の無いカットは最後にまとめてください）"
            )
            self.imageless_at = None
        return cast(str, raw)


def _read_cuts(raw: object, reader: _CutReader) -> tuple[Cut, ...]:
    if not isinstance(raw, list):
        reader.errors.append("cuts はカットの配列にしてください")
        return ()
    cuts = [reader.read(item, f"cuts[{i}]") for i, item in enumerate(raw)]
    return tuple(cut for cut in cuts if cut is not None)


def _read_spare(raw: object, names: frozenset[str], errors: list[str]) -> tuple[str, ...]:
    """Images queued after the cuts' images, in display order. On purpose, an image may
    appear here more than once and may also be used by a cut: the same image can be
    queued again. Only existence is checked."""
    if raw is None:
        return ()
    if not isinstance(raw, list):
        errors.append("spare は画像のファイル名の配列にしてください")
        return ()
    for i, name in enumerate(raw):
        error = _image_name_error(name, f"spare[{i}]", names)
        if error is not None:
            errors.append(error)
    return tuple(cast(list[str], raw))


def validate(data: object, beats: BeatResult, image_names: Sequence[str]) -> Script:
    """Check the whole script against the song's beats and the images in the folder."""
    header = read_header(data)
    obj = _as_object(data)
    errors: list[str] = []
    grid = _read_grid(obj, errors)
    gb = grid_beats(beats, grid) if grid is not None else None
    origin = _read_origin(obj, gb, errors)
    names = frozenset(image_names)
    reader = _CutReader(
        names=names,
        origin=origin[1] if origin is not None else None,
        beat_count=len(gb or ()),
        errors=errors,
    )
    cuts = _read_cuts(obj.get("cuts"), reader)
    spare = _read_spare(obj.get("spare"), names, errors)
    if spare and reader.imageless_at is not None:
        errors.append(
            f"{reader.imageless_at} に image がありません。spare があるときは、どのカットにも"
            " image を書いてください（spare の画像を使うなら、そのカットの image に書きます）"
        )
    if errors or grid is None or origin is None:
        raise ScriptError(errors)
    return Script(
        audio=header.audio,
        images=header.images,
        bar_one_at=origin[0],
        origin=origin[1],
        grid=grid,
        cuts=cuts,
        spare=spare,
    )


# --- building and writing --------------------------------------------------------


def build_initial(audio: str, images: str, beats: BeatResult, image_names: Sequence[str]) -> Script:
    """A cut every INITIAL_STEP grid beats from the first, one per image in order, until the
    beats or the images run out; images left over go to `spare`."""
    gb = grid_beats(beats, "normal")
    indices = range(0, len(gb), INITIAL_STEP)
    used = min(len(indices), len(image_names))
    cuts = tuple(
        Cut(index=index, image=name) for index, name in zip(indices, image_names, strict=False)
    )
    return Script(
        audio=audio,
        images=images,
        bar_one_at=gb[0] if gb else 0.0,
        origin=0,
        grid="normal",
        cuts=cuts,
        spare=tuple(image_names[used:]),
    )


def _cut_to_json(cut: Cut, origin: int) -> dict[str, str]:
    item = {"at": at_of(cut.index, origin)}
    if cut.image is not None:
        item["image"] = cut.image
    return item


def to_json(script: Script) -> dict[str, object]:
    """The script as the JSON object that is written to the file."""
    return {
        "version": SCRIPT_VERSION,
        "audio": script.audio,
        "images": script.images,
        "barOneAt": script.bar_one_at,
        "grid": script.grid,
        "cuts": [_cut_to_json(cut, script.origin) for cut in script.cuts],
        "spare": list(script.spare),
    }


def _dump(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)


def _cut_line(item: dict[str, str]) -> str:
    fields = ", ".join(f"{_dump(key)}: {_dump(value)}" for key, value in item.items())
    return f"    {{ {fields} }}"


def serialize(script: Script) -> str:
    """2-space indented JSON with each cut on one line, so diffs and hand edits stay readable."""
    data = to_json(script)
    cut_items = cast(list[dict[str, str]], data["cuts"])
    lines = ["{"]
    for key, value in data.items():
        if key == "cuts":
            body = ",\n".join(_cut_line(item) for item in cut_items)
            rendered = f"[\n{body}\n  ]" if cut_items else "[]"
        else:
            rendered = _dump(value)
        lines.append(f"  {_dump(key)}: {rendered},")
    lines[-1] = lines[-1].removesuffix(",")
    return "\n".join([*lines, "}"]) + "\n"
