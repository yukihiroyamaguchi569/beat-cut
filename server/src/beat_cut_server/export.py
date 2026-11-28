"""MP4 export: plan validation and FFmpeg argument building (pure), plus the FFmpeg runner."""

import json
import shutil
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

WIDTH = 1920
HEIGHT = 1080
MAX_FPS = 60
MAX_SECONDS = 30 * 60
MAX_IMAGES = 200
MAX_CUTS = 2000
STDERR_TAIL_LINES = 5


class PlanError(Exception):
    """The export plan is malformed or out of bounds."""


class ExportError(Exception):
    """FFmpeg could not produce the video. The message is safe to show to the user."""


@dataclass(frozen=True)
class Cut:
    image_index: int
    frame_count: int


@dataclass(frozen=True)
class ExportPlan:
    fps: int
    lead_frames: int
    cuts: tuple[Cut, ...]

    @property
    def total_frames(self) -> int:
        return self.lead_frames + sum(cut.frame_count for cut in self.cuts)


def _is_int(value: object) -> bool:
    # bool is a subclass of int, but true/false is never a valid count
    return isinstance(value, int) and not isinstance(value, bool)


def _parse_cut(raw: object, position: int, image_count: int) -> Cut:
    if not isinstance(raw, dict):
        raise PlanError(f"cuts[{position}] はオブジェクトにしてください")
    image_index = raw.get("imageIndex")
    frame_count = raw.get("frameCount")
    if not _is_int(image_index) or not 0 <= image_index < image_count:
        raise PlanError(f"cuts[{position}].imageIndex は 0〜{image_count - 1} の整数にしてください")
    if not _is_int(frame_count) or frame_count < 1:
        raise PlanError(f"cuts[{position}].frameCount は 1 以上の整数にしてください")
    return Cut(image_index=image_index, frame_count=frame_count)


def parse_plan(raw: str, image_count: int) -> ExportPlan:
    """Parse and validate the plan JSON against the number of uploaded images."""
    try:
        data = json.loads(raw)
    # ValueError covers JSONDecodeError and over-long integers
    except (ValueError, RecursionError) as error:
        raise PlanError("plan が JSON として読めません") from error
    if not isinstance(data, dict):
        raise PlanError("plan は JSON のオブジェクトにしてください")

    fps = data.get("fps")
    if not _is_int(fps) or not 1 <= fps <= MAX_FPS:
        raise PlanError(f"fps は 1〜{MAX_FPS} の整数にしてください")
    lead_frames = data.get("leadFrames")
    if not _is_int(lead_frames) or lead_frames < 0:
        raise PlanError("leadFrames は 0 以上の整数にしてください")
    raw_cuts = data.get("cuts")
    if not isinstance(raw_cuts, list) or not raw_cuts:
        raise PlanError("cuts は 1 つ以上の要素を持つ配列にしてください")
    if len(raw_cuts) > MAX_CUTS:
        raise PlanError(f"cuts は {MAX_CUTS} 個までです")

    cuts = tuple(_parse_cut(item, i, image_count) for i, item in enumerate(raw_cuts))
    plan = ExportPlan(fps=fps, lead_frames=lead_frames, cuts=cuts)
    if plan.total_frames > MAX_SECONDS * fps:
        raise PlanError(f"動画が長すぎます（{MAX_SECONDS // 60} 分まで）")
    return plan


def _fit_filter() -> str:
    """Letterbox one image into the frame, keeping its aspect ratio."""
    return (
        f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
        f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,format=yuv420p"
    )


def _hold_filter(frame_count: int, fps: int) -> str:
    """Repeat a single frame exactly frame_count times at a constant rate."""
    return f"loop=loop={frame_count - 1}:size=1:start=0,setpts=N/{fps}/TB"


def build_filter_graph(plan: ExportPlan) -> tuple[str, list[int]]:
    """Build the filter graph and the image indexes it reads, in FFmpeg input order.

    Each used image is decoded once as a single frame and split per use; the
    loop filter then emits that frame an exact number of times, so cut
    boundaries are counted in frames and never rounded through seconds.
    After concat, frames are renumbered 0, 1, 2... at 1/fps: segment
    timestamps (from inputs with other time bases) can collide after concat,
    and a collision would make the CFR output drop a frame.
    Audio is input 0; images are inputs 1.. in the returned order.
    """
    used = sorted({cut.image_index for cut in plan.cuts})
    input_of = {image_index: n + 1 for n, image_index in enumerate(used)}
    uses: dict[int, list[str]] = {image_index: [] for image_index in used}
    segments: list[str] = []
    holds: list[str] = []

    if plan.lead_frames > 0:
        holds.append(
            f"color=c=black:s={WIDTH}x{HEIGHT}:r={plan.fps},"
            f"trim=end_frame={plan.lead_frames},setsar=1,format=yuv420p[lead]"
        )
        segments.append("[lead]")
    for position, cut in enumerate(plan.cuts):
        source = f"[i{cut.image_index}u{len(uses[cut.image_index])}]"
        uses[cut.image_index].append(source)
        holds.append(f"{source}{_hold_filter(cut.frame_count, plan.fps)}[c{position}]")
        segments.append(f"[c{position}]")

    sources = [
        f"[{input_of[image_index]}:v]trim=end_frame=1,{_fit_filter()},"
        f"split={len(labels)}{''.join(labels)}"
        for image_index, labels in uses.items()
    ]
    seconds = plan.total_frames / plan.fps
    audio = f"[0:a]apad=whole_dur={seconds:.6f},atrim=end={seconds:.6f}[a]"
    concat = f"{''.join(segments)}concat=n={len(segments)}:v=1:a=0,settb=1/{plan.fps},setpts=N[v]"
    return ";".join([*sources, *holds, concat, audio]), used


def build_ffmpeg_args(
    plan: ExportPlan, audio_path: Path, image_paths: Sequence[Path], output_path: Path
) -> list[str]:
    """Build FFmpeg arguments (without the executable) to render the plan to an MP4."""
    graph, used = build_filter_graph(plan)
    inputs = ["-i", str(audio_path)]
    for image_index in used:
        inputs += ["-i", str(image_paths[image_index])]
    return [
        "-hide_banner",
        "-nostdin",
        "-y",
        *inputs,
        "-filter_complex",
        graph,
        "-map",
        "[v]",
        "-map",
        "[a]",
        "-fps_mode",
        "cfr",
        "-r",
        str(plan.fps),
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-movflags",
        "+faststart",
        str(output_path),
    ]


Runner = Callable[[list[str], float], None]


def _stderr_tail(stderr: str | bytes | None) -> str:
    if isinstance(stderr, bytes):
        stderr = stderr.decode("utf-8", errors="replace")
    lines = [line for line in (stderr or "").splitlines() if line.strip()]
    return "\n".join(lines[-STDERR_TAIL_LINES:])


def run_ffmpeg(args: list[str], timeout: float) -> None:
    """Run FFmpeg with the given arguments. Raises ExportError with a user-facing reason."""
    executable = shutil.which("ffmpeg")
    if executable is None:
        raise ExportError("FFmpeg が見つかりません。FFmpeg をインストールしてください")
    try:
        subprocess.run(
            [executable, *args],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            check=True,
        )
    except subprocess.TimeoutExpired as error:
        raise ExportError(f"書き出しが {timeout:g} 秒以内に終わりませんでした") from error
    except subprocess.CalledProcessError as error:
        raise ExportError(f"FFmpeg が失敗しました:\n{_stderr_tail(error.stderr)}") from error
    except OSError as error:
        raise ExportError(f"FFmpeg を起動できませんでした（{executable}）") from error
