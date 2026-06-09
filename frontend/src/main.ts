import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { createI18n } from 'vue-i18n'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import App from './App.vue'
import zh from './locales/zh'
import en from './locales/en'
import './style.css'

const savedLocale = localStorage.getItem('locale') === 'en' ? 'en' : 'zh'

const i18n = createI18n({
  legacy: false,
  locale: savedLocale,
  fallbackLocale: 'en',
  messages: { zh, en },
})

const app = createApp(App)
app.use(createPinia())
app.use(i18n)
app.use(ElementPlus)
app.mount('#app')
