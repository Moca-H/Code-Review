<script setup lang="ts">
import { onMounted, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useScanStore } from '@/store/scanStore'
import { useEventBus } from '@/composables/useEventBus'
import { usePyApi } from '@/composables/usePyApi'
import type {
  AgentStep,
  FileReview,
  ProjectProfile,
  ScanMode,
  ScanProgress,
} from '@/types/review'

import { ElMessage } from 'element-plus'

import FolderPicker from '@/components/FolderPicker.vue'
import ModelConfig from '@/components/ModelConfig.vue'
import ExcludePatternsEditor from '@/components/ExcludePatternsEditor.vue'
import ScanProgressBar from '@/components/ScanProgress.vue'
import CommentList from '@/components/CommentList.vue'
import LanguageSwitch from '@/components/LanguageSwitch.vue'
import FixPreviewDialog from '@/components/FixPreviewDialog.vue'
import ProjectProfileCard from '@/components/ProjectProfileCard.vue'

const { isReady } = usePyApi()
const { t } = useI18n()
const store = useScanStore()

useEventBus<ScanProgress>('scan:progress', (d) => store.onProgress(d))
useEventBus<{ job_id: string; file_review: FileReview }>('scan:file_done', (d) =>
  store.onFileDone(d)
)
useEventBus<{ job_id: string; file: string; step: AgentStep }>('scan:agent_step', (d) =>
  store.onAgentStep(d)
)
useEventBus<{ job_id: string }>('scan:profile_start', () => store.onProfileStart())
useEventBus<{ job_id: string; profile: ProjectProfile }>('scan:profile_done', (d) =>
  store.onProfileDone(d)
)
useEventBus<{ job_id: string }>('scan:complete', () => store.onComplete())
useEventBus<{ job_id: string }>('scan:cancelled', () => store.onCancelled())
useEventBus<{ job_id?: string; error: string }>('scan:error', (d) => store.onError(d))

async function handleTestConnection(): Promise<void> {
  const result = await store.testConnection()
  if (!result) return
  if (result.ok) {
    ElMessage.success(t('modelConfig.testOk', { ms: result.latency_ms }))
  } else {
    ElMessage.error(t('modelConfig.testFail', { error: result.message }))
  }
}

function onScanModeChange(value: string | number | boolean | undefined): void {
  store.setScanMode(value as ScanMode)
}

onMounted(async () => {
  if (isReady.value) {
    await store.loadProviders()
  }
})

watch(isReady, async (ready) => {
  if (ready && store.providers.length === 0) {
    await store.loadProviders()
  }
})
</script>

<template>
  <el-container class="app">
    <el-header class="header">
      <h2 class="title">{{ t('app.title') }}</h2>
      <div class="header-right">
        <el-tag :type="isReady ? 'success' : 'info'" effect="plain">
          {{ isReady ? t('app.ready') : t('app.browser') }}
        </el-tag>
        <LanguageSwitch />
      </div>
    </el-header>

    <el-main class="main">
      <el-alert
        v-if="!isReady"
        type="warning"
        :closable="false"
        show-icon
        class="browser-warn"
      >
        <template #title>
          <strong>{{ t('app.browserWarn.title') }}</strong>
          —
          {{ t('app.browserWarn.body') }}<code>uv run reviewer-app --dev</code>{{ t('app.browserWarn.tail') }}
        </template>
      </el-alert>

      <el-row :gutter="16" class="row">
        <el-col :span="10" class="col config-col">
          <div class="config-scroll">
            <el-card shadow="never" class="config-card">
              <template #header>
                <div class="card-header-row">
                  <strong>{{ t('card.projectRoot') }}</strong>
                  <el-radio-group
                    :model-value="store.scanMode"
                    size="small"
                    @update:model-value="onScanModeChange"
                  >
                    <el-radio-button value="folder">
                      {{ t('folderPicker.modeFolder') }}
                    </el-radio-button>
                    <el-radio-button value="file">
                      {{ t('folderPicker.modeFile') }}
                    </el-radio-button>
                  </el-radio-group>
                </div>
              </template>
              <FolderPicker />
            </el-card>

            <el-card shadow="never" class="config-card">
              <template #header>
                <div class="card-header-row">
                  <strong>{{ t('card.model') }}</strong>
                  <el-button
                    size="small"
                    :loading="store.testing"
                    :disabled="!isReady || !store.modelName"
                    @click="handleTestConnection"
                  >
                    {{ t('modelConfig.testConnection') }}
                  </el-button>
                </div>
              </template>
              <ModelConfig />
            </el-card>

            <el-collapse class="config-card exclude-collapse">
              <el-collapse-item name="exclude" :title="t('card.excludePatterns')">
                <ExcludePatternsEditor />
              </el-collapse-item>
            </el-collapse>
          </div>

          <el-button
            type="primary"
            size="large"
            :loading="store.status === 'scanning'"
            :disabled="!store.canScan || !isReady"
            class="scan-btn"
            @click="store.startScan()"
          >
            {{ store.status === 'scanning' ? t('scan.scanning') : t('scan.button') }}
          </el-button>
        </el-col>

        <el-col :span="14" class="col result-col">
          <el-card shadow="never" class="progress-card">
            <ScanProgressBar />
          </el-card>

          <el-card shadow="never" class="results-card">
            <template #header>
              <div class="results-header">
                <strong>
                  {{
                    t('results.title', {
                      issues: store.totalIssues,
                      files: store.fileReviews.length,
                    })
                  }}
                </strong>
                <el-dropdown
                  v-if="store.exportable"
                  trigger="click"
                  @command="(cmd: string) => store.exportResults(cmd as 'md' | 'json').then(ok => { if (!ok) ElMessage.error(t('export.failed')) ; else ElMessage.success(t('export.success')) })"
                >
                  <el-button size="small" type="primary" plain>
                    {{ t('export.button') }}
                  </el-button>
                  <template #dropdown>
                    <el-dropdown-menu>
                      <el-dropdown-item command="md">{{ t('export.markdown') }}</el-dropdown-item>
                      <el-dropdown-item command="json">{{ t('export.json') }}</el-dropdown-item>
                    </el-dropdown-menu>
                  </template>
                </el-dropdown>
              </div>
            </template>
            <div class="results-body">
              <ProjectProfileCard />
              <CommentList />
            </div>
          </el-card>
        </el-col>
      </el-row>
    </el-main>
    <FixPreviewDialog />
  </el-container>
</template>

<style scoped>
.app {
  height: 100vh;
}
.header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  border-bottom: 1px solid var(--el-border-color);
  background: var(--el-bg-color-page);
}
.header-right {
  display: flex;
  align-items: center;
  gap: 12px;
}
.title {
  margin: 0;
  font-size: 18px;
  font-weight: 600;
}
.main {
  height: calc(100vh - 60px);
  padding: 12px;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
.browser-warn {
  margin-bottom: 12px;
  flex-shrink: 0;
}
.browser-warn code {
  background: var(--el-fill-color);
  padding: 1px 6px;
  border-radius: 3px;
  font-family: ui-monospace, Consolas, monospace;
}
.row {
  flex: 1;
  height: 0;
}
.col {
  display: flex;
  flex-direction: column;
  gap: 12px;
  height: 100%;
  min-height: 0;
}
.config-col {
  min-height: 0;
}
.config-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding-right: 4px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.result-col {
  min-height: 0;
}
.config-card {
  flex-shrink: 0;
}
.card-header-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.exclude-collapse {
  background: var(--el-bg-color);
  border: 1px solid var(--el-card-border-color, var(--el-border-color-light));
  border-radius: 4px;
  overflow: hidden;
}
.exclude-collapse :deep(.el-collapse-item__header) {
  height: 48px;
  line-height: 48px;
  padding: 0 20px;
  font-weight: 700;
  font-size: 14px;
  border-bottom: none;
  background: var(--el-bg-color);
}
.exclude-collapse :deep(.el-collapse-item__wrap) {
  border-bottom: none;
  background: var(--el-bg-color);
}
.exclude-collapse :deep(.el-collapse-item__content) {
  padding: 12px 20px 16px;
}
.scan-btn {
  align-self: stretch;
  flex-shrink: 0;
}
.progress-card {
  flex-shrink: 0;
}
.results-card {
  flex: 1;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
.results-card :deep(.el-card__header) {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.results-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  width: 100%;
}
.results-body {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 100%;
}
.results-card {
  flex: 1;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}
.results-card :deep(.el-card__body) {
  flex: 1;
  overflow-y: auto;
}
</style>
