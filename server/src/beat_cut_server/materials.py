"""Materials in a project folder: listing audio and images, and resolving paths safely."""

import os
import re
import stat
from pathlib import Path

from .safe_text import is_encodable

IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif", ".bmp"})
AUDIO_EXTENSIONS = frozenset({".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"})
CURRENT_DIR = "."

_DIGIT_RUN_OR_CHAR = re.compile(r"\d+|\D", re.DOTALL)
# Like the collator: punctuation and symbols, then numbers, then letters.
_OTHER, _NUMBER, _LETTER = 0, 1, 2


def _sort_part(part: str) -> tuple[int, int, str]:
    if part.isdigit():
        return _NUMBER, int(part), ""
    return (_LETTER if part.isalpha() else _OTHER), 0, part.casefold()


def name_sort_key(name: str) -> tuple[tuple[tuple[int, int, str], ...], str]:
    """Sort key approximating the web UI's numeric collator: digit runs compare as numbers
    ("2.png" before "10.png") and letters ignore case. Ties fall back to code-point order."""
    return tuple(_sort_part(part) for part in _DIGIT_RUN_OR_CHAR.findall(name)), name


def resolve_inside(root: Path, relative: str) -> Path | None:
    """`relative` under `root` with symlinks resolved, or None when it leaves `root`.

    `root` must already be resolved.
    """
    if not relative or Path(relative).is_absolute():
        return None
    try:
        target = (root / relative).resolve()
    # a NUL byte (ValueError), a symlink loop (RuntimeError or OSError, by Python
    # version) or an unreadable directory: the path is simply not usable
    except (OSError, RuntimeError, ValueError):
        return None
    return target if target.is_relative_to(root) else None


def resolve_file(root: Path, relative: str, extensions: frozenset[str]) -> Path | None:
    """A regular file inside `root` with one of `extensions`, or None. Both the name as
    given and the resolved target must have the extension, so a symlink cannot disguise
    one kind of file as another."""
    if Path(relative).suffix.lower() not in extensions:
        return None
    target = resolve_inside(root, relative)
    if target is None or target.suffix.lower() not in extensions or not target.is_file():
        return None
    return target


def resolve_dir(root: Path, relative: str) -> Path | None:
    target = resolve_inside(root, relative)
    return target if target is not None and target.is_dir() else None


def _list_files(directory: Path, root: Path, extensions: frozenset[str]) -> list[str]:
    """Names of the visible files in `directory` with `extensions` that stay inside `root`."""
    names = [
        entry.name
        for entry in directory.iterdir()
        if not entry.name.startswith(".")
        and is_encodable(entry.name)
        and resolve_file(root, str(entry.relative_to(root)), extensions) is not None
    ]
    return sorted(names, key=name_sort_key)


def list_images(directory: Path, root: Path) -> list[str]:
    return _list_files(directory, root, IMAGE_EXTENSIONS)


def list_audio(directory: Path, root: Path) -> list[str]:
    return _list_files(directory, root, AUDIO_EXTENSIONS)


def list_image_dirs(folder: Path) -> list[str]:
    """List "." when `folder` holds images itself, then its visible subfolders that hold images."""
    found = [CURRENT_DIR] if list_images(folder, folder) else []
    subfolders = sorted(
        (
            entry.name
            for entry in folder.iterdir()
            if not entry.name.startswith(".")
            and is_encodable(entry.name)
            and resolve_dir(folder, entry.name) is not None
        ),
        key=name_sort_key,
    )
    return found + [name for name in subfolders if list_images(folder / name, folder)]


DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def open_folder(folder: Path) -> int:
    """A descriptor of `folder`, refusing a symlink in its last component. Raises OSError
    (or ValueError for a NUL byte)."""
    return os.open(folder, DIR_FLAGS)


def open_file_at(dir_fd: int, name: str) -> tuple[int, int] | None:
    """A read-only descriptor and the size of `name` in `dir_fd` if it is a regular file
    and not a symlink, or None. The caller closes the descriptor. Checking the opened
    descriptor closes the gap between a check of the path and the read."""
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=dir_fd)
    except (OSError, ValueError):
        return None
    try:
        info = os.fstat(fd)
    except OSError:
        os.close(fd)
        return None
    if not stat.S_ISREG(info.st_mode):
        os.close(fd)
        return None
    return fd, info.st_size


def open_inside(root: Path, target: Path) -> tuple[int, int] | None:
    """Open `target` (a resolved path inside the resolved `root`) like open_file_at, walking
    from `root` one directory at a time without following any symlink, so a directory
    swapped for a link after the check cannot lead outside. A resolved path has no links,
    so legitimately linked materials still open. None when anything is off."""
    try:
        parts = target.relative_to(root).parts
    except ValueError:
        return None
    if not parts:
        return None
    try:
        dir_fd = open_folder(root)
    except (OSError, ValueError):
        return None
    try:
        for name in parts[:-1]:
            parent, dir_fd = dir_fd, -1
            try:
                dir_fd = os.open(name, DIR_FLAGS, dir_fd=parent)
            finally:
                os.close(parent)
        return open_file_at(dir_fd, parts[-1])
    except (OSError, ValueError):
        return None
    finally:
        if dir_fd >= 0:
            os.close(dir_fd)
