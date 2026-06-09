#!/usr/bin/env python3
"""Build script for Code Review Agent.

Usage:
    python build.py          # build frontend + package exe (--onedir)
    python build.py --onefile  # build frontend + package exe (--onefile)
    python build.py --skip-frontend  # skip frontend build, only run PyInstaller
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FRONTEND = ROOT / "frontend"
DIST = ROOT / "dist"


def run(cmd: list[str], cwd: Path | None = None) -> None:
    print(f">>> {' '.join(cmd)}")
    subprocess.check_call(cmd, cwd=cwd or ROOT)


def build_frontend() -> None:
    print("\n=== Building frontend ===")
    run(["npm", "run", "build"], cwd=FRONTEND)
    dist = FRONTEND / "dist"
    if not dist.exists():
        print("ERROR: frontend/dist not found after build", file=sys.stderr)
        sys.exit(1)
    print(f"Frontend built: {dist} ({sum(1 for _ in dist.rglob('*'))} files)")


def build_exe(onefile: bool = False) -> None:
    print("\n=== Building exe with PyInstaller ===")

    # Clean previous PyInstaller output
    build_dir = ROOT / "build"
    if build_dir.exists():
        shutil.rmtree(build_dir)

    cmd = [sys.executable, "-m", "PyInstaller", "reviewer.spec", "--noconfirm"]
    if onefile:
        cmd.append("--onefile")

    run(cmd)

    if onefile:
        exe = DIST / "CodeReviewAgent.exe"
    else:
        exe = DIST / "CodeReviewAgent" / "CodeReviewAgent.exe"

    if exe.exists():
        size_mb = exe.stat().st_size / (1024 * 1024)
        print(f"\nDone! exe at: {exe} ({size_mb:.1f} MB)")
    else:
        print(f"\nWARNING: exe not found at expected path: {exe}")
        print("Check the build output above for errors.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Code Review Agent exe")
    parser.add_argument("--onefile", action="store_true", help="Build single-file exe")
    parser.add_argument("--skip-frontend", action="store_true", help="Skip frontend build")
    args = parser.parse_args()

    if not args.skip_frontend:
        build_frontend()

    build_exe(onefile=args.onefile)


if __name__ == "__main__":
    main()
