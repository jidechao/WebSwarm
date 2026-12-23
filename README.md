# WebSwarm

> **兼顾深度推理与广度覆盖的渐进式递归多智能体 Web 搜索框架**
>
> 基于论文 *WebSwarm: Recursive Multi-Agent Orchestration for Deep-and-Wide Web Search* ([2607.08662v1.pdf](2607.08662v1.pdf)) 的高保真复现与工程化实现。

---

## 一、WebSwarm 是什么？

**WebSwarm** 是一个面向复杂信息检索与研究型任务的**多智能体 Web 搜索编排系统**。它专门解决传统 AI 搜索智能体在面对“既要挖得深、又要铺得广”的任务时的核心瓶颈：

- **单 ReAct 智能体**：上下文窗口受限，长轨迹下容易遗漏实体或偏离约束，难以同时兼顾深度与覆盖率。
- **传统多智能体（根级切分 / 先规划后编排）**：往往只在根节点拆一次任务，或还没看到任何网页证据就写死静态 DAG；协作模式固定，且切分维度经常与信息在 Web 上的实际组织方式错位。

本项目在完整还原论文 **Algorithm 1**、**四种搜索模式**、**Web-Probing**、**Scout 兄弟经验复用** 及附录原版 Prompt（Figure 8–11）的基础上，提供了开箱即用的工程能力：

- **核心 Python 异步引擎**：支持深度嵌套递归委派、角色分层模型路由、全局预算/并发护栏与路由误判熔断恢复。
- **可插拔 Web 工具链**：原生支持论文默认组合（Serper + Jina Reader）、Tavily，以及零 API Key 兜底（`ddgs` + 本地 `httpx` HTML 转 Markdown），抓取后统一做 LLM 目标导向页面摘要。
- **命令行工具（CLI）**：支持终端实时树形进度、论文消融实验开关、`--preset paper` 一键对齐论文超参，以及本地历史运行回放。
- **零构建双语实时 Web 可视化界面**：FastAPI + SSE 实时事件流，默认中文（支持一键切换中/英文），无需 Node/npm，单条命令启动，直观观测递归委派树生长、Web-Probing 拓扑判断、Scout 经验传递与 Markdown 表格汇总结果。

---

## 二、原理解析

WebSwarm 的核心思想是**“边取证、边发现、边递归分解、边动态选择协作模式”**（Progressive Recursive Delegation）。

### 1. 整体架构与执行循环

```mermaid
flowchart TD
    User["用户查询 q₀ (CLI / Web UI)"] --> Root["Root Orchestrator (Figure 8)"]
    Root -->|"solve_subtask(task, verb)"| Dispatch["递归 SolveNode 调度器 (Algorithm 1)"]

    Dispatch -->|"atom"| Atom["Atom 节点\n聚焦 ReAct 搜索"]
    Dispatch -->|"deep"| Deep["Deep 节点\n串行 Searcher -> 独立 Verifier"]
    Dispatch -->|"entity_collect"| EC["EntityCollect 节点\n3 路并发召回 -> 去重 -> 低置信度核验"]
    Dispatch -->|"wide"| Wide["Wide 节点\n多轮渐进循环 while not Ready"]

    Deep -->|"Searcher / Verifier"| Atom
    EC -->|"多路召回 & 核验"| Atom

    Wide -->|"展开前探测 (可选)"| Probe["Web-Probing Agent (Figure 9)\n判断 centralized / with_gaps / distributed"]
    Probe -->|"结构提示 hᵥ"| WidePlan["Wide 渐进规划器"]
    WidePlan -->|"发现实体 / 嵌套子任务"| Dispatch
    WidePlan -->|"同构批量扇出 (N > 2)"| Scout["先跑 2 个 Scout 节点"]
    Scout -->|"提炼过程级经验 (Figure 10)"| Exp["Experience Extractor (≤150 词)"]
    Exp -->|"注入经验 kₛ"| Siblings["并发执行其余兄弟节点"]
    Siblings -.->|"支持递归嵌套"| Dispatch
    WidePlan -->|"证据齐备 Ready"| Agg["Wide 聚合器\n生成结构化答案 / Markdown 表格"]

    Atom -->|"search / fetch_url"| Toolkit["可插拔 WebToolkit\n运行内缓存 + LLM 目标导向摘要"]
```

### 2. 四种搜索模式（Search Modes）

每个搜索节点在创建时同时耦合**局部目标 $q_v$** 与**搜索模式 $m_v$**，按需组合不同协作结构：

| 搜索模式 | 适用子任务特征 | 内部协作机制 |
| :--- | :--- | :--- |
| **`atom`** | 单实体属性查询、窄范围事实验证 | 聚焦 ReAct 节点，直接并发调用 `search` / `fetch_url` 获取并核实证据。 |
| **`deep`** | 目标实体未知、需从多条间接/模糊约束中反推锁定 | 串行迭代：`Searcher (atom)` 沿不同线索提出候选 → 独立对抗式 `Verifier (atom)` 逐条核验原始约束，不通过则立刻换向。 |
| **`wide`** | 跨一组对象或维度收集结构化属性（如填表、多厂商对比） | 多轮渐进循环：可先调用 `entity_collect` 或 `deep` 发现实体，再按网页组织维度扇出同构子节点（支持嵌套任意模式），最终聚合输出。 |
| **`entity_collect`** | 枚举边界未知的完整实体集合（高查全 + 高查准） | 并发派发多路互补 `atom` 召回（默认 3 路）→ 合并去重并分级 → 对单源/边缘低置信度实体并发二次核验。 |

### 3. 两大互补引导信号

论文消融实验（Section 4.3）验证了两个信号分工高度互补：

1. **Web-Probing（网页结构探测）—— 降本提效**：
   - 在 `wide` 节点扇出前先做轻量采样，判断目标信息在网上的实际拓扑结构：`centralized`（1–3 个中心聚合页覆盖全部）、`centralized_with_gaps`（中心页覆盖大部但有缺口）或 `distributed`（按巡演/品牌/产品等维度分散）。
   - 避免按字面盲拆（例如查某歌手 15 年演唱会记录，探测发现按“官方巡演”拆比按“年份”拆效率高得多），显著减少无效工具调用。
2. **Sibling-Node Experience（同构兄弟节点经验复用）—— 提质避坑**：
   - 当 `wide` 准备批量派发同构兄弟节点（数量 $> 2$）时，先运行前 2 个 **Scout 节点**，从其完整搜索轨迹中提炼 ≤150 词的**过程级经验**（哪些站点权威、哪些查询词有效、哪些域名 403 需绕过），再注入其余兄弟节点，显著提升结构化提取质量（Item-F1）。

### 4. 本实现的工程增强

针对真实联网运行与论文解读文章指出的“模式路由错误可能沿递归树放大”问题，本实现补充了以下工程护栏：

- **三层路由容错与熔断**：`wide` 锚点未解前置早退返回 `suggested_fallback_mode: deep`；Scout 双节点均低置信度/失败时触发熔断，中止剩余兄弟并发扇出；Root 接收 `[Confidence / Gaps / Routing Hint]` 触发纠偏重委派。
- **全局预算耗尽短路保护**：当 `max_tool_calls` 达到上限时，`wide`、`deep` 与 `Root` 自动短路直接收口聚合，避免继续派发空转子节点。
- **运行级缓存与并发加速**：单次运行内自动缓存 `search` 与 `fetch_url` 原始页面，杜绝跨节点重复抓取；单节点内多工具调用采用 `asyncio.gather` 并发执行。
- **Reasoning 模型兼容**：原生保留 DeepSeek 等推理模型多轮工具调用所需的 `reasoning_content` 字段。

---

## 三、应用场景

| 场景类型 | 典型任务示例 | WebSwarm 典型执行路径 |
| :--- | :--- | :--- |
| **多约束深度溯源（Deep）** | “找出某位 1981–1984 年出生、某年加盟某老牌英格兰俱乐部的球员” | `Root → deep (多路 Searcher 换向 + 独立 Verifier 对抗核验)` |
| **广度竞品/产品调研（Wide）** | “对比主流向量数据库厂商，整理各家产品定位、架构与优缺点表格” | `Root → wide (Web-Probing → Scout 2 节点提炼经验 → 兄弟并发 → 表格汇总)` |
| **深广交织研究（Deep + Wide）** | “先根据线索锁定某位汽车工业先驱及其品牌，再整理该品牌 2010–2024 年全部在美新发车型的核心参数表” | `Root → deep (锁定实体) → wide (entity_collect 枚举车型 → Scout + 并行 atom 补齐参数)` |
| **未知边界名录收集（Entity Collect）** | “列出某跨国酒企核心常驻产品线（排除限定款与风味变体）” | `Root → entity_collect (3 路互补召回 → 去重分级 → 边缘款独立核验)` |
| **学术复现与消融对比** | 对比开启/关闭 Web-Probing、Scout 经验、递归委派及强制模式对工具耗时与质量的影响 | CLI / Web UI 一键切换消融开关并回放 `runs/` 指标 |

---

## 四、安装与配置

### 1. 环境要求
- Python `>= 3.11`（推荐使用 [uv](https://docs.astral.sh/uv/) 管理独立虚拟环境）

### 2. 创建虚拟环境并安装

```powershell
# 在项目根目录创建 Python 3.11 独立虚拟环境
uv venv .venv --python 3.11

# 安装项目及测试依赖
uv pip install --python .venv\Scripts\python.exe -e ".[dev]"
```

> **Windows 中文路径提示**：如果项目位于包含中文字符的目录（如 `Paper复现`）下且遇到 `ModuleNotFoundError: No module named 'webswarm'`，执行以下命令将 `.pth` 改为纯 ASCII 相对定位即可解决：
> ```powershell
> Set-Content -Path .venv\Lib\site-packages\_editable_impl_webswarm.pth -Value 'import sys, pathlib; sys.path.insert(0, str(pathlib.Path(sys.prefix).parent / "src"))' -Encoding Ascii
> ```

### 3. 配置 `.env`

复制模板文件为 `.env` 并按需填写（`.env` 已被 `.gitignore` 忽略，不会提交泄露密钥）：

```powershell
Copy-Item .env.example .env
```

**LLM 配置自动识别优先级**：`WEBSWARM_LLM_*` > `DEEPSEEK_*` > `OPENAI_*`。
支持所有 OpenAI-Compatible 接口（DeepSeek、OpenAI、智谱 GLM、通义 Qwen、OpenRouter、本地 SGLang / vLLM 等）：

```dotenv
# 示例：使用 DeepSeek
DEEPSEEK_BASE_URL=https://api.deepseek.com/
DEEPSEEK_API_KEY=sk-xxxxxxxx
DEEPSEEK_MODEL=deepseek-chat

# 可选：按角色分层配置不同模型（不填则默认共用主模型）
# WEBSWARM_MODEL_ROOT=deepseek-reasoner
# WEBSWARM_MODEL_ATOM=deepseek-chat
# WEBSWARM_MODEL_SUMMARIZER=deepseek-chat
```

**Web 搜索与网页抓取 Provider（自动选择）**：

| 能力 | 默认自动选择优先级 (`auto`) | 所需环境变量 | 说明 |
| :--- | :--- | :--- | :--- |
| **Web 搜索** | `serper` → `tavily` → `duckduckgo` | `SERPER_API_KEY` / `TAVILY_API_KEY` | 论文默认使用 Serper；未填 Key 时自动启用 `ddgs` 零 Key 兜底 |
| **网页抓取** | `jina` → `tavily` → `local` | `JINA_API_KEY` / `TAVILY_API_KEY` | 论文默认使用 Jina Reader；未填 Key 时自动启用本地 `httpx` + Markdown 兜底 |

> **速度建议**：零 Key 兜底可直接开箱体验；如追求更快的检索速度与更高稳定性，推荐在 `.env` 中配置 `SERPER_API_KEY`（或 `TAVILY_API_KEY`）与 `JINA_API_KEY`。

---

## 五、使用指南

### 1. 启动实时 Web 可视化界面（推荐）

```powershell
.venv\Scripts\webswarm serve
```

- 默认绑定 `http://127.0.0.1:8080`；若 8080 端口被占用，会自动顺延至下一个空闲端口（如 `8081`）并在终端打印实际地址，也可用 `--port 8081` 手动指定。
- **核心功能**：
  - **中/英文双语界面**：默认中文，点击左上角 `EN` / `中文` 按钮一键切换。
  - **实时递归委派树**：动态展示 `root` / `atom` / `deep` / `wide` / `entity_collect` 节点、`[探路 Scout]`、`[探测: distributed]` 与 `[已注入经验]` 徽章。
  - **节点详情抽屉**：点击树中任意节点，查看其局部目标、Web-Probing 拓扑报告、提炼/注入的兄弟经验、每步工具调用与来源链接。
  - **Markdown 表格渲染与历史回放**：内置离线 GFM 表格渲染器，点击左侧运行历史可随时回放任意历史任务。

### 2. 命令行运行（CLI）

```powershell
# 基础查询
.venv\Scripts\webswarm run "对比主流的几家向量数据库厂商，给出各家产品的优缺点，用 Markdown 表格整理"

# 指定预算、深度或模型
.venv\Scripts\webswarm run "你的问题" --max-tool-calls 40 --max-depth 4 --model deepseek-chat

# 一键启用论文实验超参预设（temperature=0.6, top_p=0.95, 200 步上限, 240K 截断）
.venv\Scripts\webswarm run "你的问题" --preset paper

# 论文 Section 4.3 消融对比实验
.venv\Scripts\webswarm run "你的问题" --no-probing          # 关闭 Web-Probing
.venv\Scripts\webswarm run "你的问题" --no-experience       # 关闭 Scout 经验复用
.venv\Scripts\webswarm run "你的问题" --no-recursive        # 关闭子节点递归委派
.venv\Scripts\webswarm run "你的问题" --force-mode wide     # All-to-wide
.venv\Scripts\webswarm run "你的问题" --force-mode deep     # All-to-deep

# 查看与回放本地历史运行（保存在 runs/<run_id>/）
.venv\Scripts\webswarm list
.venv\Scripts\webswarm inspect <run_id>
```

### 3. 作为 Python SDK 调用

```python
import asyncio
from webswarm.config import load_config
from webswarm.engine import WebSwarmEngine

async def main():
    cfg = load_config()  # 自动读取当前目录 .env
    engine = WebSwarmEngine(cfg)
    try:
        snapshot = await engine.run("Compare FastAPI, Django, and Flask in a Markdown table.")
        print(snapshot.final_answer)
        print("Metrics:", snapshot.metrics.model_dump())
    finally:
        await engine.close()

asyncio.run(main())
```

### 4. 运行自动化测试

```powershell
.venv\Scripts\pytest -v
```

测试套件涵盖配置自动检测、可插拔工具与目标导向摘要、四种搜索模式全流程、论文消融开关、Scout 熔断与预算短路保护、以及 FastAPI/SSE 接口与历史回放。

---

## 六、项目结构

```text
WebSwarm/
├── pyproject.toml                  # 依赖与 webswarm CLI 入口
├── .env.example                    # 环境变量配置模板
├── src/webswarm/
│   ├── config.py                   # .env / YAML / CLI 配置加载与 paper 预设
│   ├── models.py                   # 递归树节点、拓扑提示、运行快照等数据模型
│   ├── events.py                   # 异步 EventBus（驱动 SSE / CLI / 持久化）
│   ├── persistence.py              # 本地 runs/<run_id>/ JSON/JSONL 存储与回放
│   ├── llm/client.py               # 统一 OpenAI-Compatible 异步客户端与角色路由
│   ├── tools/
│   │   ├── base.py                 # Figure 11 工具定义、运行内缓存与目标导向摘要
│   │   ├── search_providers.py     # Serper / Tavily / DuckDuckGo (ddgs)
│   │   └── fetch_providers.py      # Jina Reader / Tavily Extract / 本地 HTTP 抓取
│   ├── prompts/templates.py        # 论文 Figure 8/9/10 原版及四模式内部 Prompt
│   ├── engine/
│   │   ├── budget.py               # 并发信号量、全局预算控制与取消机制
│   │   ├── probing.py              # Web-Probing Agent (Figure 9)
│   │   ├── experience.py           # Scout 经验提炼器 (Figure 10)
│   │   ├── orchestrator.py         # Root Orchestrator 与递归调度器 (Algorithm 1)
│   │   └── modes/                  # atom / deep / entity_collect / wide 实现
│   ├── cli.py                      # Typer + Rich 命令行界面
│   └── web/
│       ├── app.py                  # FastAPI REST + SSE 服务
│       └── static/                 # 零构建中英双语前端 (index.html / styles.css / app.js)
└── tests/                          # 离线单元测试、Mock 端到端测试与 Web API 测试
```

---

## 七、参考与致谢

- 论文：Xiaoshuai Song et al., *WebSwarm: Recursive Multi-Agent Orchestration for Deep-and-Wide Web Search*, arXiv:2607.08662v1, 2026. ([2607.08662v1.pdf](2607.08662v1.pdf))
- 官方仓库参考：`https://github.com/songxiaoshuai/WebSwarm`
