"""Resource path helpers for dev and PyInstaller-packaged modes."""

from __future__ import annotations

import sys
from pathlib import Path


def resource_path(*parts: str) -> Path:
    """Resolve a path relative to the reviewer package root.

    In a PyInstaller ``--onefile`` bundle the package lives inside
    ``sys._MEIPASS``; in ``--onedir`` mode it sits next to the executable.
    During development it is simply the directory containing ``__init__.py``.
    """
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(sys._MEIPASS)
    else:
        base = Path(__file__).resolve().parent
    return base.joinpath(*parts)
