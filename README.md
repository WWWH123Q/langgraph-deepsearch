# LangGraph DeepSearch

<p align="center">
  <img src="./asset/cover.png" alt="LangGraph DeepSearch Cover" width="820">
</p>

<p align="center">
  <strong>一个基于 LangGraph 的自动化深度研究系统</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-blue" />
  <img src="https://img.shields.io/badge/FastAPI-Backend-009688" />
  <img src="https://img.shields.io/badge/LangGraph-Workflow-purple" />
  <img src="https://img.shields.io/badge/LangChain-LLM-green" />
  <img src="https://img.shields.io/badge/Vue3-Frontend-42b883" />
  <img src="https://img.shields.io/badge/RAG-Local%20%2B%20Web-orange" />
</p>

---

## 项目简介

**LangGraph DeepSearch** 是一个面向复杂主题调研的自动化深度研究系统。

用户只需要输入一个研究主题，系统就可以自动完成：

1. 研究主题拆解；
2. 多任务检索；
3. 本地知识库与网络搜索融合；
4. 单任务总结；
5. 多任务汇总；
6. Markdown 研究报告生成。

它不是简单的单轮问答系统，而是一个具备 **任务规划、资料检索、上下文整理、任务总结、报告生成** 能力的完整 Deep Research 工作流。

---

## 效果展示

### 1. 首页输入研究主题

<p align="center">
  <img src="./asset/home.png" alt="Home Page" width="820">
</p>

用户输入研究主题，选择搜索模式后，即可启动深度研究流程。

---

### 2. 执行研究任务

<p align="center">
  <img src="./asset/running.png" alt="Running Page" width="820">
</p>

系统会自动规划多个子任务，并依次执行搜索、整理、总结等步骤。

---

### 3. 生成最终报告

<p align="center">
  <img src="./asset/report.png" alt="Report Page" width="820">
</p>

最终输出结构化 Markdown 报告，包含背景概览、核心洞见、证据数据、风险挑战和参考来源。

---


## 核心功能

### 1. 自动任务规划

系统会先把用户输入的大主题拆解成多个更小、更明确的研究任务。

例如输入：

```text
RAG 技术在企业知识库问答中的应用
```

系统可能自动拆解为：

```text
任务 1：概念背景梳理
任务 2：核心技术流程
任务 3：企业应用场景
任务 4：优势与局限分析
任务 5：未来发展趋势
```

这样可以避免直接对一个大而模糊的问题进行粗糙搜索，使调研过程更有层次。

---

### 2. LangGraph 工作流编排

项目使用 LangGraph 编排深度研究流程。

整体流程如下：

```text
START
  ↓
plan_tasks
  ↓
execute_tasks
  ↓
write_report
  ↓
END
```

对应含义：

| 节点 | 作用 |
|---|---|
| `plan_tasks` | 根据研究主题生成 TODO 任务列表 |
| `execute_tasks` | 逐个执行任务，完成检索和任务总结 |
| `write_report` | 汇总全部任务结果，生成最终研究报告 |

这种设计让项目逻辑更加清晰，也方便后续扩展新的节点，例如反思、重试、人工审核、引用校验等。

---

### 3. 多搜索后端支持

项目支持多种搜索模式：

| 搜索模式 | 说明 |
|---|---|
| `duckduckgo` | 使用 DuckDuckGo 进行普通网络搜索 |
| `tavily` | 使用 Tavily 搜索 API |
| `searxng` | 使用自部署或第三方 SearxNG 服务 |
| `perplexity` | 使用 Perplexity 风格的搜索回答 |
| `advanced` | 扩展搜索模式 |
| `local_rag` | 只检索本地知识库 |
| `hybrid_rag` | 本地知识库和网络搜索并行检索 |

---

### 4. Local RAG 本地知识库检索

`local_rag` 模式用于检索本地知识库内容。

适合以下场景：

- 项目文档问答；
- 本地代码说明检索；
- 课程资料总结；
- 私有资料分析；
- 个人笔记检索；
- 本地知识库辅助研究。

本地知识库默认目录为：

```text
backend/knowledge_base
```

可以通过环境变量修改：

```env
LOCAL_RAG_DIR=./knowledge_base
LOCAL_RAG_TOP_K=5
```

---

### 5. Hybrid RAG 双来源检索

`hybrid_rag` 是本项目的重要特色。

它会同时检索：

1. 本地知识库；
2. 网络搜索结果。

并且系统会区分来源类型：

```text
source_type = local
source_type = web
```

这样可以清楚知道哪些信息来自本地资料，哪些信息来自网络搜索。

<p align="center">
  <img src="./asset/hybrid-rag.png" alt="Hybrid RAG" width="820">
</p>

Hybrid RAG 的优势：

- 本地资料不容易被网络搜索干扰；
- 网络搜索可以补充最新信息；
- 两类来源可以统一进入总结流程；
- 最终报告中的来源更清晰；
- 更适合“本地项目资料 + 外部背景知识”的综合研究任务。

---

### 6. 自动生成 Markdown 研究报告

系统最终会把每个子任务的总结和来源信息汇总成完整报告。

报告结构包括：

1. 背景概览；
2. 核心洞见；
3. 证据与数据；
4. 风险与挑战；
5. 参考来源。

最终结果可以直接用于学习总结、项目分析、技术调研或后续文档整理。

---

## 系统架构

<p align="center">
  <img src="./asset/architecture.png" alt="System Architecture" width="860">
</p>

整体架构如下：

```text
Frontend
  ↓
FastAPI Backend
  ↓
DeepResearchAgent
  ↓
LangGraph Workflow
  ├── PlanningService
  ├── SearchService
  ├── SummarizationService
  └── ReportingService
  ↓
Markdown Research Report
```

---

## 模块说明

| 模块 | 文件 | 作用 |
|---|---|---|
| 流程编排 | `agent.py` | 构建并执行 LangGraph 工作流 |
| 配置管理 | `config.py` | 读取 `.env` 和请求参数，统一管理配置 |
| 状态模型 | `models.py` | 定义研究状态、任务项和输出结构 |
| Prompt 模板 | `prompts.py` | 定义任务规划、总结、报告生成的提示词 |
| LLM 调用 | `llm.py` | 创建和调用 OpenAI-compatible 聊天模型 |
| 任务规划 | `planner.py` | 将研究主题拆解为多个 TodoItem |
| 搜索调度 | `search.py` | 根据搜索模式调用不同检索后端 |
| 任务总结 | `summarizer.py` | 基于检索上下文生成单任务总结 |
| 报告生成 | `reporter.py` | 汇总所有任务结果并生成最终报告 |
| 文本清理 | `text_processing.py` | 清理模型输出中的工具调用标记等内容 |

---

## 工作流程

完整执行链路如下：

```text
用户输入研究主题
        ↓
创建 DeepResearchAgent
        ↓
构建 LangGraph 工作流
        ↓
plan_tasks：规划研究任务
        ↓
生成 TodoItem 列表
        ↓
execute_tasks：逐个执行任务
        ↓
dispatch_search：调用搜索后端
        ↓
prepare_research_context：整理来源和上下文
        ↓
summarizer：生成单任务总结
        ↓
write_report：汇总所有任务结果
        ↓
返回 Markdown 研究报告
```

---

## 项目结构

```text
.
├── backend
│   ├── src
│   │   ├── agent.py
│   │   ├── config.py
│   │   ├── models.py
│   │   ├── prompts.py
│   │   ├── services
│   │   │   ├── llm.py
│   │   │   ├── planner.py
│   │   │   ├── search.py
│   │   │   ├── summarizer.py
│   │   │   ├── reporter.py
│   │   │   ├── text_processing.py
│   │   │   └── tool_events.py
│   │   └── utils.py
│   │
│   ├── knowledge_base
│   ├── notes
│   ├── .env.example
│   └── run.py
│
├── frontend
│   ├── src
│   │   ├── App.vue
│   │   ├── main.ts
│   │   ├── services
│   │   └── views
│   ├── package.json
│   └── vite.config.ts
│
├── asset
│   ├── cover.png
│   ├── home.png
│   ├── running.png
│   ├── report.png
│   ├── architecture.png
│   └── hybrid-rag.png
│
└── README.md
```

---

## 技术栈

### 后端

- Python
- FastAPI
- LangGraph
- LangChain
- OpenAI-compatible LLM API
- DuckDuckGo
- Tavily
- SearxNG
- Perplexity
- Local RAG
- Hybrid RAG

### 前端

- Vue 3
- TypeScript
- Vite
- Axios
- Markdown 渲染

---

## 快速开始

### 1. 克隆项目

```bash
git clone <your-repository-url>
cd <your-project-name>
```

---

### 2. 启动后端

进入后端目录：

```bash
cd backend
```

创建虚拟环境：

```bash
python -m venv .venv
```

激活虚拟环境。

Windows PowerShell：

```bash
.venv\Scripts\activate
```

macOS / Linux：

```bash
source .venv/bin/activate
```

安装依赖：

```bash
pip install -r requirements.txt
```

复制环境变量文件：

```bash
cp .env.example .env
```

如果是 Windows PowerShell，也可以手动复制 `.env.example` 并重命名为 `.env`。

---

### 3. 配置后端环境变量

可以根据自己的模型服务修改 `backend/.env`。

#### 使用 Ollama

```env
LLM_PROVIDER=ollama
LOCAL_LLM=qwen2.5:3b
OLLAMA_BASE_URL=http://localhost:11434

SEARCH_API=hybrid_rag
FETCH_FULL_PAGE=true

LOCAL_RAG_DIR=./knowledge_base
LOCAL_RAG_TOP_K=5
HYBRID_WEB_SEARCH_API=duckduckgo

HOST=0.0.0.0
PORT=8000
CORS_ORIGINS=http://localhost:5173,http://localhost:3000
LOG_LEVEL=INFO
```

#### 使用 LM Studio

```env
LLM_PROVIDER=lmstudio
LLM_MODEL_ID=local-model
LMSTUDIO_BASE_URL=http://localhost:1234/v1

SEARCH_API=hybrid_rag
FETCH_FULL_PAGE=true

LOCAL_RAG_DIR=./knowledge_base
LOCAL_RAG_TOP_K=5
HYBRID_WEB_SEARCH_API=duckduckgo

HOST=0.0.0.0
PORT=8000
CORS_ORIGINS=http://localhost:5173,http://localhost:3000
LOG_LEVEL=INFO
```

#### 使用自定义 OpenAI-compatible 服务

```env
LLM_PROVIDER=custom
LLM_API_KEY=your_api_key
LLM_BASE_URL=https://api.example.com/v1
LLM_MODEL_ID=your_model_name

SEARCH_API=hybrid_rag
FETCH_FULL_PAGE=true

LOCAL_RAG_DIR=./knowledge_base
LOCAL_RAG_TOP_K=5
HYBRID_WEB_SEARCH_API=duckduckgo

HOST=0.0.0.0
PORT=8000
CORS_ORIGINS=http://localhost:5173,http://localhost:3000
LOG_LEVEL=INFO
```

---

### 4. 启动后端服务

```bash
python run.py
```

启动成功后，可以访问接口文档：

```text
http://localhost:8000/docs
```

健康检查接口：

```text
http://localhost:8000/healthz
```

---

### 5. 启动前端

打开一个新的终端，进入前端目录：

```bash
cd frontend
```

安装依赖：

```bash
npm install
```

启动开发服务：

```bash
npm run dev
```

访问前端页面：

```text
http://localhost:5173
```

---

## API 示例

### 发起研究请求

```bash
curl -X POST "http://localhost:8000/research" \
  -H "accept: application/json" \
  -H "Content-Type: application/json" \
  -d '{
    "topic": "RAG 技术在企业知识库问答中的应用",
    "search_api": "hybrid_rag"
  }'
```

---

### 请求参数

| 参数 | 类型 | 说明 |
|---|---|---|
| `topic` | string | 用户输入的研究主题 |
| `search_api` | string | 搜索模式，可选 `duckduckgo`、`tavily`、`searxng`、`perplexity`、`advanced`、`local_rag`、`hybrid_rag` |

---

### 返回示例

```json
{
  "report_markdown": "# 研究报告\n\n## 背景概览\n...",
  "todo_items": [
    {
      "id": 1,
      "title": "背景梳理",
      "intent": "梳理 RAG 的基本概念与发展背景",
      "query": "RAG Retrieval-Augmented Generation background",
      "status": "completed",
      "summary": "## 任务总结\n...",
      "sources_summary": "### 本地知识库来源\n..."
    }
  ]
}
```

---

## 搜索模式说明

### duckduckgo

适合普通网络搜索，不需要额外 API Key。

```env
SEARCH_API=duckduckgo
```

---

### local_rag

只检索本地知识库。

```env
SEARCH_API=local_rag
LOCAL_RAG_DIR=./knowledge_base
LOCAL_RAG_TOP_K=5
```

适合测试本地文档、项目资料和私有知识库。

---

### hybrid_rag

同时检索本地知识库和网络搜索。

```env
SEARCH_API=hybrid_rag
LOCAL_RAG_DIR=./knowledge_base
LOCAL_RAG_TOP_K=5
HYBRID_WEB_SEARCH_API=duckduckgo
```

适合需要同时结合本地资料和外部资料的研究任务。

---

## 本地知识库使用方法

将需要检索的文件放入：

```text
backend/knowledge_base
```

当前适合放入的文件类型包括：

```text
.txt
.md
.py
.json
.yaml
.yml
.toml
.csv
```

示例：

```text
backend/knowledge_base
├── rag_notes.md
├── project_intro.txt
├── code_summary.md
└── config_notes.md
```

然后将搜索模式设置为：

```env
SEARCH_API=local_rag
```

或：

```env
SEARCH_API=hybrid_rag
```

---

## 项目优势

### 1. 从单轮问答升级为多阶段研究流程

普通问答系统通常是：

```text
用户问题 → 模型回答
```

本项目的流程是：

```text
用户主题 → 任务规划 → 多源检索 → 单任务总结 → 综合报告
```

这种方式更适合复杂、开放、需要资料整合的问题。

---

### 2. 任务拆解让搜索更精准

大主题通常很宽泛，直接搜索容易得到混乱结果。

本项目会先生成多个子任务，每个子任务都有明确的目标和检索关键词，从而提升搜索质量和总结质量。

---

### 3. LangGraph 让流程更清晰

项目使用图结构管理流程节点，使每一步职责明确：

- 规划归规划；
- 搜索归搜索；
- 总结归总结；
- 报告归报告。

这比把所有逻辑写在一个函数里更容易维护，也更方便扩展。

---

### 4. 支持本地资料和网络资料融合

通过 `hybrid_rag`，系统可以同时利用本地知识库和网络搜索结果。

本地资料适合保证项目相关性，网络搜索适合补充外部背景和最新信息。

---

### 5. 来源可区分、可追踪

系统会区分本地来源和网络来源，使最终报告更容易追踪信息依据。

这对于研究报告、技术分析、项目文档总结非常重要。

---

### 6. 模块化程度高

核心能力被拆分为多个独立模块：

```text
planner.py      负责任务规划
search.py       负责搜索调度
summarizer.py   负责单任务总结
reporter.py     负责最终报告生成
llm.py          负责模型创建和调用
config.py       负责配置管理
models.py       负责状态结构定义
```

后续如果想替换搜索引擎、接入向量数据库、修改报告格式，都可以单独修改对应模块。

---

## 适用场景

本项目适合用于：

- 学术主题调研；
- 技术方案分析；
- 行业研究报告生成；
- 本地知识库问答；
- 项目代码文档分析；
- 课程资料总结；
- 论文阅读辅助；
- 产品竞品分析；
- 学习笔记整理；
- 个人知识库检索。

---

## 后续优化方向

后续可以继续扩展：

- 接入 Chroma / FAISS 等向量数据库；
- 增加 PDF / Word / Markdown 文件上传；
- 增加研究历史记录；
- 增加报告导出功能；
- 增加引用编号和段落级来源标注；
- 增加搜索结果评分机制；
- 增加任务失败重试机制；
- 增加反思节点，提高报告质量；
- 增加人工审核节点；
- 增加多轮追问能力；
- 增加用户自定义报告模板。

---

## 常见问题

### 1. 为什么生成报告比较慢？

因为系统不是直接让模型回答，而是会经历：

```text
任务规划 → 多次检索 → 多次总结 → 报告生成
```

研究主题越复杂，任务越多，耗时就越长。

---

### 2. 为什么 local_rag 没有检索到内容？

请检查：

1. `LOCAL_RAG_DIR` 是否配置正确；
2. 本地知识库目录是否存在；
3. 目录中是否有支持的文本文件；
4. 文件内容是否与查询主题相关；
5. `LOCAL_RAG_TOP_K` 是否设置过小。

---

### 3. hybrid_rag 和 local_rag 有什么区别？

`local_rag` 只检索本地知识库。

`hybrid_rag` 会同时检索本地知识库和网络搜索结果。

如果研究主题只依赖项目内部资料，使用 `local_rag` 即可。

如果既需要本地资料，又需要外部背景信息，建议使用 `hybrid_rag`。

---

### 4. 可以使用本地模型吗？

可以。

项目支持 Ollama 和 LM Studio，也支持其他 OpenAI-compatible 模型服务。

只需要在 `.env` 中配置对应的 `LLM_PROVIDER`、模型名称和服务地址即可。

---

### 5. 最终报告可以直接使用吗？

最终报告适合作为初稿、学习笔记或技术调研基础材料。

如果用于正式论文、商业报告或公开发布，建议进一步人工校对来源、事实和表述。

---

## 项目亮点总结

```text
基于 LangGraph 的清晰流程编排
自动任务规划
多搜索后端支持
Local RAG 本地知识库检索
Hybrid RAG 双来源检索
本地来源和网络来源区分
单任务总结与最终报告分离
Markdown 结构化报告输出
前后端完整闭环
模块化设计，方便扩展
```

---

## License

本项目主要用于学习、研究和个人项目展示。