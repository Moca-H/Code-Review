<script setup lang="ts">
import { computed } from 'vue'
import { useScanStore } from '@/store/scanStore'
import { usePyApi } from '@/composables/usePyApi'
import { useI18n } from 'vue-i18n'
import { Document, Folder } from '@element-plus/icons-vue'

const store = useScanStore()
const { isReady } = usePyApi()
const { t } = useI18n()

const isFileMode = computed(() => store.scanMode === 'file')
const targetPlaceholder = computed(() =>
  isFileMode.value ? t('folderPicker.filePlaceholder') : t('folderPicker.folderPlaceholder')
)
const buttonLabel = computed(() =>
  isFileMode.value ? t('folderPicker.chooseFile') : t('folderPicker.chooseFolder')
)
const buttonIcon = computed(() => (isFileMode.value ? Document : Folder))

function pickTarget(): void {
  if (isFileMode.value) {
    void store.pickFile()
    return
  }
  void store.pickFolder()
}
</script>

<template>
  <el-input
    :model-value="store.targetDisplay"
    :placeholder="targetPlaceholder"
    readonly
  >
    <template #append>
      <el-button
        :icon="buttonIcon"
        :disabled="!isReady"
        @click="pickTarget()"
      >
        {{ buttonLabel }}
      </el-button>
    </template>
  </el-input>
</template>

