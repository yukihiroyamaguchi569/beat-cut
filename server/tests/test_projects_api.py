import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from beat_cut_server import projects as projects_module
from beat_cut_server.app import DEFAULT_ALLOWED_ORIGINS, create_app
from beat_cut_server.projects import Projects, project_id
from beat_cut_server.projects_api import MAX_JSON_BYTES
from beat_cut_server.script import SCRIPT_NAME

from .test_projects import RESULT, FakeClock, FakeDetector, make_folder

HEADERS = {"Origin": "http://localhost:5173"}


@pytest.fixture
def detector() -> FakeDetector:
    return FakeDetector()


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    return tmp_path / "data"


@pytest.fixture
def client(detector: FakeDetector, data_dir: Path) -> TestClient:
    app = create_app(
        detect=detector,
        allowed_origins=DEFAULT_ALLOWED_ORIGINS,
        data_dir=data_dir,
        clock=FakeClock(),
    )
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    return make_folder(tmp_path)


def create(client: TestClient, folder: Path) -> str:
    response = client.post(
        "/api/projects",
        json={"path": str(folder), "audio": "song.mp3", "images": "panels"},
        headers=HEADERS,
    )
    assert response.status_code == 200, response.text
    return response.json()["id"]


def put_script(client: TestClient, id_: str, script: object, base: object):
    return client.put(
        f"/api/projects/{id_}/script",
        json={"script": script, "baseVersion": base},
        headers=HEADERS,
    )


# --- open and create ------------------------------------------------------------


def test_open_without_script_returns_candidates(
    client: TestClient, folder: Path, data_dir: Path
) -> None:
    response = client.post("/api/projects/open", json={"path": str(folder)}, headers=HEADERS)

    assert response.status_code == 200
    assert response.json() == {"candidates": {"audio": ["song.mp3"], "imageDirs": ["panels"]}}
    assert not (folder / SCRIPT_NAME).exists()
    assert not data_dir.exists()


def test_open_with_script_registers_it(client: TestClient, folder: Path) -> None:
    id_ = create(client, folder)

    response = client.post("/api/projects/open", json={"path": str(folder)}, headers=HEADERS)

    assert response.json() == {"id": id_}
    listed = client.get("/api/projects", headers=HEADERS).json()
    assert [(p["id"], p["name"], p["path"]) for p in listed] == [(id_, "work", str(folder))]


@pytest.mark.parametrize("body", [{}, {"path": "relative"}, {"path": "/no/such/dir"}, {"path": 1}])
def test_open_rejects_bad_paths(client: TestClient, body: dict[str, object]) -> None:
    response = client.post("/api/projects/open", json=body, headers=HEADERS)

    assert response.status_code == 400
    assert "path" in response.json()["detail"]


@pytest.mark.parametrize("content", [b"not json", b"[1]", b'"x"'])
def test_non_object_body_is_400(client: TestClient, content: bytes) -> None:
    response = client.post("/api/projects/open", content=content, headers=HEADERS)
    assert response.status_code == 400


def test_oversized_body_is_413(client: TestClient) -> None:
    big = json.dumps({"path": "x" * MAX_JSON_BYTES})
    response = client.post("/api/projects/open", content=big, headers=HEADERS)
    assert response.status_code == 413


def test_create_writes_the_script_and_detects_once(
    client: TestClient, folder: Path, detector: FakeDetector
) -> None:
    id_ = create(client, folder)

    text = (folder / SCRIPT_NAME).read_text()
    assert '    { "at": "1:1", "image": "01.png" },\n' in text
    assert client.get(f"/api/projects/{id_}", headers=HEADERS).status_code == 200
    assert len(detector.calls) == 1  # the detail read the cache


def test_create_over_an_existing_script_is_409(client: TestClient, folder: Path) -> None:
    (folder / SCRIPT_NAME).write_text("mine")

    response = client.post(
        "/api/projects",
        json={"path": str(folder), "audio": "song.mp3", "images": "panels"},
        headers=HEADERS,
    )

    assert response.status_code == 409
    assert (folder / SCRIPT_NAME).read_text() == "mine"


def test_create_with_audio_outside_is_400(client: TestClient, folder: Path) -> None:
    response = client.post(
        "/api/projects",
        json={"path": str(folder), "audio": "../song.mp3", "images": "panels"},
        headers=HEADERS,
    )

    assert response.status_code == 400
    assert not (folder / SCRIPT_NAME).exists()


# --- reading ----------------------------------------------------------------------


def test_detail_returns_everything(client: TestClient, folder: Path) -> None:
    id_ = create(client, folder)

    body = client.get(f"/api/projects/{id_}", headers=HEADERS).json()

    assert body["id"] == id_
    assert (body["name"], body["path"]) == ("work", str(folder))
    assert body["audioName"] == "song.mp3"
    assert body["images"] == ["01.png", "02.png", "10.png"]
    assert body["beats"] == {"beats": RESULT.beats, "tempo": 120.0, "duration": 6.0}
    assert body["script"]["cuts"][0] == {"at": "1:1", "image": "01.png"}
    assert body["scriptError"] is None
    assert (
        body["version"]
        == client.get(f"/api/projects/{id_}/version", headers=HEADERS).json()["version"]
    )


def test_invalid_script_on_disk_is_200_with_script_error(client: TestClient, folder: Path) -> None:
    id_ = create(client, folder)
    (folder / SCRIPT_NAME).write_text('{\n  "version": 1,\n  oops\n}')

    response = client.get(f"/api/projects/{id_}", headers=HEADERS)

    assert response.status_code == 200
    body = response.json()
    assert body["script"] is None
    assert "3 行 3 列目" in body["scriptError"]
    assert body["images"] == []


def test_detail_reports_invalid_cut_positions(client: TestClient, folder: Path) -> None:
    id_ = create(client, folder)
    text = (folder / SCRIPT_NAME).read_text().replace('"2:1"', '"2:5"')
    (folder / SCRIPT_NAME).write_text(text)

    body = client.get(f"/api/projects/{id_}", headers=HEADERS).json()

    assert body["scriptError"] == 'cuts[1].at: "2:5" の拍は 1〜4 です'
    assert body["beats"] is not None
    assert body["images"] == ["01.png", "02.png", "10.png"]


def test_opening_moves_a_project_to_the_top(client: TestClient, tmp_path: Path) -> None:
    first = make_folder(tmp_path / "one")
    second = make_folder(tmp_path / "two")
    first_id = create(client, first)
    second_id = create(client, second)

    client.get(f"/api/projects/{first_id}", headers=HEADERS)

    listed = client.get("/api/projects", headers=HEADERS).json()
    assert [p["id"] for p in listed] == [first_id, second_id]
    assert listed[0]["openedAt"] > listed[1]["openedAt"]


def test_deleted_script_drops_the_project(client: TestClient, folder: Path) -> None:
    id_ = create(client, folder)
    (folder / SCRIPT_NAME).unlink()

    assert client.get("/api/projects", headers=HEADERS).json() == []
    assert client.get(f"/api/projects/{id_}", headers=HEADERS).status_code == 404


@pytest.mark.parametrize(
    "path",
    ["", "/version", "/audio", "/images/01.png"],
)
def test_unknown_id_is_404(client: TestClient, path: str) -> None:
    assert client.get(f"/api/projects/0123456789abcdef{path}", headers=HEADERS).status_code == 404


def test_unknown_id_put_is_404(client: TestClient) -> None:
    assert put_script(client, "0123456789abcdef", {}, "x").status_code == 404


# --- files ---------------------------------------------------------------------------


def test_audio_and_images_are_served_without_caching(client: TestClient, folder: Path) -> None:
    id_ = create(client, folder)

    audio = client.get(f"/api/projects/{id_}/audio", headers=HEADERS)
    image = client.get(f"/api/projects/{id_}/images/02.png", headers=HEADERS)

    assert (audio.status_code, audio.content) == (200, b"audio")
    assert audio.headers["cache-control"] == "no-cache"
    assert (image.status_code, image.content) == (200, b"img")
    assert image.headers["content-type"] == "image/png"
    assert image.headers["cache-control"] == "no-cache"


@pytest.mark.parametrize(
    "name",
    [
        "..%2Fsong.mp3",
        "..%2F..%2Fsecret.png",
        "%2Fetc%2Fpasswd",
        "notes.txt",
        "missing.png",
        ".hidden.png",
    ],
)
def test_image_endpoint_refuses_anything_else(
    client: TestClient, folder: Path, tmp_path: Path, name: str
) -> None:
    (tmp_path / "secret.png").write_bytes(b"secret")
    (folder / "panels" / "notes.txt").write_text("x")
    (folder / "panels" / ".hidden.png").write_bytes(b"x")
    id_ = create(client, folder)

    response = client.get(f"/api/projects/{id_}/images/{name}", headers=HEADERS)

    assert response.status_code == 404
    assert b"secret" not in response.content


def test_audio_endpoint_refuses_audio_outside(
    client: TestClient, folder: Path, tmp_path: Path
) -> None:
    id_ = create(client, folder)
    (tmp_path / "outside.mp3").write_bytes(b"secret")
    text = (folder / SCRIPT_NAME).read_text().replace('"song.mp3"', '"../outside.mp3"')
    (folder / SCRIPT_NAME).write_text(text)

    response = client.get(f"/api/projects/{id_}/audio", headers=HEADERS)

    assert response.status_code == 404
    assert b"secret" not in response.content


# --- saving ----------------------------------------------------------------------------


def current(client: TestClient, id_: str) -> dict[str, object]:
    return client.get(f"/api/projects/{id_}", headers=HEADERS).json()


def test_put_writes_the_file_and_returns_the_new_version(client: TestClient, folder: Path) -> None:
    id_ = create(client, folder)
    detail = current(client, id_)
    script = detail["script"]
    script["cuts"] = [{"at": "1:1", "image": "10.png"}, {"at": "1:3"}]
    script["spare"] = []

    response = put_script(client, id_, script, detail["version"])

    assert response.status_code == 200
    text = (folder / SCRIPT_NAME).read_text()
    assert '    { "at": "1:1", "image": "10.png" },\n    { "at": "1:3" }\n' in text
    assert response.json()["version"] == current(client, id_)["version"]
    assert response.json()["version"] != detail["version"]


def test_put_with_a_stale_version_is_409_and_leaves_the_file(
    client: TestClient, folder: Path
) -> None:
    id_ = create(client, folder)
    detail = current(client, id_)
    edited_by_hand = (folder / SCRIPT_NAME).read_text() + "\n"
    (folder / SCRIPT_NAME).write_text(edited_by_hand)

    response = put_script(client, id_, detail["script"], detail["version"])

    assert response.status_code == 409
    assert (folder / SCRIPT_NAME).read_text() == edited_by_hand


def test_put_after_an_image_is_added_is_409(client: TestClient, folder: Path) -> None:
    id_ = create(client, folder)
    detail = current(client, id_)
    (folder / "panels" / "11.png").write_bytes(b"x")

    assert put_script(client, id_, detail["script"], detail["version"]).status_code == 409


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"cuts": [{"at": "2:5", "image": "01.png"}]}, 'cuts[0].at: "2:5" の拍は 1〜4 です'),
        ({"audio": "/etc/passwd"}, "絶対パス"),
        ({"images": "../"}, "images"),
        ({"extra": 1}, '"extra" は台本に書けないキーです'),
    ],
)
def test_put_with_an_invalid_script_is_400_and_leaves_the_file(
    client: TestClient, folder: Path, change: dict[str, object], expected: str
) -> None:
    id_ = create(client, folder)
    detail = current(client, id_)
    before = (folder / SCRIPT_NAME).read_text()

    response = put_script(client, id_, {**detail["script"], **change}, detail["version"])

    assert response.status_code == 400
    assert expected in response.json()["detail"]
    assert (folder / SCRIPT_NAME).read_text() == before


@pytest.mark.parametrize("script", [None, [], "text"])
def test_put_with_a_non_object_script_is_400(
    client: TestClient, folder: Path, script: object
) -> None:
    id_ = create(client, folder)
    version = current(client, id_)["version"]

    assert put_script(client, id_, script, version).status_code == 400


def test_put_without_base_version_is_400(client: TestClient, folder: Path) -> None:
    id_ = create(client, folder)
    before = (folder / SCRIPT_NAME).read_text()

    response = put_script(client, id_, current(client, id_)["script"], None)

    assert response.status_code == 400
    assert (folder / SCRIPT_NAME).read_text() == before


# --- Origin -------------------------------------------------------------------------------


def test_wrong_origin_writes_and_registers_nothing(
    client: TestClient, folder: Path, data_dir: Path, detector: FakeDetector
) -> None:
    bad = {"Origin": "http://evil.example"}
    body = {"path": str(folder), "audio": "song.mp3", "images": "panels"}

    assert client.post("/api/projects", json=body, headers=bad).status_code == 403
    assert client.post("/api/projects/open", json=body, headers=bad).status_code == 403
    assert client.get("/api/projects").status_code == 403
    assert not (folder / SCRIPT_NAME).exists()
    assert not data_dir.exists()
    assert detector.calls == []


def test_wrong_origin_cannot_put_or_read_files(client: TestClient, folder: Path) -> None:
    id_ = create(client, folder)
    detail = current(client, id_)
    before = (folder / SCRIPT_NAME).read_text()
    bad = {"Origin": "http://evil.example"}

    response = client.put(
        f"/api/projects/{id_}/script",
        json={"script": {**detail["script"], "cuts": []}, "baseVersion": detail["version"]},
        headers=bad,
    )

    assert response.status_code == 403
    assert (folder / SCRIPT_NAME).read_text() == before
    assert client.get(f"/api/projects/{id_}/audio", headers=bad).status_code == 403


# --- registry poisoning ------------------------------------------------------------


def test_poisoned_registry_entries_are_ignored(
    client: TestClient, folder: Path, data_dir: Path
) -> None:
    other = folder / "notes.json"
    other.write_text("keep me")
    script = folder / SCRIPT_NAME
    script.write_text("keep me too")
    data_dir.mkdir()
    entries = [
        # a file that is not a script, under its own correct id
        {"id": project_id(other), "scriptPath": str(other), "openedAt": "2026"},
        # a real script under an id that is not its own
        {"id": "f" * 16, "scriptPath": str(script), "openedAt": "2026"},
        # a relative path
        {"id": project_id(Path(SCRIPT_NAME)), "scriptPath": SCRIPT_NAME, "openedAt": "2026"},
    ]
    (data_dir / "projects.json").write_text(json.dumps(entries))

    assert client.get("/api/projects", headers=HEADERS).json() == []
    for entry in entries:
        id_ = entry["id"]
        assert client.get(f"/api/projects/{id_}", headers=HEADERS).status_code == 404
        assert put_script(client, id_, {}, "x").status_code == 404
    assert other.read_text() == "keep me"
    assert script.read_text() == "keep me too"


# --- symlinked scripts ----------------------------------------------------------------


@pytest.mark.parametrize("target", ["outside", "inside"])
def test_open_refuses_a_symlinked_script(
    client: TestClient, folder: Path, tmp_path: Path, data_dir: Path, target: str
) -> None:
    real = (tmp_path if target == "outside" else folder) / "real.json"
    real.write_text("{}")
    (folder / SCRIPT_NAME).symlink_to(real)

    response = client.post("/api/projects/open", json={"path": str(folder)}, headers=HEADERS)

    assert response.status_code == 400
    assert "シンボリックリンク" in response.json()["detail"]
    assert not data_dir.exists()
    assert real.read_text() == "{}"


def test_script_replaced_by_a_symlink_is_neither_read_nor_written(
    client: TestClient, folder: Path, tmp_path: Path
) -> None:
    id_ = create(client, folder)
    detail = current(client, id_)
    outside = tmp_path / "outside.json"
    outside.write_text((folder / SCRIPT_NAME).read_text())
    (folder / SCRIPT_NAME).unlink()
    (folder / SCRIPT_NAME).symlink_to(outside)
    before = outside.read_text()

    assert client.get(f"/api/projects/{id_}", headers=HEADERS).status_code == 404
    assert client.get(f"/api/projects/{id_}/version", headers=HEADERS).status_code == 404
    assert client.get(f"/api/projects/{id_}/audio", headers=HEADERS).status_code == 404
    assert put_script(client, id_, detail["script"], detail["version"]).status_code == 404
    assert client.get("/api/projects", headers=HEADERS).json() == []
    assert outside.read_text() == before
    assert (folder / SCRIPT_NAME).is_symlink()


# --- races ------------------------------------------------------------------------------


def test_put_loses_to_an_edit_made_after_the_first_version_check(
    client: TestClient, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    id_ = create(client, folder)
    detail = current(client, id_)
    real_version = Projects._version_at
    external = '{"edited": "by hand"}\n'
    script_path = folder / SCRIPT_NAME

    def version_then_edit(self: Projects, dir_fd: int, checked_folder: Path) -> str:
        version = real_version(self, dir_fd, checked_folder)
        if script_path.read_text() != external:
            # an editor saves right after the first check passed
            script_path.write_text(external)
        return version

    monkeypatch.setattr(Projects, "_version_at", version_then_edit)
    response = put_script(client, id_, {**detail["script"], "cuts": []}, detail["version"])

    assert response.status_code == 409
    assert (folder / SCRIPT_NAME).read_text() == external
    assert [p.name for p in folder.iterdir() if p.name.startswith(".")] == []


# --- extensions through symlinks ------------------------------------------------------


@pytest.mark.parametrize(
    ("alias", "target"), [("alias.txt", "photo.png"), ("alias.png", "notes.txt")]
)
def test_aliases_with_a_mismatched_extension_are_neither_listed_nor_served(
    client: TestClient, folder: Path, alias: str, target: str
) -> None:
    (folder / "panels" / target).write_bytes(b"data")
    (folder / "panels" / alias).symlink_to(folder / "panels" / target)
    id_ = create(client, folder)

    assert alias not in current(client, id_)["images"]
    assert client.get(f"/api/projects/{id_}/images/{alias}", headers=HEADERS).status_code == 404


# --- paths that cannot be resolved ------------------------------------------------------


@pytest.fixture
def loop_folder(folder: Path) -> Path:
    (folder / "loop.mp3").symlink_to(folder / "loop.mp3")
    (folder / "loopdir").symlink_to(folder / "loopdir")
    return folder


@pytest.mark.parametrize(
    ("audio", "images"),
    [
        ("so\0ng.mp3", "panels"),
        ("song.mp3", "pan\0els"),
        ("loop.mp3", "panels"),
        ("song.mp3", "loopdir"),
    ],
)
def test_unresolvable_material_paths_are_400_on_create(
    client: TestClient, loop_folder: Path, audio: str, images: str
) -> None:
    response = client.post(
        "/api/projects",
        json={"path": str(loop_folder), "audio": audio, "images": images},
        headers=HEADERS,
    )

    assert response.status_code == 400
    assert not (loop_folder / SCRIPT_NAME).exists()


@pytest.mark.parametrize(
    "change",
    [{"audio": "so\0ng.mp3"}, {"images": "pan\0els"}, {"audio": "loop.mp3"}, {"images": "loopdir"}],
)
def test_unresolvable_material_paths_are_400_on_put_and_a_script_error_on_get(
    client: TestClient, loop_folder: Path, change: dict[str, str]
) -> None:
    id_ = create(client, loop_folder)
    detail = current(client, id_)
    before = (loop_folder / SCRIPT_NAME).read_text()

    response = put_script(client, id_, {**detail["script"], **change}, detail["version"])

    assert response.status_code == 400
    assert (loop_folder / SCRIPT_NAME).read_text() == before
    key, value = next(iter(change.items()))
    script = json.loads(before)
    script[key] = value
    (loop_folder / SCRIPT_NAME).write_text(json.dumps(script))
    got = client.get(f"/api/projects/{id_}", headers=HEADERS)
    assert got.status_code == 200
    assert got.json()["scriptError"].startswith(f"{key}: ")
    assert client.get(f"/api/projects/{id_}/version", headers=HEADERS).status_code == 200
    assert client.get(f"/api/projects/{id_}/audio", headers=HEADERS).status_code in {200, 404}


@pytest.mark.parametrize("path", ["/tmp/a\0b", "\0"])
def test_nul_in_the_folder_path_is_400(client: TestClient, path: str) -> None:
    response = client.post("/api/projects/open", json={"path": path}, headers=HEADERS)
    assert response.status_code == 400


# --- serving from a descriptor ------------------------------------------------------------


def test_served_files_have_length_type_and_no_cache(client: TestClient, folder: Path) -> None:
    (folder / "panels" / "big.webp").write_bytes(bytes(range(256)) * 5000)
    id_ = create(client, folder)

    image = client.get(f"/api/projects/{id_}/images/big.webp", headers=HEADERS)
    audio = client.get(f"/api/projects/{id_}/audio", headers=HEADERS)

    assert image.content == bytes(range(256)) * 5000
    assert image.headers["content-length"] == str(256 * 5000)
    assert image.headers["content-type"] == "image/webp"
    assert image.headers["cache-control"] == "no-cache"
    assert audio.headers["content-type"] == "audio/mpeg"
    assert audio.headers["content-length"] == "5"


@pytest.mark.parametrize("endpoint", ["audio", "images/01.png"])
def test_a_file_swapped_for_a_symlink_after_the_check_is_404(
    client: TestClient,
    folder: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    endpoint: str,
) -> None:
    id_ = create(client, folder)
    secret = tmp_path / "secret.png"
    secret.write_bytes(b"secret")
    swapped = folder / "panels" / "swapped.png"
    swapped.symlink_to(secret)
    # the check passed, then the checked file was replaced by a symlink
    monkeypatch.setattr(Projects, "audio_file", lambda self, id_: swapped)
    monkeypatch.setattr(Projects, "image_file", lambda self, id_, name: swapped)

    response = client.get(f"/api/projects/{id_}/{endpoint}", headers=HEADERS)

    assert response.status_code == 404
    assert b"secret" not in response.content


def test_a_directory_in_place_of_the_file_is_404(
    client: TestClient, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    id_ = create(client, folder)
    monkeypatch.setattr(Projects, "audio_file", lambda self, id_: folder / "panels")

    assert client.get(f"/api/projects/{id_}/audio", headers=HEADERS).status_code == 404


def test_the_descriptor_is_closed_after_sending(
    client: TestClient, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    id_ = create(client, folder)
    opened: list[int] = []
    real_open = projects_module.open_inside

    def recording_open(root: Path, path: Path) -> tuple[int, int] | None:
        result = real_open(root, path)
        if result is not None:
            opened.append(result[0])
        return result

    monkeypatch.setattr(projects_module, "open_inside", recording_open)
    assert client.get(f"/api/projects/{id_}/images/01.png", headers=HEADERS).content == b"img"

    (fd,) = opened
    with pytest.raises(OSError):
        os.fstat(fd)


def test_a_failing_fstat_closes_the_descriptor_and_is_404(
    client: TestClient, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    id_ = create(client, folder)
    real_open, real_fstat = os.open, os.fstat
    opened: list[int] = []

    def recording_open(*args: object, **kwargs: object) -> int:
        fd = real_open(*args, **kwargs)  # type: ignore[arg-type]
        opened.append(fd)
        return fd

    def failing_fstat(fd: int) -> os.stat_result:
        raise OSError("fstat failed")

    monkeypatch.setattr(os, "open", recording_open)
    monkeypatch.setattr(os, "fstat", failing_fstat)
    response = client.get(f"/api/projects/{id_}/images/01.png", headers=HEADERS)
    monkeypatch.undo()

    assert response.status_code == 404
    assert opened
    for fd in opened:
        with pytest.raises(OSError):
            real_fstat(fd)


# --- directories swapped mid-request ------------------------------------------------------


def test_an_images_dir_swapped_for_a_symlink_after_the_check_is_404(
    client: TestClient, folder: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    id_ = create(client, folder)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "01.png").write_bytes(b"secret")
    real_image_file = Projects.image_file

    def check_then_swap(self: Projects, id_: str, name: str) -> Path:
        path = real_image_file(self, id_, name)
        (folder / "panels").rename(folder / "panels-real")
        (folder / "panels").symlink_to(outside)
        return path

    monkeypatch.setattr(Projects, "image_file", check_then_swap)
    response = client.get(f"/api/projects/{id_}/images/01.png", headers=HEADERS)

    assert response.status_code == 404
    assert b"secret" not in response.content


def test_a_project_folder_swapped_for_a_symlink_mid_put_is_not_written_through(
    client: TestClient, folder: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    id_ = create(client, folder)
    detail = current(client, id_)
    original = (folder / SCRIPT_NAME).read_text()
    outside = tmp_path / "outside"
    real_folder = tmp_path / "work-real"
    real_checked_text = Projects._checked_text

    def check_then_swap(self: Projects, checked_folder: Path, data: object) -> str:
        text = real_checked_text(self, checked_folder, data)
        # same files, so the version still matches, but in a folder we must not write to
        outside.mkdir()
        (outside / SCRIPT_NAME).write_text(original)
        folder.rename(real_folder)
        folder.symlink_to(outside)
        return text

    monkeypatch.setattr(Projects, "_checked_text", check_then_swap)
    response = put_script(client, id_, {**detail["script"], "cuts": []}, detail["version"])

    assert response.status_code == 404
    assert (outside / SCRIPT_NAME).read_text() == original
    assert sorted(p.name for p in outside.iterdir()) == [SCRIPT_NAME]
    assert (real_folder / SCRIPT_NAME).read_text() == original


def test_read_only_folder_gives_a_readable_json_error(client: TestClient, folder: Path) -> None:
    id_ = create(client, folder)
    detail = current(client, id_)
    other = folder.parent / "other"
    other.mkdir()
    (other / "song.mp3").write_bytes(b"audio")
    folder.chmod(0o555)
    other.chmod(0o555)
    try:
        put = put_script(client, id_, {**detail["script"], "cuts": []}, detail["version"])
        created = client.post(
            "/api/projects",
            json={"path": str(other), "audio": "song.mp3", "images": "."},
            headers=HEADERS,
        )
    finally:
        folder.chmod(0o755)
        other.chmod(0o755)

    for response in (put, created):
        assert response.status_code == 500
        assert "書き込めません" in response.json()["detail"]


def test_huge_integer_bar_one_at_is_400_on_put_and_a_script_error_on_get(
    client: TestClient, folder: Path
) -> None:
    id_ = create(client, folder)
    detail = current(client, id_)
    before = (folder / SCRIPT_NAME).read_text()
    huge = str(10**400)
    body = json.dumps({"script": detail["script"], "baseVersion": detail["version"]})
    body = body.replace('"barOneAt": 0.0', f'"barOneAt": {huge}')
    assert huge in body

    put = client.put(f"/api/projects/{id_}/script", content=body, headers=HEADERS)

    assert put.status_code == 400
    assert "barOneAt は" in put.json()["detail"]
    assert (folder / SCRIPT_NAME).read_text() == before
    (folder / SCRIPT_NAME).write_text(before.replace('"barOneAt": 0.0', f'"barOneAt": {huge}'))
    got = client.get(f"/api/projects/{id_}", headers=HEADERS)
    assert got.status_code == 200
    assert "barOneAt は" in got.json()["scriptError"]


def test_huge_integer_in_the_cache_is_detected_again_over_http(
    client: TestClient, folder: Path, data_dir: Path, detector: FakeDetector
) -> None:
    id_ = create(client, folder)
    (entry,) = (data_dir / "cache").iterdir()
    entry.write_text(entry.read_text().replace('"tempo": 120.0', f'"tempo": {10**400}'))

    response = client.get(f"/api/projects/{id_}", headers=HEADERS)

    assert response.status_code == 200
    assert response.json()["beats"]["tempo"] == 120.0
    assert len(detector.calls) == 2


# --- strings that cannot be UTF-8 encoded -------------------------------------------------


def test_unencodable_script_on_disk_is_a_script_error(client: TestClient, folder: Path) -> None:
    id_ = create(client, folder)
    text = (folder / SCRIPT_NAME).read_text().replace('"song.mp3"', '"\\ud800"')
    (folder / SCRIPT_NAME).write_text(text)

    response = client.get(f"/api/projects/{id_}", headers=HEADERS)

    assert response.status_code == 200
    assert response.json()["scriptError"] == "audio に使えない文字が含まれています"
    assert client.get(f"/api/projects/{id_}/version", headers=HEADERS).status_code == 200


def test_unencodable_put_is_400_and_leaves_the_file(client: TestClient, folder: Path) -> None:
    id_ = create(client, folder)
    detail = current(client, id_)
    before = (folder / SCRIPT_NAME).read_text()
    body = json.dumps(
        {"script": {**detail["script"], "audio": "AUDIO"}, "baseVersion": detail["version"]}
    )

    response = client.put(
        f"/api/projects/{id_}/script", content=body.replace("AUDIO", "\\ud800"), headers=HEADERS
    )

    assert response.status_code == 400
    assert "使えない文字" in response.json()["detail"]
    assert (folder / SCRIPT_NAME).read_text() == before


@pytest.mark.parametrize("endpoint", ["/api/projects/open", "/api/projects"])
def test_unencodable_paths_are_400(
    client: TestClient, folder: Path, data_dir: Path, endpoint: str
) -> None:
    body = '{"path": "/tmp/\\ud800", "audio": "song.mp3", "images": "panels"}'

    response = client.post(endpoint, content=body, headers=HEADERS)

    assert response.status_code == 400
    assert "使えない文字" in response.json()["detail"]
    assert not data_dir.exists()


def test_unencodable_registry_entry_is_skipped(
    client: TestClient, folder: Path, data_dir: Path
) -> None:
    id_ = create(client, folder)
    registry = data_dir / "projects.json"
    good = json.loads(registry.read_text())
    bad = (
        '{"id": "0123456789abcdef", "scriptPath": "/tmp/\\ud800/beat-cut.json", "openedAt": "9999"}'
    )
    registry.write_text("[" + bad + ", " + json.dumps(good[0]) + "]")

    response = client.get("/api/projects", headers=HEADERS)

    assert response.status_code == 200
    assert [p["id"] for p in response.json()] == [id_]
