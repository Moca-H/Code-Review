# Reviewer Backend

Python 后端 + 扫描引擎。负责目录遍历、并发 LLM 调用、结果解析，以及通过 PyWebView 桥接层向前端实时推送扫描进度。

## 技术栈

- **Python** 3.13+
- **LLM 调用** — langchain-litellm + litellm（统一走 `core/llm.py` 的 `get_llm()`）
- **Schema** — Pydantic v2（`core/schemas.py` 是类型真理来源）
- **目录遍历** — pathspec（gitignore 格式排除）
- **并发** — ThreadPoolExecutor（默认 5 workers）
- **桌面壳** — PyWebView 6+
- **密钥管理** — keyring（系统 keychain）
- **包管理** — uv

## 安装

```bash
uv sync
```

加新依赖后重新 `uv sync` 即可。

## 模块说明

```
src/reviewer/
├── core/
│   ├── llm.py           # litellm 封装，统一调用入口（不要直接 import litellm）
│   ├── providers.py     # 内置 provider preset + 默认排除规则 + 文件类型白名单
│   ├── prompts.py       # 单文件审查 prompt 模板
│   ├── schemas.py       # ReviewComment / ReviewResult / FileReview / ScanJobConfig
│   ├── scanner.py       # 目录遍历 + pathspec gitignore 排除 + 大小过滤
│   ├── engine.py        # ThreadPoolExecutor 并发 review，流式回调
│   ├── agent.py         # LangGraph agent 逻辑
│   ├── planner.py       # 扫描计划生成
│   ├── fixes.py         # 修复建议生成
│   └── tools.py         # agent 工具定义
├── rules/
│   └── default.md       # 默认审查规则 (安全 / Bug / 代码质量 / 风格)
├── api.py               # PyWebView API 桥接层 (暴露给前端的接口)
├── app.py               # PyWebView 应用入口
└── cli.py               # 命令行入口
```

## CLI 使用

### 基本扫描

```bash
# 设 API key (PowerShell)
$env:DEEPSEEK_API_KEY="sk-..."

# 扫一个项目目录
uv run python -m reviewer.cli scan ./src --model deepseek/deepseek-v4-flash

# 扫其他目录
uv run python -m reviewer.cli scan D:\path\to\project --model deepseek/deepseek-v4-flash
```

### 输出说明

| 符号 | 含义 |
|---|---|
| `✓ file.py` | 该文件无问题 |
| `! file.py (3 comments)` | 有 warning 级评论，展开显示 `L<行号> [严重程度/类别] 消息` |
| `✗ file.py (error)` | 该文件 review 失败（网络/解析错误等） |
| `· file.py (skipped: too_large)` | 文件超过 100KB 被跳过 |

最后输出汇总：总文件数 / 已审 / 跳过 / 出错 / issues 数。

### 完整参数

```bash
uv run python -m reviewer.cli scan ROOT \
    --model MODEL_ID \
    [--api-key KEY] \
    [--api-base URL] \
    [--exclude-file path/to/excludes.txt]  # gitignore 格式，默认用内置
    [--rules path/to/rules.md]             # 项目专属规则，默认用 rules/default.md
    [--concurrency 5]                      # 并行 worker 数
```

### 切换 Provider

| Provider | model 字符串示例 | 环境变量 |
|---|---|---|
| Anthropic | `anthropic/claude-sonnet-4-6` | `ANTHROPIC_API_KEY` |
| OpenAI | `openai/gpt-5.5` / `openai/gpt-5.5-pro` | `OPENAI_API_KEY` |
| DeepSeek | `deepseek/deepseek-v4-flash` / `deepseek/deepseek-v4-pro` | `DEEPSEEK_API_KEY` |
| 阿里云百炼 / Qwen | `dashscope/qwen3.7-max` / `dashscope/qwen3-coder-next` | `DASHSCOPE_API_KEY` |
| Moonshot / Kimi | `moonshot/kimi-k2.6` | `MOONSHOT_API_KEY` |
| 火山方舟 / Doubao | `volcengine/doubao-seed-2-0-pro-260215` | `VOLCENGINE_API_KEY` |
| MiniMax | `minimax/MiniMax-M2.7` | `MINIMAX_API_KEY` |
| Gemini | `gemini/gemini-3-pro` | `GEMINI_API_KEY` |
| OpenRouter | `openrouter/openai/gpt-5.5` | `OPENROUTER_API_KEY` |
| Ollama (本地) | `ollama/qwen3-coder-next` | 无 |
| 自定义 OpenAI 兼容 | `openai/<model-name>` + `--api-base https://...` | `--api-key` 传 |

## PyWebView 桌面应用

```bash
# 开发模式 (加载 Vite dev server)
uv run reviewer-app --dev

# 生产模式 (加载 frontend/dist/index.html)
uv run reviewer-app
```

`api.py` 的 `Api` 类暴露给前端，方法名不以 `_` 开头才会被前端调用。入参/返回值只能是基础类型。

## 开发

```bash
# 运行测试
uv run pytest

# 类型检查
uv run mypy src/

# 代码格式化
uv run ruff check src/
uv run ruff format src/
```

## 关键约定

- **不要直接 import litellm**，统一走 `core/llm.py`
- **不要在主线程做长任务**，会冻 PyWebView GUI
- **不要把 API Key 写进 .env 或代码**，用 keyring
- **改 `schemas.py` 时必须同步更新**前端 `types/review.ts`
- LLM 响应解析用 `engine._extract_text()`，处理 extended thinking 等非纯字符串 content blocks
- 流式输出用 `api._emit("event_name", payload)` 推送 CustomEvent
- API Key fallback 链：`config.api_key` > keyring > 环境变量
