"""Projects: the recent-projects registry, the beats cache, and reading and writing scripts.

Side effects sit behind injectable boundaries (data directory, clock, beat detector) so
tests run against tmp_path with fakes.
"""

import errno
import hashlib
import json
import os
import secrets
import stat
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from .beats import AudioDecodeError, BeatResult
from .materials import (
    AUDIO_EXTENSIONS,
    list_audio,
    list_image_dirs,
    list_images,
    open_file_at,
    open_folder,
    open_inside,
    resolve_dir,
    resolve_file,
)
from .safe_text import first_unencodable
from .script import (
    SCRIPT_NAME,
    Header,
    Script,
    ScriptError,
    build_initial,
    finite_float,
    load_json,
    read_header,
    serialize,
    to_json,
    validate,
)

Clock = Callable[[], datetime]
Detector = Callable[[Path], BeatResult]
ID_LENGTH = 16
FILE_MODE = 0o644
# os.link fails with these where the filesystem has no hard links (exFAT, FAT, some shares)
NO_HARD_LINKS = frozenset({errno.EPERM, errno.ENOTSUP, errno.EOPNOTSUPP})


class ProjectNotFound(Exception):
    """No such project, or the thing asked for is not in it."""


class InvalidRequest(Exception):
    """The request cannot be done as asked. The message is user-facing."""


class Conflict(Exception):
    """The request clashes with what is on disk. The message is user-facing."""


class WriteFailed(Exception):
    """The script could not be written (read-only folder, no permission, disk full).
    The message is user-facing."""


def _write_failed(error: OSError) -> WriteFailed:
    reason = error.strerror or type(error).__name__
    return WriteFailed(
        f"{SCRIPT_NAME} を書き込めませんでした（{reason}）。"
        "フォルダが読み取り専用でないか、書き込みの権限があるかを確かめてください"
    )


def default_data_dir() -> Path:
    raw = os.environ.get("BEAT_CUT_DATA_DIR")
    return Path(raw) if raw else Path.home() / ".beat-cut"


def utc_now() -> datetime:
    return datetime.now(UTC)


def project_id(script_path: Path) -> str:
    return hashlib.sha256(str(script_path).encode()).hexdigest()[:ID_LENGTH]


def _write_fd(fd: int, text: str) -> None:
    view = memoryview(text.encode("utf-8"))
    while view:
        view = view[os.write(fd, view) :]


def _write_all(fd: int, text: str) -> None:
    """Write `text` to `fd` and close it."""
    try:
        _write_fd(fd, text)
    finally:
        os.close(fd)


def _write_temp(dir_fd: int, name: str, text: str) -> str:
    """Write `text` to a new hidden temp file beside `name` and return the temp's name.
    A temp file left by a failed write is removed."""
    temp = f".{name}.{secrets.token_hex(8)}.tmp"
    fd = os.open(
        temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, FILE_MODE, dir_fd=dir_fd
    )
    try:
        _write_all(fd, text)
    except BaseException:
        _unlink_quietly(temp, dir_fd)
        raise
    return temp


def atomic_write_at(
    dir_fd: int, name: str, text: str, before_replace: Callable[[], None] | None = None
) -> None:
    """Write `name` in the directory `dir_fd` via a temp file and os.replace, so readers
    never see a half-written file. Everything is relative to `dir_fd`, so the directory
    cannot be swapped for a link midway. `before_replace` runs once the temp file is
    complete and may raise to abandon the write."""
    temp = _write_temp(dir_fd, name, text)
    try:
        if before_replace is not None:
            before_replace()
        os.replace(temp, name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
    finally:
        # already gone after a successful replace
        _unlink_quietly(temp, dir_fd)


def _unlink_quietly(name: str, dir_fd: int) -> None:
    with suppress(FileNotFoundError):
        os.unlink(name, dir_fd=dir_fd)


def atomic_write_text(path: Path, text: str) -> None:
    """atomic_write_at for a file in our own data directory, creating the directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    dir_fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        atomic_write_at(dir_fd, path.name, text)
    finally:
        os.close(dir_fd)


def exclusive_write_at(dir_fd: int, name: str, text: str) -> None:
    """Create `name` in the directory `dir_fd` with `text`, never replacing anything there.

    The full text goes to a temp file first and is then published with os.link, which
    fails with FileExistsError when the name exists (also as a symlink). So the name never
    shows a partial file, and a failure only ever removes our own temp file. Where the
    filesystem has no hard links, _create_in_place is used instead.
    """
    temp = _write_temp(dir_fd, name, text)
    try:
        os.link(temp, name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
    except OSError as error:
        if error.errno not in NO_HARD_LINKS:
            raise
        linked = False
    else:
        linked = True
    finally:
        _unlink_quietly(temp, dir_fd)
    if not linked:
        _create_in_place(dir_fd, name, text)


def _create_in_place(dir_fd: int, name: str, text: str) -> None:
    """Exclusive create under the final name, for filesystems without hard links. A reader
    may see the file while it is written. On failure only the file this call created is
    removed: one that replaced it meanwhile has another inode and is left alone."""
    fd = os.open(
        name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, FILE_MODE, dir_fd=dir_fd
    )
    try:
        created = os.fstat(fd)
    except BaseException:
        os.close(fd)
        # Identity is unknown, but this call just created the file under O_EXCL and has
        # written nothing: remove it only while it is still an empty regular file.
        # Only an empty file can ever be removed here, so no content can be lost.
        _unlink_if_empty(dir_fd, name)
        raise
    try:
        _write_fd(fd, text)
        os.fsync(fd)
    except BaseException:
        _unlink_if_same(dir_fd, name, created)
        raise
    finally:
        os.close(fd)


def _unlink_if_empty(dir_fd: int, name: str) -> None:
    with suppress(OSError):
        current = os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
        if stat.S_ISREG(current.st_mode) and current.st_size == 0:
            os.unlink(name, dir_fd=dir_fd)


def _unlink_if_same(dir_fd: int, name: str, created: os.stat_result) -> None:
    with suppress(OSError):
        current = os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
        if (current.st_dev, current.st_ino) == (created.st_dev, created.st_ino):
            os.unlink(name, dir_fd=dir_fd)


def _read_json_file(path: Path) -> object:
    """The file's JSON, or None when it is missing or unreadable."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None


def is_script_file(path: Path) -> bool:
    """A regular file that is not a symlink, in a folder given by its resolved path."""
    try:
        return not path.is_symlink() and path.is_file() and path.parent.resolve() == path.parent
    except (OSError, RuntimeError, ValueError):
        return False


@contextmanager
def folder_descriptor(folder: Path) -> Iterator[int]:
    """A descriptor of the project folder, refusing a folder that became a symlink.
    Raises ProjectNotFound."""
    try:
        dir_fd = open_folder(folder)
    except (OSError, ValueError) as error:
        raise ProjectNotFound(folder) from error
    try:
        yield dir_fd
    finally:
        os.close(dir_fd)


def read_script_at(dir_fd: int) -> bytes:
    """The script's bytes in the folder `dir_fd`, never through a symlink.
    Raises ProjectNotFound."""
    opened = open_file_at(dir_fd, SCRIPT_NAME)
    if opened is None:
        raise ProjectNotFound(SCRIPT_NAME)
    with os.fdopen(opened[0], "rb") as file:
        return file.read()


def read_script_bytes(script_path: Path) -> bytes:
    with folder_descriptor(script_path.parent) as dir_fd:
        return read_script_at(dir_fd)


@dataclass(frozen=True)
class OpenedFile:
    """A checked file, opened for reading. Whoever receives it closes `fd`."""

    fd: int
    size: int
    name: str


# --- registry -------------------------------------------------------------------


@dataclass(frozen=True)
class Entry:
    id: str
    script_path: Path
    opened_at: str  # ISO 8601 in UTC


def _parse_entry(raw: object) -> Entry | None:
    """An entry, or None unless it names an absolute script path under that path's own id.

    The registry file can be edited by hand, so it never decides which file gets written.
    """
    if not isinstance(raw, dict):
        return None
    item = cast(dict[str, object], raw)
    if first_unencodable(item) is not None:
        return None
    values = (item.get("id"), item.get("scriptPath"), item.get("openedAt"))
    if not all(isinstance(value, str) for value in values):
        return None
    id_, raw_path, opened_at = cast(tuple[str, str, str], values)
    path = Path(raw_path)
    if not path.is_absolute() or path.name != SCRIPT_NAME or project_id(path) != id_:
        return None
    return Entry(id=id_, script_path=path, opened_at=opened_at)


class Registry:
    """Recently opened projects in one JSON file. A missing or corrupt file reads as empty.

    Entries touched by this process are also kept in memory, so a project still opens when
    the file cannot be written; it is just not remembered after a restart.
    """

    def __init__(self, path: Path, clock: Clock) -> None:
        self.path = path
        self.clock = clock
        self._lock = threading.Lock()
        self._touched: dict[str, Entry] = {}

    def _read(self) -> list[Entry]:
        data = _read_json_file(self.path)
        stored = data if isinstance(data, list) else []
        entries = {e.id: e for e in map(_parse_entry, stored) if e is not None}
        return list((entries | self._touched).values())

    def touch(self, script_path: Path) -> str:
        """Record that the project was opened now and return its id."""
        id_ = project_id(script_path)
        entry = Entry(id=id_, script_path=script_path, opened_at=self.clock().isoformat())
        with self._lock:
            self._touched[id_] = entry
            raw = [
                {"id": e.id, "scriptPath": str(e.script_path), "openedAt": e.opened_at}
                for e in self._read()
            ]
            # read-only or full data directory: remembered in memory only
            with suppress(OSError):
                atomic_write_text(self.path, json.dumps(raw, ensure_ascii=False, indent=2) + "\n")
        return id_

    def recent(self) -> list[Entry]:
        """Projects whose script still exists, newest first."""
        entries = [e for e in self._read() if is_script_file(e.script_path)]
        return sorted(entries, key=lambda e: e.opened_at, reverse=True)

    def find(self, id_: str) -> Path | None:
        return next((e.script_path for e in self.recent() if e.id == id_), None)


# --- beats cache ----------------------------------------------------------------------


def parse_beat_result(raw: object) -> BeatResult | None:
    """A cached result, or None when it is malformed."""
    if not isinstance(raw, dict) or first_unencodable(raw) is not None:
        return None
    item = cast(dict[str, object], raw)
    raw_beats = item.get("beats")
    if not isinstance(raw_beats, list):
        return None
    beats = [finite_float(b) for b in raw_beats]
    tempo, duration = finite_float(item.get("tempo")), finite_float(item.get("duration"))
    if tempo is None or duration is None or None in beats:
        return None
    return BeatResult(beats=cast(list[float], beats), tempo=tempo, duration=duration)


class BeatsCache:
    """Detected beats per audio file, keyed by its resolved path, size and mtime."""

    def __init__(self, directory: Path, detect: Detector) -> None:
        self.directory = directory
        self.detect = detect

    def _entry_path(self, audio: Path) -> Path:
        stat = audio.stat()
        key = f"{audio.resolve()}\0{stat.st_size}\0{stat.st_mtime_ns}"
        return self.directory / f"{hashlib.sha256(key.encode()).hexdigest()}.json"

    def get(self, audio: Path) -> BeatResult:
        """Cached beats, or detect and cache them. Raises AudioDecodeError."""
        entry = self._entry_path(audio)
        cached = parse_beat_result(_read_json_file(entry))
        if cached is not None:
            return cached
        result = self.detect(audio)
        # a cache that cannot be written only means detecting again next time
        with suppress(OSError):
            atomic_write_text(entry, json.dumps(asdict(result)))
        return result


# --- projects --------------------------------------------------------------------------


def _folder_of(path: object) -> Path:
    if not isinstance(path, str) or not Path(path).is_absolute() or not Path(path).is_dir():
        raise InvalidRequest("path には既存のフォルダの絶対パスを指定してください")
    return Path(path).resolve()


def _audio_path(folder: Path, relative: str) -> Path:
    audio = resolve_file(folder, relative, AUDIO_EXTENSIONS)
    if audio is None:
        kinds = " / ".join(sorted(ext.removeprefix(".") for ext in AUDIO_EXTENSIONS))
        raise ScriptError(
            [f'audio: "{relative}" はフォルダの中の曲のファイル（{kinds}）にしてください']
        )
    return audio


def _images_dir(folder: Path, relative: str) -> Path:
    directory = resolve_dir(folder, relative)
    if directory is None:
        raise ScriptError([f'images: "{relative}" はフォルダの中のフォルダにしてください'])
    return directory


def _read_header_text(raw: bytes) -> tuple[object, Header]:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ScriptError([f"{SCRIPT_NAME} が UTF-8 のテキストとして読めません"]) from error
    data = load_json(text)
    return data, read_header(data)


def _image_names(folder: Path, raw: bytes) -> list[str]:
    """The images the script points at, or none when its header cannot be read."""
    try:
        _, header = _read_header_text(raw)
        return list_images(_images_dir(folder, header.images), folder)
    except ScriptError:
        return []


def compute_version(raw: bytes, image_names: list[str]) -> str:
    digest = hashlib.sha256(raw)
    digest.update(b"\0")
    digest.update(json.dumps(image_names, ensure_ascii=False).encode())
    return digest.hexdigest()


@dataclass(frozen=True)
class Loaded:
    """A validated script with the beats and images it was checked against."""

    script: Script
    beats: BeatResult
    image_names: list[str]


class Projects:
    """Everything the project endpoints do, without HTTP. Methods block; call them from a
    thread pool."""

    def __init__(self, data_dir: Path, detect: Detector, clock: Clock = utc_now) -> None:
        self.registry = Registry(data_dir / "projects.json", clock)
        self.cache = BeatsCache(data_dir / "cache", detect)
        # Serialises read-check-write of script files.
        self._lock = threading.Lock()

    def _script_path(self, id_: str) -> Path:
        path = self.registry.find(id_)
        if path is None:
            raise ProjectNotFound(id_)
        return path

    def _beats(self, audio: Path) -> BeatResult:
        try:
            return self.cache.get(audio)
        except AudioDecodeError as error:
            raise ScriptError([f"audio: {error}"]) from error

    def _version_at(self, dir_fd: int, folder: Path) -> str:
        raw = read_script_at(dir_fd)
        return compute_version(raw, _image_names(folder, raw))

    def open(self, path: object) -> dict[str, object]:
        folder = _folder_of(path)
        script_path = folder / SCRIPT_NAME
        if script_path.is_symlink() or (script_path.exists() and not script_path.is_file()):
            raise InvalidRequest(
                f"{SCRIPT_NAME} がシンボリックリンクか、ふつうのファイルではありません。"
                "フォルダの中に実体のファイルとして置いてください"
            )
        if script_path.is_file():
            return {"id": self.registry.touch(script_path)}
        candidates = {"audio": list_audio(folder, folder), "imageDirs": list_image_dirs(folder)}
        return {"candidates": candidates}

    def create(self, path: object, audio: object, images: object) -> str:
        folder = _folder_of(path)
        if not isinstance(audio, str) or not isinstance(images, str):
            raise InvalidRequest("audio と images にはフォルダからの相対パスを書いてください")
        script_path = folder / SCRIPT_NAME
        exists = Conflict(f"このフォルダにはもう {SCRIPT_NAME} があります")
        # A quick check before the slow beat detection; the exclusive create below is
        # what guarantees an existing file is never replaced.
        if script_path.exists() or script_path.is_symlink():
            raise exists
        try:
            names = list_images(_images_dir(folder, images), folder)
            beats = self._beats(_audio_path(folder, audio))
        except ScriptError as error:
            raise InvalidRequest(str(error)) from error
        text = serialize(build_initial(audio, images, beats, names))
        try:
            with folder_descriptor(folder) as dir_fd:
                exclusive_write_at(dir_fd, SCRIPT_NAME, text)
        except FileExistsError as error:
            raise exists from error
        except OSError as error:
            raise _write_failed(error) from error
        return self.registry.touch(script_path)

    def recent(self) -> list[dict[str, object]]:
        return [
            {
                "id": entry.id,
                "name": entry.script_path.parent.name,
                "path": str(entry.script_path.parent),
                "openedAt": entry.opened_at,
            }
            for entry in self.registry.recent()
        ]

    def _inspect(self, folder: Path, raw: bytes, state: dict[str, object]) -> None:
        """Fill `state` step by step; a ScriptError leaves what was found so far."""
        data, header = _read_header_text(raw)
        state["images"] = names = list_images(_images_dir(folder, header.images), folder)
        state["audioName"] = header.audio
        beats = self._beats(_audio_path(folder, header.audio))
        state["beats"] = asdict(beats)
        state["script"] = to_json(validate(data, beats, names))

    def load(self, folder: Path) -> Loaded:
        """Read and validate the script in `folder` (an absolute, resolved path).
        Raises ProjectNotFound when there is no script file, ScriptError when it is invalid."""
        data, header = _read_header_text(read_script_bytes(folder / SCRIPT_NAME))
        names = list_images(_images_dir(folder, header.images), folder)
        beats = self._beats(_audio_path(folder, header.audio))
        return Loaded(script=validate(data, beats, names), beats=beats, image_names=names)

    def detail(self, id_: str) -> dict[str, object]:
        script_path = self._script_path(id_)
        self.registry.touch(script_path)
        folder = script_path.parent
        raw = read_script_bytes(script_path)
        state: dict[str, object] = {
            "audioName": None,
            "images": [],
            "beats": None,
            "script": None,
            "scriptError": None,
        }
        try:
            self._inspect(folder, raw, state)
        except ScriptError as error:
            state["scriptError"] = str(error)
        return {
            "id": id_,
            "name": folder.name,
            "path": str(folder),
            "version": compute_version(raw, _image_names(folder, raw)),
            **state,
        }

    def version(self, id_: str) -> str:
        folder = self._script_path(id_).parent
        with folder_descriptor(folder) as dir_fd:
            return self._version_at(dir_fd, folder)

    def _header(self, script_path: Path) -> Header:
        try:
            return _read_header_text(read_script_bytes(script_path))[1]
        except ScriptError as error:
            raise ProjectNotFound(script_path) from error

    def audio_file(self, id_: str) -> Path:
        script_path = self._script_path(id_)
        try:
            return _audio_path(script_path.parent, self._header(script_path).audio)
        except ScriptError as error:
            raise ProjectNotFound(id_) from error

    def image_file(self, id_: str, name: str) -> Path:
        script_path = self._script_path(id_)
        folder = script_path.parent
        try:
            directory = _images_dir(folder, self._header(script_path).images)
        except ScriptError as error:
            raise ProjectNotFound(id_) from error
        if name not in list_images(directory, folder):
            raise ProjectNotFound(name)
        return (directory / name).resolve()

    def _open(self, folder: Path, path: Path) -> OpenedFile:
        opened = open_inside(folder, path)
        if opened is None:
            raise ProjectNotFound(path)
        return OpenedFile(fd=opened[0], size=opened[1], name=path.name)

    def open_audio(self, id_: str) -> OpenedFile:
        return self._open(self._script_path(id_).parent, self.audio_file(id_))

    def open_image(self, id_: str, name: str) -> OpenedFile:
        return self._open(self._script_path(id_).parent, self.image_file(id_, name))

    def _checked_text(self, folder: Path, data: object) -> str:
        header = read_header(data)
        names = list_images(_images_dir(folder, header.images), folder)
        beats = self._beats(_audio_path(folder, header.audio))
        return serialize(validate(data, beats, names))

    def save_script(self, id_: str, data: object, base_version: object) -> str:
        """Validate and write the script unless the file changed since `base_version`."""
        script_path = self._script_path(id_)
        if not isinstance(base_version, str):
            raise InvalidRequest("baseVersion には読み込んだときの version を書いてください")
        try:
            text = self._checked_text(script_path.parent, data)
        except ScriptError as error:
            raise InvalidRequest(str(error)) from error

        folder = script_path.parent
        # The lock keeps our own writes apart. Editors outside this process share no lock
        # with us, so the version is checked again right before the replace; the window
        # left between that check and os.replace is accepted. Reads and the write go
        # through one descriptor of the folder, so a folder swapped for a link meanwhile
        # is never written through.
        with self._lock, folder_descriptor(folder) as dir_fd:

            def check_unchanged() -> None:
                if self._version_at(dir_fd, folder) != base_version:
                    raise Conflict("台本がほかの場所で変更されています。読み込み直してください")

            check_unchanged()
            try:
                atomic_write_at(dir_fd, SCRIPT_NAME, text, before_replace=check_unchanged)
            except OSError as error:
                raise _write_failed(error) from error
            return self._version_at(dir_fd, folder)
