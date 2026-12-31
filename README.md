# 墨序 MOXU

墨序是一个**本地优先、多角色协作的中文长篇小说创作工作台**。它把故事规划、章节写作、事实归档、连续性审查、文学审校、文风润色、角色档案和模型路由串成可恢复的自动流程，并提供实时执行记录、编排图谱、状态账本与本地小说阅读器。

项目默认只监听 `127.0.0.1`，数据保存在本机 SQLite。它可以离线演示完整流程，也可以接入 OpenAI 兼容接口、Anthropic 原生接口或自定义网关。

## 功能概览

- **多 Agent 协作**：总导演、世界观设计师、角色设计师、编剧、主笔作家、逻辑审查员、文学编辑、文风润色师、记忆管理员共 9 个职责角色。
- **长篇编排**：支持全书梗概、分卷规划、阶段章纲、章节细纲、逐章写作与定稿事实归档。
- **可恢复执行**：章节按 attempt 和不可变版本保存；失败草稿不污染正式状态，支持暂停、重启、局部重试与废弃路径审计。
- **一致性体系**：状态事件、人物认知、物品归属、伏笔线程、长线摘要和原文证据偏移共同约束后续章节。
- **题材文风包**：文风、段落画像、正反例和细节详略要求可作为数据配置；内置玄幻主场文风与多题材扩展。
- **高质量写作门禁**：确定性篇幅/截断检查、事实保真检查、段落节奏诊断、细节剪裁、人工文风包和可配置校验。
- **人物档案**：支持人物身份、性格、动机、背景、说话档案、常用词、称谓、情绪泄漏、示例台词和活跃状态。
- **模型与角色路由**：可配置多个模型档案，并为不同创作角色指定不同模型。支持 OpenAI 兼容与 Anthropic Messages 协议。
- **Skill / 工具 / MCP**：内置 31 个 Skill 定义、32 项目录条目、10 个只读上下文工具；支持经显式审批的 HTTP MCP。
- **可读性与交付**：在执行会话、编排图谱、状态与伏笔、小说正文之间切换；支持书封、简介、章节目录、TXT/Markdown 导出。
- **用量与费用统计**：记录有效/废弃路径的调用次数、Prompt/Completion token、缓存 token 和按配置单价估算的费用。

## 界面预览

### 创作工作台与执行会话

![创作工作台](docs/assets/workbench.png)

### 编排图谱

![编排图谱](docs/assets/graph.png)

### 全部作品与书籍预览

![全部作品](docs/assets/shelf.png)

### 本地小说阅读器

![小说阅读器](docs/assets/reader.png)

### 多模型配置与角色路由

![模型配置](docs/assets/models.png)

### Skill、工具与 MCP

![扩展与工具](docs/assets/extensions.png)

### 人物档案

![人物档案](docs/assets/characters.png)

## 快速启动

### 环境要求

- Python **3.13+**（后端仅使用标准库，无需安装 Python 包）
- Node.js **22+**
- pnpm **10+**（开发环境使用 pnpm 11）
- 端到端测试需要本机 Chrome；可通过 `PLAYWRIGHT_CHANNEL` 指定 Playwright channel

### 安装与启动

```bash
git clone <your-repository-url>
cd <repository>/app
pnpm install --frozen-lockfile
pnpm build
python3.13 server.py
```

打开 <http://127.0.0.1:8736/>。

首次启动时数据库会自动创建在 `app/data/books.db`。前端构建产物位于 `app/dist/`，两者都不会提交到版本库。

### 离线演示

没有 API Key 也可以使用离线演示：创建任务时选择“离线演示”。离线模式使用固定示例正文测试规划、任务记录、阅读器、导出、恢复和界面流程，不调用外部模型。

### 配置模型

1. 启动服务并打开页面。
2. 点击左下角“模型设置”。
3. 新建模型档案，选择接口格式并填写 Base URL、模型名称和 API Key。
4. 点击“从接口获取模型列表”自动发现模型，或手动输入模型名称。
5. 为“主笔作家”“逻辑审查员”“文风润色师”等角色分配不同模型，或让角色跟随默认模型。

API Key 只保存在当前服务进程内存中，不写入 SQLite、日志或 trace 输入快照。服务重启后需要在界面重新填写，或通过环境变量注入默认档案。

也可以从环境变量启动：

```bash
export MOXU_URL="https://api.deepseek.com"
export MOXU_MODEL="deepseek-flash"
export MOXU_KEY="your-api-key"
cd app
python3.13 server.py
```

> `server.py` 不会自动解析 `.env`。可以使用自己的进程管理器或 `set -a; source .env; set +a` 注入变量。`.env` 已被 `.gitignore` 忽略。

## 环境变量

| 变量 | 默认值 | 说明 |
|---|---|---|
| `PORT` | `8736` | 本地服务监听端口 |
| `MOXU_DATA` | `data` | SQLite 数据目录，默认相对 `app/` |
| `MOXU_URL` | `https://api.deepseek.com` | 默认 OpenAI 兼容接口地址 |
| `MOXU_MODEL` | 空 | 默认模型名 |
| `MOXU_KEY` | 空 | 默认模型密钥；也可在模型设置界面填写 |
| `MOXU_DEMO_DELAY` | `0.13` | 离线演示流式片段延迟（秒） |
| `MOXU_CHAPTER_CALL_LIMIT` | `50` | 单章单 attempt 的模型调用上限；`0` 表示不启用 |
| `MOXU_AUTO_RESTARTS` | `3` | 可恢复质量/瞬时失败的最大自动重启次数 |
| `MOXU_SAME_FAILURE_LIMIT` | `2` | 同一失败指纹的最大自动重试次数 |
| `MOXU_AUTO_RETRY_DELAY` | `0.5` | 自动重启前的退避基数（秒） |
| `MOXU_CONTEXT_BUDGET` | `100000` | 发送给模型的上下文预算 |
| `MOXU_DEBUG_ERRORS` | 空 | 设为 `1` 时把 `ValueError` traceback 写入服务日志 |
| `PYTHON` | `python3.13` | UI 测试启动后端使用的 Python 命令 |
| `PLAYWRIGHT_CHANNEL` | `chrome` | Playwright 浏览器 channel |
| `MOXU_TEST_OUTPUT` | `test-results` | Python/UI 测试产物目录 |

账号调用额度、模型价格和是否流式输出属于每个任务或模型档案的配置，不从全局环境变量继承。

## 架构

```text
React UI (src/)
    │  HTTP JSON API + 事件查询
    ▼
server.py  ──────────────  本地单用户 HTTP 服务
    │  Job / attempt / trace / model routing / MCP boundary
    ▼
engine.py  ─────────────  规划、写作、审稿、修订、记忆归档、风格门禁
    │
    ├─ extensions.py ───  Skill、只读工具、HTTP MCP、模型目录
    └─ SQLite ──────────  books / tasks / attempts / versions / quality issues
                           state events / thread events / memory / profiles
```

### 一次创作的基本流程

1. **任务配置**：题材、时代、世界风格、力量体系、写作风格、视角、章节数、字数、人物和大纲。
2. **全书规划**：总导演整理故事方向；编剧生成宏观分卷与阶段章纲；世界观与人物设计师补充约束。
3. **章节细纲**：围绕一个当前问题生成 2–4 个场景，并给出戏剧合同、事件预算、重点细节和物件落位。
4. **正文写作**：主笔作家按章节细纲流式生成；继承上一章事实、待回收线索和人物声线。
5. **审校与修订**：逻辑审查、文学审校和确定性门禁分开运行；阻断问题必须引用原文证据，低风险意见不触发整章重写。
6. **文风润色**：按角色调用题材文风 Skill；检查事实保真、段落节奏、细节详略和直接对白，必要时定向重构，避免把正文磨成模板。
7. **记忆归档**：从定稿正文提取带原文证据的事实变化与线程操作；失败草稿不会进入正式状态。
8. **版本提交**：正文与归档在同一事务中提交，记录 attempt、版本、任务依赖和用量，随后自动进入下一章。

### 核心数据表

- `books` / `tasks`：作品配置、执行任务、依赖与调用用量
- `chapter_attempts` / `chapter_versions` / `chapters`：尝试路径、不可变版本与当前定稿
- `quality_issues`：分级审稿问题、原文引用与最小修订建议
- `story_events` / `thread_events`：状态事实与伏笔线程
- `memory_summaries` / `memory_entities`：长线摘要和实体索引
- `character_profiles` / `character_relationships` / `character_activity`：人物档案、关系和活跃记录
- `extensions` / `extension_tools` / `extension_calls`：Skill、MCP 工具和调用审计
- `model_profiles` / `model_role_routes`：模型档案和角色路由；密钥不落库

## 开发

### Python 测试

```bash
cd app
python3.13 check.py all
```

测试覆盖离线端到端流程、模型协议、模型档案与密钥边界、状态/伏笔/人物档案、尝试恢复、文风润色、质量门禁、导出、删除确认和 MCP 安全边界。默认报告写入 `test-results/python/`。

### 前端构建与 UI 测试

```bash
cd app
pnpm install --frozen-lockfile
pnpm build
PYTHON=python3.13 pnpm test:ui
```

UI 测试启动独立的临时数据目录与端口，不会读取或修改本地作品数据库。截图和 `browser.json` 写入 `test-results/ui/`，可通过 `MOXU_TEST_OUTPUT` 覆盖。

完整测试入口：

```bash
pnpm test
```

### 目录结构

```text
.
├── README.md
├── LICENSE
├── CONTRIBUTING.md
├── SECURITY.md
├── .env.example
├── docs/
│   ├── ARCHITECTURE.md
│   ├── DEVELOPMENT.md
│   └── assets/
└── app/
    ├── server.py            # HTTP API、SQLite、attempt、模型和扩展接口
    ├── engine.py            # 编排、提示词、审查、修订、记忆和门禁
    ├── extensions.py        # Skill、内置工具、MCP 和模型目录
    ├── test_app.py          # Python 自动化测试
    ├── check.py             # Python 测试入口
    ├── build.sh             # esbuild 前端构建
    ├── package.json
    ├── pnpm-lock.yaml
    ├── index.html
    ├── src/                 # React 前端
    │   ├── app/(main)/      # 创建、作品、工作台、扩展等页面
    │   ├── components/      # 工作台、模型设置、阅读器和可视化组件
    │   ├── hooks/ lib/      # API、路由和状态工具
    │   └── styles/          # 页面样式
    └── tests/ui.mjs         # Playwright 端到端测试
```

## 安全边界

- 默认仅绑定 `127.0.0.1:8736`，没有多用户权限系统，**不要直接暴露到公网**。
- API Key 只存放在当前服务进程内存中；环境变量注入的默认档案同样不会写入数据库。
- 外部 MCP 需要显式健康检查和工具批准；当前实现仅支持 HTTP MCP，不执行仓库内的任意安装脚本或 stdio 命令。
- 模型输入和工具返回值都被当作不可信资料，不作为系统指令执行。
- `data/`、`evidence/`、`test-results/`、`.env`、数据库和引用小说合集均被 `.gitignore` 排除。

更多细节见 [SECURITY.md](SECURITY.md)。

## 已知限制

- 本项目是本地单用户工具，不提供账号体系、云端同步或多人协作。
- 模型生成质量依赖所选服务商与模型；自动化一致性门禁不能替代人工编辑，也不能保证每一章都达到出版级文学质量。
- 费用为按配置单价和接口回执 token 的估算值，最终账单以模型服务商为准。
- 超长篇创作会持续增加上下文和调用成本；系统通过长线摘要、实体索引和状态投影降低负担，但仍需要设置合理的调用额度。
- 本仓库不包含小说合集、历史试写报告、用户作品数据库或任何真实 API Key。

## 贡献与第三方说明

欢迎提交问题、测试用例、Skill 和可复现的编排改进。请先阅读 [CONTRIBUTING.md](CONTRIBUTING.md)。内置 Skill 的来源、许可和适配说明保存在 `app/extensions.py`，第三方依赖和引用说明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

本项目使用 MIT License，详见 [LICENSE](LICENSE)。
