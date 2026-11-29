import errno
import json
import os
from collections.abc import Callable, Iterator
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from beat_cut_server.beats import AudioDecodeError, BeatResult
from beat_cut_server.materials import (
    list_audio,
    list_image_dirs,
    list_images,
    name_sort_key,
    resolve_dir,
    resolve_file,
    resolve_inside,
)
from beat_cut_server.projects import (
    BeatsCache,
    Conflict,
    InvalidRequest,
    ProjectNotFound,
    Projects,
    Registry,
    WriteFailed,
    atomic_write_text,
    default_data_dir,
    exclusive_write_at,
    parse_beat_result,
    project_id,
)
from beat_cut_server.script import SCRIPT_NAME, load_json

RESULT = BeatResult(beats=[i * 0.5 for i in range(12)], tempo=120.0, duration=6.0)


class FakeDetector:
    def __init__(self, result: BeatResult = RESULT, error: Exception | None = None) -> None:
        self.result = result
        self.error = error
        self.calls: list[Path] = []

    def __call__(self, path: Path) -> BeatResult:
        self.calls.append(path)
        if self.error is not None:
            raise self.error
        return self.result


class FakeClock:
    def __init__(self) -> None:
        self.now = datetime(2026, 1, 1, tzinfo=UTC)

    def __call__(self) -> datetime:
        self.now += timedelta(seconds=1)
        return self.now


def make_folder(root: Path, images: list[str] | None = None) -> Path:
    folder = root / "work"
    (folder / "panels").mkdir(parents=True)
    (folder / "song.mp3").write_bytes(b"audio")
    for name in images if images is not None else ["01.png", "02.png", "10.png"]:
        (folder / "panels" / name).write_bytes(b"img")
    return folder.resolve()


# --- materials ------------------------------------------------------------------


def test_names_sort_numerically_and_without_case() -> None:
    names = ["10.png", "b.png", "2.png", "A.png", "a10.png", "a2.png", "01.png"]
    assert sorted(names, key=name_sort_key) == [
        "01.png",
        "2.png",
        "10.png",
        "A.png",
        "a2.png",
        "a10.png",
        "b.png",
    ]


def test_image_listing_filters_and_sorts(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    for name in ["10.png", "2.JPG", ".hidden.png", "notes.txt", "1.webp", "x.avif"]:
        (root / name).write_bytes(b"x")
    (root / "dir.png").mkdir()

    assert list_images(root, root) == ["1.webp", "2.JPG", "10.png", "x.avif"]


def test_listing_skips_symlinks_pointing_outside(tmp_path: Path) -> None:
    outside = tmp_path / "outside.png"
    outside.write_bytes(b"x")
    root = tmp_path / "root"
    root.mkdir()
    (root / "link.png").symlink_to(outside)
    (root / "real.png").write_bytes(b"x")
    root = root.resolve()

    assert list_images(root, root) == ["real.png"]


def test_audio_and_image_dir_candidates(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    (root / "song.mp3").write_bytes(b"x")
    (root / "b.WAV").write_bytes(b"x")
    (root / "cover.png").write_bytes(b"x")
    for sub in ["panels", "empty", ".cache"]:
        (root / sub).mkdir()
    (root / "panels" / "1.png").write_bytes(b"x")
    (root / ".cache" / "1.png").write_bytes(b"x")

    assert list_audio(root, root) == ["b.WAV", "song.mp3"]
    assert list_image_dirs(root) == [".", "panels"]
    (root / "cover.png").unlink()
    assert list_image_dirs(root) == ["panels"]


def test_resolution_stays_inside_the_folder(tmp_path: Path) -> None:
    root = (tmp_path / "root").resolve()
    (root / "sub").mkdir(parents=True)
    (root / "a.mp3").write_bytes(b"x")
    (tmp_path / "secret.mp3").write_bytes(b"x")
    (root / "out.mp3").symlink_to(tmp_path / "secret.mp3")
    (root / "outdir").symlink_to(tmp_path)

    assert resolve_file(root, "a.mp3", frozenset({".mp3"})) == root / "a.mp3"
    assert resolve_file(root, "sub/../a.mp3", frozenset({".mp3"})) == root / "a.mp3"
    assert resolve_file(root, "../secret.mp3", frozenset({".mp3"})) is None
    assert resolve_file(root, str(root / "a.mp3"), frozenset({".mp3"})) is None
    assert resolve_file(root, "out.mp3", frozenset({".mp3"})) is None
    assert resolve_file(root, "a.mp3", frozenset({".wav"})) is None
    assert resolve_file(root, "sub", frozenset({""})) is None
    assert resolve_file(root, "missing.mp3", frozenset({".mp3"})) is None
    assert resolve_dir(root, ".") == root
    assert resolve_dir(root, "outdir") is None
    assert resolve_dir(root, "a.mp3") is None
    assert resolve_inside(root, "") is None


# --- small helpers ------------------------------------------------------------------


def test_default_data_dir_reads_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BEAT_CUT_DATA_DIR", "/somewhere")
    assert default_data_dir() == Path("/somewhere")
    monkeypatch.delenv("BEAT_CUT_DATA_DIR")
    assert default_data_dir() == Path.home() / ".beat-cut"


def test_project_id_is_stable_and_short() -> None:
    assert project_id(Path("/a/beat-cut.json")) == project_id(Path("/a/beat-cut.json"))
    assert project_id(Path("/a/beat-cut.json")) != project_id(Path("/b/beat-cut.json"))
    assert len(project_id(Path("/a"))) == 16


def test_atomic_write_leaves_no_temp_file(tmp_path: Path) -> None:
    target = tmp_path / "deep" / "file.json"
    atomic_write_text(target, "one")
    atomic_write_text(target, "two")

    assert target.read_text() == "two"
    assert [p.name for p in target.parent.iterdir()] == ["file.json"]


def test_atomic_write_failure_keeps_the_old_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "file.json"
    target.write_text("old")

    def fail(*_: object, **__: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(OSError):
        atomic_write_text(target, "new")
    assert target.read_text() == "old"
    assert [p.name for p in tmp_path.iterdir()] == ["file.json"]


# --- registry -------------------------------------------------------------------------


@pytest.mark.parametrize("content", [None, "", "{not json", '{"a": 1}', '[1, {"id": 2}]'])
def test_missing_or_corrupt_registry_reads_as_empty(tmp_path: Path, content: str | None) -> None:
    path = tmp_path / "projects.json"
    if content is not None:
        path.write_text(content)
    registry = Registry(path, FakeClock())

    assert registry.recent() == []
    script = tmp_path / SCRIPT_NAME
    script.write_text("{}")
    registry.touch(script)
    assert [e.script_path for e in registry.recent()] == [script]


def test_registry_lists_newest_first_and_drops_stale_entries(tmp_path: Path) -> None:
    registry = Registry(tmp_path / "data" / "projects.json", FakeClock())
    scripts = []
    for name in ["a", "b", "c"]:
        (tmp_path / name).mkdir()
        script = tmp_path / name / SCRIPT_NAME
        script.write_text("{}")
        scripts.append(script)
        registry.touch(script)
    registry.touch(scripts[0])
    scripts[1].unlink()

    assert [e.script_path for e in registry.recent()] == [scripts[0], scripts[2]]
    assert registry.find(project_id(scripts[1])) is None
    assert registry.find(project_id(scripts[2])) == scripts[2]


# --- beats cache ------------------------------------------------------------------------


def test_cache_hit_avoids_detection(tmp_path: Path) -> None:
    audio = tmp_path / "song.mp3"
    audio.write_bytes(b"audio")
    detector = FakeDetector()
    cache = BeatsCache(tmp_path / "cache", detector)

    assert cache.get(audio) == RESULT
    assert BeatsCache(tmp_path / "cache", detector).get(audio) == RESULT
    assert len(detector.calls) == 1


def test_cache_is_invalidated_when_the_audio_changes(tmp_path: Path) -> None:
    audio = tmp_path / "song.mp3"
    audio.write_bytes(b"audio")
    detector = FakeDetector()
    cache = BeatsCache(tmp_path / "cache", detector)
    cache.get(audio)

    audio.write_bytes(b"other audio")
    cache.get(audio)
    stat = audio.stat()
    os.utime(audio, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))
    cache.get(audio)

    assert len(detector.calls) == 3


def test_malformed_cache_entry_is_recomputed(tmp_path: Path) -> None:
    audio = tmp_path / "song.mp3"
    audio.write_bytes(b"audio")
    detector = FakeDetector()
    cache = BeatsCache(tmp_path / "cache", detector)
    cache.get(audio)
    (entry,) = (tmp_path / "cache").iterdir()
    entry.write_text('{"beats": "nope"}')

    assert cache.get(audio) == RESULT
    assert len(detector.calls) == 2
    assert parse_beat_result(json.loads(entry.read_text())) == RESULT


def test_detection_error_is_not_cached(tmp_path: Path) -> None:
    audio = tmp_path / "song.mp3"
    audio.write_bytes(b"audio")
    cache = BeatsCache(tmp_path / "cache", FakeDetector(error=AudioDecodeError("bad")))

    with pytest.raises(AudioDecodeError):
        cache.get(audio)
    assert not (tmp_path / "cache").exists()


@pytest.mark.parametrize(
    "raw",
    [
        None,
        [],
        {"beats": [1.0], "tempo": 1.0},
        {"beats": [True], "tempo": 1.0, "duration": 1.0},
        {"beats": [1.0], "tempo": "x", "duration": 1.0},
        {"beats": [float("nan")], "tempo": 1.0, "duration": 1.0},
    ],
)
def test_parse_beat_result_rejects_malformed(raw: object) -> None:
    assert parse_beat_result(raw) is None


# --- projects -------------------------------------------------------------------------


def make_projects(tmp_path: Path, detector: FakeDetector | None = None) -> Projects:
    return Projects(tmp_path / "data", detector or FakeDetector(), FakeClock())


def test_open_without_script_lists_candidates_and_writes_nothing(tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    projects = make_projects(tmp_path)

    assert projects.open(str(folder)) == {
        "candidates": {"audio": ["song.mp3"], "imageDirs": ["panels"]}
    }
    assert not (folder / SCRIPT_NAME).exists()
    assert not (tmp_path / "data").exists()


@pytest.mark.parametrize("path", [None, 3, "relative/dir", "/does/not/exist"])
def test_open_rejects_bad_paths(tmp_path: Path, path: object) -> None:
    with pytest.raises(InvalidRequest):
        make_projects(tmp_path).open(path)


def test_open_rejects_a_file_path(tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    with pytest.raises(InvalidRequest):
        make_projects(tmp_path).open(str(folder / "song.mp3"))


def test_create_writes_the_initial_script_and_registers(tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    projects = make_projects(tmp_path)

    id_ = projects.create(str(folder), "song.mp3", "panels")

    data = load_json((folder / SCRIPT_NAME).read_text())
    assert data["cuts"] == [
        {"at": "1:1", "image": "01.png"},
        {"at": "2:1", "image": "02.png"},
        {"at": "3:1", "image": "10.png"},
    ]
    assert projects.open(str(folder)) == {"id": id_}
    assert projects.detail(id_)["scriptError"] is None


def test_create_refuses_an_existing_script(tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    (folder / SCRIPT_NAME).write_text("mine")

    with pytest.raises(Conflict):
        make_projects(tmp_path).create(str(folder), "song.mp3", "panels")
    assert (folder / SCRIPT_NAME).read_text() == "mine"


@pytest.mark.parametrize(
    ("audio", "images"),
    [("../song.mp3", "panels"), ("song.mp3", ".."), ("panels", "panels"), (None, "panels")],
)
def test_create_rejects_materials_outside_or_missing(
    tmp_path: Path, audio: object, images: object
) -> None:
    folder = make_folder(tmp_path)
    (tmp_path / "song.mp3").write_bytes(b"x")
    detector = FakeDetector()

    with pytest.raises(InvalidRequest):
        make_projects(tmp_path, detector).create(str(folder), audio, images)
    assert not (folder / SCRIPT_NAME).exists()
    assert detector.calls == []


def test_create_reports_undecodable_audio(tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    projects = make_projects(tmp_path, FakeDetector(error=AudioDecodeError("読めません")))

    with pytest.raises(InvalidRequest, match="audio: 読めません"):
        projects.create(str(folder), "song.mp3", "panels")
    assert not (folder / SCRIPT_NAME).exists()


def test_version_changes_when_an_image_is_added(tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    projects = make_projects(tmp_path)
    id_ = projects.create(str(folder), "song.mp3", "panels")
    before = projects.version(id_)

    assert projects.version(id_) == before
    (folder / "panels" / "03.png").write_bytes(b"x")
    assert projects.version(id_) != before
    assert projects.detail(id_)["version"] == projects.version(id_)


def test_version_changes_when_the_script_is_edited(tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    projects = make_projects(tmp_path)
    id_ = projects.create(str(folder), "song.mp3", "panels")
    before = projects.version(id_)

    (folder / SCRIPT_NAME).write_text((folder / SCRIPT_NAME).read_text() + " ")
    assert projects.version(id_) != before


def test_detail_of_a_broken_script_keeps_what_it_found(tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    projects = make_projects(tmp_path)
    id_ = projects.create(str(folder), "song.mp3", "panels")
    (folder / "song.mp3").unlink()

    detail = projects.detail(id_)

    assert detail["script"] is None
    assert detail["beats"] is None
    assert detail["images"] == ["01.png", "02.png", "10.png"]
    assert 'audio: "song.mp3"' in str(detail["scriptError"])


def test_unknown_id_is_not_found(tmp_path: Path) -> None:
    with pytest.raises(ProjectNotFound):
        make_projects(tmp_path).detail("0" * 16)


def test_image_file_only_serves_listed_images(tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    (folder / "panels" / "notes.txt").write_text("x")
    projects = make_projects(tmp_path)
    id_ = projects.create(str(folder), "song.mp3", "panels")

    assert projects.image_file(id_, "02.png") == folder / "panels" / "02.png"
    for name in ["notes.txt", "../song.mp3", "missing.png"]:
        with pytest.raises(ProjectNotFound):
            projects.image_file(id_, name)
    assert projects.audio_file(id_) == folder / "song.mp3"


# --- exclusive creation -----------------------------------------------------------------


def test_create_never_replaces_a_script_that_appears_after_the_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = make_folder(tmp_path)
    script = folder / SCRIPT_NAME
    script.write_text("written by someone else")
    # The existence check misses it, as if the file appeared right after the check.
    real_exists, real_is_symlink = Path.exists, Path.is_symlink
    monkeypatch.setattr(Path, "exists", lambda p, **kw: p != script and real_exists(p, **kw))
    monkeypatch.setattr(Path, "is_symlink", lambda p: p != script and real_is_symlink(p))

    with pytest.raises(Conflict):
        make_projects(tmp_path).create(str(folder), "song.mp3", "panels")
    assert script.read_text() == "written by someone else"
    assert sorted(p.name for p in folder.iterdir()) == [SCRIPT_NAME, "panels", "song.mp3"]


@pytest.fixture
def dir_fd(tmp_path: Path) -> Iterator[int]:
    fd = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    yield fd
    os.close(fd)


def test_exclusive_write_publishes_only_a_complete_file(
    tmp_path: Path, dir_fd: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / SCRIPT_NAME
    real_write = os.write
    seen_while_writing: list[bool] = []

    def write_then_fail(fd: int, data: bytes) -> int:
        seen_while_writing.append(target.exists())
        real_write(fd, bytes(data[:3]))
        raise OSError("disk full")

    monkeypatch.setattr(os, "write", write_then_fail)
    with pytest.raises(OSError, match="disk full"):
        exclusive_write_at(dir_fd, SCRIPT_NAME, "hello world")
    monkeypatch.undo()

    assert seen_while_writing == [False]
    assert list(tmp_path.iterdir()) == []


def test_exclusive_write_creates_the_file(tmp_path: Path, dir_fd: int) -> None:
    exclusive_write_at(dir_fd, SCRIPT_NAME, "new")

    assert (tmp_path / SCRIPT_NAME).read_text() == "new"
    assert [p.name for p in tmp_path.iterdir()] == [SCRIPT_NAME]


def test_exclusive_write_refuses_an_existing_file(tmp_path: Path, dir_fd: int) -> None:
    target = tmp_path / SCRIPT_NAME
    target.write_text("old")

    with pytest.raises(FileExistsError):
        exclusive_write_at(dir_fd, SCRIPT_NAME, "new")
    assert target.read_text() == "old"
    assert [p.name for p in tmp_path.iterdir()] == [SCRIPT_NAME]


@pytest.mark.parametrize("then_fail", [False, True])
def test_a_file_that_appears_during_the_write_is_neither_replaced_nor_deleted(
    tmp_path: Path, dir_fd: int, monkeypatch: pytest.MonkeyPatch, then_fail: bool
) -> None:
    target = tmp_path / SCRIPT_NAME
    real_write = os.write

    def someone_else_saves(fd: int, data: bytes) -> int:
        target.write_text("theirs")
        if then_fail:
            raise OSError("disk full")
        return real_write(fd, data)

    monkeypatch.setattr(os, "write", someone_else_saves)
    with pytest.raises(OSError):  # FileExistsError is an OSError too
        exclusive_write_at(dir_fd, SCRIPT_NAME, "ours")
    monkeypatch.undo()

    assert target.read_text() == "theirs"
    assert [p.name for p in tmp_path.iterdir()] == [SCRIPT_NAME]


@pytest.mark.parametrize("error", [RuntimeError("loop"), OSError("loop"), ValueError("nul")])
def test_resolve_errors_mean_not_usable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    root = tmp_path.resolve()

    def fail(*_: object, **__: object) -> Path:
        raise error

    monkeypatch.setattr(Path, "resolve", fail)
    assert resolve_inside(root, "song.mp3") is None


# --- filesystems without hard links -------------------------------------------------------


@pytest.fixture(params=[errno.EPERM, errno.ENOTSUP])
def no_hard_links(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> int:
    code = request.param

    def refuse(*_: object, **__: object) -> None:
        raise OSError(code, os.strerror(code))

    monkeypatch.setattr(os, "link", refuse)
    return code


def test_create_falls_back_when_hard_links_are_unsupported(
    tmp_path: Path, no_hard_links: int
) -> None:
    folder = make_folder(tmp_path)
    projects = make_projects(tmp_path)

    id_ = projects.create(str(folder), "song.mp3", "panels")

    assert projects.detail(id_)["scriptError"] is None
    assert sorted(p.name for p in folder.iterdir()) == [SCRIPT_NAME, "panels", "song.mp3"]


def test_fallback_refuses_an_existing_file(tmp_path: Path, dir_fd: int, no_hard_links: int) -> None:
    target = tmp_path / SCRIPT_NAME
    target.write_text("old")

    with pytest.raises(FileExistsError):
        exclusive_write_at(dir_fd, SCRIPT_NAME, "new")
    assert target.read_text() == "old"
    assert [p.name for p in tmp_path.iterdir()] == [SCRIPT_NAME]


def test_create_with_fallback_is_a_conflict_for_a_file_that_appears(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_hard_links: int
) -> None:
    folder = make_folder(tmp_path)
    script = folder / SCRIPT_NAME
    script.write_text("written by someone else")
    real_exists, real_is_symlink = Path.exists, Path.is_symlink
    monkeypatch.setattr(Path, "exists", lambda p, **kw: p != script and real_exists(p, **kw))
    monkeypatch.setattr(Path, "is_symlink", lambda p: p != script and real_is_symlink(p))

    with pytest.raises(Conflict):
        make_projects(tmp_path).create(str(folder), "song.mp3", "panels")
    assert script.read_text() == "written by someone else"


@pytest.mark.parametrize("replaced_meanwhile", [False, True])
def test_fallback_write_failure_removes_only_its_own_file(
    tmp_path: Path,
    dir_fd: int,
    monkeypatch: pytest.MonkeyPatch,
    no_hard_links: int,
    replaced_meanwhile: bool,
) -> None:
    target = tmp_path / SCRIPT_NAME
    real_write = os.write
    calls: list[int] = []

    def fail_in_fallback(fd: int, data: bytes) -> int:
        calls.append(fd)
        if len(calls) == 1:  # the temp file
            return real_write(fd, data)
        if replaced_meanwhile:
            target.unlink()
            target.write_text("theirs")
        raise OSError(errno.ENOSPC, "disk full")

    monkeypatch.setattr(os, "write", fail_in_fallback)
    with pytest.raises(OSError, match="disk full"):
        exclusive_write_at(dir_fd, SCRIPT_NAME, "ours")
    monkeypatch.undo()

    if replaced_meanwhile:
        assert target.read_text() == "theirs"
        assert [p.name for p in tmp_path.iterdir()] == [SCRIPT_NAME]
    else:
        assert list(tmp_path.iterdir()) == []


# --- folders we cannot write to ------------------------------------------------------------


@pytest.fixture
def read_only(tmp_path: Path) -> Iterator[Callable[[Path], None]]:
    locked: list[Path] = []

    def lock(path: Path) -> None:
        path.chmod(0o555)
        locked.append(path)

    yield lock
    for path in locked:
        path.chmod(0o755)


def test_create_in_a_read_only_folder_is_a_readable_error(
    tmp_path: Path, read_only: Callable[[Path], None]
) -> None:
    folder = make_folder(tmp_path)
    read_only(folder)

    with pytest.raises(WriteFailed, match="書き込めません"):
        make_projects(tmp_path).create(str(folder), "song.mp3", "panels")
    assert not (folder / SCRIPT_NAME).exists()


def test_save_in_a_read_only_folder_is_a_readable_error(
    tmp_path: Path, read_only: Callable[[Path], None]
) -> None:
    folder = make_folder(tmp_path)
    projects = make_projects(tmp_path)
    id_ = projects.create(str(folder), "song.mp3", "panels")
    detail = projects.detail(id_)
    before = (folder / SCRIPT_NAME).read_text()
    read_only(folder)

    with pytest.raises(WriteFailed, match="書き込めません"):
        projects.save_script(id_, {**detail["script"], "cuts": []}, detail["version"])
    assert (folder / SCRIPT_NAME).read_text() == before


def test_fallback_fstat_failure_leaves_no_empty_script(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, no_hard_links: int
) -> None:
    folder = make_folder(tmp_path)
    projects = make_projects(tmp_path)

    def failing_fstat(fd: int) -> os.stat_result:
        raise OSError(errno.EIO, "I/O error")

    monkeypatch.setattr(os, "fstat", failing_fstat)
    with pytest.raises(WriteFailed, match="書き込めません"):
        projects.create(str(folder), "song.mp3", "panels")
    monkeypatch.undo()

    assert not (folder / SCRIPT_NAME).exists()
    assert sorted(p.name for p in folder.iterdir()) == ["panels", "song.mp3"]


def test_fallback_fstat_failure_keeps_a_file_with_content(
    tmp_path: Path, dir_fd: int, monkeypatch: pytest.MonkeyPatch, no_hard_links: int
) -> None:
    target = tmp_path / SCRIPT_NAME
    real_open = os.open

    def open_then_someone_writes(*args: object, **kwargs: object) -> int:
        fd = real_open(*args, **kwargs)  # type: ignore[arg-type]
        if args and args[0] == SCRIPT_NAME:
            target.write_text("theirs")
        return fd

    def failing_fstat(fd: int) -> os.stat_result:
        raise OSError(errno.EIO, "I/O error")

    monkeypatch.setattr(os, "open", open_then_someone_writes)
    monkeypatch.setattr(os, "fstat", failing_fstat)
    with pytest.raises(OSError):
        exclusive_write_at(dir_fd, SCRIPT_NAME, "ours")
    monkeypatch.undo()

    assert target.read_text() == "theirs"


# --- data directory we cannot write to ------------------------------------------------------


def test_read_only_data_dir_still_creates_and_opens_projects(
    tmp_path: Path, read_only: Callable[[Path], None]
) -> None:
    folder = make_folder(tmp_path)
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    read_only(data_dir)
    detector = FakeDetector()
    projects = Projects(data_dir, detector, FakeClock())

    id_ = projects.create(str(folder), "song.mp3", "panels")
    detail = projects.detail(id_)

    assert detail["beats"] == asdict(RESULT)
    assert detail["scriptError"] is None
    assert projects.open(str(folder)) == {"id": id_}
    assert [entry["id"] for entry in projects.recent()] == [id_]
    assert list(data_dir.iterdir()) == []
    # nothing was cached, so every read detects again
    assert len(detector.calls) == 2
    projects.detail(id_)
    assert len(detector.calls) == 3


def test_cache_write_failure_returns_the_detected_beats(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    audio = tmp_path / "song.mp3"
    audio.write_bytes(b"audio")
    detector = FakeDetector()
    cache = BeatsCache(tmp_path / "cache", detector)

    def disk_full(*_: object, **__: object) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(os, "replace", disk_full)
    assert cache.get(audio) == RESULT
    assert cache.get(audio) == RESULT
    assert len(detector.calls) == 2


def test_registry_remembers_in_memory_when_the_file_cannot_be_written(
    tmp_path: Path, read_only: Callable[[Path], None]
) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    read_only(data_dir)
    script = tmp_path / SCRIPT_NAME
    script.write_text("{}")
    registry = Registry(data_dir / "projects.json", FakeClock())

    id_ = registry.touch(script.resolve())

    assert registry.find(id_) == script.resolve()
    assert not (data_dir / "projects.json").exists()


@pytest.mark.parametrize(
    "raw",
    [
        {"beats": [10**400], "tempo": 1.0, "duration": 1.0},
        {"beats": [1.0], "tempo": 10**400, "duration": 1.0},
        {"beats": [1.0], "tempo": 1.0, "duration": -(10**400)},
    ],
)
def test_parse_beat_result_rejects_huge_integers(raw: object) -> None:
    assert parse_beat_result(raw) is None


@pytest.mark.parametrize("field", ["beats", "tempo", "duration"])
def test_huge_integer_in_the_cache_means_detect_again(tmp_path: Path, field: str) -> None:
    audio = tmp_path / "song.mp3"
    audio.write_bytes(b"audio")
    detector = FakeDetector()
    cache = BeatsCache(tmp_path / "cache", detector)
    cache.get(audio)
    (entry,) = (tmp_path / "cache").iterdir()
    data = json.loads(entry.read_text())
    data[field] = [10**400] if field == "beats" else 10**400
    entry.write_text(json.dumps(data))

    assert cache.get(audio) == RESULT
    assert len(detector.calls) == 2


def test_listing_skips_names_that_cannot_be_utf8_encoded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Linux decodes undecodable file name bytes to lone surrogates; macOS cannot make one.
    root = tmp_path.resolve()
    (root / "ok.png").write_bytes(b"x")
    (root / "sub").mkdir()
    (root / "sub" / "1.png").write_bytes(b"x")
    real_iterdir = Path.iterdir

    def with_bad_names(path: Path) -> Iterator[Path]:
        yield from real_iterdir(path)
        yield path / "\udcff.png"
        yield path / "\udcffdir"

    monkeypatch.setattr(Path, "iterdir", with_bad_names)
    assert list_images(root, root) == ["ok.png"]
    assert list_image_dirs(root) == [".", "sub"]
