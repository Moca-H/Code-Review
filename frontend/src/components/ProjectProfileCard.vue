<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useScanStore } from '@/store/scanStore'

const store = useScanStore()
const { t } = useI18n()

const active = ref<string[]>([])

const visible = computed(() => store.isProfiling || !!store.projectProfile)
const profile = computed(() => store.projectProfile)

watch(
  () => [store.isProfiling, store.projectProfile?.error] as const,
  ([profiling, error]) => {
    if (profiling || error) {
      active.value = ['profile']
    }
  },
  { immediate: true }
)

const plannerMeta = computed(() => {
  const p = profile.value
  if (!p?.model_used) return ''
  return t('results.profilePlannerMeta', {
    model: p.model_used,
    ms: p.elapsed_ms ?? 0,
  })
})

const sections = computed(() => {
  const p = profile.value
  if (!p || p.error) return []
  return [
    {
      title: t('results.profileConventions'),
      items: p.conventions,
    },
    {
      title: t('results.profileFocusAreas'),
      items: p.focus_areas,
    },
    {
      title: t('results.profileSkipPatterns'),
      items: p.skip_patterns,
    },
  ].filter((section) => section.items.length > 0)
})
</script>

<template>
  <el-collapse v-if="visible" v-model="active" class="profile-collapse">
    <el-collapse-item name="profile">
      <template #title>
        <div class="profile-header">
          <strong>{{ t('results.profileTitle') }}</strong>
          <div class="profile-header-right">
            <span v-if="plannerMeta" class="profile-meta">{{ plannerMeta }}</span>
            <el-tag v-if="store.isProfiling" size="small" type="info" effect="plain">
              {{ t('progress.profilingShort') }}
            </el-tag>
          </div>
        </div>
      </template>

      <div v-if="store.isProfiling && !profile" class="profile-loading">
        <el-skeleton animated :rows="4" />
      </div>

      <div v-else-if="profile?.error" class="profile-error">
        {{ t('results.profileError', { error: profile.error }) }}
      </div>

      <div v-else-if="profile" class="profile-body">
        <div v-if="profile.tech_stack" class="profile-block">
          <div class="profile-label">{{ t('results.profileStack') }}</div>
          <div class="profile-text">{{ profile.tech_stack }}</div>
        </div>

        <div v-if="profile.architecture" class="profile-block">
          <div class="profile-label">{{ t('results.profileArchitecture') }}</div>
          <div class="profile-text">{{ profile.architecture }}</div>
        </div>

        <div v-for="section in sections" :key="section.title" class="profile-block">
          <div class="profile-label">{{ section.title }}</div>
          <ul class="profile-list">
            <li v-for="item in section.items" :key="item">{{ item }}</li>
          </ul>
        </div>
      </div>

      <div v-else class="profile-empty">
        {{ t('results.profileEmpty') }}
      </div>
    </el-collapse-item>
  </el-collapse>
</template>

<style scoped>
.profile-collapse {
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  overflow: hidden;
}
.profile-collapse :deep(.el-collapse-item__header) {
  min-height: 42px;
  line-height: 42px;
  padding: 0 14px;
  border-bottom: none;
  background: var(--el-bg-color);
}
.profile-collapse :deep(.el-collapse-item__wrap) {
  border-bottom: none;
  background: var(--el-bg-color);
}
.profile-collapse :deep(.el-collapse-item__content) {
  padding: 0 14px 14px;
}
.profile-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  width: 100%;
}
.profile-header-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}
.profile-meta {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.profile-loading,
.profile-empty,
.profile-error {
  font-size: 13px;
}
.profile-empty {
  color: var(--el-text-color-secondary);
}
.profile-error {
  color: var(--el-color-danger);
}
.profile-body {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.profile-block {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.profile-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--el-text-color-secondary);
}
.profile-text {
  font-size: 13px;
  line-height: 1.55;
  color: var(--el-text-color-primary);
}
.profile-list {
  margin: 0;
  padding-left: 18px;
  color: var(--el-text-color-primary);
}
.profile-list li {
  font-size: 13px;
  line-height: 1.55;
}
</style>
