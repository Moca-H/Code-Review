"""PyWebView desktop application entry point.

Two modes:

- ``--dev``: load Vite dev server at http://localhost:5173 (HMR works)
- prod (default): serve ``frontend/dist`` via pywebview's built-in HTTP server
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import webview

from .api import Api

DEV_URL = "http://localhost:5173"

# backend/src/reviewer/app.py → project_root = parents[3]
PROJECT_ROOT = Path(__file__).resolve().parents[3]
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"


def main() -> int:
    parser = argparse.ArgumentParser(prog="reviewer-app", description="Code Review Agent desktop app")
    parser.add_argument(
        "--dev",
        action="store_true",
        help="Load Vite dev server at http://localhost:5173 (run `npm run dev` first)",
    )
    parser.add_argument(
        "--url",
        default=None,
        help="Override the URL to load (advanced)",
    )
    args = parser.parse_args()

    if args.url:
        url = args.url
    elif args.dev:
        url = DEV_URL
    else:
        if not FRONTEND_DIST.exists():
            print(
                f"Frontend dist not found at {FRONTEND_DIST}\n"
                "  - For development: run `npm run dev` in frontend/ and start with --dev\n"
                "  - For production: run `npm run build` in frontend/ first",
                file=sys.stderr,
            )
            return 1
        url = str(FRONTEND_DIST / "index.html")

    api = Api()
    window = webview.create_window(
        title="Code Review Agent",
        url=url,
        js_api=api,
        width=1400,
        height=900,
        min_size=(900, 600),
    )
    api.set_window(window)

    webview.start(debug=args.dev)
    return 0


if __name__ == "__main__":
    sys.exit(main())
