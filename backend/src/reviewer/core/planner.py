"""Project profile planner — A2.

Runs once before per-file scanning. Walks the project tree, samples a few
high-signal files (README / manifest / entry / CLAUDE.md), and asks the LLM
to produce a compact ``ProjectProfile``. The profile is then injected into
every per-file review prompt so the reviewer has context instead of treating
each file as a stranger.

One single LLM call. Failure is non-fatal: the scan continues with an empty
profile.
"""

from __future__ import annotations

import ast
import json
import threading
import time
from collections.abc import Iterable
from pathlib import Path

from langchain_core.output_parsers import PydanticOutputParser
from pathspec import GitIgnoreSpec
from pydantic import ValidationError

from .llm import get_llm
from .prompts import (
    LANGUAGE_INSTRUCTIONS,
    SYSTEM_PROMPT_PLANNER,
    USER_PROMPT_PLANNER,
)
from .schemas import ProjectProfile, ScanJobConfig

# Per-file caps so the planner prompt stays under a sane token budget.
MAX_FILE_BYTES = 4096
MAX_ENTRY_BYTES = 2048
MAX_TREE_ENTRIES = 200
MAX_TREE_DEPTH = 3

# Sampled in this order; first match wins per category.
README_CANDIDATES = ("README.md", "README.MD", "Readme.md", "README.rst", "README.txt")
GUIDE_CANDIDATES = ("CLAUDE.md", "AGENTS.md", "CONTRIBUTING.md")
MANIFEST_CANDIDATES = (
    "package.json",
    "pyproject.toml",
    "setup.py",
    "setup.cfg",
    "Cargo.toml",
    "go.mod",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "composer.json",
    "Gemfile",
)
ENTRY_CANDIDATES = (
    "src/main.ts",
    "src/main.js",
    "src/main.py",
    "src/index.ts",
    "src/index.js",
    "src/App.vue",
    "src/App.tsx",
    "app/page.tsx",
    "app/layout.tsx",
    "main.go",
    "main.rs",
    "main.py",
    "cmd/main.go",
    "manage.py",
)


# ---------------------------------------------------------------------------
# Input gathering
# ---------------------------------------------------------------------------


def _read_truncated(path: Path, max_bytes: int) -> str:
    try:
        raw = path.read_bytes()
    except OSError:
        return ""
    if len(raw) > max_bytes:
        return raw[:max_bytes].decode("utf-8", errors="replace") + "\n…[truncated]"
    return raw.decode("utf-8", errors="replace")


def _first_existing(root: Path, candidates: Iterable[str]) -> Path | None:
    for rel in candidates:
        p = root / rel
        if p.is_file():
            return p
    return None


def _build_tree(
    root: Path,
    exclude_spec: GitIgnoreSpec,
    *,
    max_entries: int = MAX_TREE_ENTRIES,
    max_depth: int = MAX_TREE_DEPTH,
) -> str:
    """Render an ASCII tree honoring the project's exclude rules."""
    lines = [f"{root.name}/"]
    count = [1]
    truncated = [False]

    def walk(d: Path, prefix: str, depth: int) -> None:
        if depth >= max_depth or count[0] >= max_entries:
            return
        try:
            entries = sorted(d.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except OSError:
            return

        rel_base = d.relative_to(root).as_posix()
        rel_base = "" if rel_base == "." else rel_base + "/"

        filtered: list[Path] = []
        for e in entries:
            match_path = rel_base + e.name + ("/" if e.is_dir() else "")
            if exclude_spec.match_file(match_path):
                continue
            filtered.append(e)

        for i, e in enumerate(filtered):
            if count[0] >= max_entries:
                lines.append(prefix + "└── …")
                truncated[0] = True
                return
            is_last = i == len(filtered) - 1
            connector = "└── " if is_last else "├── "
            extension = "    " if is_last else "│   "
            lines.append(prefix + connector + e.name + ("/" if e.is_dir() else ""))
            count[0] += 1
            if e.is_dir():
                walk(e, prefix + extension, depth + 1)

    walk(root, "", 0)
    if truncated[0]:
        lines.append(f"[tree truncated at {max_entries} entries]")
    return "\n".join(lines)


def _sample_files(root: Path) -> list[tuple[str, str, str]]:
    """Return ``(label, rel_path, content)`` triples for the sampled key files."""
    samples: list[tuple[str, str, str]] = []

    readme = _first_existing(root, README_CANDIDATES)
    if readme is not None:
        samples.append(("README", readme.relative_to(root).as_posix(), _read_truncated(readme, MAX_FILE_BYTES)))

    guide = _first_existing(root, GUIDE_CANDIDATES)
    if guide is not None:
        samples.append(("Agent guide", guide.relative_to(root).as_posix(), _read_truncated(guide, MAX_FILE_BYTES)))

    # All manifests we can find (multi-language monorepos often have several).
    manifests_collected = 0
    for rel in MANIFEST_CANDIDATES:
        if manifests_collected >= 4:
            break
        p = root / rel
        if p.is_file():
            samples.append(("Manifest", p.relative_to(root).as_posix(), _read_truncated(p, MAX_FILE_BYTES)))
            manifests_collected += 1

    # Also pick up manifests in immediate subdirectories (e.g. backend/, frontend/).
    if manifests_collected < 4:
        for sub in sorted(p for p in root.iterdir() if p.is_dir()):
            if manifests_collected >= 4:
                break
            for rel in MANIFEST_CANDIDATES:
                p = sub / rel
                if p.is_file():
                    samples.append(("Manifest", p.relative_to(root).as_posix(), _read_truncated(p, MAX_FILE_BYTES)))
                    manifests_collected += 1
                    break

    entry = _first_existing(root, ENTRY_CANDIDATES)
    if entry is not None:
        samples.append(("Entry file", entry.relative_to(root).as_posix(), _read_truncated(entry, MAX_ENTRY_BYTES)))
    else:
        # Look one level deep too (backend/src/main.py, frontend/src/main.ts, ...)
        for sub in sorted(p for p in root.iterdir() if p.is_dir()):
            entry = _first_existing(sub, ENTRY_CANDIDATES)
            if entry is not None:
                samples.append(("Entry file", entry.relative_to(root).as_posix(), _read_truncated(entry, MAX_ENTRY_BYTES)))
                break

    return samples


def _render_samples(samples: list[tuple[str, str, str]]) -> str:
    if not samples:
        return "(no notable files found)"
    blocks: list[str] = []
    for label, rel, content in samples:
        if not content.strip():
            continue
        blocks.append(f"## {label}: `{rel}`\n\n```\n{content}\n```\n")
    return "\n".join(blocks) if blocks else "(no notable files found)"


# ---------------------------------------------------------------------------
# Response parsing — same defensive helpers the file reviewer uses.
# ---------------------------------------------------------------------------


def _extract_text(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(str(block.get("text", "")))
            elif isinstance(block, str):
                parts.append(block)
        if parts:
            return "\n".join(parts)
    return str(content)


def _strip_code_fence(text: str) -> str:
    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped
    lines = stripped.splitlines()
    if len(lines) >= 3 and lines[-1].strip() == "```":
        return "\n".join(lines[1:-1]).strip()
    return stripped


def _extract_json_object(text: str) -> str:
    decoder = json.JSONDecoder()
    for i, ch in enumerate(text):
        if ch != "{":
            continue
        try:
            obj, _ = decoder.raw_decode(text[i:])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            return json.dumps(obj, ensure_ascii=False)
    return text


def _parse_profile(text: str) -> ProjectProfile:
    candidates = [_extract_json_object(_strip_code_fence(text))]
    # Last-resort: ast.literal_eval (handles single-quoted dicts some models emit).
    try:
        obj = ast.literal_eval(_strip_code_fence(text))
        if isinstance(obj, dict):
            candidates.append(json.dumps(obj, ensure_ascii=False))
    except Exception:
        pass

    last_err: Exception | None = None
    for c in candidates:
        try:
            return ProjectProfile.model_validate_json(c)
        except ValidationError as e:
            last_err = e
    if last_err:
        raise last_err
    raise ValueError("Empty planner output")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def run_planner(
    root: Path,
    exclude_spec: GitIgnoreSpec,
    config: ScanJobConfig,
    cancel: threading.Event,
) -> ProjectProfile:
    """Build a project profile via one LLM call. Never raises — failures get
    captured into ``ProjectProfile.error`` so the scan can proceed regardless.
    """
    started = time.time()

    if cancel.is_set():
        return ProjectProfile(error="cancelled", elapsed_ms=0, model_used=config.model)

    try:
        tree = _build_tree(root, exclude_spec)
        samples = _sample_files(root)
        sampled_text = _render_samples(samples)
    except Exception as e:
        return ProjectProfile(
            error=f"input gathering failed: {type(e).__name__}: {e}",
            elapsed_ms=int((time.time() - started) * 1000),
            model_used=config.model,
        )

    parser = PydanticOutputParser(pydantic_object=ProjectProfile)
    system_msg = SYSTEM_PROMPT_PLANNER.format(
        language_instruction=LANGUAGE_INSTRUCTIONS.get(
            config.language, LANGUAGE_INSTRUCTIONS["zh"]
        ),
    )
    user_msg = USER_PROMPT_PLANNER.format(
        directory_tree=tree,
        sampled_files=sampled_text,
        format_instructions=parser.get_format_instructions(),
    )

    try:
        llm = get_llm(model=config.model, api_key=config.api_key, api_base=config.api_base)
        response = llm.invoke([("system", system_msg), ("user", user_msg)])
        text = _extract_text(response.content)
        profile = _parse_profile(text)
    except Exception as e:
        return ProjectProfile(
            error=f"{type(e).__name__}: {e}",
            elapsed_ms=int((time.time() - started) * 1000),
            model_used=config.model,
        )

    profile.model_used = config.model
    profile.elapsed_ms = int((time.time() - started) * 1000)
    return profile
