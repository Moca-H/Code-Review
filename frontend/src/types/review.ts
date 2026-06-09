/**
 * Review schema mirror. Keep in sync with backend/src/reviewer/core/schemas.py
 * and the runtime payloads sent by backend/src/reviewer/api.py.
 */

export type Severity = 'info' | 'warning' | 'critical'

export type Category = 'style' | 'bug' | 'security' | 'performance' | 'rule'

export type SkipReason = 'too_large' | 'binary' | 'encoding_error'

export type Language = 'zh' | 'en'
export type ScanMode = 'folder' | 'file'

export interface ReviewComment {
  file: string
  line: number
  severity: Severity
  category: Category
  message: string
  suggested_fix?: string | null
}

export interface ReviewResult {
  summary: string
  comments: ReviewComment[]
}

/**
 * One tool call made by the agent while reviewing a file in deep mode.
 * Empty list in workflow mode.
 */
export interface AgentStep {
  index: number
  tool: string
  args: Record<string, unknown>
  output_preview: string
  output_truncated: boolean
  elapsed_ms: number
  error?: string | null
}

/**
 * One-shot project profile generated before scanning starts.
 * Injected into every file-review prompt as background context.
 */
export interface ProjectProfile {
  tech_stack: string
  architecture: string
  conventions: string[]
  focus_areas: string[]
  skip_patterns: string[]
  model_used: string
  elapsed_ms: number
  error?: string | null
}

export interface FileReview {
  file: string
  summary: string
  comments: ReviewComment[]
  skipped?: SkipReason | null
  error?: string | null
  duration_ms: number
  agent_steps: AgentStep[]
}

export interface ProviderInfo {
  id: string
  label: string
  models: string[]
  model_prefix: string
  env_key: string | null
  requires_base_url: boolean
}

/**
 * Sent to Python's start_scan. `provider_id` is used backend-side to
 * look up an API key from the system keychain when `api_key` is empty.
 * `language` controls the LLM output language (Chinese / English).
 */
export interface ScanJobConfig {
  root: string
  scan_mode?: ScanMode
  selected_file?: string | null
  model: string
  api_key?: string | null
  api_base?: string | null
  exclude_patterns: string
  concurrency: number
  language: Language
  rules_path?: string | null
  provider_id?: string
  /** Deep (agent) mode: each file is reviewed by a tool-using loop. ~3-10x cost. */
  deep_mode?: boolean
  max_agent_steps?: number
  max_agent_input_tokens?: number
  /** Project profiling: one extra LLM call before scanning. On by default. */
  enable_profiling?: boolean
}

export interface ScanProgress {
  job_id: string
  done: number
  total: number
}

export type ScanStatus = 'idle' | 'scanning' | 'completed' | 'cancelled' | 'error'

export interface FixProposalRequest {
  root: string
  file: string
  model: string
  api_key?: string | null
  api_base?: string | null
  provider_id?: string
  rules_path?: string | null
  language: Language
  comment: ReviewComment
  file_comments: ReviewComment[]
}

export interface FixProposal {
  file: string
  line: number
  summary: string
  unified_diff: string
  base_sha256: string
  updated_content: string
}

export interface FixProposalResult {
  ok: boolean
  proposal?: FixProposal | null
  error?: string | null
}

export interface ApplyFixRequest {
  root: string
  file: string
  base_sha256: string
  updated_content: string
}

export interface ApplyFixResult {
  ok: boolean
  file: string
  error?: string | null
}
