"""Strings from parsed JSON that cannot be UTF-8 encoded (lone surrogates such as "\\ud800").

json.loads accepts them, but they break hashing, file paths and JSON responses, so every
parsed JSON text is checked here once, at the boundary.
"""

from typing import cast

WHOLE = "（全体）"
KEY = "キー"
UNENCODABLE_MESSAGE = "{place} に使えない文字が含まれています"


def is_encodable(text: str) -> bool:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def first_unencodable(value: object, where: str = "") -> str | None:
    """Where the first string (key or value, at any depth) that cannot be UTF-8 encoded
    sits, like "cuts[2].image", or None when there is none. The place is built only from
    keys that are encodable, so it is always safe to show."""
    if isinstance(value, str):
        return None if is_encodable(value) else (where or WHOLE)
    if isinstance(value, list):
        items = cast(list[object], value)
        return next(
            (p for i, item in enumerate(items) if (p := first_unencodable(item, f"{where}[{i}]"))),
            None,
        )
    if isinstance(value, dict):
        return _first_in_object(cast(dict[str, object], value), where)
    return None


def _first_in_object(obj: dict[str, object], where: str) -> str | None:
    for key, item in obj.items():
        if not is_encodable(key):
            return f"{where} の{KEY}" if where else KEY
        place = first_unencodable(item, f"{where}.{key}" if where else key)
        if place is not None:
            return place
    return None


def unencodable_message(value: object) -> str | None:
    """The user-facing message for `value`, or None when every string in it is fine."""
    place = first_unencodable(value)
    return None if place is None else UNENCODABLE_MESSAGE.format(place=place)
