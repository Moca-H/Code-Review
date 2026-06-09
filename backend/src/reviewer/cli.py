"""CLI entry point: scan a project folder with parallel LLM workers."""

from __future__ import annotations

import argparse
import sys
import threading
from pathlib import Path

from rich.console import Console

from .core.engine import scan_project
from .core.providers import DEFAULT_EXCLUDES, PROVIDERS
from .core.schemas import FileReview, ScanJobConfig

console = Console()

KEYRING_SERVICE = "code-review-agent"  # must match api.py


def _resolve_api_key(model: str, explicit_key: str | None) -> tuple[str | None, str]:
    """Pick an API key for ``model``, in priority order:

    1. ``--api-key`` from the CLI
    2. system keychain (same store the UI writes to)
    3. provider's env var (legacy behavior)

    Returns ``(key, source)`` where ``source`` is one of "arg" / "keyring" / "env" / "none".
    """
    if explicit_key:
        return explicit_key, "arg"

    provider_id = model.split("/", 1)[0] if "/" in model else None
    if provider_id and provider_id in PROVIDERS:
        try:
            import keyring
            stored = keyring.get_password(KEYRING_SERVICE, provider_id)
            if stored:
                return stored, "keyring"
        except Exception:
            pass

        env_key = PROVIDERS[provider_id].get("env_key")
        if env_key:
            import os
            env_value = os.environ.get(env_key)
            if env_value:
                return env_value, "env"

    return None, "none"


def _print_file_review(fr: FileReview) -> None:
    if fr.skipped:
        console.print(f"[yellow]·[/yellow] {fr.file} [dim](skipped: {fr.skipped})[/dim]")
        return
    if fr.error:
        console.print(f"[red]✗[/red] {fr.file} [red]({fr.error})[/red]")
        return
    n = len(fr.comments)
    if n == 0:
        console.print(f"[green]✓[/green] {fr.file} [dim](no issues)[/dim]")
        return
    tag = "red" if any(c.severity == "critical" for c in fr.comments) else "yellow"
    console.print(f"[{tag}]![/{tag}] {fr.file} [bold]({n} comment{'s' if n != 1 else ''})[/bold]")
    for c in fr.comments:
        console.print(f"    L{c.line} [{c.severity}/{c.category}] {c.message}")


def main() -> int:
    parser = argparse.ArgumentParser(prog="reviewer", description="AI code review CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sc = sub.add_parser("scan", help="Scan a project folder")
    sc.add_argument("root", type=Path, help="Project root folder")
    sc.add_argument(
        "--model",
        default="deepseek/deepseek-v4-flash",
        help="litellm model id (default: %(default)s)",
    )
    sc.add_argument(
        "--api-key",
        default=None,
        help="API key (falls back to env: DEEPSEEK_API_KEY / ANTHROPIC_API_KEY / OPENAI_API_KEY / ...)",
    )
    sc.add_argument(
        "--api-base",
        default=None,
        help="Custom OpenAI-compatible endpoint URL",
    )
    sc.add_argument(
        "--exclude-file",
        type=Path,
        default=None,
        help="Path to gitignore-format exclude file (defaults to built-in DEFAULT_EXCLUDES)",
    )
    sc.add_argument(
        "--rules",
        type=Path,
        default=None,
        help="Path to custom rules markdown",
    )
    sc.add_argument(
        "--concurrency",
        type=int,
        default=5,
        help="Parallel LLM workers (default: 5)",
    )
    sc.add_argument(
        "--deep",
        action="store_true",
        help="Enable agent mode: each file goes through a tool-using loop (3-10x cost)",
    )
    sc.add_argument(
        "--max-steps",
        type=int,
        default=12,
        help="Max tool calls per file in --deep mode (default: 12)",
    )
    sc.add_argument(
        "--no-profile",
        action="store_true",
        help="Skip the project-profiling LLM call before scanning",
    )

    args = parser.parse_args()

    if args.cmd != "scan":
        return 0

    if not args.root.is_dir():
        console.print(f"[red]Not a directory: {args.root}[/red]")
        return 1

    exclude_text = (
        args.exclude_file.read_text(encoding="utf-8")
        if args.exclude_file
        else DEFAULT_EXCLUDES
    )

    api_key, key_source = _resolve_api_key(args.model, args.api_key)
    if key_source == "keyring":
        console.print("[dim]Using API key from system keychain[/dim]")
    elif key_source == "env":
        console.print("[dim]Using API key from environment variable[/dim]")
    elif key_source == "none":
        console.print(
            "[yellow]No API key found — pass --api-key, set the provider env var, "
            "or save one via the desktop app first.[/yellow]"
        )

    config = ScanJobConfig(
        root=str(args.root.resolve()),
        model=args.model,
        api_key=api_key,
        api_base=args.api_base,
        exclude_patterns=exclude_text,
        concurrency=args.concurrency,
        rules_path=str(args.rules.resolve()) if args.rules else None,
        deep_mode=args.deep,
        max_agent_steps=args.max_steps,
        enable_profiling=not args.no_profile,
    )

    cancel = threading.Event()
    progress_state = {"done": 0, "total": 0}

    def on_progress(done: int, total: int) -> None:
        progress_state["done"] = done
        progress_state["total"] = total

    def on_agent_step(rel: str, step) -> None:  # noqa: ANN001 — AgentStep
        args_str = ", ".join(f"{k}={v!r}" for k, v in (step.args or {}).items())
        if len(args_str) > 80:
            args_str = args_str[:80] + "…"
        tag = "red" if step.error else "cyan"
        console.print(
            f"  [dim]·[/dim] [{tag}]{step.tool}[/{tag}]({args_str}) "
            f"[dim]{step.elapsed_ms}ms · {rel}[/dim]"
        )

    def on_profile_start() -> None:
        console.print("[dim]Analyzing project (planner)...[/dim]")

    def on_profile_done(profile) -> None:  # noqa: ANN001 — ProjectProfile
        if profile.error:
            console.print(
                f"[yellow]Planner failed (continuing without profile): {profile.error}[/yellow]"
            )
            return
        console.print(f"[bold]Project profile[/bold] [dim]({profile.elapsed_ms}ms)[/dim]")
        if profile.tech_stack:
            console.print(f"  [cyan]Stack:[/cyan] {profile.tech_stack}")
        if profile.architecture:
            console.print(f"  [cyan]Architecture:[/cyan] {profile.architecture}")
        for label, items in [
            ("Conventions", profile.conventions),
            ("Focus", profile.focus_areas),
            ("Skip", profile.skip_patterns),
        ]:
            if items:
                console.print(f"  [cyan]{label}:[/cyan]")
                for it in items:
                    console.print(f"    - {it}")
        console.print()

    mode = "deep" if args.deep else "workflow"
    profile_state = "off" if args.no_profile else "on"
    console.print(
        f"[dim]Scanning {args.root} with {args.model} "
        f"(mode={mode}, profile={profile_state}, workers={args.concurrency})...[/dim]"
    )

    try:
        results = scan_project(
            config,
            on_progress=on_progress,
            on_file_done=_print_file_review,
            cancel_event=cancel,
            on_agent_step=on_agent_step if args.deep else None,
            on_profile_start=on_profile_start if not args.no_profile else None,
            on_profile_done=on_profile_done if not args.no_profile else None,
        )
    except KeyboardInterrupt:
        cancel.set()
        console.print("\n[yellow]Cancelled[/yellow]")
        return 130
    except Exception as e:
        console.print(f"[red]Scan failed: {type(e).__name__}: {e}[/red]")
        return 2

    total = len(results)
    skipped = sum(1 for r in results if r.skipped)
    errored = sum(1 for r in results if r.error)
    reviewed = total - skipped - errored
    issues = sum(len(r.comments) for r in results)
    console.print(
        f"\n[bold]Summary:[/bold] {total} files | "
        f"{reviewed} reviewed | {skipped} skipped | {errored} errored | "
        f"[bold]{issues} issues found[/bold]"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
