import json
import subprocess
from pathlib import Path

import pytest

from beat_cut_server import export
from beat_cut_server.export import (
    MAX_CUTS,
    MAX_FPS,
    MAX_SECONDS,
    Cut,
    ExportError,
    ExportPlan,
    PlanError,
    build_ffmpeg_args,
    build_filter_graph,
    parse_plan,
    run_ffmpeg,
)


def plan_json(fps=30, lead=7, cuts=None, **extra) -> str:
    if cuts is None:
        cuts = [{"imageIndex": 0, "frameCount": 5}]
    return json.dumps({"fps": fps, "leadFrames": lead, "cuts": cuts, **extra})


# --- parse_plan: valid -------------------------------------------------------


def test_parse_plan_reads_fields_in_order() -> None:
    raw = plan_json(
        lead=299,
        cuts=[{"imageIndex": 1, "frameCount": 25}, {"imageIndex": 0, "frameCount": 24}],
    )

    plan = parse_plan(raw, image_count=2)

    assert plan == ExportPlan(
        fps=30,
        lead_frames=299,
        cuts=(Cut(image_index=1, frame_count=25), Cut(image_index=0, frame_count=24)),
    )
    assert plan.total_frames == 348


def test_parse_plan_accepts_boundaries() -> None:
    raw = plan_json(fps=MAX_FPS, lead=0, cuts=[{"imageIndex": 2, "frameCount": 1}])

    plan = parse_plan(raw, image_count=3)

    assert plan.fps == MAX_FPS
    assert plan.lead_frames == 0
    assert plan.total_frames == 1


def test_parse_plan_accepts_exactly_max_duration() -> None:
    raw = plan_json(fps=1, lead=MAX_SECONDS - 1, cuts=[{"imageIndex": 0, "frameCount": 1}])

    assert parse_plan(raw, image_count=1).total_frames == MAX_SECONDS


def test_parse_plan_accepts_max_cuts() -> None:
    cuts = [{"imageIndex": 0, "frameCount": 1}] * MAX_CUTS

    assert len(parse_plan(plan_json(cuts=cuts), image_count=1).cuts) == MAX_CUTS


# --- parse_plan: invalid ---------------------------------------------------------


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "not json",
        "[]",
        '"text"',
        "null",
        plan_json(fps=0),
        plan_json(fps=-30),
        plan_json(fps=MAX_FPS + 1),
        plan_json(fps=29.97),
        plan_json(fps="30"),
        plan_json(fps=True),
        plan_json(fps=None),
        json.dumps({"leadFrames": 0, "cuts": [{"imageIndex": 0, "frameCount": 1}]}),
        plan_json(lead=-1),
        plan_json(lead=1.5),
        plan_json(lead="0"),
        plan_json(lead=None),
        plan_json(cuts=[]),
        plan_json(cuts={}),
        plan_json(cuts="x"),
        json.dumps({"fps": 30, "leadFrames": 0}),
        plan_json(cuts=[1]),
        plan_json(cuts=[None]),
        plan_json(cuts=[{"imageIndex": 0, "frameCount": 0}]),
        plan_json(cuts=[{"imageIndex": 0, "frameCount": -3}]),
        plan_json(cuts=[{"imageIndex": 0, "frameCount": 2.0}]),
        plan_json(cuts=[{"imageIndex": 0, "frameCount": True}]),
        plan_json(cuts=[{"imageIndex": 0}]),
        plan_json(cuts=[{"frameCount": 1}]),
        plan_json(cuts=[{"imageIndex": -1, "frameCount": 1}]),
        plan_json(cuts=[{"imageIndex": 2, "frameCount": 1}]),
        plan_json(cuts=[{"imageIndex": "0", "frameCount": 1}]),
        plan_json(cuts=[{"imageIndex": False, "frameCount": 1}]),
        plan_json(cuts=[{"imageIndex": 0, "frameCount": 1}, {"imageIndex": 5, "frameCount": 1}]),
        plan_json(cuts=[{"imageIndex": 0, "frameCount": 1}] * (MAX_CUTS + 1)),
        plan_json(fps=1, lead=MAX_SECONDS, cuts=[{"imageIndex": 0, "frameCount": 1}]),
        plan_json(fps=30, lead=0, cuts=[{"imageIndex": 0, "frameCount": MAX_SECONDS * 30 + 1}]),
    ],
)
def test_parse_plan_rejects_invalid(raw: str) -> None:
    with pytest.raises(PlanError):
        parse_plan(raw, image_count=2)


def test_parse_plan_message_names_the_bad_cut() -> None:
    raw = plan_json(cuts=[{"imageIndex": 0, "frameCount": 1}, {"imageIndex": 9, "frameCount": 1}])

    with pytest.raises(PlanError, match=r"cuts\[1\]\.imageIndex は 0〜1"):
        parse_plan(raw, image_count=2)


# --- build_filter_graph / build_ffmpeg_args ----------------------------------


def make_plan(lead: int, *cuts: tuple[int, int], fps: int = 30) -> ExportPlan:
    return ExportPlan(
        fps=fps,
        lead_frames=lead,
        cuts=tuple(Cut(image_index=i, frame_count=n) for i, n in cuts),
    )


def test_filter_graph_normal_case() -> None:
    graph, used = build_filter_graph(make_plan(7, (0, 5), (1, 11)))

    assert used == [0, 1]
    chains = graph.split(";")
    assert chains[0].startswith("[1:v]trim=end_frame=1,scale=1920:1080:")
    assert chains[0].endswith("split=1[i0u0]")
    assert chains[1].startswith("[2:v]trim=end_frame=1,")
    assert chains[1].endswith("split=1[i1u0]")
    assert chains[2] == (
        "color=c=black:s=1920x1080:r=30,trim=end_frame=7,setsar=1,format=yuv420p[lead]"
    )
    assert chains[3] == "[i0u0]loop=loop=4:size=1:start=0,setpts=N/30/TB[c0]"
    assert chains[4] == "[i1u0]loop=loop=10:size=1:start=0,setpts=N/30/TB[c1]"
    assert chains[5] == "[lead][c0][c1]concat=n=3:v=1:a=0,settb=1/30,setpts=N[v]"
    # 23 frames at 30 fps
    assert chains[6] == "[0:a]apad=whole_dur=0.766667,atrim=end=0.766667[a]"
    assert len(chains) == 7


def test_filter_graph_letterboxes_keeping_aspect_ratio() -> None:
    graph, _ = build_filter_graph(make_plan(0, (0, 1)))

    assert "scale=1920:1080:force_original_aspect_ratio=decrease" in graph
    assert "pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=black" in graph
    assert "format=yuv420p" in graph


def test_filter_graph_without_lead_has_no_black_segment() -> None:
    graph, _ = build_filter_graph(make_plan(0, (0, 5), (1, 3)))

    assert "color=c=black:s=" not in graph
    assert "[lead]" not in graph
    assert "[c0][c1]concat=n=2:v=1:a=0,settb=1/30,setpts=N[v]" in graph


def test_filter_graph_reuses_one_input_for_a_repeated_image() -> None:
    graph, used = build_filter_graph(make_plan(2, (0, 3), (1, 4), (0, 6)))

    assert used == [0, 1]
    assert graph.count("[1:v]") == 1
    assert "[1:v]trim=end_frame=1," in graph
    assert "split=2[i0u0][i0u1]" in graph
    assert "[i0u0]loop=loop=2:size=1:start=0,setpts=N/30/TB[c0]" in graph
    assert "[i1u0]loop=loop=3:size=1:start=0,setpts=N/30/TB[c1]" in graph
    assert "[i0u1]loop=loop=5:size=1:start=0,setpts=N/30/TB[c2]" in graph
    assert "[lead][c0][c1][c2]concat=n=4:v=1:a=0,settb=1/30,setpts=N[v]" in graph


def test_filter_graph_single_frame_cut_loops_zero_times() -> None:
    graph, _ = build_filter_graph(make_plan(0, (0, 1)))

    assert "loop=loop=0:size=1:start=0" in graph
    assert "[c0]concat=n=1:v=1:a=0,settb=1/30,setpts=N[v]" in graph


def test_filter_graph_skips_unused_images_and_keeps_input_order() -> None:
    graph, used = build_filter_graph(make_plan(0, (3, 2), (1, 2)))

    assert used == [1, 3]
    assert "[1:v]trim=end_frame=1," in graph  # image 1 is input 1
    assert "[2:v]trim=end_frame=1," in graph  # image 3 is input 2
    assert "[3:v]" not in graph
    assert "split=1[i3u0]" in graph


def test_filter_graph_audio_length_matches_frames_at_other_fps() -> None:
    graph, _ = build_filter_graph(make_plan(0, (0, 7), fps=24))

    assert "apad=whole_dur=0.291667,atrim=end=0.291667[a]" in graph
    assert "setpts=N/24/TB" in graph


def test_build_ffmpeg_args_inputs_and_output_settings(tmp_path: Path) -> None:
    images = [tmp_path / f"image-{i:03d}" for i in range(3)]
    output = tmp_path / "out.mp4"

    args = build_ffmpeg_args(make_plan(1, (2, 3), (0, 4)), tmp_path / "audio", images, output)

    assert args[:3] == ["-hide_banner", "-nostdin", "-y"]
    inputs = [args[i + 1] for i, arg in enumerate(args) if arg == "-i"]
    assert inputs == [str(tmp_path / "audio"), str(images[0]), str(images[2])]
    assert args[args.index("-filter_complex") + 1].startswith("[1:v]")
    assert args[args.index("-r") + 1] == "30"
    assert args[args.index("-fps_mode") + 1] == "cfr"
    assert args[args.index("-c:v") + 1] == "libx264"
    assert args[args.index("-pix_fmt") + 1] == "yuv420p"
    assert args[args.index("-c:a") + 1] == "aac"
    assert args[args.index("-movflags") + 1] == "+faststart"
    maps = [args[i + 1] for i, arg in enumerate(args) if arg == "-map"]
    assert maps == ["[v]", "[a]"]
    assert args[-1] == str(output)
    assert all(isinstance(arg, str) for arg in args)


# --- run_ffmpeg -------------------------------------------------------------------


def test_run_ffmpeg_without_ffmpeg_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(export.shutil, "which", lambda name: None)
    calls = []
    monkeypatch.setattr(export.subprocess, "run", lambda *a, **k: calls.append(a))

    with pytest.raises(ExportError, match="FFmpeg が見つかりません"):
        run_ffmpeg(["-version"], timeout=5)
    assert calls == []


def test_run_ffmpeg_passes_list_with_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(export.shutil, "which", lambda name: "/bin/ffmpeg")
    seen = {}

    def fake_run(cmd, **kwargs):
        seen["cmd"] = cmd
        seen.update(kwargs)

    monkeypatch.setattr(export.subprocess, "run", fake_run)

    run_ffmpeg(["-i", "a b; rm -rf /"], timeout=12)

    assert seen["cmd"] == ["/bin/ffmpeg", "-i", "a b; rm -rf /"]
    assert seen["timeout"] == 12
    assert seen["check"] is True
    assert "shell" not in seen


def test_run_ffmpeg_failure_keeps_only_stderr_tail(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(export.shutil, "which", lambda name: "/bin/ffmpeg")
    stderr = "\n".join(f"line {n}" for n in range(100)) + "\n\n"

    def fake_run(cmd, **kwargs):
        raise subprocess.CalledProcessError(1, cmd, stderr=stderr)

    monkeypatch.setattr(export.subprocess, "run", fake_run)

    with pytest.raises(ExportError) as caught:
        run_ffmpeg([], timeout=5)
    message = str(caught.value)
    assert message.startswith("FFmpeg が失敗しました")
    assert message.splitlines()[1:] == [f"line {n}" for n in range(95, 100)]


def test_run_ffmpeg_timeout_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(export.shutil, "which", lambda name: "/bin/ffmpeg")

    def fake_run(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])

    monkeypatch.setattr(export.subprocess, "run", fake_run)

    with pytest.raises(ExportError, match="2.5 秒以内に終わりませんでした"):
        run_ffmpeg([], timeout=2.5)


@pytest.mark.parametrize(
    "raw",
    [
        '{"fps": ' + "1" * 5000 + "}",  # over Python's int digit limit -> ValueError
        "[" * 100_000 + "]" * 100_000,  # too deep -> RecursionError
    ],
)
def test_parse_plan_rejects_json_the_decoder_cannot_handle(raw: str) -> None:
    with pytest.raises(PlanError):
        parse_plan(raw, image_count=1)


def test_run_ffmpeg_that_cannot_start_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(export.shutil, "which", lambda name: "/gone/ffmpeg")

    def fake_run(cmd, **kwargs):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(export.subprocess, "run", fake_run)

    with pytest.raises(ExportError, match=r"FFmpeg を起動できませんでした（/gone/ffmpeg）"):
        run_ffmpeg([], timeout=5)
