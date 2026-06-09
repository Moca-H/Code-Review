<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { useScanStore } from '@/store/scanStore'

const store = useScanStore()
const { t } = useI18n()

const visible = computed({
  get: () => store.fixDialogVisible,
  set: (value: boolean) => {
    if (!value) store.closeFixDialog()
  },
})

const hasDiff = computed(() => store.hasFixDiff)
const diffLines = computed(() => {
  const diff = store.fixProposal?.unified_diff ?? ''
  return diff.split('\n').map((text) => ({
    text,
    kind: text.startsWith('@@')
      ? 'hunk'
      : text.startsWith('---') || text.startsWith('+++')
        ? 'header'
        : text.startsWith('+')
          ? 'add'
          : text.startsWith('-')
            ? 'remove'
            : 'context',
  }))
})

async function handleApply(): Promise<void> {
  const ok = await store.applyFix()
  if (ok) {
    ElMessage.success(t('fix.applySuccess'))
    return
  }
  ElMessage.error(store.fixError || t('fix.applyError'))
}
</script>

<template>
  <el-dialog
    v-model="visible"
    :title="t('fix.previewTitle')"
    width="820px"
    destroy-on-close
  >
    <div v-if="store.fixError" class="error-banner">
      {{ store.fixError }}
    </div>

    <div v-if="store.fixLoading && !store.fixProposal" class="loading-state">
      <el-skeleton :rows="8" animated />
      <div class="loading-text">{{ t('fix.generating') }}</div>
    </div>

    <div v-else-if="store.fixProposal" class="preview-body">
      <div class="meta-grid">
        <div class="meta-card">
          <div class="meta-label">{{ t('fix.fileLabel') }}</div>
          <div class="meta-value mono">{{ store.fixProposal.file }}</div>
        </div>
        <div class="meta-card">
          <div class="meta-label">{{ t('fix.lineLabel') }}</div>
          <div class="meta-value">L{{ store.fixProposal.line }}</div>
        </div>
      </div>

      <div class="summary-card">
        <div class="meta-label">{{ t('fix.summaryLabel') }}</div>
        <div class="summary-text">{{ store.fixProposal.summary }}</div>
      </div>

      <div class="diff-card">
        <div class="diff-head">
          <span class="meta-label">{{ t('fix.diffLabel') }}</span>
          <div class="diff-legend" v-if="hasDiff">
            <span class="legend-item legend-add">+ Add</span>
            <span class="legend-item legend-remove">- Remove</span>
            <span class="legend-item legend-hunk">@@ Hunk</span>
          </div>
          <el-tag v-else size="small" type="warning" effect="plain">
            {{ t('fix.noChanges') }}
          </el-tag>
        </div>
        <div v-if="hasDiff" class="diff-block">
          <div
            v-for="(line, index) in diffLines"
            :key="index"
            class="diff-line"
            :class="`diff-line-${line.kind}`"
          >
            {{ line.text || ' ' }}
          </div>
        </div>
        <div v-else class="empty-diff">{{ t('fix.noChangesHint') }}</div>
      </div>
    </div>

    <div v-else class="empty-state">
      {{ store.fixError || t('fix.noPreview') }}
    </div>

    <template #footer>
      <div class="dialog-footer">
        <el-button @click="store.closeFixDialog()">{{ t('fix.cancel') }}</el-button>
        <el-button
          type="primary"
          :loading="store.applyFixLoading"
          :disabled="!hasDiff"
          @click="handleApply"
        >
          {{ t('fix.apply') }}
        </el-button>
      </div>
    </template>
  </el-dialog>
</template>

<style scoped>
.preview-body {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.loading-state {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.loading-text {
  font-size: 13px;
  color: var(--el-text-color-secondary);
  text-align: center;
}

.empty-state {
  display: flex;
  flex-direction: column;
  gap: 12px;
  color: var(--el-text-color-secondary);
}

.error-banner {
  border: 1px solid var(--el-color-danger-light-7);
  background: var(--el-color-danger-light-9);
  color: var(--el-color-danger);
  border-radius: 10px;
  padding: 10px 12px;
  font-size: 13px;
  line-height: 1.5;
  margin-bottom: 12px;
}

.meta-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.meta-card,
.summary-card,
.diff-card {
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 12px;
  background: var(--el-fill-color-extra-light);
  padding: 12px 14px;
}

.meta-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--el-text-color-secondary);
  margin-bottom: 6px;
}

.meta-value,
.summary-text,
.empty-diff {
  font-size: 14px;
  line-height: 1.5;
  color: var(--el-text-color-primary);
}

.mono {
  font-family: ui-monospace, 'Cascadia Code', Consolas, monospace;
  word-break: break-all;
}

.diff-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  margin-bottom: 8px;
}

.diff-legend {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.legend-item {
  font-size: 11px;
  font-weight: 600;
  border-radius: 999px;
  padding: 3px 8px;
}

.legend-add {
  background: rgba(34, 197, 94, 0.12);
  color: #15803d;
}

.legend-remove {
  background: rgba(239, 68, 68, 0.12);
  color: #b91c1c;
}

.legend-hunk {
  background: rgba(59, 130, 246, 0.12);
  color: #1d4ed8;
}

.diff-block {
  margin: 0;
  max-height: 420px;
  overflow: auto;
  padding: 12px;
  border-radius: 10px;
  background: #0b1020;
  color: #e5eefc;
  font-size: 12px;
  line-height: 1.6;
  font-family: ui-monospace, 'Cascadia Code', Consolas, monospace;
}

.diff-line {
  white-space: pre-wrap;
  word-break: break-word;
  padding: 2px 10px;
  border-radius: 6px;
}

.diff-line + .diff-line {
  margin-top: 2px;
}

.diff-line-header {
  color: #93c5fd;
  background: rgba(59, 130, 246, 0.12);
}

.diff-line-hunk {
  color: #c4b5fd;
  background: rgba(124, 58, 237, 0.16);
}

.diff-line-add {
  color: #86efac;
  background: rgba(34, 197, 94, 0.18);
}

.diff-line-remove {
  color: #fca5a5;
  background: rgba(239, 68, 68, 0.18);
}

.diff-line-context {
  color: #dbeafe;
}

.dialog-footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
</style>
