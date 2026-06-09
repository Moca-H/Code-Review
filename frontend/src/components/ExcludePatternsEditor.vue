<script setup lang="ts">
import { onMounted, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useScanStore } from '@/store/scanStore'
import { usePyApi } from '@/composables/usePyApi'

const store = useScanStore()
const { isReady } = usePyApi()
const { t } = useI18n()

onMounted(() => {
  if (isReady.value) store.loadDefaultExcludes()
})

// 若 PyWebView 是延后 ready 的(pywebviewready 事件晚于 mount),补一次
watch(isReady, (ready) => {
  if (ready) store.loadDefaultExcludes()
})
</script>

<template>
  <div>
    <el-input
      v-model="store.excludePatterns"
      type="textarea"
      :rows="7"
      :placeholder="t('exclude.placeholder')"
      resize="vertical"
      class="patterns-textarea"
    />
    <div class="hint">{{ t('exclude.hint') }}</div>
  </div>
</template>

<style scoped>
.patterns-textarea :deep(textarea) {
  font-family: ui-monospace, 'Cascadia Code', Consolas, monospace;
  font-size: 12px;
  line-height: 1.5;
}
.hint {
  margin-top: 6px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
</style>
