<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useScanStore } from '@/store/scanStore'
import { usePyApi } from '@/composables/usePyApi'

const store = useScanStore()
const { isReady } = usePyApi()
const { t } = useI18n()

const requiresBaseUrl = computed(() => store.currentProvider?.requires_base_url ?? false)
const modelOptions = computed(() => store.currentProvider?.models ?? [])

interface AutoCompleteItem {
  value: string
}

function fetchModelSuggestions(
  _q: string,
  cb: (results: AutoCompleteItem[]) => void
): void {
  cb(modelOptions.value.map((m) => ({ value: m })))
}

// 用户切换 provider 时,重置模型/key/baseURL 字段并尝试读取已存的 key
watch(
  () => store.providerId,
  async () => {
    store.modelName = store.currentProvider?.models?.[0] ?? ''
    store.apiBase = ''
    store.apiKey = ''
    if (isReady.value) await store.loadStoredApiKey()
  }
)

// 初次挂载时(仅 PyWebView 模式)加载当前 provider 的存储 key
onMounted(() => {
  if (isReady.value) store.loadStoredApiKey()
})

// 若 PyWebView 是延后 ready 的(pywebviewready 事件晚于 mount),补一次
watch(isReady, (ready) => {
  if (ready) store.loadStoredApiKey()
})

const advancedOpen = ref<string[]>([])
</script>

<template>
  <el-form label-width="100px" label-position="left" size="default">
    <el-form-item :label="t('modelConfig.provider')">
      <el-select v-model="store.providerId" style="width: 100%">
        <el-option
          v-for="p in store.providers"
          :key="p.id"
          :value="p.id"
          :label="p.label"
        />
      </el-select>
    </el-form-item>

    <el-form-item :label="t('modelConfig.model')">
      <el-autocomplete
        v-model="store.modelName"
        :fetch-suggestions="fetchModelSuggestions"
        :placeholder="t('modelConfig.modelPlaceholder')"
        style="width: 100%"
        clearable
      />
    </el-form-item>

    <el-form-item v-if="requiresBaseUrl" :label="t('modelConfig.baseUrl')">
      <el-input
        v-model="store.apiBase"
        :placeholder="t('modelConfig.baseUrlPlaceholder')"
      />
    </el-form-item>

    <el-form-item :label="t('modelConfig.apiKey')">
      <el-input
        v-model="store.apiKey"
        type="password"
        show-password
        :placeholder="t('modelConfig.apiKeyPlaceholder')"
      />
    </el-form-item>

    <el-form-item label=" ">
      <el-checkbox v-model="store.rememberApiKey">
        {{ t('modelConfig.rememberKey') }}
      </el-checkbox>
    </el-form-item>

    <el-form-item :label="t('modelConfig.concurrency')">
      <el-input-number
        v-model="store.concurrency"
        :min="1"
        :max="20"
        style="width: 140px"
      />
    </el-form-item>

    <el-collapse v-model="advancedOpen" class="advanced">
      <el-collapse-item name="advanced" :title="t('modelConfig.advancedToggle')">
        <div class="advanced-row">
          <div class="advanced-head">
            <span class="advanced-label">{{ t('modelConfig.enableProfiling') }}</span>
            <el-switch v-model="store.enableProfiling" />
          </div>
          <div class="advanced-hint">{{ t('modelConfig.enableProfilingHint') }}</div>
        </div>

        <div class="advanced-row">
          <div class="advanced-head">
            <span class="advanced-label">{{ t('modelConfig.deepMode') }}</span>
            <el-switch v-model="store.deepMode" />
          </div>
          <div class="advanced-hint">{{ t('modelConfig.deepModeHint') }}</div>
        </div>

        <div v-if="store.deepMode" class="advanced-row">
          <div class="advanced-head">
            <span class="advanced-label">{{ t('modelConfig.maxAgentSteps') }}</span>
            <el-input-number
              v-model="store.maxAgentSteps"
              :min="3"
              :max="30"
              size="small"
              controls-position="right"
              style="width: 110px"
            />
          </div>
          <div class="advanced-hint">{{ t('modelConfig.maxAgentStepsHint') }}</div>
        </div>
      </el-collapse-item>
    </el-collapse>
  </el-form>
</template>

<style scoped>
.advanced {
  margin-top: 8px;
  border-top: 1px solid var(--el-border-color-lighter);
}
.advanced :deep(.el-collapse-item__header) {
  font-size: 13px;
  color: var(--el-text-color-secondary);
  height: 40px;
  line-height: 40px;
  border-bottom: none;
}
.advanced :deep(.el-collapse-item__wrap) {
  border-bottom: none;
}
.advanced :deep(.el-collapse-item__content) {
  padding: 4px 4px 8px;
}
.advanced-row {
  padding: 8px 0;
}
.advanced-row + .advanced-row {
  border-top: 1px dashed var(--el-border-color-lighter);
}
.advanced-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 28px;
}
.advanced-label {
  font-size: 13px;
  color: var(--el-text-color-primary);
}
.advanced-hint {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  line-height: 1.5;
  margin-top: 6px;
  padding-right: 4px;
}
</style>
