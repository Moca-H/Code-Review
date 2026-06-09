# Reviewer Frontend

Vue 3 + TypeScript + Element Plus + Vite 前端 SPA，通过 PyWebView 桥接层与 Python 后端通信，提供代码审查的完整交互界面。

## 技术栈

- **Vue 3** — Composition API + `<script setup>`
- **TypeScript** — 严格类型
- **Element Plus** — UI 组件库
- **Pinia** — 状态管理
- **vue-i18n** — 国际化 (中文 / English)
- **diff2html** — 代码 diff 渲染
- **Vite 6** — 构建工具

## 安装

```bash
npm install
# 或 pnpm install
```

## 开发

```bash
npm run dev
# 浏览器打开 http://localhost:5173
```

浏览器模式下右上角会显示 "Browser mode" — 这是预期的，说明 PyWebView 还没连。在 PyWebView 容器里加载时，标签会变成 "PyWebView API ready"。

## 构建

```bash
npm run build
# 产物在 dist/
```

## 类型检查

```bash
npm run type-check
```

## 项目结构

```
src/
├── App.vue                           主页面 (左右分栏布局)
├── main.ts                           应用入口
├── style.css                         全局样式
│
├── components/
│   ├── FolderPicker.vue              文件夹选择器 (调 pywebview selectFolder)
│   ├── ModelConfig.vue               Provider / 模型 / API Key 配置面板
│   ├── ExcludePatternsEditor.vue     排除规则编辑器 (gitignore 格式)
│   ├── ScanProgress.vue              扫描进度条 + 状态信息
│   ├── CommentList.vue               审查结果列表 (按文件分组)
│   ├── ProjectProfileCard.vue        项目概览卡片
│   ├── FixPreviewDialog.vue          修复预览弹窗 (diff 视图)
│   └── LanguageSwitch.vue            语言切换按钮
│
├── composables/
│   ├── usePyApi.ts                   PyWebView 桥接，等 pywebviewready 后放行 API 调用
│   └── useEventBus.ts                事件总线，监听 Python 推送的 py:scan:* 事件
│
├── store/
│   └── scanStore.ts                  Pinia store，集中管理扫描状态 / 结果 / 配置
│
├── types/
│   └── review.ts                     TypeScript 类型定义 (镜像后端 Pydantic schema)
│
└── locales/
    ├── zh.ts                         中文翻译
    └── en.ts                         English translations
```

## 关键模块

### usePyApi — PyWebView 桥接

调用 Python 后端的统一入口。内部会等 `pywebviewready` 事件后再放行所有 API 调用，浏览器模式下提供 fallback。

```ts
import { callApi } from '@/composables/usePyApi'
const result = await callApi('startScan', config)
```

### useEventBus — 事件总线

监听 Python 通过 `evaluate_js` 推送的 CustomEvent，用于实时接收扫描进度和结果。

```ts
import { useEventBus } from '@/composables/useEventBus'
useEventBus('py:scan:file_done', (payload) => { ... })
```

### scanStore — 状态管理

Pinia store，集中管理扫描状态、结果、配置。组件直接 import 使用。

## 与后端的约定

- **调 Python** 必须用 `composables/usePyApi.ts` 的 `callApi()`
- **监听推送** 用 `composables/useEventBus.ts` 的 `useEventBus<T>(event, handler)`
- **类型同步** — `types/review.ts` 必须跟后端 `core/schemas.py` 保持一致，改后端时记得同步
- **不要用 `file://` 加载**，要么 Vite dev server (端口 5173) 要么 PyWebView 内置 HTTP
