import copy
import json

import pytest

from beat_cut_server.beats import BeatResult
from beat_cut_server.safe_text import first_unencodable
from beat_cut_server.script import (
    Cut,
    Script,
    ScriptError,
    apply_grid,
    at_of,
    build_initial,
    finite_float,
    grid_beats,
    index_of,
    load_json,
    read_header,
    serialize,
    snap_index,
    to_json,
    validate,
)

# 12 beats, 0.5 s apart; the last one sits exactly at the end and is not a grid beat.
BEATS = BeatResult(beats=[i * 0.5 for i in range(13)], tempo=120.0, duration=6.0)
IMAGES = ["01.png", "02.png", "05.png", "07.png"]


def valid_script() -> dict[str, object]:
    return {
        "version": 1,
        "audio": "song.mp3",
        "images": "panels",
        "barOneAt": 0.5,
        "grid": "normal",
        "cuts": [
            {"at": "1:1", "image": "01.png"},
            {"at": "2:1", "image": "05.png"},
            {"at": "2:3", "image": "02.png"},
        ],
        "spare": ["07.png"],
    }


def errors_of(data: object, beats: BeatResult = BEATS, images: list[str] = IMAGES) -> str:
    with pytest.raises(ScriptError) as info:
        validate(data, beats, images)
    return str(info.value)


def with_changes(**changes: object) -> dict[str, object]:
    data = valid_script()
    data.update(changes)
    return data


# --- grid and positions -------------------------------------------------------


def test_apply_grid_matches_the_web_ui() -> None:
    assert apply_grid([0, 1, 2, 3, 4], "half") == [0, 2, 4]
    assert apply_grid([0, 1, 2], "normal") == [0, 1, 2]
    assert apply_grid([0, 1, 3], "double") == [0, 0.5, 1, 2, 3]
    assert apply_grid([], "double") == []


def test_grid_beats_drop_beats_at_or_after_the_end() -> None:
    result = BeatResult(beats=[0.0, 1.0, 2.0, 3.0], tempo=60.0, duration=2.0)
    assert grid_beats(result, "normal") == [0.0, 1.0]
    assert grid_beats(result, "double") == [0.0, 0.5, 1.0, 1.5]


def test_snap_index_picks_the_nearest_and_the_earlier_on_a_tie() -> None:
    beats = [0.0, 1.0, 2.0]
    assert snap_index(beats, -5.0) == 0
    assert snap_index(beats, 1.4) == 1
    assert snap_index(beats, 1.5) == 1
    assert snap_index(beats, 1.6) == 2
    assert snap_index(beats, 99.0) == 2


@pytest.mark.parametrize(
    ("index", "origin", "at"),
    [(0, 0, "1:1"), (3, 0, "1:4"), (4, 0, "2:1"), (2, 3, "0:4"), (0, 5, "-1:4"), (0, 8, "-1:1")],
)
def test_at_of_and_index_of_are_inverse(index: int, origin: int, at: str) -> None:
    assert at_of(index, origin) == at
    bar, beat = (int(part) for part in at.split(":"))
    assert index_of(bar, beat, origin) == index


# --- valid scripts -----------------------------------------------------------------


def test_valid_script_is_parsed_into_grid_indices() -> None:
    script = validate(valid_script(), BEATS, IMAGES)

    assert script.origin == 1
    assert script.bar_one_at == 0.5
    assert script.cuts == (Cut(1, "01.png"), Cut(5, "05.png"), Cut(7, "02.png"))
    assert script.spare == ("07.png",)
    assert to_json(script) == valid_script()


def test_bar_one_at_is_snapped_to_the_nearest_grid_beat() -> None:
    script = validate(with_changes(barOneAt=0.74), BEATS, IMAGES)

    assert script.origin == 1
    assert script.bar_one_at == 0.5
    assert to_json(script)["barOneAt"] == 0.5


def test_zero_and_negative_bars_are_before_bar_one() -> None:
    data = with_changes(
        barOneAt=4.0,  # index 8
        cuts=[
            {"at": "-1:1", "image": "01.png"},
            {"at": "0:4", "image": "02.png"},
            {"at": "1:1", "image": "05.png"},
        ],
    )
    script = validate(data, BEATS, IMAGES)

    assert [cut.index for cut in script.cuts] == [0, 7, 8]
    assert to_json(script)["cuts"] == data["cuts"]


def test_half_grid_positions_count_every_other_beat() -> None:
    data = with_changes(grid="half", barOneAt=0.0, cuts=[{"at": "2:2", "image": "01.png"}])
    script = validate(data, BEATS, IMAGES)

    # half grid beats: 0, 1, 2, ... 5 s -> "2:2" is the 6th of them
    assert script.cuts == (Cut(5, "01.png"),)
    assert grid_beats(BEATS, "half")[5] == 5.0


def test_double_grid_positions_count_half_beats() -> None:
    data = with_changes(grid="double", barOneAt=0.125, cuts=[{"at": "6:4", "image": "01.png"}])
    script = validate(data, BEATS, IMAGES)

    assert script.origin == 0  # 0.125 is a tie between 0.0 and 0.25; the earlier wins
    assert script.cuts == (Cut(23, "01.png"),)  # the last grid beat (5.75 s)
    assert "範囲の外" in errors_of(with_changes(grid="double", barOneAt=0.0, cuts=[{"at": "7:1"}]))


def test_same_image_many_times_and_trailing_imageless_cuts_are_allowed() -> None:
    data = with_changes(
        cuts=[{"at": "1:1", "image": "01.png"}, {"at": "1:2", "image": "01.png"}, {"at": "1:3"}],
        spare=[],
    )
    script = validate(data, BEATS, IMAGES)

    assert [cut.image for cut in script.cuts] == ["01.png", "01.png", None]


def test_null_image_counts_as_omitted() -> None:
    data = with_changes(cuts=[{"at": "1:1", "image": None}], spare=[])
    assert validate(data, BEATS, IMAGES).cuts == (Cut(1, None),)


def test_spare_is_optional_and_may_repeat() -> None:
    data = valid_script()
    del data["spare"]
    assert validate(data, BEATS, IMAGES).spare == ()
    assert validate(with_changes(spare=["07.png", "07.png"]), BEATS, IMAGES).spare == (
        "07.png",
        "07.png",
    )


def test_empty_cuts_are_allowed() -> None:
    assert validate(with_changes(cuts=[]), BEATS, IMAGES).cuts == ()


def test_no_beats_keeps_bar_one_at_and_rejects_any_cut() -> None:
    empty = BeatResult(beats=[], tempo=0.0, duration=3.0)
    script = validate(with_changes(cuts=[], barOneAt=1.5), empty, IMAGES)

    assert (script.origin, script.bar_one_at) == (0, 1.5)
    assert "範囲の外" in errors_of(valid_script(), beats=empty)


# --- invalid scripts, one rule at a time ------------------------------------------


@pytest.mark.parametrize(
    ("cuts", "expected"),
    [
        ([{"at": "1-1", "image": "01.png"}], 'cuts[0].at は "小節:拍" の形'),
        ([{"at": 5, "image": "01.png"}], 'cuts[0].at は "小節:拍" の形'),
        ([{"at": "1:1.5", "image": "01.png"}], 'cuts[0].at は "小節:拍" の形'),
        ([{"image": "01.png"}], 'cuts[0].at は "小節:拍" の形'),
        ([{"at": "2:5", "image": "01.png"}], 'cuts[0].at: "2:5" の拍は 1〜4 です'),
        ([{"at": "2:0", "image": "01.png"}], 'cuts[0].at: "2:0" の拍は 1〜4 です'),
        ([{"at": "4:1", "image": "01.png"}], 'cuts[0].at: "4:1" は曲の拍の範囲の外です'),
        ([{"at": "0:3", "image": "01.png"}], 'cuts[0].at: "0:3" は曲の拍の範囲の外です'),
        (
            [{"at": "2:1", "image": "01.png"}, {"at": "1:4", "image": "02.png"}],
            'cuts[1].at: "1:4" が前のカットより前です',
        ),
        (
            [{"at": "2:1", "image": "01.png"}, {"at": "2:1", "image": "02.png"}],
            'cuts[1].at: "2:1" が前のカットと同じ位置です',
        ),
        (
            [{"at": "1:1", "image": "99.png"}],
            'cuts[0].image: "99.png" は画像のフォルダにありません',
        ),
        ([{"at": "1:1", "image": "sub/01.png"}], 'cuts[0].image: "sub/01.png" はファイル名だけ'),
        ([{"at": "1:1", "image": "..\\01.png"}], "はファイル名だけ"),
        ([{"at": "1:1", "image": ""}], "cuts[0].image には画像のファイル名を文字列で"),
        ([{"at": "1:1", "image": 3}], "cuts[0].image には画像のファイル名を文字列で"),
        (
            [{"at": "1:1"}, {"at": "1:2", "image": "01.png"}],
            "cuts[0] に image がありません（画像の無いカットは最後にまとめてください）",
        ),
        ([{"at": "1:1", "image": "01.png", "img": "x"}], 'cuts[0]: "img" は書けないキーです'),
        (["1:1"], "cuts[0] は"),
        ({"at": "1:1"}, "cuts はカットの配列にしてください"),
    ],
)
def test_bad_cuts_are_rejected(cuts: object, expected: str) -> None:
    assert expected in errors_of(with_changes(cuts=cuts, spare=[]))


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"version": 2}, "version は 1 にしてください"),
        ({"version": "1"}, "version は 1 にしてください"),
        ({"version": True}, "version は 1 にしてください"),
        ({"grid": "triple"}, "grid は half / normal / double のどれか"),
        ({"barOneAt": "0.5"}, "barOneAt は"),
        ({"barOneAt": True}, "barOneAt は"),
        ({"spare": ["99.png"]}, 'spare[0]: "99.png" は画像のフォルダにありません'),
        ({"spare": "07.png"}, "spare は画像のファイル名の配列"),
        ({"audio": "/abs/song.mp3"}, 'audio: "/abs/song.mp3" は絶対パスです'),
        ({"images": "C:\\panels"}, 'images: "C:\\panels" は絶対パスです'),
        ({"audio": ""}, "audio にはフォルダからの相対パス"),
        ({"images": 3}, "images にはフォルダからの相対パス"),
        ({"cut": []}, '"cut" は台本に書けないキーです'),
    ],
)
def test_bad_top_level_values_are_rejected(changes: dict[str, object], expected: str) -> None:
    assert expected in errors_of(with_changes(**changes))


def test_missing_required_key_is_named() -> None:
    data = valid_script()
    del data["grid"]
    assert '"grid" がありません' in errors_of(data)


def test_spare_with_imageless_cuts_is_rejected() -> None:
    data = with_changes(cuts=[{"at": "1:1", "image": "01.png"}, {"at": "1:2"}])
    assert "cuts[1] に image がありません。spare があるときは" in errors_of(data)


def test_non_object_script_is_rejected() -> None:
    assert "オブジェクト" in errors_of([1, 2])


def test_several_errors_are_reported_together_up_to_a_limit() -> None:
    data = with_changes(
        grid="x",
        cuts=[{"at": f"1:{n}", "image": "nope.png"} for n in range(5, 12)],
    )
    with pytest.raises(ScriptError) as info:
        validate(data, BEATS, IMAGES)
    assert info.value.messages[0].startswith("grid は")
    assert len(info.value.messages) == 5


def test_read_header_needs_only_the_top_level() -> None:
    assert read_header(valid_script()).audio == "song.mp3"
    with pytest.raises(ScriptError, match="images"):
        read_header(with_changes(images=None))


# --- JSON text -------------------------------------------------------------------


def test_json_syntax_error_names_line_and_column() -> None:
    with pytest.raises(ScriptError, match="2 行 12 列目"):
        load_json('{\n  "audio": ,\n}')


def test_duplicate_keys_and_nan_are_rejected() -> None:
    with pytest.raises(ScriptError, match='キー "grid" が 2 回'):
        load_json('{"grid": "half", "grid": "normal"}')
    with pytest.raises(ScriptError, match="NaN は使えません"):
        load_json('{"barOneAt": NaN}')


def test_deeply_nested_json_is_a_script_error() -> None:
    with pytest.raises(ScriptError):
        load_json("[" * 100_000 + "]" * 100_000)


# --- building and serializing --------------------------------------------------------


def test_initial_script_with_more_images_than_beats() -> None:
    names = [f"{n:02d}.png" for n in range(1, 6)]
    script = build_initial("song.mp3", ".", BEATS, names)

    # 12 grid beats -> cuts at 0, 4, 8
    assert script.cuts == (Cut(0, "01.png"), Cut(4, "02.png"), Cut(8, "03.png"))
    assert script.spare == ("04.png", "05.png")
    assert (script.origin, script.bar_one_at, script.grid) == (0, 0.0, "normal")


def test_initial_script_with_more_beats_than_images() -> None:
    script = build_initial("song.mp3", "panels", BEATS, ["a.png"])

    assert script.cuts == (Cut(0, "a.png"),)
    assert script.spare == ()


def test_initial_script_without_beats_puts_every_image_in_spare() -> None:
    empty = BeatResult(beats=[], tempo=0.0, duration=1.0)
    script = build_initial("song.mp3", "panels", empty, ["a.png", "b.png"])

    assert script.cuts == ()
    assert script.spare == ("a.png", "b.png")
    assert validate(json.loads(serialize(script)), empty, ["a.png", "b.png"]) == script


def test_initial_script_round_trips() -> None:
    script = build_initial("曲.mp3", "panels", BEATS, IMAGES)
    assert validate(load_json(serialize(script)), BEATS, IMAGES) == script


def test_serializer_writes_one_cut_per_line_and_round_trips() -> None:
    data = with_changes(
        audio="曲.mp3",
        cuts=[{"at": "1:1", "image": "01.png"}, {"at": "2:1", "image": "05.png"}, {"at": "2:2"}],
        spare=[],
    )
    script = validate(data, BEATS, IMAGES)
    text = serialize(script)

    assert text == (
        "{\n"
        '  "version": 1,\n'
        '  "audio": "曲.mp3",\n'
        '  "images": "panels",\n'
        '  "barOneAt": 0.5,\n'
        '  "grid": "normal",\n'
        '  "cuts": [\n'
        '    { "at": "1:1", "image": "01.png" },\n'
        '    { "at": "2:1", "image": "05.png" },\n'
        '    { "at": "2:2" }\n'
        "  ],\n"
        '  "spare": []\n'
        "}\n"
    )
    assert validate(load_json(text), BEATS, IMAGES) == script


def test_serializer_writes_empty_cuts_and_escapes_names() -> None:
    script = Script(
        audio='a "b".mp3',
        images=".",
        bar_one_at=0.0,
        origin=0,
        grid="half",
        cuts=(),
        spare=("x.png",),
    )
    text = serialize(script)

    assert '  "cuts": [],\n' in text
    assert json.loads(text)["audio"] == 'a "b".mp3'


def test_validate_does_not_change_its_input() -> None:
    data = with_changes(barOneAt=0.7)
    before = copy.deepcopy(data)
    validate(data, BEATS, IMAGES)
    assert data == before


def test_spare_may_repeat_images_that_cuts_already_use() -> None:
    data = with_changes(spare=["01.png", "07.png", "01.png"])
    assert validate(data, BEATS, IMAGES).spare == ("01.png", "07.png", "01.png")


HUGE = 10**400


@pytest.mark.parametrize("value", [HUGE, -HUGE])
def test_huge_integer_bar_one_at_is_an_invalid_bar_one_at(value: int) -> None:
    assert "barOneAt は" in errors_of(with_changes(barOneAt=value))
    assert "barOneAt は" in errors_of(load_json(json.dumps(with_changes(barOneAt=value))))


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (1, 1.0),
        (0.5, 0.5),
        (HUGE, None),
        (float("inf"), None),
        (float("nan"), None),
        (True, None),
        ("1", None),
        (None, None),
    ],
)
def test_finite_float(value: object, expected: float | None) -> None:
    assert finite_float(value) == expected


# --- strings that cannot be UTF-8 encoded -------------------------------------------------

LONE = "\ud800"


def assert_encodable(text: str) -> None:
    text.encode("utf-8")


@pytest.mark.parametrize(
    ("changes", "place"),
    [
        ({"audio": LONE}, "audio"),
        ({"images": f"pan{LONE}els"}, "images"),
        ({"cuts": [{"at": "1:1", "image": f"{LONE}.png"}]}, "cuts[0].image"),
        ({"spare": ["07.png", f"x{LONE}.png"]}, "spare[1]"),
        ({"cuts": [{"at": "1:1", LONE: "x"}]}, "cuts[0] のキー"),
        ({LONE: 1}, "キー"),
    ],
)
def test_unencodable_strings_are_named_without_repeating_them(
    changes: dict[str, object], place: str
) -> None:
    message = errors_of(with_changes(**changes))

    assert message == f"{place} に使えない文字が含まれています"
    assert_encodable(message)


def test_unencodable_text_on_disk_is_rejected_by_the_parser() -> None:
    data = load_json('{"audio": "\\ud800"}')
    with pytest.raises(ScriptError) as info:
        read_header(data)
    assert str(info.value) == "audio に使えない文字が含まれています"


def test_duplicate_unencodable_key_message_is_encodable() -> None:
    with pytest.raises(ScriptError) as info:
        load_json('{"\\ud800": 1, "\\ud800": 2}')
    assert_encodable(str(info.value))


@pytest.mark.parametrize(
    ("value", "place"),
    [
        ("ok", None),
        ({"a": [1, "ok", {"b": None}]}, None),
        (LONE, "（全体）"),
        ({"a": [1, {"b": LONE}]}, "a[1].b"),
        ([LONE], "[0]"),
        ({LONE: 1}, "キー"),
    ],
)
def test_first_unencodable(value: object, place: str | None) -> None:
    assert first_unencodable(value) == place
