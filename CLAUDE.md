# Code Review Agent — Claude 协作指南

## 项目目标

AI 代码审查桌面应用,BYOK 模式。**用户选一个文件夹 → 选模型 → 配置排除规则 → 后端遍历并发跑 LLM → 前端实时显示按文件分组的评论。**

审查维度: 通用代码质量 / 安全漏洞 / Bug、逻辑错误 / 项目专属规则。

## 架构

```
PyWebView Host (Python 主进程)
  ├── Main Thread: GUI loop (不能阻塞!)
  └── Worker Thread (start_scan 启动):
        scanner.iter_code_files (os.walk + gitignore exclude + 扩展名白名单)
            ↓
        engine.scan_project (ThreadPoolExecutor 5 worker 并发)
            ↓ 每文件调 LLM
        get_llm + invoke + PydanticOutputParser
            ↓ on_file_done 回调
        Api._emit (evaluate_js → CustomEvent('py:scan:*'))
            ↓
Vue 3 SPA (Vite dev / pywebview 内置 HTTP)
  ├── window.pywebview.api.* 调 Python (start_scan / select_folder / ...)
  └── useEventBus 监听 py:scan:* 事件 → 更新 scanStore (pinia)
        ↓
  组件树: FolderPicker / ModelConfig / ExcludePatternsEditor / ScanProgress / CommentList
```

## 关键约定

### 后端

- 包管理: **uv** (`uv sync` / `uv run`)
- LLM 调用: 统一走 `core/llm.py` 的 `get_llm()`,**不要直接 import litellm**
- LLM 响应解析: 用 `engine._extract_text()` 处理 content blocks(Claude extended thinking、DeepSeek V4 等 reasoning 模型返回的不是纯字符串)
- Schema: `core/schemas.py` 是真理来源,前端 `types/review.ts` 必须保持同步
- API key: 通过 `keyring` 库存系统 keychain(Windows Credential Manager),**不写 .env**
- 默认排除规则、provider preset、文件扩展名白名单: 全部在 `core/providers.py`
- 长任务: agent 逻辑必须跑在 worker thread,**不能在 PyWebView 主线程**
- 流式输出: 用 `api._emit("event_name", payload)` 推 `py:<event_name>` CustomEvent

### 前端

- 包管理: npm 或 pnpm
- 调 Python: 必须用 `composables/usePyApi.ts` 的 `callApi()`,内部会等 `pywebviewready`
- 监听 Python 推送: 用 `composables/useEventBus.ts` 的 `useEventBus<T>(event, handler)`
- 状态管理: 集中在 `store/scanStore.ts` (pinia),组件直接 import 用
- Schema 镜像: `types/review.ts` 必须跟 Python pydantic 保持一致
- 不要用 `file://` 加载,要么 Vite dev server (端口 5173) 要么 PyWebView 内置 HTTP

### PyWebView 集成要点

- `api.py` 的 `Api` class 暴露给前端,方法名不以 `_` 开头才会暴露
- 入参 / 返回值只能是基础类型 (int/str/dict/list/bool)
- `Api._emit()` 通过 `window.evaluate_js(...)` 把 JS 注入前端,触发 CustomEvent
- Cancel: 用 `threading.Event()`,worker 每次循环检查。已运行的 LLM 调用不会被中断(ThreadPoolExecutor 限制)
- API key fallback 链: `config.api_key` > keyring > 环境变量

## 依赖版本固定原因

- `litellm >= 1.82.6, < 2.0.0`: 跳过 2026/03 PyPI 供应链事件中的恶意版本 1.82.7 / 1.82.8
- `pywebview >= 6.0`: 用上 `Window.state` 状态同步、新版 FileDialog API
- `pathspec >= 0.12`: GitIgnoreSpec 类 + `check_*()` API + 性能后端

## Roadmap

| Phase | 任务 | 状态 |
|---|---|---|
| A | 后端核心: providers / schemas / prompts / scanner / engine / cli | ✅ |
| B | PyWebView 集成: api.py + app.py | ✅ |
| C | 前端单页 UI: 5 组件 + scanStore + useEventBus + App.vue | ✅ |
| V2 | 项目概览阶段(扫前先送目录树+README 让模型给项目特征作 context) | 待办 |
| V2 | 评论导出 markdown / JSON | 待办 |
| V3 | 自定义 provider preset 持久化(JSON 文件) | 待办 |
| V3 | 历史扫描记录 + diff 对比 | 待办 |
| V3 | 单文件依赖图分析,review 时把上游函数定义送给模型 | 待办 |
| V4 | Apply mode: 让模型生成 patch,用户审完一键应用 | 待办 |
| V4 | PyInstaller / Nuitka 打包 exe | 待办 |

## 用户偏好

- Windows 环境,bash shell (Git Bash) 或 PowerShell
- 熟 Vue / 前端,Python 后端为辅
- 中文沟通

## 不要做的事

- 不要直接 import litellm,统一走 `core/llm.py`
- 不要在主线程做长任务,会冻 PyWebView GUI
- 不要把 API key 写进 .env 或代码,用 keyring
- 不要把 litellm 升到 2.x (可能 breaking)
- 不要在 PyWebView 集成后用 `file://` 协议加载前端
- 不要在 `engine._review_one_file` 里捕获 KeyboardInterrupt 或 SystemExit (要让它逃出去)
- 改后端 `schemas.py` 时,**必须**同步更新前端 `types/review.ts`
