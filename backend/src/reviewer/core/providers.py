"""Built-in provider presets, default exclude patterns, file-type whitelist."""

from __future__ import annotations

from typing import TypedDict


class ProviderInfo(TypedDict):
    id: str
    label: str
    models: list[str]
    model_prefix: str
    env_key: str | None
    requires_base_url: bool


PROVIDERS: dict[str, ProviderInfo] = {
    "anthropic": {
        "id": "anthropic",
        "label": "Anthropic",
        "models": [
            "claude-opus-4-7",
            "claude-sonnet-4-6",
            "claude-haiku-4-5-20251001",
        ],
        "model_prefix": "anthropic/",
        "env_key": "ANTHROPIC_API_KEY",
        "requires_base_url": False,
    },
    "openai": {
        "id": "openai",
        "label": "OpenAI",
        "models": [
            "gpt-5.5-pro",
            "gpt-5.5",
            "gpt-5.4-pro",
            "gpt-5.4",
            "gpt-5.4-mini",
            "gpt-5.4-nano",
        ],
        "model_prefix": "openai/",
        "env_key": "OPENAI_API_KEY",
        "requires_base_url": False,
    },
    "deepseek": {
        "id": "deepseek",
        "label": "DeepSeek",
        "models": [
            "deepseek-v4-pro",
            "deepseek-v4-flash",
        ],
        "model_prefix": "deepseek/",
        "env_key": "DEEPSEEK_API_KEY",
        "requires_base_url": False,
    },
    "dashscope": {
        "id": "dashscope",
        "label": "阿里云百炼 / Qwen",
        "models": [
            "qwen3.7-max",
            "qwen3.7-max-2026-05-20",
            "qwen3-coder-next",
            "qwen3-coder-plus",
            "qwen3-coder-flash",
            "qwen3.6-plus",
            "qwen3.6-flash",
            "qwen3.6-max-preview",
            "qwen3.6-35b-a3b",
            "qwen3.6-27b",
        ],
        "model_prefix": "dashscope/",
        "env_key": "DASHSCOPE_API_KEY",
        "requires_base_url": False,
    },
    "moonshot": {
        "id": "moonshot",
        "label": "Moonshot / Kimi",
        "models": [
            "kimi-k2.6",
            "kimi-k2.5",
            "kimi-k2-0905-preview",
            "kimi-k2-turbo-preview",
            "moonshot-v1-128k",
        ],
        "model_prefix": "moonshot/",
        "env_key": "MOONSHOT_API_KEY",
        "requires_base_url": False,
    },
    "volcengine": {
        "id": "volcengine",
        "label": "火山方舟 / Doubao",
        "models": [
            "doubao-seed-2-0-pro-260215",
            "doubao-seed-2-0-lite-260215",
            "doubao-seed-2-0-code-preview-260215",
            "doubao-seed-2-0-mini-260215",
            "doubao-seed-2.0-code",
            "doubao-seed-2.0-pro",
            "doubao-seed-2.0-lite",
            "ark-code-latest",
        ],
        "model_prefix": "volcengine/",
        "env_key": "VOLCENGINE_API_KEY",
        "requires_base_url": False,
    },
    "minimax": {
        "id": "minimax",
        "label": "MiniMax",
        "models": [
            "MiniMax-M2.7",
            "MiniMax-M2.7-highspeed",
            "MiniMax-M2.5",
            "MiniMax-M2.5-highspeed",
            "MiniMax-M2.1",
            "MiniMax-M2",
        ],
        "model_prefix": "minimax/",
        "env_key": "MINIMAX_API_KEY",
        "requires_base_url": False,
    },
    "gemini": {
        "id": "gemini",
        "label": "Google Gemini",
        "models": [
            "gemini-3-pro",
            "gemini-2.5-pro",
            "gemini-2.5-flash",
            "gemini-2.5-flash-lite",
        ],
        "model_prefix": "gemini/",
        "env_key": "GEMINI_API_KEY",
        "requires_base_url": False,
    },
    "openrouter": {
        "id": "openrouter",
        "label": "OpenRouter",
        "models": [
            "openai/gpt-5.5-pro",
            "openai/gpt-5.5",
            "anthropic/claude-opus-4.7",
            "anthropic/claude-sonnet-4.6",
            "google/gemini-3-pro",
            "deepseek/deepseek-v4-pro",
            "qwen/qwen3.7-max",
            "moonshotai/kimi-k2.6",
        ],
        "model_prefix": "openrouter/",
        "env_key": "OPENROUTER_API_KEY",
        "requires_base_url": False,
    },
    "ollama": {
        "id": "ollama",
        "label": "Ollama (本地)",
        "models": ["qwen3-coder-next", "qwen3-coder", "qwen2.5-coder", "deepseek-coder-v2", "llama3.2"],
        "model_prefix": "ollama/",
        "env_key": None,
        "requires_base_url": False,
    },
    "custom": {
        "id": "custom",
        "label": "Custom (OpenAI compatible)",
        "models": [],
        "model_prefix": "openai/",
        "env_key": None,
        "requires_base_url": True,
    },
}


CODE_EXTENSIONS: set[str] = {
    ".py", ".pyi",
    ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte",
    ".go", ".rs", ".rb", ".php", ".java", ".kt", ".scala",
    ".cs", ".swift", ".m", ".mm",
    ".c", ".cpp", ".h", ".hpp", ".cc", ".cxx",
    ".css", ".scss", ".sass", ".less",
    ".html", ".htm", ".xml",
    ".sh", ".bash", ".zsh", ".fish", ".ps1",
    ".sql",
    ".yaml", ".yml", ".toml", ".json",
    ".md", ".rst",
}


MAX_FILE_SIZE = 100 * 1024  # 100 KB; larger files are skipped


LANGUAGE_MAP: dict[str, str] = {
    ".py": "python", ".pyi": "python",
    ".js": "javascript", ".jsx": "jsx",
    ".ts": "typescript", ".tsx": "tsx",
    ".mjs": "javascript", ".cjs": "javascript",
    ".vue": "vue", ".svelte": "svelte",
    ".go": "go", ".rs": "rust", ".rb": "ruby", ".php": "php",
    ".java": "java", ".kt": "kotlin", ".scala": "scala",
    ".cs": "csharp", ".swift": "swift",
    ".m": "objective-c", ".mm": "objective-c",
    ".c": "c", ".cpp": "cpp", ".h": "c", ".hpp": "cpp",
    ".cc": "cpp", ".cxx": "cpp",
    ".css": "css", ".scss": "scss", ".sass": "sass", ".less": "less",
    ".html": "html", ".htm": "html", ".xml": "xml",
    ".sh": "bash", ".bash": "bash", ".zsh": "zsh",
    ".fish": "fish", ".ps1": "powershell",
    ".sql": "sql",
    ".yaml": "yaml", ".yml": "yaml", ".toml": "toml", ".json": "json",
    ".md": "markdown", ".rst": "rst",
}


def language_for(ext: str) -> str:
    """Map a file extension (with leading dot) to a syntax-highlight language id."""
    return LANGUAGE_MAP.get(ext.lower(), "text")


# ---------------------------------------------------------------------------
# Deep (agent) mode incompatibility list
# ---------------------------------------------------------------------------
# Models that return ``reasoning_content`` (thinking / reasoner variants) and
# whose API rejects subsequent calls in a multi-turn conversation when the
# reasoning content isn't echoed back. ``langchain-litellm`` currently doesn't
# round-trip ``reasoning_content``, so multi-turn tool calling fails.
#
# Matched as a case-insensitive substring of the litellm model id.
# Add a new entry whenever a user reports the symptom:
#   "reasoning content in the thinking mode must be passed back to the API"
#
# Workflow mode (single invoke) is unaffected and stays available for these models.
DEEP_MODE_INCOMPATIBLE_MODELS: set[str] = {
    "deepseek-reasoner",
    "deepseek-v4-flash",  # user-confirmed: routes through thinking variant
    "deepseek-v4-pro",    # assumed same behavior
}


def deep_mode_incompatibility_reason(model: str) -> str | None:
    """Return a user-facing error string if ``model`` can't run in deep mode."""
    lower = model.lower()
    matched = next((m for m in DEEP_MODE_INCOMPATIBLE_MODELS if m in lower), None)
    if matched is None:
        return None
    return (
        f"Model '{model}' uses a thinking/reasoning mode that is currently "
        "incompatible with deep (agent) mode multi-turn tool calling. "
        "Pick a non-thinking model — e.g. anthropic/claude-sonnet-4-6, "
        "openai/gpt-4o, or deepseek/deepseek-chat — or turn off deep mode."
    )


DEFAULT_EXCLUDES = """# Version control
.git/
.svn/
.hg/

# Dependencies
node_modules/
vendor/
bower_components/
__pycache__/
*.pyc
.venv/
venv/
env/
.tox/
.mypy_cache/
.pytest_cache/
.ruff_cache/

# Build outputs
dist/
build/
target/
out/
.next/
.nuxt/
*.min.js
*.min.css
*.map

# IDE / OS
.vscode/
.idea/
.DS_Store
Thumbs.db

# Lock files
package-lock.json
pnpm-lock.yaml
yarn.lock
uv.lock
poetry.lock
Cargo.lock

# Secrets
.env
.env.*

# Binary / media
*.zip
*.tar.gz
*.7z
*.png
*.jpg
*.jpeg
*.gif
*.ico
*.svg
*.pdf
*.mp4
*.mp3
*.woff
*.woff2
*.ttf
*.otf
"""