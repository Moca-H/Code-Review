<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { useScanStore } from '@/store/scanStore'
import type { Language } from '@/types/review'

const { locale, t } = useI18n()
const store = useScanStore()

function setLang(lang: Language): void {
  locale.value = lang
  store.language = lang
  localStorage.setItem('locale', lang)
}

function onLanguageUpdate(value: string | number | boolean | undefined): void {
  setLang(value as Language)
}
</script>

<template>
  <el-radio-group
    :model-value="locale"
    size="small"
    @update:model-value="onLanguageUpdate"
  >
    <el-radio-button value="zh">{{ t('language.zh') }}</el-radio-button>
    <el-radio-button value="en">{{ t('language.en') }}</el-radio-button>
  </el-radio-group>
</template>
