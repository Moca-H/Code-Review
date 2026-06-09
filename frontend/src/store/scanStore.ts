import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { usePyApi } from '@/composables/usePyApi'
import type {
  AgentStep,
  ApplyFixRequest,
  ApplyFixResult,
  FileReview,
  FixProposal,
  FixProposalRequest,
  FixProposalResult,
  Language,
  ProjectProfile,
  ProviderInfo,
  ReviewComment,
  ScanJobConfig,
  ScanMode,
  ScanProgress,
  ScanStatus,
} from '@/types/review'

interface SelectedFileInfo {
  root: string
  selected_file: string
  display_path: string
}

export const useScanStore = defineStore('scan', () => {
  const { callApi } = usePyApi()

  // ----- Config state -----
  const root = ref('')
  const scanMode = ref<ScanMode>('folder')
  const selectedFile = ref('')
  const selectedFileDisplay = ref('')
  const providerId = ref('deepseek')
  const modelName = ref('deepseek-v4-flash')
  const apiKey = ref('')
  const rememberApiKey = ref(true)
  const apiBase = ref('')
  const excludePatterns = ref('')
  const concurrency = ref(5)
  const language = ref<Language>(
    localStorage.getItem('locale') === 'en' ? 'en' : 'zh'
  )
  // Deep (agent) mode. Off by default — ~3-10x token cost.
  const deepMode = ref(false)
  const maxAgentSteps = ref(12)
  // Project profiling (A2). On by default — one extra LLM call before scanning.
  const enableProfiling = ref(true)

  // ----- Loaded async -----
  const providers = ref<ProviderInfo[]>([])

  // ----- Scan state -----
  const status = ref<ScanStatus>('idle')
  const jobId = ref('')
  const progress = ref<ScanProgress | null>(null)
  const fileReviews = ref<FileReview[]>([])
  const lastError = ref('')
  const isProfiling = ref(false)
  const projectProfile = ref<ProjectProfile | null>(null)
  // Per-file agent traces (deep mode). Keyed by file path relative to root.
  const agentSteps = ref<Record<string, AgentStep[]>>({})

  // ----- Test connection state -----
  const testing = ref(false)

  interface TestConnectionResult {
    ok: boolean
    message: string
    latency_ms: number
  }

  // ----- Fix state -----
  const fixDialogVisible = ref(false)
  const fixLoading = ref(false)
  const applyFixLoading = ref(false)
  const fixError = ref('')
  const fixProposal = ref<FixProposal | null>(null)
  const selectedFixComment = ref<ReviewComment | null>(null)
  const appliedFixKeys = ref<string[]>([])

  // ----- Computed -----
  const currentProvider = computed(() =>
    providers.value.find((p) => p.id === providerId.value)
  )
  const fullModelId = computed(() => {
    const prefix = currentProvider.value?.model_prefix ?? ''
    return `${prefix}${modelName.value}`
  })
  const targetDisplay = computed(() =>
    scanMode.value === 'file' && selectedFileDisplay.value
      ? selectedFileDisplay.value
      : root.value
  )
  const canScan = computed(() => {
    if (status.value === 'scanning' || !modelName.value) return false
    if (scanMode.value === 'file') return !!root.value && !!selectedFile.value
    return !!root.value
  })
  const totalIssues = computed(() =>
    fileReviews.value.reduce((sum, fr) => sum + fr.comments.length, 0)
  )
  const exportable = computed(
    () =>
      fileReviews.value.length > 0 &&
      ['completed', 'cancelled'].includes(status.value)
  )
  const hasFixDiff = computed(() => !!fixProposal.value?.unified_diff.trim())

  function commentFixKey(comment: ReviewComment): string {
    return [comment.file, comment.line, comment.category, comment.message].join('::')
  }

  function isCommentFixed(comment: ReviewComment): boolean {
    return appliedFixKeys.value.includes(commentFixKey(comment))
  }

  async function exportResults(format: 'md' | 'json'): Promise<boolean> {
    const summary = {
      total_files: fileReviews.value.length,
      total_issues: totalIssues.value,
      skipped: fileReviews.value.filter((r) => r.skipped).length,
      errored: fileReviews.value.filter((r) => r.error).length,
      timestamp: new Date().toISOString(),
    }
    const payload = JSON.stringify({
      summary,
      profile: projectProfile.value,
      reviews: fileReviews.value,
    })
    return callApi<boolean>('export_results', format, payload)
  }

  // ----- Actions -----
  async function loadProviders(): Promise<void> {
    providers.value = await callApi<ProviderInfo[]>('list_providers')
  }

  async function loadDefaultExcludes(): Promise<void> {
    if (!excludePatterns.value) {
      excludePatterns.value = await callApi<string>('get_default_excludes')
    }
  }

  function setScanMode(mode: ScanMode): void {
    if (scanMode.value === mode) return
    scanMode.value = mode
    root.value = ''
    selectedFile.value = ''
    selectedFileDisplay.value = ''
  }

  async function pickFolder(): Promise<void> {
    const path = await callApi<string | null>('select_folder')
    if (!path) return
    scanMode.value = 'folder'
    root.value = path
    selectedFile.value = ''
    selectedFileDisplay.value = ''
  }

  async function pickFile(): Promise<void> {
    const selected = await callApi<SelectedFileInfo | null>('select_file')
    if (!selected) return
    scanMode.value = 'file'
    root.value = selected.root
    selectedFile.value = selected.selected_file
    selectedFileDisplay.value = selected.display_path
  }

  async function loadStoredApiKey(): Promise<void> {
    const stored = await callApi<string | null>('get_api_key', providerId.value)
    if (stored) apiKey.value = stored
  }

  async function saveApiKey(): Promise<void> {
    if (apiKey.value) {
      await callApi<boolean>('save_api_key', providerId.value, apiKey.value)
    }
  }

  async function testConnection(): Promise<TestConnectionResult | null> {
    if (!modelName.value) return null
    testing.value = true
    try {
      return await callApi<TestConnectionResult>('test_connection', {
        model: fullModelId.value,
        api_key: apiKey.value || null,
        api_key_provided: !!apiKey.value,
        api_base: apiBase.value || null,
        provider_id: providerId.value,
      })
    } catch (e) {
      return { ok: false, message: String(e), latency_ms: 0 }
    } finally {
      testing.value = false
    }
  }

  function resetFixState(): void {
    fixDialogVisible.value = false
    fixLoading.value = false
    applyFixLoading.value = false
    fixError.value = ''
    fixProposal.value = null
    selectedFixComment.value = null
  }

  async function startScan(): Promise<void> {
    if (!canScan.value) return
    fileReviews.value = []
    agentSteps.value = {}
    progress.value = { job_id: '', done: 0, total: 0 }
    lastError.value = ''
    isProfiling.value = false
    projectProfile.value = null
    status.value = 'scanning'
    appliedFixKeys.value = []
    resetFixState()

    const config: ScanJobConfig = {
      root: root.value,
      scan_mode: scanMode.value,
      selected_file: scanMode.value === 'file' ? selectedFile.value : null,
      model: fullModelId.value,
      api_key: apiKey.value || null,
      api_base: apiBase.value || null,
      exclude_patterns: excludePatterns.value,
      concurrency: concurrency.value,
      language: language.value,
      provider_id: providerId.value,
      deep_mode: deepMode.value,
      max_agent_steps: maxAgentSteps.value,
      enable_profiling: enableProfiling.value,
    }
    jobId.value = await callApi<string>('start_scan', config)
    if (apiKey.value && rememberApiKey.value) await saveApiKey()
  }

  async function cancelScan(): Promise<void> {
    await callApi<boolean>('cancel_scan')
  }

  function proposeFix(fileReview: FileReview, comment: ReviewComment): void {
    if (!root.value) {
      fixError.value = 'Project root is required'
      fixDialogVisible.value = true
      return
    }
    fixLoading.value = true
    fixError.value = ''
    fixProposal.value = null
    selectedFixComment.value = comment
    fixDialogVisible.value = true

    const request: FixProposalRequest = {
      root: root.value,
      file: fileReview.file,
      model: fullModelId.value,
      api_key: apiKey.value || null,
      api_base: apiBase.value || null,
      provider_id: providerId.value,
      language: language.value,
      comment,
      file_comments: fileReview.comments,
    }

    window.setTimeout(() => {
      void loadFixProposal(request)
    }, 0)
  }

  async function loadFixProposal(request: FixProposalRequest): Promise<void> {
    try {
      const result = await callApi<FixProposalResult>('propose_fix', request)
      if (!result.ok || !result.proposal) {
        fixError.value = result.error || 'Fix proposal failed'
        return
      }
      fixProposal.value = result.proposal
    } catch (e) {
      fixError.value = String(e)
    } finally {
      fixLoading.value = false
    }
  }

  async function applyFix(): Promise<boolean> {
    if (!fixProposal.value) return false
    applyFixLoading.value = true
    fixError.value = ''

    const request: ApplyFixRequest = {
      root: root.value,
      file: fixProposal.value.file,
      base_sha256: fixProposal.value.base_sha256,
      updated_content: fixProposal.value.updated_content,
    }

    try {
      const result = await callApi<ApplyFixResult>('apply_fix', request)
      if (!result.ok) {
        fixError.value = result.error || 'Apply fix failed'
        return false
      }
      if (selectedFixComment.value) {
        appliedFixKeys.value = [
          ...new Set([...appliedFixKeys.value, commentFixKey(selectedFixComment.value)]),
        ]
      }
      fixDialogVisible.value = false
      fixProposal.value = null
      return true
    } catch (e) {
      fixError.value = String(e)
      return false
    } finally {
      applyFixLoading.value = false
    }
  }

  function closeFixDialog(): void {
    fixDialogVisible.value = false
  }

  // ----- Event handlers -----
  function onProgress(data: ScanProgress): void {
    progress.value = data
  }
  function onFileDone(data: { job_id: string; file_review: FileReview }): void {
    fileReviews.value.push(data.file_review)
  }
  function onComplete(): void {
    isProfiling.value = false
    status.value = 'completed'
  }
  function onCancelled(): void {
    isProfiling.value = false
    status.value = 'cancelled'
  }
  function onError(data: { job_id?: string; error: string }): void {
    isProfiling.value = false
    status.value = 'error'
    lastError.value = data.error
  }
  function onAgentStep(data: { job_id: string; file: string; step: AgentStep }): void {
    const list = agentSteps.value[data.file] ?? []
    list.push(data.step)
    agentSteps.value[data.file] = list
  }
  function onProfileStart(): void {
    isProfiling.value = true
  }
  function onProfileDone(data: { job_id: string; profile: ProjectProfile }): void {
    isProfiling.value = false
    projectProfile.value = data.profile
  }

  return {
    root,
    scanMode,
    selectedFile,
    selectedFileDisplay,
    targetDisplay,
    providerId,
    modelName,
    apiKey,
    rememberApiKey,
    apiBase,
    excludePatterns,
    concurrency,
    language,
    deepMode,
    maxAgentSteps,
    enableProfiling,
    providers,
    status,
    jobId,
    progress,
    fileReviews,
    projectProfile,
    isProfiling,
    agentSteps,
    lastError,
    testing,
    fixDialogVisible,
    fixLoading,
    applyFixLoading,
    fixError,
    fixProposal,
    selectedFixComment,
    currentProvider,
    fullModelId,
    canScan,
    totalIssues,
    loadProviders,
    loadDefaultExcludes,
    setScanMode,
    pickFolder,
    pickFile,
    loadStoredApiKey,
    saveApiKey,
    testConnection,
    startScan,
    cancelScan,
    exportResults,
    exportable,
    proposeFix,
    applyFix,
    closeFixDialog,
    hasFixDiff,
    isCommentFixed,
    onProgress,
    onFileDone,
    onComplete,
    onCancelled,
    onError,
    onAgentStep,
    onProfileStart,
    onProfileDone,
  }
})
