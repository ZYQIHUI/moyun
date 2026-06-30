# 墨韵 Coding Agent

一个面向真实工程代码任务的轻量级 Coding Agent 系统，支持 CLI、Web GUI 和**桌面应用**三种模式运行。基于 FastAPI + Vue 3 + Tauri 构建，接入 DashScope 兼容的大模型 API，具备代码读写、Shell 执行、Git Diff、Token/Cache 监控、会话管理和工具调用可视化等能力。前端采用水墨画风格 UI 设计。Python 后端可打包为独立可执行文件，配合 Tauri 壳发布为 Windows 桌面应用。

## 系统架构

```
┌─────────────────────────────────────────────────────────────┐
│                    桌面壳 (Tauri / Rust)                      │
│  启动 → 找空闲端口 → 拉起后端侧车 → 健康检查 → 开窗口          │
│  main.rs ─ 生命周期管理 ─ 进程树清理                          │
└──────────────────────────┬──────────────────────────────────┘
                           │ spawns & waits
┌──────────────────────────┴──────────────────────────────────┐
│                后端侧车 (Python / PyInstaller)                │
│  server-x86_64-pc-windows-msvc.exe                          │
│  ┌──────────────────────────────────────────────────────┐   │
│  │                  前端 (Vue 3)                          │   │
│  │  水墨画 UI ─ 聊天面板 / 工具卡片 / 统计面板 / 配置弹窗  │   │
│  │  WebSocket 实时推送 ─ 思考过程 / 工具调用 / Token 统计   │   │
│  └──────────────────────┬───────────────────────────────┘   │
│                         │ REST API + WebSocket              │
│  ┌──────────────────────┴───────────────────────────────┐   │
│  │                后端 (FastAPI)                          │   │
│  │  AgentRunner ─ 后台线程执行 ─ 事件广播                  │   │
│  │  REST API ─ 配置 / 会话 / 项目管理 / 目录浏览           │   │
│  └──────────────────────┬───────────────────────────────┘   │
└──────────────────────────┼──────────────────────────────────┘
                           │
┌──────────────────────────┴──────────────────────────────────┐
│                  核心 Agent (core/)                           │
│  MoyunAgent ─ 工具调用循环 ─ 上下文压缩 ─ 子 Agent 委托        │
│  DashScopeModelClient ─ OpenAI 协议 ─ Token/Cache 统计       │
│  WorkspaceContext ─ Git 快照 ─ AGENTS.md 指令                 │
│  SessionStore ─ JSON 持久化                                   │
│                                                              │
│  工具集:                                                      │
│  Glob | Read | Grep | Write | Edit | Bash | GitDiff          │
│  WebFetch | WebSearch | TodoWrite | Agent (子 Agent)          │
└─────────────────────────────────────────────────────────────┘
```

## 目录结构

```
MoyunAgent/
├── Moyun/                  # 源码目录
│   ├── start.py            #   统一启动入口（同时拉起 server + web）
│   ├── cli.py              #   CLI 命令行入口
│   ├── core/               #   核心 Agent 模块
│   │   ├── agent.py        #     Agent 主循环、工具注册与执行、解析器、上下文压缩
│   │   ├── model_client.py #     模型客户端（Token/Cache 统计）
│   │   ├── session.py      #     会话持久化（JSON 文件存储）
│   │   ├── workspace.py    #     工作区上下文：Git 快照、AGENTS.md、环境信息
│   │   ├── config.py       #     全局配置与常量
│   │   ├── cli.py          #     CLI 参数解析与交互逻辑
│   │   ├── utils.py        #     工具函数（截断、环境变量初始化）
│   │   └── welcome.py      #     CLI 欢迎界面渲染
│   ├── server/             #   FastAPI 后端
│   │   ├── main.py         #     应用入口、路由注册、WebSocket、Agent 初始化
│   │   ├── api.py          #     REST API 端点（配置、会话、项目、目录浏览）
│   │   ├── runner.py       #     Agent 后台任务执行器（线程 + 事件广播）
│   │   ├── ws.py           #     WebSocket 连接管理器
│   │   └── requirements.txt#     Python 依赖
│   ├── web/                #   Vue 3 前端（水墨画风格 UI）
│   │   ├── src/
│   │   │   ├── components/ #     ChatPanel, ToolCallCard, StatsPanel, PlanPanel 等
│   │   │   ├── stores/     #     Pinia 状态管理（chat, agent, config, stats）
│   │   │   ├── composables/ #    WebSocket 组合式函数
│   │   │   └── styles/     #     全局水墨画 CSS
│   │   └── dist/           #     前端生产构建输出（npm run build）
│   ├── src-tauri/          #   Tauri 桌面壳源码（Rust）
│   │   ├── Cargo.toml      #     Rust 依赖
│   │   ├── src/main.rs     #     桌面入口：端口探测 → 启动侧车 → 开窗
│   │   ├── splash.html     #     启动屏
│   │   ├── capabilities/   #     Tauri 权限声明
│   │   └── sidecar/        #     侧车占位（构建时填充）
│   ├── .env                #   环境变量（API Key 等）
│   └── .moyun-agent/       #   会话数据目录
│       └── sessions/       #     JSON 会话文件
│
└── tauri/                  # 桌面端构建产物
    ├── debug/              #   debug 构建（moyun-coding-agent.exe + sidecar）
    └── release/            #   release 构建（含 deps/、build/、.fingerprint/）
```

## 技术栈

| 层级 | 技术 |
|------|------|
| 桌面壳 | Tauri 2, Rust, WebView2 |
| 后端打包 | PyInstaller (侧车可执行文件) |
| 后端框架 | FastAPI, Uvicorn, WebSocket |
| 前端框架 | Vue 3, Vite, Element Plus, Pinia |
| UI 风格 | 水墨画（Ink-wash）：宣纸底色、墨色系、印章元素、楷体标题 |
| 模型接口 | DashScope 兼容 API（OpenAI 协议），支持多模型切换 |
| 字体 | Noto Serif SC（思源宋体）、Noto Sans SC（思源黑体） |
| 语言 | Python 3.11+, Node.js 18+, Rust 2021 |

## 快速开始

### 1. 安装依赖

```bash
# 后端
pip install -r server/requirements.txt

# 前端
cd web && npm install && cd ..
```

### 2. 配置环境变量

在项目根目录创建 `.env` 文件：

```env
DASHSCOPE_API_KEY="your-api-key-here"
```

### 3. 启动项目

```bash
# 开发模式：同时启动后端(8000) + 前端开发服务器(3000)
python start.py

# 生产模式：构建前端静态文件，仅启动后端(8000)
python start.py --prod

# 仅启动后端
python start.py --no-web
```

启动后访问：
- 开发模式：http://localhost:3000 （前端热更新、后端自动重载）
- 生产模式：http://localhost:8000

### 4. CLI 模式

```bash
# 交互式对话
python cli.py

# 单次提问
python cli.py "解释当前项目的主要入口文件"

# 指定工作目录和模型
python cli.py --cwd /path/to/project --model qwen-plus

# 恢复上次会话
python cli.py --resume latest
```

CLI 内置命令：`/help`、`/memory`、`/session`、`/reset`、`/exit`

### 5. 构建桌面应用

桌面端由三层组成，改不同层重新编译的范围不同：

| 改动范围 | 重建内容 | 说明 |
|----------|----------|------|
| **前端 UI**（`web/src/`） | `npm run build` + `cargo tauri build` | 修改界面、样式、交互 |
| **Rust 壳**（`src-tauri/`） | `cargo tauri build` | 修改窗口行为、生命周期 |
| **Python 后端**（`server/`, `core/`） | PyInstaller 打包侧车 + `cargo tauri build` | 修改业务逻辑 |

构建步骤：

```bash
# 1. 构建前端静态文件
cd web && npm run build && cd ..

# 2. 打包 Python 后端为可执行文件（侧车）
cd server
pip install -r requirements.txt pyinstaller
pyinstaller --onefile --name server-x86_64-pc-windows-msvc main.py
cp dist/server-x86_64-pc-windows-msvc.exe ../src-tauri/sidecar/
cd ..

# 3. 构建 Tauri 桌面应用（输出到 ../tauri/release/）
cd src-tauri && cargo tauri build
```

构建产物说明：

```
tauri/release/
├── moyun-coding-agent.exe           # 桌面主程序 (~11 MB)
├── server-x86_64-pc-windows-msvc.exe # Python 后端侧车 (~114 MB)
├── splash.html                      # 启动屏
├── .env                             # 环境变量
└── build/ deps/ ...                # Cargo 构建缓存（可清理）
```

## 核心功能

### Agent 工具集

| 工具 | 类型 | 说明 |
|------|------|------|
| **Glob** | 只读 | 按 glob 模式搜索文件 |
| **Read** | 只读 | 读取文件内容（带行号） |
| **Grep** | 只读 | 正则搜索文件内容（优先使用 ripgrep） |
| **GitDiff** | 只读 | 查看工作区 git diff（支持 staged/unstaged） |
| **WebFetch** | 只读 | 抓取公开 URL 内容 |
| **WebSearch** | 只读 | DuckDuckGo 网页搜索 |
| **Write** | 写入 | 创建或覆盖文件 |
| **Edit** | 写入 | 精确文本替换 |
| **Bash** | 写入 | 执行 Shell 命令 |
| **TodoWrite** | 只读 | 管理任务计划列表 |
| **Agent** | 只读 | 委托子 Agent 执行调查任务（深度限制） |

### Token 统计与 Cache 监控

系统内置完整的 token 用量追踪链路：

```
模型响应 → DashScopeModelClient 提取 usage
    → MoyunAgent._accumulate_stats() 累积统计
        → event_callback 广播 stats 事件
            → WebSocket 推送到前端 StatsPanel
```

**统计指标：**

| 指标 | 说明 |
|------|------|
| Input Tokens | 累计输入 token 数 |
| Output Tokens | 累计输出 token 数 |
| Cached Tokens | 缓存命中 token 数（来自 API `prompt_tokens_details`） |
| Cache Hit Rate | 缓存命中率 = cached / input |
| API Calls | API 调用次数 |
| Steps | 工具执行步数 |

子 Agent 的 token 用量会自动合并回父 Agent 统计。

### 子 Agent 委托

主 Agent 可通过 `Agent` 工具创建只读子 Agent 执行调查任务：
- 子 Agent 继承父 Agent 的工作区和模型客户端
- `read_only=True`，不允许写入操作
- 最大深度限制（默认 1 层），防止无限递归
- 子 Agent 的 token 用量自动合并回父 Agent

### 会话管理

- 每次对话自动创建 JSON 会话文件
- 支持 `--resume latest` 恢复最近会话
- 会话包含：完整对话历史 + 工作记忆（task / files / todos / notes）
- Web GUI 提供会话列表和新对话切换

### 工作区上下文

启动时自动采集：
- Git 分支、状态、最近提交
- AGENTS.md / CLAUDE.md 项目指令文件
- 平台、Shell、OS 版本等环境信息
- 当前日期

## Web GUI 功能

水墨画风格 UI 基于中国传统水墨画视觉语言设计：

### 视觉特征
- **色彩**：宣纸米白底色、墨色（深灰至黑）主调、印章红点缀
- **质感**：SVG 噪声纸张纹理背景
- **字体**：思源宋体（标题）、思源黑体（正文）、等宽字体（代码）
- **元素**：方形印章 Logo、墨线边框、留白布局

### 功能面板
- **聊天面板**：实时对话，气泡式消息，三点墨滴思考动画
- **工具卡片**：中文符号图标（〔读〕〔写〕〔搜〕〔行〕〔异〕等），可展开查看参数和结果
- **统计面板**：Token 用量、缓存命中率、费用、步骤数的实时仪表盘
- **计划面板**：Agent TodoWrite 生成的任务计划列表
- **文件面板**：已读取文件列表
- **配置弹窗**：模型切换、API Key、温度等参数，支持预设模型快速选择
- **会话列表**：历史会话浏览和新对话切换
- **项目选择器**：目录浏览器选择工作目录，支持新建项目

### 预设模型

| 模型 | 端点 |
|------|------|
| Nex-N2-Pro | SiliconFlow |
| DeepSeek-V3 | SiliconFlow |
| DeepSeek-R1 | SiliconFlow |
| Qwen2.5-72B | SiliconFlow |

## WebSocket 事件协议

前端通过 WebSocket 接收 Agent 实时事件：

| 事件类型 | 数据结构 | 说明 |
|----------|----------|------|
| `thinking` | `{type, content, step}` | 模型思考过程片段 |
| `tool_start` | `{type, name, args}` | 工具开始执行 |
| `tool_result` | `{type, name, result, step}` | 工具执行结果 |
| `stats` | `{type, input_tokens, output_tokens, cached_tokens, cache_hit_rate, api_calls}` | Token/Cache 统计更新 |
| `final` | `{type, content}` | Agent 最终回答 |
| `done` | `{type, status}` | 任务完成（completed / error） |
| `error` | `{type, message}` | 错误信息 |

## REST API

| 方法 | 端点 | 说明 |
|------|------|------|
| GET | `/api/config` | 获取模型配置（API Key 脱敏） |
| PUT | `/api/config` | 更新模型配置 |
| GET | `/api/sessions` | 获取会话列表（最近 20 个） |
| POST | `/api/execute` | 提交 Agent 任务 |
| POST | `/api/stop` | 停止当前 Agent 执行 |
| GET | `/api/stats` | 获取运行统计 |
| GET | `/api/memory` | 获取 Agent 工作记忆 |
| GET | `/api/browse` | 浏览目录（支持 Windows 盘符） |
| GET | `/api/project` | 获取当前项目路径 |
| POST | `/api/project` | 设置/清除项目路径 |
| GET | `/api/ping` | 测试模型连通性 |

## 安全设计

- **工作区隔离**：所有文件操作限制在 workspace 目录内，路径逃逸检测
- **审批策略**：`ask`（交互确认）/ `auto`（自动批准）/ `never`（禁止）
- **写入工具标记**：Write / Edit / Bash / WebFetch / WebSearch 标记为 risky
- **重复调用检测**：连续两次完全相同的工具调用会被拦截
- **子 Agent 只读**：委托子 Agent 强制 read_only 模式

## 已知限制与后续方向

| 方向 | 状态 | 说明 |
|------|------|------|
| CodeGraph 仓库理解 | 计划中 | tree-sitter 解析 + symbol/import/call graph |
| 验证闭环 | 计划中 | TestRunner 工具 + 改后自动跑测试 + 反馈循环 |
| Prompt Caching | 计划中 | 利用 stable prefix 对接 API 级缓存 |
| 工具并行化 | 计划中 | 支持单次响应中多个工具调用并行执行 |
| SWE-bench 评测 | 计划中 | 定量评测框架 |
| 回滚 Checkpoint | 计划中 | Git stash 式回滚点管理 |

## 实验背景

本项目为「Agent 高级开发 - Coding Agent 及优化」实验实现，涵盖：

1. **基础 Coding Agent** — 工具调用循环、文件读写、Shell 执行、Git Diff、审批机制、AGENTS.md
2. **Cache-first Agent Loop** — Stable prefix prompt、Token/Cache 监控、append-only session
3. **CodeGraph 仓库理解**（计划）— tree-sitter / LSP 代码图谱
4. **验证闭环**（计划）— 测试执行 + 反馈修复
5. **GUI 可视化** — 水墨画风格界面展示完整 Agent 执行过程

详细实验要求见 `实验6-Agent高级开发-Coding Agent及优化.md`。
