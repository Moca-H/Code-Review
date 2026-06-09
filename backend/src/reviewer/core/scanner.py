"""Filesystem scanner: enumerate code files honouring exclude rules and size limit."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

from pathspec import GitIgnoreSpec

from .providers import CODE_EXTENSIONS, MAX_FILE_SIZE


def build_exclude_spec(patterns_text: str) -> GitIgnoreSpec:
    """Compile gitignore-format multiline text into a GitIgnoreSpec."""
    return GitIgnoreSpec.from_lines(patterns_text.splitlines())


def inspect_selected_file(
    root: Path,
    selected_file: str,
    max_file_size: int = MAX_FILE_SIZE,
) -> tuple[Path, str | None]:
    root = root.resolve()
    rel_path = Path(selected_file)
    if rel_path.is_absolute():
        raise ValueError("selected_file must be relative to root")

    path = (root / rel_path).resolve()
    if root not in path.parents and path != root:
        raise ValueError("selected_file must stay inside root")
    if not path.is_file():
        raise ValueError(f"Not a file: {selected_file}")

    ext = path.suffix.lower()
    if ext not in CODE_EXTENSIONS:
        raise ValueError(f"Unsupported file type: {selected_file}")

    try:
        size = path.stat().st_size
    except OSError as e:
        raise ValueError(f"Could not stat file: {selected_file}: {e}") from e

    if size > max_file_size:
        return path, "too_large"
    return path, None


def iter_code_files(
    root: Path,
    exclude_spec: GitIgnoreSpec,
    max_file_size: int = MAX_FILE_SIZE,
) -> Iterator[tuple[Path, str | None]]:
    """Yield ``(path, skip_reason)`` for every code file under ``root``.

    ``skip_reason`` is ``None`` when the file should be reviewed; otherwise it
    is a ``SkipReason`` literal (``"too_large"`` or ``"stat_error"``).

    Files filtered out entirely (excluded or non-code extension) are not yielded.
    Excluded directories are pruned in-place so large trees like ``node_modules/``
    don't get walked into.
    """
    root = root.resolve()
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir_path = Path(dirpath).relative_to(root)
        rel_dir = rel_dir_path.as_posix() if str(rel_dir_path) != "." else ""

        # Prune excluded directories in-place — os.walk respects mutations.
        dirnames[:] = [
            d for d in dirnames
            if not exclude_spec.match_file(
                (f"{rel_dir}/{d}/" if rel_dir else f"{d}/")
            )
        ]

        for filename in filenames:
            rel = f"{rel_dir}/{filename}" if rel_dir else filename

            if exclude_spec.match_file(rel):
                continue

            ext = Path(filename).suffix.lower()
            if ext not in CODE_EXTENSIONS:
                continue

            path = Path(dirpath) / filename
            try:
                size = path.stat().st_size
            except OSError:
                yield path, 'stat_error'
                continue

            if size > max_file_size:
                yield path, "too_large"
                continue

            yield path, None