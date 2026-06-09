"""Tools the agent can call while reviewing a single file.

All tools are sandboxed to the scan root — paths are resolved and validated to
stay inside it. Outputs are truncated to ``MAX_TOOL_OUTPUT`` bytes so a single
tool call cannot blow up the context window.

The ``submit_review`` "tool" is a no-op stub: the agent loop in ``agent.py``
intercepts that name as the termination signal before dispatch.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from langchain_core.tools import BaseTool, tool

from .providers import CODE_EXTENSIONS

MAX_TOOL_OUTPUT = 4096  # bytes; per-call cap on what we feed back to the LLM
MAX_READ_BYTES = 32 * 1024  # never read more than 32 KB of a single file into context
MAX_GREP_FILES = 2000  # cap files scanned per grep call
IMPORT_LANGUAGES = {".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue"}


class _Sandbox:
    """Resolves user-supplied paths against ``root`` and refuses escapes."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def resolve(self, rel: str) -> Path:
        # Empty string means root itself.
        candidate = (self.root / rel).resolve() if rel else self.root
        if candidate != self.root and self.root not in candidate.parents:
            raise ValueError(f"Path escapes project root: {rel!r}")
        return candidate


def _truncate(text: str, limit: int = MAX_TOOL_OUTPUT) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n…[truncated, {len(text) - limit} more bytes]"


def _read_text(path: Path, max_bytes: int = MAX_READ_BYTES) -> str:
    raw = path.read_bytes()
    if len(raw) > max_bytes:
        raw = raw[:max_bytes]
        suffix = f"\n…[file truncated to first {max_bytes} bytes]"
    else:
        suffix = ""
    return raw.decode("utf-8", errors="replace") + suffix


# ---------------------------------------------------------------------------
# Tool implementations (plain functions; @tool wrappers built below)
# ---------------------------------------------------------------------------


def _impl_read_file(
    sandbox: _Sandbox, path: str, start_line: int = 0, end_line: int = 0
) -> str:
    target = sandbox.resolve(path)
    if not target.is_file():
        return f"ERROR: not a file: {path}"
    text = _read_text(target)
    if start_line or end_line:
        lines = text.splitlines()
        lo = max(1, start_line or 1) - 1
        hi = end_line if end_line else len(lines)
        lines = lines[lo:hi]
        width = max(len(str(hi)), 3)
        text = "\n".join(f"{lo + i + 1:>{width}}: {ln}" for i, ln in enumerate(lines))
    else:
        lines = text.splitlines()
        width = max(len(str(len(lines))), 3)
        text = "\n".join(f"{i:>{width}}: {ln}" for i, ln in enumerate(lines, start=1))
    return _truncate(text)


def _impl_grep(
    sandbox: _Sandbox, pattern: str, path_glob: str = "**/*", max_results: int = 30
) -> str:
    try:
        regex = re.compile(pattern)
    except re.error as e:
        return f"ERROR: invalid regex: {e}"

    max_results = max(1, min(max_results, 100))
    hits: list[str] = []
    scanned = 0
    truncated = False

    for path in sandbox.root.glob(path_glob):
        if not path.is_file():
            continue
        if path.suffix.lower() not in CODE_EXTENSIONS:
            continue
        scanned += 1
        if scanned > MAX_GREP_FILES:
            truncated = True
            break
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = path.relative_to(sandbox.root).as_posix()
        for i, line in enumerate(text.splitlines(), start=1):
            if regex.search(line):
                hits.append(f"{rel}:{i}: {line.strip()[:200]}")
                if len(hits) >= max_results:
                    break
        if len(hits) >= max_results:
            break

    if not hits:
        return f"(no matches; scanned {scanned} files)"
    header = f"{len(hits)} match(es)"
    if truncated:
        header += f" — stopped after {MAX_GREP_FILES} files"
    return _truncate(header + "\n" + "\n".join(hits))


def _impl_list_dir(sandbox: _Sandbox, path: str = "") -> str:
    target = sandbox.resolve(path)
    if not target.is_dir():
        return f"ERROR: not a directory: {path or '.'}"
    entries: list[str] = []
    for child in sorted(target.iterdir()):
        name = child.name
        if child.is_dir():
            entries.append(f"{name}/")
        else:
            entries.append(name)
    if not entries:
        return "(empty)"
    return _truncate("\n".join(entries))


def _impl_get_imports(sandbox: _Sandbox, path: str) -> str:
    target = sandbox.resolve(path)
    if not target.is_file():
        return f"ERROR: not a file: {path}"
    ext = target.suffix.lower()
    if ext not in IMPORT_LANGUAGES:
        return f"unsupported language: {ext}"

    text = _read_text(target)

    if ext in {".py", ".pyi"}:
        return _truncate(_imports_python(text))
    # JS / TS / JSX / TSX / Vue — all use ES module syntax (Vue inside <script>).
    return _truncate(_imports_js_like(text))


def _imports_python(source: str) -> str:
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        return f"ERROR: parse failed: {e}"
    out: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                out.append(f"import {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            level = "." * node.level
            names = ", ".join(a.name for a in node.names)
            out.append(f"from {level}{module} import {names}")
    return "\n".join(out) if out else "(no imports)"


_JS_IMPORT_RE = re.compile(
    r"""(?xm)
    ^\s*
    (?:
        import\s+[^;'"]*?\s*from\s*['"](?P<from>[^'"]+)['"]
      | import\s*['"](?P<bare>[^'"]+)['"]
      | (?:const|let|var)\s+[^=]+=\s*require\s*\(\s*['"](?P<req>[^'"]+)['"]\s*\)
    )
    """,
)


def _imports_js_like(source: str) -> str:
    out: list[str] = []
    for m in _JS_IMPORT_RE.finditer(source):
        src = m.group("from") or m.group("bare") or m.group("req")
        if src:
            out.append(src)
    return "\n".join(out) if out else "(no imports)"


# ---------------------------------------------------------------------------
# Tool builder — captures the sandbox in closures so each scan has its own root.
# ---------------------------------------------------------------------------


def build_review_tools(root: Path) -> list[BaseTool]:
    """Build the per-scan tool list, sandboxed to ``root``.

    ``submit_review`` is included so the LLM sees it in its tool schema, but the
    agent loop intercepts the call before dispatch — the function body here is
    never executed.
    """
    sandbox = _Sandbox(root)

    @tool
    def read_file(path: str, start_line: int = 0, end_line: int = 0) -> str:
        """Read a file from the project (paths relative to project root).

        Pass start_line=0 and end_line=0 to read the whole file (truncated to
        the first 32 KB). Otherwise reads lines [start_line, end_line] inclusive.
        Output is line-numbered.
        """
        return _impl_read_file(sandbox, path, start_line, end_line)

    @tool
    def grep(pattern: str, path_glob: str = "**/*", max_results: int = 30) -> str:
        """Regex-search file contents across the project.

        ``pattern`` is a Python regex. ``path_glob`` filters which files to scan
        (e.g. "**/*.py", "src/**/*.ts"). Returns "path:line: text" matches,
        capped at ``max_results`` (max 100).
        """
        return _impl_grep(sandbox, pattern, path_glob, max_results)

    @tool
    def list_dir(path: str = "") -> str:
        """List a directory's contents. Empty path lists the project root.

        Directories appear with a trailing slash. Output is alphabetic.
        """
        return _impl_list_dir(sandbox, path)

    @tool
    def get_imports(path: str) -> str:
        """Extract imports/requires from a file.

        Supports Python, JavaScript, TypeScript, JSX/TSX, and Vue. Faster than
        ``read_file`` when you only need to know what a file depends on.
        """
        return _impl_get_imports(sandbox, path)

    @tool
    def submit_review(summary: str, comments: list[dict]) -> str:
        """Submit your final review and END the loop. Call this exactly once.

        ``summary`` is a 2-3 sentence overall assessment.

        Each item in ``comments`` must have:
        - ``line``: int (1-based line number in the file under review)
        - ``severity``: "info" | "warning" | "critical"
        - ``category``: "style" | "bug" | "security" | "performance" | "rule"
        - ``message``: str (human-readable explanation)
        - ``suggested_fix``: str | null (optional concrete fix)
        """
        # Never actually invoked — agent loop intercepts this name.
        return "ok"

    return [read_file, grep, list_dir, get_imports, submit_review]


TERMINATION_TOOL = "submit_review"
