<script setup lang="ts">
import { computed, type Component } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  CircleCheckFilled,
  CircleCloseFilled,
  Loading,
  WarningFilled,
} from '@element-plus/icons-vue'
import { useScanStore } from '@/store/scanStore'

const store = useScanStore()
const { t } = useI18n()

const isProfilingPhase = computed(
  () => store.status === 'scanning' && store.isProfiling
)

const isPreparing = computed(
  () =>
    store.status === 'scanning' &&
    !store.isProfiling &&
    (!store.progress || store.progress.total === 0)
)

const isWaitingFirstResult = computed(
  () =>
    store.status === 'scanning' &&
    !store.isProfiling &&
    !!store.progress &&
    store.progress.total > 0 &&
    store.progress.done === 0
)

const percentage = computed(() => {
  const p = store.progress
  if (!p || p.total === 0) return 0
  return Math.round((p.done / p.total) * 100)
})

const barWidth = computed(() => {
  if (isProfilingPhase.value) return 18
  if (isPreparing.value) return 32
  if (isWaitingFirstResult.value) return 46
  return percentage.value
})

const remainingFiles = computed(() => {
  const p = store.progress
  if (!p || p.total === 0) return 0
  return Math.max(p.total - p.done, 0)
})

interface ProgressState {
  title: string
  detail: string
  icon: Component
}

const progressState = computed<ProgressState>(() => {
  switch (store.status) {
    case 'idle':
      return {
        title: t('progress.idle'),
        detail: t('progress.readyHint'),
        icon: CircleCheckFilled,
      }
    case 'scanning':
      if (isProfilingPhase.value) {
        return {
          title: t('progress.profiling'),
          detail: t('progress.profilingHint'),
          icon: Loading,
        }
      }
      if (isPreparing.value) {
        return {
          title: t('progress.preparing'),
          detail: t('progress.preparingHint'),
          icon: Loading,
        }
      }
      if (isWaitingFirstResult.value) {
        return {
          title: t('progress.waitingFirstResult', {
            total: store.progress?.total ?? 0,
          }),
          detail: t('progress.waitingFirstResultHint'),
          icon: Loading,
        }
      }
      return {
        title: t('progress.scanning', {
          done: store.progress?.done ?? 0,
          total: store.progress?.total ?? 0,
          percent: percentage.value,
        }),
        detail: t('progress.remaining', { count: remainingFiles.value }),
        icon: Loading,
      }
    case 'completed':
      return {
        title: t('progress.completed', {
          issues: store.totalIssues,
          files: store.fileReviews.length,
        }),
        detail: t('progress.doneHint'),
        icon: CircleCheckFilled,
      }
    case 'cancelled':
      return {
        title: t('progress.cancelled', { files: store.fileReviews.length }),
        detail: t('progress.cancelHint'),
        icon: WarningFilled,
      }
    case 'error':
      return {
        title: t('progress.error', { message: store.lastError }),
        detail: t('progress.errorHint'),
        icon: CircleCloseFilled,
      }
    default:
      return {
        title: t('progress.idle'),
        detail: t('progress.readyHint'),
        icon: CircleCheckFilled,
      }
  }
})

const isScanning = computed(() => store.status === 'scanning')
</script>

<template>
  <section class="progress-panel" :class="`status-${store.status}`">
    <div class="panel-kicker">{{ t('progress.panelTitle') }}</div>

    <div class="progress-head">
      <div class="progress-main">
        <span class="status-icon" :class="`status-${store.status}`">
          <el-icon class="status-icon-inner">
            <component :is="progressState.icon" />
          </el-icon>
        </span>

        <div class="progress-copy">
          <div class="progress-title">{{ progressState.title }}</div>
          <div class="progress-subtitle">{{ progressState.detail }}</div>
        </div>
      </div>

      <div v-if="store.progress && !isProfilingPhase && !isPreparing && !isWaitingFirstResult" class="progress-meta">
        <span class="meta-pill">
          {{ store.progress.done }}/{{ store.progress.total }}
        </span>
        <span class="meta-pill meta-pill-accent">{{ percentage }}%</span>
      </div>

      <div v-else-if="isWaitingFirstResult" class="progress-meta">
        <span class="meta-pill">
          0/{{ store.progress?.total ?? 0 }}
        </span>
        <span class="meta-pill meta-pill-accent">{{ t('progress.waitingShort') }}</span>
      </div>

      <div v-else-if="isProfilingPhase" class="progress-meta">
        <span class="meta-pill meta-pill-accent">{{ t('progress.profilingShort') }}</span>
      </div>

      <div v-else-if="isPreparing" class="progress-meta">
        <span class="meta-pill meta-pill-accent">{{ t('progress.preparingShort') }}</span>
      </div>

      <el-button
        v-if="isScanning"
        type="warning"
        plain
        size="small"
        class="cancel-btn"
        @click="store.cancelScan()"
      >
        {{ t('scan.cancel') }}
      </el-button>
    </div>

    <div
      class="progress-track"
      :class="{
        'is-profiling': isProfilingPhase,
        'is-preparing': isPreparing,
        'is-waiting': isWaitingFirstResult,
      }"
      aria-hidden="true"
    >
      <div
        class="progress-fill"
        :class="{
          'is-scanning': isScanning,
          'is-profiling': isProfilingPhase,
          'is-preparing': isPreparing,
          'is-waiting': isWaitingFirstResult,
        }"
        :style="{ width: `${barWidth}%` }"
      />
    </div>
  </section>
</template>

<style scoped>
.progress-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 14px 16px 16px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 14px;
  background: linear-gradient(180deg, var(--el-bg-color) 0%, var(--el-fill-color-extra-light) 100%);
}

.panel-kicker {
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--el-text-color-secondary);
}

.progress-head {
  display: flex;
  align-items: flex-start;
  gap: 12px;
}

.progress-main {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  min-width: 0;
  flex: 1;
}

.status-icon {
  flex: 0 0 32px;
  width: 32px;
  height: 32px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-secondary);
  box-shadow: inset 0 0 0 1px var(--el-border-color-lighter);
}

.status-icon.status-scanning {
  background: linear-gradient(180deg, var(--el-color-primary-light-9), var(--el-color-primary-light-8));
  color: var(--el-color-primary);
  animation: icon-pulse 1.5s ease-in-out infinite;
}

.status-icon.status-completed {
  background: linear-gradient(180deg, var(--el-color-success-light-9), var(--el-color-success-light-8));
  color: var(--el-color-success);
}

.status-icon.status-cancelled {
  background: linear-gradient(180deg, var(--el-color-warning-light-9), var(--el-color-warning-light-8));
  color: var(--el-color-warning);
}

.status-icon.status-error {
  background: linear-gradient(180deg, var(--el-color-danger-light-9), var(--el-color-danger-light-8));
  color: var(--el-color-danger);
}

.status-icon-inner {
  font-size: 18px;
}

.progress-copy {
  min-width: 0;
  flex: 1;
}

.progress-title {
  font-size: 14px;
  font-weight: 600;
  line-height: 1.45;
  color: var(--el-text-color-primary);
  word-break: break-word;
}

.progress-subtitle {
  margin-top: 4px;
  font-size: 12px;
  line-height: 1.45;
  color: var(--el-text-color-secondary);
  word-break: break-word;
}

.progress-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
  white-space: nowrap;
}

.meta-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 28px;
  padding: 0 10px;
  border-radius: 999px;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-secondary);
  font-size: 12px;
  font-weight: 600;
}

.meta-pill-accent {
  background: linear-gradient(180deg, var(--el-color-primary-light-9), var(--el-color-primary-light-8));
  color: var(--el-color-primary);
}

.cancel-btn {
  flex-shrink: 0;
}

.progress-track {
  position: relative;
  height: 10px;
  border-radius: 999px;
  background: linear-gradient(180deg, var(--el-fill-color-lighter), var(--el-fill-color));
  overflow: hidden;
  box-shadow: inset 0 1px 2px rgba(0, 0, 0, 0.06);
}

.progress-track.is-profiling::after {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(90deg, transparent 0%, rgba(64, 158, 255, 0.1) 50%, transparent 100%);
  animation: preparing-track 1.6s linear infinite;
}

.progress-track.is-preparing::after {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(90deg, transparent 0%, rgba(64, 158, 255, 0.08) 50%, transparent 100%);
  animation: preparing-track 1.8s linear infinite;
}

.progress-track.is-waiting::after {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(90deg, transparent 0%, rgba(124, 58, 237, 0.1) 50%, transparent 100%);
  animation: preparing-track 1.4s linear infinite;
}

.progress-fill {
  position: absolute;
  inset: 0 auto 0 0;
  border-radius: inherit;
  background: linear-gradient(90deg, var(--el-color-primary), #7c3aed);
  box-shadow: 0 0 18px rgba(64, 158, 255, 0.28);
  transition: width 0.35s ease;
  overflow: hidden;
}

.progress-fill.is-scanning::after {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(90deg, transparent 0%, rgba(255, 255, 255, 0.32) 50%, transparent 100%);
  transform: translateX(-100%);
  animation: sheen 1.6s linear infinite;
}

.progress-fill.is-profiling {
  animation: profiling-bar 1.3s ease-in-out infinite alternate;
}

.progress-fill.is-preparing {
  animation: preparing-bar 1.4s ease-in-out infinite alternate;
}

.progress-fill.is-waiting {
  animation: waiting-bar 1.2s ease-in-out infinite alternate;
}

.progress-panel.status-completed .progress-fill {
  background: linear-gradient(90deg, var(--el-color-success), #22c55e);
}

.progress-panel.status-cancelled .progress-fill {
  background: linear-gradient(90deg, var(--el-color-warning), #f59e0b);
}

.progress-panel.status-error .progress-fill {
  background: linear-gradient(90deg, var(--el-color-danger), #ef4444);
}

@keyframes icon-pulse {
  0%,
  100% {
    transform: scale(1);
  }
  50% {
    transform: scale(1.04);
  }
}

@keyframes sheen {
  to {
    transform: translateX(100%);
  }
}

@keyframes preparing-track {
  to {
    transform: translateX(100%);
  }
}

@keyframes profiling-bar {
  0% {
    transform: translateX(-8%);
  }
  100% {
    transform: translateX(8%);
  }
}

@keyframes preparing-bar {
  0% {
    transform: translateX(-6%);
  }
  100% {
    transform: translateX(12%);
  }
}

@keyframes waiting-bar {
  0% {
    transform: translateX(-4%);
  }
  100% {
    transform: translateX(10%);
  }
}
</style>
