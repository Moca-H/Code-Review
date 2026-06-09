"""Parallel single-file review engine."""

from __future__ import annotations

import ast
import json
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from langchain_core.output_parsers import PydanticOutputParser

from .._paths import resource_path
from .llm import get_llm
from .planner import run_planner
from .prompts import (
    LANGUAGE_INSTRUCTIONS,
    SYSTEM_PROMPT_FILE,
    USER_PROMPT_FILE,
    format_profile_for_prompt,
)
from .providers import deep_mode_incompatibility_reason, language_for
from .scanner import build_exclude_spec, inspect_selected_file, iter_code_files
from .schemas import AgentStep, FileReview, ProjectProfile, ReviewResult, ScanJobConfig

DEFAULT_RULES_PATH = resource_path("rules", "default.md")


def _number_lines(text: str) -> str:
    """Prepend each line with its 1-based number so the model can cite accurately."""
    lines = text.splitlines() or [""]
    width = max(len(str(len(lines))), 3)
    return "\n".join(f"{i:>{width}}: {line}" for i, line in enumerate(lines, start=1))


def _load_rules(rules_path: Path | None) -> str:
    return (rules_path or DEFAULT_RULES_PATH).read_text(encoding="utf-8")


def _extract_text(content: object) -> str:
    """Pull the final text out of an AIMessage.content.

    Reasoning-capable models (Claude with extended thinking, DeepSeek V4, ...)
    return ``content`` as a list of blocks like
    ``[{"type": "thinking", ...}, {"type": "text", "text": "..."}]``.
    For plain models it's just a string.
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, dict):
                if block.get("type") == "text":
                    parts.append(str(block.get("text", "")))
            elif isinstance(block, str):
                parts.append(block)
        if parts:
            return "\n".join(parts)
    return str(content)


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


def _strip_code_fence(text: str) -> str:
    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped
    lines = stripped.splitlines()
    if len(lines) >= 3 and lines[-1].strip() == "```":
        return "\n".join(lines[1:-1]).strip()
    return stripped


def _json_parse_candidates(text: str) -> list[str]:
    stripped = _strip_code_fence(text)
    candidates: list[str] = []

    extracted = _extract_json_object(stripped)
    if extracted.strip():
        candidates.append(extracted)

    wrapped = stripped
    if wrapped.startswith('"summary"') or wrapped.startswith("'summary'"):
        last_comments_bracket = wrapped.rfind("]")
        if last_comments_bracket != -1:
            wrapped = wrapped[: last_comments_bracket + 1]
        wrapped = "{" + wrapped
    if wrapped.startswith("{"):
        missing = wrapped.count("{") - wrapped.count("}")
        if missing > 0:
            wrapped += "}" * missing
    if wrapped.strip() and wrapped not in candidates:
        candidates.append(wrapped)

    normalized: list[str] = []
    for candidate in candidates:
        try:
            obj = ast.literal_eval(candidate)
        except Exception:
            continue
        if isinstance(obj, dict):
            normalized_candidate = json.dumps(obj, ensure_ascii=False)
            if normalized_candidate not in candidates and normalized_candidate not in normalized:
                normalized.append(normalized_candidate)

    return candidates + normalized


def _parse_review_result(text: str, parser: PydanticOutputParser) -> ReviewResult:
    last_error: Exception | None = None
    for candidate in _json_parse_candidates(text):
        try:
            return parser.parse(candidate)
        except Exception as e:
            last_error = e
    if last_error is not None:
        raise last_error
    raise ValueError("Empty model output")


def _review_one_file(
    file_path: Path,
    root: Path,
    config: ScanJobConfig,
    rules: str,
    cancel: threading.Event | None = None,
    on_agent_step: Callable[[str, AgentStep], None] | None = None,
    project_profile: ProjectProfile | None = None,
) -> FileReview:
    rel = file_path.relative_to(root).as_posix()

    if config.deep_mode:
        # Lazy import so workflow-mode scans don't pay the langchain tool-binding cost.
        from .agent import review_one_file_agent

        return review_one_file_agent(
            file_path=file_path,
            root=root,
            config=config,
            rules=rules,
            cancel=cancel or threading.Event(),
            on_step=(lambda step: on_agent_step(rel, step)) if on_agent_step else None,
            project_profile=project_profile,
        )

    start = time.time()

    try:
        content = file_path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return FileReview(
            file=rel,
            error=f"read failed: {e}",
            duration_ms=int((time.time() - start) * 1000),
        )

    parser = PydanticOutputParser(pydantic_object=ReviewResult)
    llm = get_llm(model=config.model, api_key=config.api_key, api_base=config.api_base)
    system_msg = SYSTEM_PROMPT_FILE.format(
        rules=rules,
        language_instruction=LANGUAGE_INSTRUCTIONS.get(
            config.language, LANGUAGE_INSTRUCTIONS["zh"]
        ),
        project_profile=format_profile_for_prompt(project_profile),
    )
    user_msg = USER_PROMPT_FILE.format(
        file_path=rel,
        language=language_for(file_path.suffix),
        numbered_content=_number_lines(content),
        format_instructions=parser.get_format_instructions(),
    )

    try:
        response = llm.invoke([("system", system_msg), ("user", user_msg)])
        text = _extract_text(response.content)
        result = _parse_review_result(text, parser)
        # Normalize: the model may use absolute/bare paths in `file`; force relative.
        for c in result.comments:
            c.file = rel
        return FileReview(
            file=rel,
            summary=result.summary,
            comments=result.comments,
            duration_ms=int((time.time() - start) * 1000),
        )
    except Exception as e:
        return FileReview(
            file=rel,
            error=f"{type(e).__name__}: {e}",
            duration_ms=int((time.time() - start) * 1000),
        )


def scan_project(
    config: ScanJobConfig,
    on_progress: Callable[[int, int], None] | None = None,
    on_file_done: Callable[[FileReview], None] | None = None,
    cancel_event: threading.Event | None = None,
    on_agent_step: Callable[[str, AgentStep], None] | None = None,
    on_profile_start: Callable[[], None] | None = None,
    on_profile_done: Callable[[ProjectProfile], None] | None = None,
) -> list[FileReview]:
    """Scan a project directory with parallel LLM workers.

    ``on_progress(done, total)`` and ``on_file_done(file_review)`` fire as
    files complete. ``on_agent_step(rel_path, step)`` fires in deep_mode every
    time the per-file agent invokes a tool. ``on_profile_start()`` and
    ``on_profile_done(profile)`` fire around the optional planner phase.
    Returns all results at the end.
    """
    root = Path(config.root).resolve()
    if not root.is_dir():
        raise ValueError(f"Not a directory: {root}")

    if config.deep_mode:
        reason = deep_mode_incompatibility_reason(config.model)
        if reason:
            raise ValueError(reason)

    exclude_spec = build_exclude_spec(config.exclude_patterns)
    rules = _load_rules(Path(config.rules_path) if config.rules_path else None)
    cancel = cancel_event or threading.Event()

    # Optional project profiling phase (A2). One LLM call before scanning.
    # Failures are non-fatal — profile.error is set and the scan proceeds.
    project_profile: ProjectProfile | None = None
    if config.enable_profiling and not cancel.is_set():
        if on_profile_start is not None:
            on_profile_start()
        project_profile = run_planner(root, exclude_spec, config, cancel)
        if on_profile_done is not None:
            on_profile_done(project_profile)

    if config.scan_mode == "file":
        if not config.selected_file:
            raise ValueError("selected_file is required in file mode")
        file_entries = [inspect_selected_file(root, config.selected_file)]
    else:
        file_entries = list(iter_code_files(root, exclude_spec))
    total = len(file_entries)

    if on_progress:
        on_progress(0, total)

    results: list[FileReview] = []

    # Skipped files (too large, etc.) are emitted immediately without an LLM call.
    pending: list[Path] = []
    for path, skip_reason in file_entries:
        if skip_reason is not None:
            rel = path.relative_to(root).as_posix()
            fr = FileReview(file=rel, skipped=skip_reason)
            results.append(fr)
            if on_file_done:
                on_file_done(fr)
        else:
            pending.append(path)

    done = len(results)
    if on_progress:
        on_progress(done, total)

    workers = max(1, config.concurrency or 5)
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futures = {
            ex.submit(
                _review_one_file, p, root, config, rules, cancel, on_agent_step, project_profile
            ): p
            for p in pending
        }
        for fut in as_completed(futures):
            if cancel.is_set():
                for f in futures:
                    f.cancel()
                break
            review = fut.result()
            results.append(review)
            done += 1
            if on_file_done:
                on_file_done(review)
            if on_progress:
                on_progress(done, total)

    return results
