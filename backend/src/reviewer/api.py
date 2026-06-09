"""PyWebView ``js_api`` bridge.

Exposed methods (callable from the frontend as ``window.pywebview.api.X(...)``):

- ``select_folder()``        → open native folder picker, return path or None
- ``select_file()``          → open native file picker, return root/relative/display paths
- ``list_providers()``       → built-in provider presets
- ``get_default_excludes()`` → multiline gitignore-format default excludes
- ``save_api_key(provider, api_key)`` → write to system keychain via keyring
- ``get_api_key(provider)``  → read from system keychain
- ``start_scan(config)``     → spawn a worker thread running the scan engine
- ``cancel_scan()``          → signal the worker to stop after the current file
- ``export_results(format, data_json)`` → open save dialog + write .md or .json file

While a scan runs the worker emits events back to JS via ``evaluate_js``:
``py:scan:progress`` / ``py:scan:file_done`` / ``py:scan:complete``
/ ``py:scan:cancelled`` / ``py:scan:error``.
"""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import keyring
import litellm
import webview

from .core.engine import scan_project
from .core.fixes import apply_fix, propose_fix
from .core.providers import DEFAULT_EXCLUDES, PROVIDERS
from .core.schemas import (
    AgentStep,
    ApplyFixRequest,
    FileReview,
    FixProposalRequest,
    ProjectProfile,
    ScanJobConfig,
)

KEYRING_SERVICE = "code-review-agent"


class Api:
    """Bridge object passed to ``webview.create_window(js_api=...)``."""

    def __init__(self) -> None:
        self._window: webview.Window | None = None
        self._current_job_id: str | None = None
        self._cancel_event: threading.Event = threading.Event()
        self._scan_thread: threading.Thread | None = None

    # ----- App wiring (called from app.py, not from JS) -----

    def set_window(self, window: webview.Window) -> None:
        self._window = window

    # ----- Internal helpers (leading underscore => not exposed to JS) -----

    def _emit(self, event: str, payload: dict[str, Any]) -> None:
        """Dispatch a CustomEvent('py:<event>') into the frontend."""
        if self._window is None:
            return
        js = (
            "window.dispatchEvent(new CustomEvent("
            f"{json.dumps('py:' + event)}, "
            f"{{detail: {json.dumps(payload)}}}"
            "))"
        )
        try:
            self._window.evaluate_js(js)
        except Exception:
            # Window may be closing; swallow to avoid crashing the worker.
            pass

    # ----- Exposed methods -----

    def select_folder(self) -> str | None:
        if self._window is None:
            return None
        dialog_type = getattr(
            getattr(webview, "FileDialog", None), "FOLDER", None
        ) or getattr(webview, "FOLDER_DIALOG", 2)
        result = self._window.create_file_dialog(dialog_type)
        if not result:
            return None
        if isinstance(result, (list, tuple)):
            return str(result[0]) if result else None
        return str(result)

    def select_file(self) -> dict[str, str] | None:
        if self._window is None:
            return None
        dialog_type = getattr(
            getattr(webview, "FileDialog", None), "OPEN", None
        ) or getattr(webview, "OPEN_DIALOG", 1)
        result = self._window.create_file_dialog(dialog_type)
        if not result:
            return None
        path = result[0] if isinstance(result, (list, tuple)) else str(result)
        if not path:
            return None
        selected = Path(path).resolve()
        return {
            "root": str(selected.parent),
            "selected_file": selected.name,
            "display_path": str(selected),
        }

    def list_providers(self) -> list[dict[str, Any]]:
        return [dict(p) for p in PROVIDERS.values()]

    def get_default_excludes(self) -> str:
        return DEFAULT_EXCLUDES

    def save_api_key(self, provider: str, api_key: str) -> bool:
        try:
            keyring.set_password(KEYRING_SERVICE, provider, api_key)
            return True
        except Exception:
            return False

    def get_api_key(self, provider: str) -> str | None:
        try:
            return keyring.get_password(KEYRING_SERVICE, provider)
        except Exception:
            return None

    def test_connection(self, config: dict[str, Any]) -> dict[str, Any]:
        """Ping the configured LLM with a tiny prompt to verify connectivity.

        ``config`` accepts: model, api_key, api_base, provider_id.
        Returns ``{"ok": bool, "message": str, "latency_ms": int}``.
        """
        provider_id = config.get("provider_id")
        api_key = config.get("api_key") or ""
        if not api_key and not config.get("api_key_provided") and provider_id:
            api_key = self.get_api_key(provider_id) or ""

        model = config.get("model", "")
        if not model:
            return {"ok": False, "message": "Model is required", "latency_ms": 0}

        start = time.time()
        env_key = PROVIDERS.get(provider_id, {}).get("env_key") if provider_id else None
        old_env_value = os.environ.pop(env_key, None) if api_key and env_key else None
        try:
            litellm.completion(
                model=model,
                messages=[{"role": "user", "content": "Reply with OK"}],
                api_key=api_key or None,
                api_base=config.get("api_base") or None,
                max_tokens=10,
                temperature=0,
            )
            return {
                "ok": True,
                "message": "Connected",
                "latency_ms": int((time.time() - start) * 1000),
            }
        except Exception as e:
            return {
                "ok": False,
                "message": f"{type(e).__name__}: {e}",
                "latency_ms": int((time.time() - start) * 1000),
            }
        finally:
            if env_key and old_env_value is not None:
                os.environ[env_key] = old_env_value

    def propose_fix(self, request: dict[str, Any]) -> dict[str, Any]:
        provider_id = request.get("provider_id")
        if not request.get("api_key") and provider_id:
            stored = self.get_api_key(provider_id)
            if stored:
                request["api_key"] = stored

        try:
            proposal = propose_fix(FixProposalRequest(**request))
            return {"ok": True, "proposal": proposal.model_dump(mode="json")}
        except Exception as e:
            return {"ok": False, "error": f"{type(e).__name__}: {e}"}

    def apply_fix(self, request: dict[str, Any]) -> dict[str, Any]:
        try:
            result = apply_fix(ApplyFixRequest(**request))
            return result.model_dump(mode="json")
        except Exception as e:
            file = request.get("file", "")
            return {"ok": False, "file": file, "error": f"{type(e).__name__}: {e}"}

    def start_scan(self, config: dict[str, Any]) -> str:
        """Begin a scan in a background thread. Returns the job_id (empty string on rejection).

        ``config`` shape (from frontend):
            {
                "root": str,
                "scan_mode": "folder" | "file",
                "selected_file": str|None,  # path relative to root when scan_mode == "file"
                "model": str,           # full litellm model id like "deepseek/deepseek-v4-flash"
                "api_key": str|None,    # optional override; if None, falls back to keyring then env
                "api_base": str|None,
                "exclude_patterns": str,
                "concurrency": int,
                "rules_path": str|None,
                "provider_id": str|None,  # for keyring lookup fallback (not part of ScanJobConfig)
            }
        """
        if self._scan_thread is not None and self._scan_thread.is_alive():
            self._emit("scan:error", {"error": "Another scan is in progress"})
            return ""

        job_id = str(uuid.uuid4())
        self._current_job_id = job_id
        self._cancel_event = threading.Event()

        provider_id = config.get("provider_id")
        if not config.get("api_key") and provider_id:
            stored = self.get_api_key(provider_id)
            if stored:
                config["api_key"] = stored

        try:
            cfg = ScanJobConfig(
                **{k: v for k, v in config.items() if k in ScanJobConfig.model_fields}
            )
        except Exception as e:
            self._emit("scan:error", {"job_id": job_id, "error": f"Invalid config: {e}"})
            return job_id

        self._scan_thread = threading.Thread(
            target=self._run_scan,
            args=(job_id, cfg),
            daemon=True,
        )
        self._scan_thread.start()
        return job_id

    def cancel_scan(self) -> bool:
        self._cancel_event.set()
        return True

    def export_results(self, format: str, data_json: str) -> bool:
        """Save scan results to a file via a native save dialog.

        Args:
            format: ``"md"`` or ``"json"``
            data_json: JSON string of ``{"summary": {...}, "reviews": [...]}``
        """
        if self._window is None:
            return False
        data = json.loads(data_json)
        ext = "md" if format == "md" else "json"
        stamp = datetime.now().strftime("%Y-%m-%d")
        default_name = f"review-results-{stamp}.{ext}"

        save_type = getattr(
            getattr(webview, "FileDialog", None), "SAVE", None
        ) or getattr(webview, "SAVE_DIALOG", 1)
        result = self._window.create_file_dialog(
            save_type,
            save_filename=default_name,
        )
        if not result:
            return False
        path = result[0] if isinstance(result, (list, tuple)) else str(result)
        if not path:
            return False

        try:
            with open(path, "w", encoding="utf-8") as f:
                if format == "json":
                    json.dump(data, f, ensure_ascii=False, indent=2)
                else:
                    f.write(self._format_markdown_export(data))
            return True
        except Exception:
            return False

    @staticmethod
    def _format_markdown_export(data: dict[str, Any]) -> str:
        summary = data.get("summary", {})
        profile: dict[str, Any] | None = data.get("profile")
        reviews: list[dict[str, Any]] = data.get("reviews", [])
        total = summary.get("total_files", len(reviews))
        issues = summary.get("total_issues", 0)
        skipped = summary.get("skipped", 0)
        errored = summary.get("errored", 0)
        ts = summary.get("timestamp", datetime.now().isoformat())

        lines = [
            "# Scan Report",
            "",
            f"- **Date**: {ts}",
            f"- **Files scanned**: {total}",
            f"- **Issues found**: {issues}",
            f"- **Skipped**: {skipped}  |  **Errored**: {errored}",
            "",
        ]
        if profile:
            lines.extend(Api._format_profile_section(profile))

        for fr in reviews:
            fname = fr.get("file", "")
            ferror = fr.get("error")
            fskipped = fr.get("skipped")
            comments: list[dict[str, Any]] = fr.get("comments", [])
            summary_text = fr.get("summary", "")
            agent_steps: list[dict[str, Any]] = fr.get("agent_steps", []) or []

            if ferror:
                lines.append(f"## `{fname}` — Error: {ferror}")
                if agent_steps:
                    lines.extend(Api._format_agent_trace(agent_steps))
                lines.append("")
                continue
            if fskipped:
                lines.append(f"## `{fname}` — Skipped ({fskipped})")
                lines.append("")
                continue
            if not comments and not agent_steps:
                continue

            if comments:
                lines.append(f"## `{fname}` ({len(comments)} issues)")
            else:
                lines.append(f"## `{fname}` — no issues")
            lines.append("")
            if summary_text:
                lines.append(f"*{summary_text}*")
                lines.append("")
            for c in comments:
                sev = c.get("severity", "").upper()
                cat = c.get("category", "")
                line = c.get("line", "?")
                msg = c.get("message", "")
                fix = c.get("suggested_fix")
                lines.append(f"- **L{line}** `[{sev}/{cat}]` {msg}")
                if fix:
                    lines.append(f"\n> Suggested fix:\n> ```\n> {fix}\n> ```")
            if agent_steps:
                lines.extend(Api._format_agent_trace(agent_steps))
            lines.append("")

        return "\n".join(lines)

    @staticmethod
    def _format_profile_section(profile: dict[str, Any]) -> list[str]:
        """Render the optional planner-produced project profile."""
        lines = ["## Project profile", ""]
        error = profile.get("error")
        if error:
            lines.append(f"- **Planner error**: {error}")
            lines.append("")
            return lines

        tech_stack = profile.get("tech_stack")
        architecture = profile.get("architecture")
        conventions = profile.get("conventions") or []
        focus_areas = profile.get("focus_areas") or []
        skip_patterns = profile.get("skip_patterns") or []
        model_used = profile.get("model_used")
        elapsed_ms = profile.get("elapsed_ms")

        if tech_stack:
            lines.append(f"- **Stack**: {tech_stack}")
        if architecture:
            lines.append(f"- **Architecture**: {architecture}")
        if model_used:
            detail = f"- **Planner model**: {model_used}"
            if isinstance(elapsed_ms, int) and elapsed_ms > 0:
                detail += f" ({elapsed_ms}ms)"
            lines.append(detail)
        lines.append("")

        for title, items in [
            ("Conventions", conventions),
            ("Focus areas", focus_areas),
            ("Skip patterns", skip_patterns),
        ]:
            if not items:
                continue
            lines.append(f"### {title}")
            lines.append("")
            for item in items:
                lines.append(f"- {item}")
            lines.append("")
        return lines

    @staticmethod
    def _format_agent_trace(steps: list[dict[str, Any]]) -> list[str]:
        """Render an agent trace as a small Markdown subsection."""
        out = ["", f"### Agent trace ({len(steps)} steps)", ""]
        for i, step in enumerate(steps, start=1):
            tool = step.get("tool", "?")
            elapsed = step.get("elapsed_ms", 0)
            error = step.get("error")
            args = step.get("args") or {}

            # submit_review args duplicate the comments already rendered above,
            # so just show the tool name + timing.
            if tool == "submit_review":
                arg_str = ""
            else:
                pairs = []
                for k, v in args.items():
                    text = str(v)
                    if len(text) > 60:
                        text = text[:60] + "…"
                    pairs.append(f"`{k}`={text!r}" if isinstance(v, str) else f"`{k}`={text}")
                arg_str = "(" + ", ".join(pairs) + ")" if pairs else ""
            line = f"{i}. **{tool}**{arg_str} — {elapsed}ms"
            if error:
                line += f"  ⚠️ {error}"
            out.append(line)
        return out

    # ----- Worker -----

    def _run_scan(self, job_id: str, cfg: ScanJobConfig) -> None:
        def on_progress(done: int, total: int) -> None:
            self._emit("scan:progress", {"job_id": job_id, "done": done, "total": total})

        def on_file_done(fr: FileReview) -> None:
            self._emit(
                "scan:file_done",
                {"job_id": job_id, "file_review": fr.model_dump(mode="json")},
            )

        def on_agent_step(file: str, step: AgentStep) -> None:
            self._emit(
                "scan:agent_step",
                {
                    "job_id": job_id,
                    "file": file,
                    "step": step.model_dump(mode="json"),
                },
            )

        def on_profile_start() -> None:
            self._emit("scan:profile_start", {"job_id": job_id})

        def on_profile_done(profile: ProjectProfile) -> None:
            self._emit(
                "scan:profile_done",
                {"job_id": job_id, "profile": profile.model_dump(mode="json")},
            )

        try:
            scan_project(
                cfg,
                on_progress=on_progress,
                on_file_done=on_file_done,
                cancel_event=self._cancel_event,
                on_agent_step=on_agent_step if cfg.deep_mode else None,
                on_profile_start=on_profile_start if cfg.enable_profiling else None,
                on_profile_done=on_profile_done if cfg.enable_profiling else None,
            )
            if self._cancel_event.is_set():
                self._emit("scan:cancelled", {"job_id": job_id})
            else:
                self._emit("scan:complete", {"job_id": job_id})
        except Exception as e:
            self._emit("scan:error", {"job_id": job_id, "error": f"{type(e).__name__}: {e}"})
