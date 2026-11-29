"""The `beat-cut` command: create, check and inspect a project's script from a terminal.

Meant for people and LLMs editing beat-cut.json by hand. The logic sits in functions that
take the boundaries (projects with their detector and data directory, the base directory
for relative paths, the output streams), so tests run them against tmp_path with fakes.
"""

import argparse
import json
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn, TextIO, TypedDict

from .beats import detect_beats
from .materials import list_audio, list_image_dirs
from .projects import (
    Conflict,
    Detector,
    InvalidRequest,
    Loaded,
    ProjectNotFound,
    Projects,
    WriteFailed,
    default_data_dir,
)
from .script import SCRIPT_NAME, ScriptError, at_of, grid_beats

EXIT_ERROR = 1
EXIT_USAGE = 2
TIME_DIGITS = 3


class CliError(Exception):
    """A user error. The message is user-facing."""

    def __init__(self, message: str, code: int = EXIT_ERROR) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Context:
    projects: Projects
    base: Path  # where relative paths given on the command line start from
    out: TextIO


# --- paths ------------------------------------------------------------------------


def user_base(env: Mapping[str, str], cwd: Path) -> Path:
    """The directory the user typed the command in.

    `npm run` starts scripts in the package root and `uv --directory server` moves into
    server/, so the working directory is not that place. npm keeps it in INIT_CWD; a shell
    keeps it in PWD, which uv leaves unchanged. Without either, the working directory.
    """
    inside_npm = bool(env.get("npm_lifecycle_event"))
    candidates = [env.get("INIT_CWD") if inside_npm else None, env.get("PWD")]
    for raw in candidates:
        if raw and Path(raw).is_absolute() and Path(raw).is_dir():
            return Path(raw)
    return cwd


def resolve_folder(arg: str, base: Path) -> Path:
    """The project folder named by `arg`: the folder itself or its beat-cut.json."""
    path = Path(arg).expanduser()
    if not path.is_absolute():
        path = base / path
    if path.name == SCRIPT_NAME and not path.is_dir():
        path = path.parent
    if not path.is_dir():
        raise CliError(f"フォルダが見つかりません: {path}")
    return path.resolve()


# --- init -------------------------------------------------------------------------


def _choose(given: str | None, candidates: list[str], what: str, flag: str) -> str:
    if given is not None:
        return given
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        raise CliError(f"フォルダの中に{what}が見つかりません")
    listed = "\n".join(f"  {name}" for name in candidates)
    raise CliError(f"{what}の候補が複数あります。{flag} で選んでください:\n{listed}")


def run_init(ctx: Context, target: str, audio: str | None, images: str | None) -> int:
    folder = resolve_folder(target, ctx.base)
    script_path = folder / SCRIPT_NAME
    if script_path.exists() or script_path.is_symlink():
        raise CliError(f"このフォルダにはもう {SCRIPT_NAME} があります: {script_path}")
    chosen_audio = _choose(audio, list_audio(folder, folder), "曲のファイル", "--audio")
    chosen_images = _choose(images, list_image_dirs(folder), "画像のフォルダ", "--images")
    ctx.projects.create(str(folder), chosen_audio, chosen_images)
    print(f"{SCRIPT_NAME} を作りました。", file=ctx.out)
    _print_summary(ctx.out, script_path, ctx.projects.load(folder))
    return 0


# --- check ------------------------------------------------------------------------


def _used_images(loaded: Loaded) -> list[str]:
    """Images the cuts show, each once, in the order they first appear."""
    return list(dict.fromkeys(cut.image for cut in loaded.script.cuts if cut.image is not None))


def summary_lines(script_path: Path, loaded: Loaded) -> list[str]:
    script, beats = loaded.script, loaded.beats
    grid = grid_beats(beats, script.grid)
    span = f"、{at_of(0, script.origin)} 〜 {at_of(len(grid) - 1, script.origin)}" if grid else ""
    used = _used_images(loaded)
    unused = [n for n in loaded.image_names if n not in used and n not in script.spare]
    spare = script.spare
    imageless = sum(cut.image is None for cut in script.cuts)
    lines = [
        f"台本: {script_path}",
        f"曲: {script.audio}（テンポ {beats.tempo:.1f} BPM、長さ {beats.duration:.3f} 秒）",
        f"grid: {script.grid}（拍 {len(grid)} 個{span}、1 小節目の頭 {script.bar_one_at:.3f} 秒）",
        f"カット: {len(script.cuts)} 個（画像なし {imageless} 個）",
        f"画像: {script.images} の {len(loaded.image_names)} 枚のうち {len(used)} 枚をカットで使用",
        f"spare: {len(script.spare)} 枚" + (f"（{', '.join(script.spare)}）" if spare else ""),
    ]
    if unused:
        lines.append(f"どこにも使っていない画像: {', '.join(unused)}")
    return lines


def _print_summary(out: TextIO, script_path: Path, loaded: Loaded) -> None:
    print("\n".join(summary_lines(script_path, loaded)), file=out)


def run_check(ctx: Context, target: str) -> int:
    folder = resolve_folder(target, ctx.base)
    loaded = ctx.projects.load(folder)
    print("台本に誤りはありません。", file=ctx.out)
    _print_summary(ctx.out, folder / SCRIPT_NAME, loaded)
    return 0


# --- beats ------------------------------------------------------------------------


class BeatRow(TypedDict):
    at: str
    time: float
    cut: bool
    image: str | None  # None when there is no cut here or the cut has no image


def beat_rows(loaded: Loaded) -> list[BeatRow]:
    """Every grid beat with its position, time and cut."""
    script = loaded.script
    cuts = {cut.index: cut for cut in script.cuts}
    return [
        BeatRow(
            at=at_of(index, script.origin),
            time=round(time, TIME_DIGITS),
            cut=index in cuts,
            image=cuts[index].image if index in cuts else None,
        )
        for index, time in enumerate(grid_beats(loaded.beats, script.grid))
    ]


def beats_data(loaded: Loaded) -> dict[str, object]:
    """The beats and the images: what to read to decide where cuts go."""
    return {
        "grid": loaded.script.grid,
        "tempo": round(loaded.beats.tempo, TIME_DIGITS),
        "barOneAt": round(loaded.script.bar_one_at, TIME_DIGITS),
        "duration": round(loaded.beats.duration, TIME_DIGITS),
        "beats": beat_rows(loaded),
        "images": loaded.image_names,
        "spare": list(loaded.script.spare),
    }


def _beat_line(row: BeatRow) -> str:
    mark = ""
    if row["cut"]:
        mark = f"  ● {row['image'] if row['image'] is not None else '（画像なし）'}"
    return f"{row['at']:>7}  {row['time']:>9.3f}{mark}"


def beats_lines(loaded: Loaded) -> list[str]:
    script, beats, images = loaded.script, loaded.beats, loaded.image_names
    head = (
        f"grid: {script.grid}  テンポ: {beats.tempo:.1f} BPM  "
        f"1 小節目の頭: {script.bar_one_at:.3f} 秒  曲の長さ: {beats.duration:.3f} 秒"
    )
    return [
        head,
        "",
        "拍（小節:拍、時刻 [秒]、● はカットとその画像）:",
        *map(_beat_line, beat_rows(loaded)),
        "",
        f"画像（images: {script.images}、{len(images)} 枚）:",
        *(f"  {name}" for name in images),
        "",
        "spare: " + (", ".join(script.spare) if script.spare else "なし"),
    ]


def run_beats(ctx: Context, target: str, as_json: bool) -> int:
    folder = resolve_folder(target, ctx.base)
    loaded = ctx.projects.load(folder)
    if as_json:
        print(json.dumps(beats_data(loaded), ensure_ascii=False), file=ctx.out)
    else:
        print("\n".join(beats_lines(loaded)), file=ctx.out)
    return 0


# --- arguments and dispatch ---------------------------------------------------------


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        usage = self.format_usage()
        raise CliError(f"コマンドの書き方が違います（{message}）\n{usage}", EXIT_USAGE)


TARGET_HELP = f"プロジェクトのフォルダか、その {SCRIPT_NAME} のパス"


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="beat-cut", description="beat-cut の台本（beat-cut.json）を扱う")
    commands = parser.add_subparsers(dest="command", required=True, parser_class=_Parser)
    init = commands.add_parser("init", help="フォルダに最初の台本を作る")
    init.add_argument("folder", help="曲と画像の入ったフォルダ")
    init.add_argument("--audio", help="曲のファイル（フォルダからの相対パス）")
    init.add_argument("--images", help="画像のフォルダ（フォルダからの相対パス。. も可）")
    check = commands.add_parser("check", help="台本に誤りがないか確かめる")
    check.add_argument("target", help=TARGET_HELP)
    beats = commands.add_parser("beats", help="拍の位置と時刻、カット、画像の一覧を出す")
    beats.add_argument("target", help=TARGET_HELP)
    beats.add_argument("--json", action="store_true", help="JSON で出す")
    return parser


def _dispatch(ctx: Context, args: argparse.Namespace) -> int:
    if args.command == "init":
        return run_init(ctx, args.folder, args.audio, args.images)
    if args.command == "check":
        return run_check(ctx, args.target)
    return run_beats(ctx, args.target, args.json)


def _error_text(error: Exception) -> str:
    if isinstance(error, ScriptError):
        return "台本に誤りがあります:\n" + "\n".join(f"  - {m}" for m in error.messages)
    if isinstance(error, ProjectNotFound):
        return f"{SCRIPT_NAME} がありません。先に beat-cut init で作ってください"
    if isinstance(error, OSError):
        return f"ファイルを読み書きできませんでした（{error.strerror or type(error).__name__}）"
    return str(error)


USER_ERRORS = (CliError, ScriptError, ProjectNotFound, InvalidRequest, Conflict, WriteFailed)


def main(  # noqa: PLR0913 -- each argument is an injectable boundary
    argv: Sequence[str] | None = None,
    *,
    detect: Detector = detect_beats,
    data_dir: Path | None = None,
    env: Mapping[str, str] = os.environ,
    cwd: Callable[[], Path] = Path.cwd,
    out: TextIO | None = None,
    err: TextIO | None = None,
) -> int:
    out = out or sys.stdout
    err = err or sys.stderr
    try:
        args = build_parser().parse_args(argv)
        ctx = Context(
            projects=Projects(data_dir or default_data_dir(), detect),
            base=user_base(env, cwd()),
            out=out,
        )
        return _dispatch(ctx, args)
    except (*USER_ERRORS, OSError) as error:
        print(_error_text(error), file=err)
        return error.code if isinstance(error, CliError) else EXIT_ERROR


def entry() -> None:
    sys.exit(main())
