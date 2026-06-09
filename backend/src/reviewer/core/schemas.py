"""Pydantic schemas for review output and scan job state.

Mirror these in ``frontend/src/types/review.ts`` when changing.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

Severity = Literal["info", "warning", "critical"]
Category = Literal["style", "bug", "security", "performance", "rule"]
SkipReason = Literal["too_large", "binary", "encoding_error"]
Language = Literal["zh", "en"]
ScanMode = Literal["folder", "file"]


class ReviewComment(BaseModel):
    """A single review comment on a specific line."""

    file: str = Field(description="File path relative to scan root")
    line: int = Field(description="Line number in the file", ge=1)
    severity: Severity = Field(description="info | warning | critical")
    category: Category = Field(description="style | bug | security | performance | rule")
    message: str = Field(description="Human-readable explanation")
    suggested_fix: str | None = Field(
        default=None,
        description="Concrete code suggestion when applicable",
    )


class ReviewResult(BaseModel):
    """LLM output for one file (this is what the model returns)."""

    summary: str = Field(description="2-3 sentence overall assessment")
    comments: list[ReviewComment] = Field(default_factory=list)


class AgentStep(BaseModel):
    """One tool call made by the agent while reviewing a single file."""

    index: int = Field(description="0-based step index within this file's agent run")
    tool: str = Field(description="Tool name, e.g. read_file / grep / submit_review")
    args: dict = Field(default_factory=dict, description="Arguments the model passed")
    output_preview: str = Field(
        default="",
        description="First ~500 chars of tool output (for UI display only)",
    )
    output_truncated: bool = False
    elapsed_ms: int = 0
    error: str | None = None


class ProjectProfile(BaseModel):
    """One-shot project context produced by the planner before scanning.

    Injected into every per-file review prompt so the model knows what kind of
    project it's reviewing (stack / architecture / focus areas) instead of
    treating each file as if it were the first file in a random project.
    """

    tech_stack: str = Field(
        default="",
        description="One-line summary of the tech stack and project type",
    )
    architecture: str = Field(
        default="",
        description="2-3 sentence summary of how the project is structured",
    )
    conventions: list[str] = Field(
        default_factory=list,
        description="Coding conventions / style rules detected from the codebase",
    )
    focus_areas: list[str] = Field(
        default_factory=list,
        description="Files / modules / patterns that deserve extra reviewer attention",
    )
    skip_patterns: list[str] = Field(
        default_factory=list,
        description="Files / patterns where reviewer should be lenient (generated, vendored, fixtures)",
    )
    model_used: str = ""
    elapsed_ms: int = 0
    error: str | None = None


class FileReview(BaseModel):
    """Per-file review result + metadata, surfaced to the UI per file."""

    file: str  # path relative to scan root
    summary: str = ""
    comments: list[ReviewComment] = Field(default_factory=list)
    skipped: SkipReason | None = None
    error: str | None = None
    duration_ms: int = 0
    # Populated only in deep_mode (empty list in workflow mode).
    agent_steps: list[AgentStep] = Field(default_factory=list)


class ScanJobConfig(BaseModel):
    """User-supplied scan configuration (one job = one button press)."""

    root: str
    scan_mode: ScanMode = "folder"
    selected_file: str | None = None
    model: str
    api_key: str | None = None
    api_base: str | None = None
    exclude_patterns: str = ""
    concurrency: int = 5
    rules_path: str | None = None
    language: Language = "zh"
    # —— Deep (agent) mode ——
    # When True, each file is reviewed by an LLM-driven tool-using loop instead of
    # a single invoke. Roughly 3-10x cost; off by default.
    deep_mode: bool = False
    max_agent_steps: int = 12
    max_agent_input_tokens: int = 80_000
    # —— Project profiling (A2) ——
    # When True, run one extra LLM call before scanning to extract a project profile
    # (tech stack / architecture / focus areas) that gets injected into every
    # per-file review prompt. Cheap (one call) and helps both workflow and deep modes.
    enable_profiling: bool = True

    @model_validator(mode="after")
    def validate_target(self) -> "ScanJobConfig":
        if self.scan_mode == "file":
            if not self.selected_file:
                raise ValueError("selected_file is required in file mode")
        elif self.selected_file:
            raise ValueError("selected_file is only allowed in file mode")
        return self


class ScanProgress(BaseModel):
    job_id: str
    done: int
    total: int


class ProviderInfo(BaseModel):
    """Front-facing provider preset metadata."""

    id: str
    label: str
    models: list[str]
    model_prefix: str
    env_key: str | None
    requires_base_url: bool


class FixGenerationResult(BaseModel):
    summary: str = Field(description="Short explanation of the proposed fix")
    updated_content: str = Field(description="Full updated file content after applying the fix")


class FixProposalRequest(BaseModel):
    root: str
    file: str
    model: str
    api_key: str | None = None
    api_base: str | None = None
    provider_id: str | None = None
    rules_path: str | None = None
    language: Language = "zh"
    comment: ReviewComment
    file_comments: list[ReviewComment] = Field(default_factory=list)


class FixProposal(BaseModel):
    file: str
    line: int
    summary: str
    unified_diff: str
    base_sha256: str
    updated_content: str


class FixProposalResult(BaseModel):
    ok: bool
    proposal: FixProposal | None = None
    error: str | None = None


class ApplyFixRequest(BaseModel):
    root: str
    file: str
    base_sha256: str
    updated_content: str


class ApplyFixResult(BaseModel):
    ok: bool
    file: str
    error: str | None = None
