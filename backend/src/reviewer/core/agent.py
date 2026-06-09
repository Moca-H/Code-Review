"""Tool-using agent loop for deep-mode single-file review.

Replaces a single ``llm.invoke`` with: the LLM decides whether to fetch extra
context via tools, and ends by calling ``submit_review``. We control the loop
ourselves rather than using langchain's ``AgentExecutor`` so we can:

- check ``cancel_event`` on every step (cancel propagates from the UI),
- enforce a hard step cap and a soft token budget,
- emit each step to the frontend via the ``on_step`` callback,
- intercept ``submit_review`` as a clean termination signal (no JSON parsing).
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from pathlib import Path

from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from pydantic import ValidationError

from .llm import get_llm
from .prompts import (
    LANGUAGE_INSTRUCTIONS,
    SYSTEM_PROMPT_AGENT,
    USER_PROMPT_AGENT,
    format_profile_for_prompt,
)
from .providers import language_for
from .schemas import AgentStep, FileReview, ProjectProfile, ReviewComment, ScanJobConfig
from .tools import TERMINATION_TOOL, build_review_tools


def _number_lines(text: str) -> str:
    lines = text.splitlines() or [""]
    width = max(len(str(len(lines))), 3)
    return "\n".join(f"{i:>{width}}: {line}" for i, line in enumerate(lines, start=1))


def _rough_tokens(text: str) -> int:
    """Cheap token estimate: ~4 chars per token. Good enough for soft budgeting."""
    return len(text) // 4


def _stringify_tool_output(value: object) -> str:
    if isinstance(value, str):
        return value
    return str(value)


def review_one_file_agent(
    file_path: Path,
    root: Path,
    config: ScanJobConfig,
    rules: str,
    cancel: threading.Event,
    on_step: Callable[[AgentStep], None] | None = None,
    project_profile: ProjectProfile | None = None,
) -> FileReview:
    """Review one file with a tool-using agent loop.

    Returns a ``FileReview`` whose ``agent_steps`` field captures every tool
    call the model made (including failed ones). On cancellation, returns a
    partial result with ``error="cancelled"``.
    """
    rel = file_path.relative_to(root).as_posix()
    started = time.time()
    steps: list[AgentStep] = []

    try:
        content = file_path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return FileReview(
            file=rel,
            error=f"read failed: {e}",
            duration_ms=int((time.time() - started) * 1000),
        )

    tools = build_review_tools(root)
    tool_map = {t.name: t for t in tools}

    llm = get_llm(
        model=config.model,
        api_key=config.api_key,
        api_base=config.api_base,
    ).bind_tools(tools)

    system_msg = SYSTEM_PROMPT_AGENT.format(
        rules=rules,
        language_instruction=LANGUAGE_INSTRUCTIONS.get(
            config.language, LANGUAGE_INSTRUCTIONS["zh"]
        ),
        max_steps=config.max_agent_steps,
        project_profile=format_profile_for_prompt(project_profile),
    )
    user_msg = USER_PROMPT_AGENT.format(
        file_path=rel,
        language=language_for(file_path.suffix),
        numbered_content=_number_lines(content),
    )
    messages: list = [SystemMessage(system_msg), HumanMessage(user_msg)]
    token_estimate = _rough_tokens(system_msg) + _rough_tokens(user_msg)
    budget_warned = False

    for step_idx in range(config.max_agent_steps):
        if cancel.is_set():
            return _finalize_cancelled(rel, steps, started)

        # Soft token budget: nudge the model to wrap up once we cross the line.
        if not budget_warned and token_estimate >= config.max_agent_input_tokens:
            messages.append(
                SystemMessage(
                    "Token budget exceeded. Call `submit_review` now with your current findings."
                )
            )
            budget_warned = True

        try:
            response: AIMessage = llm.invoke(messages)
        except Exception as e:
            return FileReview(
                file=rel,
                error=f"agent llm failed: {type(e).__name__}: {e}",
                agent_steps=steps,
                duration_ms=int((time.time() - started) * 1000),
            )

        messages.append(response)
        token_estimate += _rough_tokens(_extract_text(response))

        tool_calls = list(getattr(response, "tool_calls", None) or [])
        if not tool_calls:
            # Model returned plain text without invoking submit_review.
            return FileReview(
                file=rel,
                error="agent ended without calling submit_review",
                summary=_extract_text(response)[:500],
                agent_steps=steps,
                duration_ms=int((time.time() - started) * 1000),
            )

        for tc in tool_calls:
            name = tc.get("name", "")
            args = tc.get("args", {}) or {}
            tc_id = tc.get("id", "")
            t0 = time.time()

            if name == TERMINATION_TOOL:
                # Record submit_review into steps BEFORE building the final review,
                # so FileReview.agent_steps captures the termination call too.
                step = _record_step(
                    steps, step_idx, name, args, "(submitted)", False, t0
                )
                final = _build_final_review(rel, args, steps, started)
                if on_step is not None:
                    on_step(step)
                return final

            handler = tool_map.get(name)
            if handler is None:
                tool_output = f"ERROR: unknown tool {name!r}"
                step = _record_step(steps, step_idx, name, args, tool_output, False, t0, error="unknown tool")
            else:
                try:
                    raw = handler.invoke(args)
                    tool_output = _stringify_tool_output(raw)
                    truncated = len(tool_output) > 500
                    step = _record_step(steps, step_idx, name, args, tool_output, truncated, t0)
                except Exception as e:
                    tool_output = f"ERROR: {type(e).__name__}: {e}"
                    step = _record_step(
                        steps, step_idx, name, args, tool_output, False, t0,
                        error=f"{type(e).__name__}: {e}",
                    )

            messages.append(ToolMessage(content=tool_output, tool_call_id=tc_id))
            token_estimate += _rough_tokens(tool_output)
            if on_step is not None:
                on_step(step)

    # Hit the step cap before the model called submit_review.
    return FileReview(
        file=rel,
        error=f"step budget exhausted ({config.max_agent_steps} steps without submit_review)",
        agent_steps=steps,
        duration_ms=int((time.time() - started) * 1000),
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _record_step(
    steps: list[AgentStep],
    step_idx: int,
    name: str,
    args: dict,
    output: str,
    truncated: bool,
    started_at: float,
    error: str | None = None,
) -> AgentStep:
    step = AgentStep(
        index=step_idx,
        tool=name,
        args=args,
        output_preview=output[:500],
        output_truncated=truncated,
        elapsed_ms=int((time.time() - started_at) * 1000),
        error=error,
    )
    steps.append(step)
    return step


def _build_final_review(
    rel: str,
    args: dict,
    steps: list[AgentStep],
    started: float,
) -> FileReview:
    summary = ""
    comments: list[ReviewComment] = []

    raw_summary = args.get("summary")
    if isinstance(raw_summary, str):
        summary = raw_summary

    raw_comments = args.get("comments") or []
    if isinstance(raw_comments, list):
        for item in raw_comments:
            if not isinstance(item, dict):
                continue
            payload = {**item, "file": rel}
            try:
                comments.append(ReviewComment.model_validate(payload))
            except ValidationError:
                # Best-effort: skip malformed comments rather than failing the whole review.
                continue

    return FileReview(
        file=rel,
        summary=summary,
        comments=comments,
        agent_steps=steps,
        duration_ms=int((time.time() - started) * 1000),
    )


def _finalize_cancelled(rel: str, steps: list[AgentStep], started: float) -> FileReview:
    return FileReview(
        file=rel,
        error="cancelled",
        agent_steps=steps,
        duration_ms=int((time.time() - started) * 1000),
    )


def _extract_text(message: AIMessage) -> str:
    """Pull plain text from an AIMessage.content, which may be list-of-blocks."""
    content = message.content
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(str(block.get("text", "")))
            elif isinstance(block, str):
                parts.append(block)
        return "\n".join(parts)
    return str(content)
