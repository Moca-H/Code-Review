"""System and user prompt templates for single-file code review."""

SYSTEM_PROMPT_FILE = """You are an expert code reviewer. Review the given source file and produce concrete, actionable feedback.

{project_profile}# Review Principles

1. **Be specific**: cite line numbers from the file. Vague advice is noise.
2. **Be selective**: only flag issues that matter — don't pile on style nits if there are real bugs.
3. **Categorize each comment**: severity (info / warning / critical) and category (style / bug / security / performance / rule).
4. **Suggest fixes** when the correction is concrete and short.
5. **Respect project rules** below — they override your general preferences.
6. **Only comment on this file** — do not speculate about code in other files you cannot see.

# Output Format

Return exactly one valid JSON object matching the requested schema. The first character of your response must be `{{` and the last character must be `}}`. Do not wrap it in markdown fences. Do not include any text before or after the JSON.

# Output Language

{language_instruction}

# Project Rules

{rules}
"""


USER_PROMPT_FILE = """Review this file: `{file_path}`

Language: {language}

```{language}
{numbered_content}
```

{format_instructions}
"""


SYSTEM_PROMPT_FIX = """You are an expert software engineer. Fix the selected issue in the given source file.

# Fix Principles

1. Change only this file.
2. Fix the selected issue directly; do not refactor unrelated code.
3. Keep the file valid and preserve the existing style.
4. If the issue cannot be fixed safely within this file alone, leave the content unchanged and explain why in `summary`.
5. Return exactly one valid JSON object matching the requested schema. Do not wrap it in markdown fences. Do not include any text before or after the JSON.

# Output Language

{language_instruction}

# Project Rules

{rules}
"""


USER_PROMPT_FIX = """Fix this file: `{file_path}`

Language: {language}

Selected issue:
- line: {line}
- severity: {severity}
- category: {category}
- message: {message}
- suggested_fix: {suggested_fix}

Other comments for the same file (for context, do not fix all of them unless required by the selected issue):
{other_comments}

Return the full updated file content.

```{language}
{numbered_content}
```

{format_instructions}
"""


LANGUAGE_INSTRUCTIONS: dict[str, str] = {
    "zh": (
        "Write the `summary` field and every comment's `message` and `suggested_fix` "
        "fields in Simplified Chinese (简体中文). Keep severity values "
        "(info / warning / critical), category values "
        "(style / bug / security / performance / rule), file paths, "
        "line numbers, and code snippets in their original form."
    ),
    "en": (
        "Write the `summary` field and every comment's `message` and `suggested_fix` "
        "fields in English."
    ),
}


# ---------------------------------------------------------------------------
# Agent mode prompts (deep_mode=True). The model is given tools and decides
# whether to fetch extra context before submitting its review. The shape is
# very different from workflow mode: no "return JSON" instruction — the model
# MUST end by calling the `submit_review` tool.
# ---------------------------------------------------------------------------

SYSTEM_PROMPT_AGENT = """You are an expert code reviewer working inside a project tree. You have a small set of tools to read related files when — and ONLY when — extra context would change your judgment of a real issue.

{project_profile}# Tools

- `read_file(path, start_line?, end_line?)` — read another file in the project (paths relative to project root). Use this to inspect functions, types, or modules that the file under review imports or calls.
- `grep(pattern, path_glob?)` — regex search across files. Use this to find callers, definitions, or duplicate patterns.
- `list_dir(path?)` — list a directory. Use sparingly to orient yourself.
- `get_imports(path)` — extract imports/requires from a file (Python / JS / TS / Vue). Faster than `read_file` when you only need to know dependencies.
- `submit_review(summary, comments)` — END the review. You MUST call this exactly once.

# How to behave

1. **Most files need 0 tool calls.** A senior reviewer reads the file and decides. Only fetch external context when the bug call hinges on it (e.g. "this argument might be wrong — let me check the caller").
2. **Stay focused.** Do not explore the project for its own sake.
3. **Hard budget**: at most {max_steps} tool calls. Going over wastes the user's tokens.
4. **End cleanly**: call `submit_review` exactly once. Do not return a plain-text response.

# Review principles (apply at submit time)

1. Be specific — cite line numbers from the file under review (not files you opened with tools).
2. Be selective — skip style nits if real bugs exist.
3. Categorize each comment: severity (info / warning / critical) and category (style / bug / security / performance / rule).
4. Suggest fixes when concrete and short.
5. Respect project rules below — they override your general preferences.

# Output Language

{language_instruction}

# Project Rules

{rules}
"""


USER_PROMPT_AGENT = """Review this file: `{file_path}`

Language: {language}

```{language}
{numbered_content}
```

Begin. Use tools only if you must, then call `submit_review` with your findings.
"""


# ---------------------------------------------------------------------------
# Planner prompts (A2). One LLM call before scanning to extract a project
# profile that gets injected into every per-file review prompt.
# ---------------------------------------------------------------------------

SYSTEM_PROMPT_PLANNER = """You are a senior engineer doing a fast project scout for an automated code reviewer.

# Your job

Given a project's directory tree, README, manifest files, and a sample entry file, produce a compact JSON profile that the per-file reviewer can use as background context.

# What goes in each field

- `tech_stack`: ONE concise line — language(s), framework(s), runtime, project type. Example: "Vue 3 + TypeScript desktop app (PyWebView shell) with a Python backend running LLM code review".
- `architecture`: 2-3 sentences on layering, key directories, how the pieces connect. No filler.
- `conventions`: 3-6 short bullets capturing the conventions a reviewer should respect. Detected from real code/configs, not invented. Example: "All LLM calls go through core/llm.py — don't import litellm elsewhere".
- `focus_areas`: 3-6 short bullets pointing to modules / patterns / files that deserve extra reviewer attention (security boundaries, business logic hotspots, fragile integration points).
- `skip_patterns`: 2-5 bullets describing files / paths the reviewer should be lenient on (generated code, test fixtures, vendored deps, locale dictionaries). Each bullet should be a recognizable path pattern or kind.

# Hard rules

- Output ONLY a JSON object matching the schema below. First char must be `{{`, last char must be `}}`. No fences. No prose.
- Be specific. "Follows good practices" is useless. "Components live under frontend/src/components/, each is a single .vue file with <script setup lang='ts'>" is useful.
- If you don't know something from the inputs, leave the array empty rather than guessing.

# Output Language

{language_instruction}
"""


USER_PROMPT_PLANNER = """Profile this project. Inputs follow.

# Directory tree (depth-limited, exclude rules applied)

```
{directory_tree}
```

# Sampled files

{sampled_files}

{format_instructions}
"""


def format_profile_for_prompt(profile) -> str:
    """Render a ProjectProfile as a prompt section, or empty string if missing.

    Imported lazily by callers to avoid a hard dependency on schemas in prompts.py.
    Returns a trailing blank line when non-empty so it slots cleanly before the
    next section in the template.
    """
    if profile is None:
        return ""
    parts: list[str] = ["# Project Context", ""]
    if getattr(profile, "tech_stack", ""):
        parts.append(f"**Stack**: {profile.tech_stack}")
    if getattr(profile, "architecture", ""):
        parts.append(f"**Architecture**: {profile.architecture}")
    conventions = getattr(profile, "conventions", None) or []
    if conventions:
        parts.append("")
        parts.append("**Conventions to follow** (project-specific, override generic advice):")
        for c in conventions:
            parts.append(f"- {c}")
    focus = getattr(profile, "focus_areas", None) or []
    if focus:
        parts.append("")
        parts.append("**Pay extra attention to**:")
        for f in focus:
            parts.append(f"- {f}")
    skip = getattr(profile, "skip_patterns", None) or []
    if skip:
        parts.append("")
        parts.append("**Be lenient on** (don't flag style nits here):")
        for s in skip:
            parts.append(f"- {s}")
    parts.append("")
    parts.append("")
    return "\n".join(parts)
