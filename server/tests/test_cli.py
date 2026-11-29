import io
import json
from pathlib import Path

import pytest

from beat_cut_server.beats import AudioDecodeError, BeatResult
from beat_cut_server.cli import CliError, main, resolve_folder, user_base
from beat_cut_server.script import SCRIPT_NAME

# 12 beats, 0.5 s apart; the song ends at 6.0
RESULT = BeatResult(beats=[i * 0.5 for i in range(12)], tempo=120.0, duration=6.0)


class FakeDetector:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[Path] = []

    def __call__(self, path: Path) -> BeatResult:
        self.calls.append(path)
        if self.error is not None:
            raise self.error
        return RESULT


class Run:
    """Runs the command against a data directory in tmp_path, from `base`."""

    def __init__(self, tmp_path: Path, detector: FakeDetector | None = None) -> None:
        self.data_dir = tmp_path / "data"
        self.base = tmp_path
        self.detector = detector or FakeDetector()
        self.out = ""
        self.err = ""

    def __call__(self, *argv: str) -> int:
        out, err = io.StringIO(), io.StringIO()
        code = main(
            list(argv),
            detect=self.detector,
            data_dir=self.data_dir,
            env={"PWD": str(self.base)},
            out=out,
            err=err,
        )
        self.out, self.err = out.getvalue(), err.getvalue()
        return code


def make_folder(root: Path, name: str = "work") -> Path:
    folder = root / name
    (folder / "panels").mkdir(parents=True)
    (folder / "song.mp3").write_bytes(b"audio")
    for image in ["01.png", "02.png", "03.png"]:
        (folder / "panels" / image).write_bytes(b"img")
    return folder.resolve()


def write_script(folder: Path, cuts: list[dict[str, str]], **extra: object) -> Path:
    script = {
        "version": 1,
        "audio": "song.mp3",
        "images": "panels",
        "barOneAt": 0.0,
        "grid": "normal",
        "cuts": cuts,
        **extra,
    }
    path = folder / SCRIPT_NAME
    path.write_text(json.dumps(script), encoding="utf-8")
    return path


@pytest.fixture
def run(tmp_path: Path) -> Run:
    return Run(tmp_path)


# --- paths ------------------------------------------------------------------------


def test_base_is_init_cwd_inside_npm(tmp_path: Path) -> None:
    env = {"npm_lifecycle_event": "script", "INIT_CWD": str(tmp_path), "PWD": "/"}
    assert user_base(env, Path("/elsewhere")) == tmp_path


def test_init_cwd_is_ignored_outside_npm(tmp_path: Path) -> None:
    env = {"INIT_CWD": "/", "PWD": str(tmp_path)}
    assert user_base(env, Path("/elsewhere")) == tmp_path


@pytest.mark.parametrize("pwd", ["relative/dir", "/no/such/dir", ""])
def test_base_falls_back_to_cwd(pwd: str) -> None:
    assert user_base({"PWD": pwd}, Path("/cwd")) == Path("/cwd")
    assert user_base({}, Path("/cwd")) == Path("/cwd")


def test_folder_from_folder_file_and_relative_path(tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    assert resolve_folder(str(folder), Path("/")) == folder
    assert resolve_folder(str(folder / SCRIPT_NAME), Path("/")) == folder
    assert resolve_folder("work", tmp_path) == folder
    assert resolve_folder("./work/beat-cut.json", tmp_path) == folder


def test_missing_folder_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(CliError, match="フォルダが見つかりません"):
        resolve_folder("nowhere", tmp_path)
    (tmp_path / "file.txt").write_text("x")
    with pytest.raises(CliError):
        resolve_folder("file.txt", tmp_path)


# --- init -------------------------------------------------------------------------


def test_init_writes_the_script_and_registers_it(run: Run, tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    assert run("init", "work") == 0
    script = json.loads((folder / SCRIPT_NAME).read_text(encoding="utf-8"))
    assert script["audio"] == "song.mp3"
    assert script["images"] == "panels"
    assert [cut["at"] for cut in script["cuts"]] == ["1:1", "2:1", "3:1"]
    assert str(folder / SCRIPT_NAME) in run.out
    assert "カット: 3 個" in run.out
    assert run.err == ""
    registry = json.loads((run.data_dir / "projects.json").read_text(encoding="utf-8"))
    assert [entry["scriptPath"] for entry in registry] == [str(folder / SCRIPT_NAME)]
    # detected once; the summary read the cache
    assert run.detector.calls == [folder / "song.mp3"]


def test_init_uses_the_cache_on_later_commands(run: Run, tmp_path: Path) -> None:
    make_folder(tmp_path)
    run("init", "work")
    assert run("check", "work") == 0
    assert run("beats", "work") == 0
    assert len(run.detector.calls) == 1


def test_init_without_audio_lists_nothing_and_writes_nothing(run: Run, tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    (folder / "song.mp3").unlink()
    assert run("init", "work") == 1
    assert "曲のファイルが見つかりません" in run.err
    assert not (folder / SCRIPT_NAME).exists()
    assert run.detector.calls == []
    assert not run.data_dir.exists()


def test_init_without_images_is_an_error(run: Run, tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    for image in (folder / "panels").iterdir():
        image.unlink()
    assert run("init", "work") == 1
    assert "画像のフォルダが見つかりません" in run.err
    assert not (folder / SCRIPT_NAME).exists()


def test_init_with_several_audio_asks_for_the_flag(run: Run, tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    (folder / "other.wav").write_bytes(b"audio")
    assert run("init", "work") == 1
    assert "--audio" in run.err
    assert "  other.wav\n  song.mp3" in run.err
    assert not (folder / SCRIPT_NAME).exists()
    assert run.detector.calls == []

    assert run("init", "work", "--audio", "other.wav") == 0
    script = json.loads((folder / SCRIPT_NAME).read_text(encoding="utf-8"))
    assert script["audio"] == "other.wav"


def test_init_with_several_image_folders_asks_for_the_flag(run: Run, tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    (folder / "cover.png").write_bytes(b"img")
    assert run("init", "work") == 1
    assert "--images" in run.err
    assert "  .\n  panels" in run.err
    assert run("init", "work", "--images", ".") == 0
    script = json.loads((folder / SCRIPT_NAME).read_text(encoding="utf-8"))
    assert script["images"] == "."
    assert [cut["image"] for cut in script["cuts"]] == ["cover.png"]


def test_init_never_clobbers_an_existing_script(run: Run, tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    (folder / SCRIPT_NAME).write_text("mine", encoding="utf-8")
    assert run("init", str(folder)) == 1
    assert "もう beat-cut.json があります" in run.err
    assert (folder / SCRIPT_NAME).read_text(encoding="utf-8") == "mine"
    assert run.detector.calls == []
    assert not run.data_dir.exists()


def test_init_with_a_bad_audio_flag_is_an_error(run: Run, tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    assert run("init", "work", "--audio", "../song.mp3") == 1
    assert 'audio: "../song.mp3"' in run.err
    assert not (folder / SCRIPT_NAME).exists()


def test_init_with_undecodable_audio_writes_nothing(tmp_path: Path) -> None:
    run = Run(tmp_path, FakeDetector(error=AudioDecodeError("音声として読めないファイルです")))
    folder = make_folder(tmp_path)
    assert run("init", "work") == 1
    assert "audio: 音声として読めないファイルです" in run.err
    assert "Traceback" not in run.err
    assert not (folder / SCRIPT_NAME).exists()


# --- check ------------------------------------------------------------------------


def test_check_prints_a_summary(run: Run, tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    write_script(
        folder,
        [{"at": "1:1", "image": "01.png"}, {"at": "1:3", "image": "01.png"}, {"at": "2:1"}],
        spare=["02.png"],
    )
    # spare and an imageless cut cannot be combined
    assert run("check", "work") == 1
    write_script(
        folder, [{"at": "1:1", "image": "01.png"}, {"at": "1:3", "image": "01.png"}, {"at": "2:1"}]
    )
    assert run("check", "work/beat-cut.json") == 0
    assert run.out.splitlines() == [
        "台本に誤りはありません。",
        f"台本: {folder / SCRIPT_NAME}",
        "曲: song.mp3（テンポ 120.0 BPM、長さ 6.000 秒）",
        "grid: normal（拍 12 個、1:1 〜 3:4、1 小節目の頭 0.000 秒）",
        "カット: 3 個（画像なし 1 個）",
        "画像: panels の 3 枚のうち 1 枚をカットで使用",
        "spare: 0 枚",
        "どこにも使っていない画像: 02.png, 03.png",
    ]


def test_check_reports_spare(run: Run, tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    write_script(folder, [{"at": "1:1", "image": "01.png"}], spare=["02.png"])
    assert run("check", str(folder)) == 0
    assert "spare: 1 枚（02.png）" in run.out
    assert "どこにも使っていない画像: 03.png" in run.out


def test_check_prints_every_message_and_fails(run: Run, tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    write_script(
        folder,
        [{"at": "2:1", "image": "01.png"}, {"at": "1:1", "image": "09.png"}, {"at": "1:5"}],
    )
    before = (folder / SCRIPT_NAME).read_bytes()
    assert run("check", "work") == 1
    assert run.out == ""
    assert run.err.splitlines() == [
        "台本に誤りがあります:",
        '  - cuts[1].at: "1:1" が前のカットより前です。カットは時間順に並べてください',
        '  - cuts[1].image: "09.png" は画像のフォルダにありません',
        '  - cuts[2].at: "1:5" の拍は 1〜4 です',
    ]
    assert (folder / SCRIPT_NAME).read_bytes() == before


def test_check_rejects_unknown_keys(run: Run, tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    write_script(folder, [], extra=1)
    assert run("check", "work") == 1
    assert '"extra" は台本に書けないキーです' in run.err


def test_check_reports_broken_json(run: Run, tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    (folder / SCRIPT_NAME).write_text("{", encoding="utf-8")
    assert run("check", "work") == 1
    assert "JSON として読めません" in run.err


def test_check_without_a_script(run: Run, tmp_path: Path) -> None:
    make_folder(tmp_path)
    assert run("check", "work") == 1
    assert "beat-cut.json がありません" in run.err


def test_check_detects_beats_when_not_cached(run: Run, tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    write_script(folder, [{"at": "1:1", "image": "01.png"}])
    assert run("check", "work") == 0
    assert run.detector.calls == [folder / "song.mp3"]
    assert len(list((run.data_dir / "cache").iterdir())) == 1


def test_check_does_not_register_the_project(run: Run, tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    write_script(folder, [{"at": "1:1", "image": "01.png"}])
    run("check", "work")
    assert not (run.data_dir / "projects.json").exists()


# --- beats ------------------------------------------------------------------------


def test_beats_lists_positions_cuts_and_images(run: Run, tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    # bar 1 starts at the third beat, so the first two are in bar 0
    write_script(folder, [{"at": "0:3", "image": "02.png"}, {"at": "1:2"}], barOneAt=1.1)
    assert run("beats", "work") == 0
    lines = run.out.splitlines()
    assert lines[0] == (
        "grid: normal  テンポ: 120.0 BPM  1 小節目の頭: 1.000 秒  曲の長さ: 6.000 秒"
    )
    assert lines[3:7] == [
        "    0:3      0.000  ● 02.png",
        "    0:4      0.500",
        "    1:1      1.000",
        "    1:2      1.500  ● （画像なし）",
    ]
    assert lines[-8:] == [
        "    3:2      5.500",
        "",
        "画像（images: panels、3 枚）:",
        "  01.png",
        "  02.png",
        "  03.png",
        "",
        "spare: なし",
    ]


def test_beats_json_shape(run: Run, tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    cuts = [{"at": "1:1", "image": "01.png"}, {"at": "1:2", "image": "03.png"}]
    write_script(folder, cuts, grid="half", spare=["02.png"])
    assert run("beats", "work", "--json") == 0
    data = json.loads(run.out)
    assert data == {
        "grid": "half",
        "tempo": 120.0,
        "barOneAt": 0.0,
        "duration": 6.0,
        "beats": [
            {"at": "1:1", "time": 0.0, "cut": True, "image": "01.png"},
            {"at": "1:2", "time": 1.0, "cut": True, "image": "03.png"},
            {"at": "1:3", "time": 2.0, "cut": False, "image": None},
            {"at": "1:4", "time": 3.0, "cut": False, "image": None},
            {"at": "2:1", "time": 4.0, "cut": False, "image": None},
            {"at": "2:2", "time": 5.0, "cut": False, "image": None},
        ],
        "images": ["01.png", "02.png", "03.png"],
        "spare": ["02.png"],
    }


def test_beats_on_an_invalid_script_fails(run: Run, tmp_path: Path) -> None:
    folder = make_folder(tmp_path)
    write_script(folder, [{"at": "9:1", "image": "01.png"}])
    assert run("beats", "work", "--json") == 1
    assert run.out == ""
    assert '"9:1" は曲の拍の範囲の外です' in run.err


# --- arguments and the real home -------------------------------------------------------


@pytest.mark.parametrize("argv", [[], ["frob"], ["check"], ["init"]])
def test_bad_arguments_exit_2_in_japanese(run: Run, argv: list[str]) -> None:
    assert run(*argv) == 2
    assert run.err.startswith("コマンドの書き方が違います")
    assert "usage: beat-cut" in run.err


def test_defaults_use_the_data_dir_variable_not_the_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.setenv("BEAT_CUT_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("npm_lifecycle_event", raising=False)
    monkeypatch.setenv("PWD", str(tmp_path))
    make_folder(tmp_path)
    assert main(["init", "work"], detect=FakeDetector()) == 0
    assert "beat-cut.json を作りました" in capsys.readouterr().out
    assert list(home.iterdir()) == []
    assert (tmp_path / "data" / "projects.json").exists()
