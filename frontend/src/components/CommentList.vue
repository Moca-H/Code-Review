<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useScanStore } from '@/store/scanStore'
import type { FileReview, Severity } from '@/types/review'

const store = useScanStore()
const { t } = useI18n()

const interestingFiles = computed(() =>
  store.fileReviews.filter(
    (fr) =>
      fr.comments.length > 0 ||
      fr.error ||
      fr.skipped ||
      (store.agentSteps[fr.file]?.length ?? 0) > 0
  )
)

const cleanCount = computed(
  () =>
    store.fileReviews.filter(
      (fr) =>
        !fr.error &&
        !fr.skipped &&
        fr.comments.length === 0 &&
        !(store.agentSteps[fr.file]?.length)
    ).length
)

function severityTagType(s: Severity): 'info' | 'warning' | 'danger' {
  if (s === 'critical') return 'danger'
  if (s === 'warning') return 'warning'
  return 'info'
}

function fileIcon(fr: FileReview): string {
  if (fr.error) return '✗'
  if (fr.skipped) return '·'
  if (fr.comments.length === 0) return '✓'
  return '!'
}

function fileIconClass(fr: FileReview): string {
  if (fr.error) return 'icon-error'
  if (fr.skipped) return 'icon-skip'
  if (fr.comments.length === 0) return 'icon-ok'
  return fr.comments.some((c) => c.severity === 'critical') ? 'icon-crit' : 'icon-warn'
}

function handleFix(fileReview: FileReview, index: number): void {
  const comment = fileReview.comments[index]
  store.proposeFix(fileReview, comment)
}

// ----- Agent trace drawer -----
const traceFile = ref<string | null>(null)
const traceSteps = computed(() =>
  traceFile.value ? store.agentSteps[traceFile.value] ?? [] : []
)

function openTrace(file: string): void {
  traceFile.value = file
}

function closeTrace(): void {
  traceFile.value = null
}

function fmtArgs(args: Record<string, unknown>): string {
  try {
    return JSON.stringify(args, null, 2)
  } catch {
    return String(args)
  }
}
</script>

<template>
  <div v-if="store.fileReviews.length === 0" class="empty">
    {{ t('results.emptyWaiting') }}
  </div>

  <div v-else>
    <div v-if="cleanCount > 0" class="clean-line">
      <span class="icon-ok">✓</span>
      {{ t('results.cleanCount', { count: cleanCount }) }}
    </div>

    <el-collapse v-if="interestingFiles.length > 0">
      <el-collapse-item
        v-for="fr in interestingFiles"
        :key="fr.file"
        :name="fr.file"
      >
        <template #title>
          <div class="file-row">
            <span class="icon" :class="fileIconClass(fr)">{{ fileIcon(fr) }}</span>
            <span class="file-path">{{ fr.file }}</span>
            <el-tag v-if="fr.error" type="danger" size="small">
              {{ t('results.fileError') }}
            </el-tag>
            <el-tag v-else-if="fr.skipped" type="info" size="small">
              {{ t('results.fileSkipped', { reason: fr.skipped }) }}
            </el-tag>
            <el-tag v-else size="small">
              {{ t('results.commentCount', { count: fr.comments.length }) }}
            </el-tag>
            <el-button
              v-if="store.agentSteps[fr.file]?.length"
              size="small"
              text
              type="info"
              class="trace-btn"
              @click.stop="openTrace(fr.file)"
            >
              {{ t('results.traceButton', { count: store.agentSteps[fr.file].length }) }}
            </el-button>
          </div>
        </template>

        <div v-if="fr.error" class="error-block">{{ fr.error }}</div>
        <div v-else-if="fr.skipped" class="skip-block">
          {{ t('results.fileSkipped', { reason: fr.skipped }) }}
        </div>
        <div v-else>
          <div v-if="fr.summary" class="summary">{{ fr.summary }}</div>
          <div v-if="fr.comments.length === 0" class="no-issues">
            {{ t('results.noIssuesInFile') }}
          </div>
          <ul v-else class="comments">
            <li v-for="(c, i) in fr.comments" :key="i" class="comment">
              <div class="comment-head">
                <div class="comment-tags">
                  <el-tag :type="severityTagType(c.severity)" size="small">
                    {{ c.severity }}
                  </el-tag>
                  <el-tag type="info" size="small" effect="plain">{{ c.category }}</el-tag>
                  <span class="line">L{{ c.line }}</span>
                </div>

                <div class="comment-actions">
                  <el-tag
                    v-if="store.isCommentFixed(c)"
                    type="success"
                    size="small"
                    effect="plain"
                  >
                    {{ t('fix.applied') }}
                  </el-tag>
                  <el-button
                    size="small"
                    text
                    type="primary"
                    :loading="store.fixLoading && store.selectedFixComment?.file === c.file && store.selectedFixComment?.line === c.line"
                    :disabled="store.isCommentFixed(c)"
                    @click.stop="handleFix(fr, i)"
                  >
                    {{ t('fix.button') }}
                  </el-button>
                </div>
              </div>
              <div class="message">{{ c.message }}</div>
              <pre v-if="c.suggested_fix" class="fix">{{ c.suggested_fix }}</pre>
            </li>
          </ul>
        </div>
      </el-collapse-item>
    </el-collapse>
  </div>

  <el-drawer
    :model-value="traceFile !== null"
    :title="traceFile ? t('results.traceTitle', { file: traceFile }) : ''"
    direction="rtl"
    size="50%"
    :before-close="closeTrace"
  >
    <div v-if="traceSteps.length === 0" class="trace-empty">
      {{ t('results.traceEmpty') }}
    </div>
    <ol v-else class="trace-list">
      <li v-for="(step, i) in traceSteps" :key="i" class="trace-step">
        <div class="trace-head">
          <span class="trace-tool">
            {{ t('results.traceStep', { index: step.index, tool: step.tool }) }}
          </span>
          <span class="trace-meta">
            {{ t('results.traceDuration', { ms: step.elapsed_ms }) }}
          </span>
        </div>
        <div v-if="step.error" class="trace-error">
          {{ t('results.traceError') }}: {{ step.error }}
        </div>
        <div v-if="Object.keys(step.args ?? {}).length > 0" class="trace-section">
          <div class="trace-label">{{ t('results.traceArgs') }}</div>
          <pre class="trace-code">{{ fmtArgs(step.args) }}</pre>
        </div>
        <div v-if="step.output_preview" class="trace-section">
          <div class="trace-label">
            {{ t('results.traceOutput') }}
            <span v-if="step.output_truncated" class="trace-meta">
              {{ t('results.traceTruncated') }}
            </span>
          </div>
          <pre class="trace-code">{{ step.output_preview }}</pre>
        </div>
      </li>
    </ol>
  </el-drawer>
</template>

<style scoped>
.empty {
  text-align: center;
  color: var(--el-text-color-secondary);
  padding: 40px 0;
}
.clean-line {
  padding: 8px 12px;
  font-size: 13px;
  color: var(--el-text-color-secondary);
  border-bottom: 1px solid var(--el-border-color-light);
  margin-bottom: 4px;
}
.file-row {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
}
.icon {
  width: 14px;
  font-weight: 700;
  text-align: center;
}
.icon-ok {
  color: var(--el-color-success);
}
.icon-warn {
  color: var(--el-color-warning);
}
.icon-crit {
  color: var(--el-color-danger);
}
.icon-error {
  color: var(--el-color-danger);
}
.icon-skip {
  color: var(--el-text-color-secondary);
}
.file-path {
  flex: 1;
  font-family: ui-monospace, 'Cascadia Code', Consolas, monospace;
  font-size: 13px;
}
.error-block,
.skip-block {
  color: var(--el-color-danger);
  padding: 8px 0;
  font-size: 13px;
}
.no-issues {
  padding: 6px 0;
  font-size: 13px;
  color: var(--el-text-color-secondary);
}
.summary {
  font-style: italic;
  margin-bottom: 12px;
  color: var(--el-text-color-secondary);
  font-size: 13px;
}
.comments {
  list-style: none;
  padding: 0;
  margin: 0;
}
.comment {
  padding: 10px 12px;
  border-left: 3px solid var(--el-border-color);
  margin-bottom: 8px;
  background: var(--el-fill-color-light);
  border-radius: 0 4px 4px 0;
}
.comment-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 6px;
}
.comment-tags {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.comment-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}
.line {
  font-family: ui-monospace, Consolas, monospace;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.message {
  font-size: 14px;
  line-height: 1.5;
}
.fix {
  margin-top: 8px;
  padding: 8px;
  background: var(--el-bg-color);
  border-radius: 4px;
  font-family: ui-monospace, Consolas, monospace;
  font-size: 12px;
  overflow-x: auto;
  white-space: pre-wrap;
}
.trace-btn {
  margin-left: 4px;
  flex-shrink: 0;
}
.trace-empty {
  text-align: center;
  color: var(--el-text-color-secondary);
  padding: 40px 12px;
}
.trace-list {
  list-style: none;
  padding: 0 16px;
  margin: 0;
}
.trace-step {
  border-left: 3px solid var(--el-border-color);
  background: var(--el-fill-color-light);
  padding: 10px 12px;
  margin-bottom: 10px;
  border-radius: 0 4px 4px 0;
}
.trace-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 6px;
}
.trace-tool {
  font-family: ui-monospace, Consolas, monospace;
  font-size: 13px;
  font-weight: 600;
}
.trace-meta {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.trace-error {
  color: var(--el-color-danger);
  font-size: 13px;
  margin-bottom: 6px;
}
.trace-section {
  margin-top: 6px;
}
.trace-label {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  margin-bottom: 4px;
}
.trace-code {
  margin: 0;
  padding: 8px;
  background: var(--el-bg-color);
  border-radius: 4px;
  font-family: ui-monospace, Consolas, monospace;
  font-size: 12px;
  line-height: 1.5;
  overflow-x: auto;
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 240px;
  overflow-y: auto;
}
</style>
