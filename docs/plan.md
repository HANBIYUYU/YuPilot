# YuPilot

---
## 1. 项目概述

### 1.1 项目简介

DevPilot 是 AI 技术支持系统，帮助用户诊断并解决软件问题。
Yu
用户提交技术问题，系统用 AI Agent 理解问题、检索文档、调查已知问题、调用外部工具、评估证据并生成带引用的解决方案。

证据不足时，系统应请求补充信息或转人工，而非编造答案。

### 1.2 核心目标

通过完整可运行项目展示实际 AI 应用工程能力，包括：

- RAG
- LLM 集成与提供商抽象
- 工具调用与执行
- Agent 工作流编排
- 状态与上下文管理
- 错误处理与可靠性
- 人在回路
- 评估与性能度量
- 全栈应用开发

### 1.3 核心工作流

```text
用户提交技术问题
        |
        v
接收问题
        |
        v
检索知识
        |
        v
评估证据
        |
   +----+----+
   |         |
 充分       不足
   |         |
   v         v
 回答      调查
   |         |
   |    +----+----+
   |    |         |
   | 搜索文档   查询问题
   |    |         |
   |    +----+----+
   |         |
   |         v
   |    再次评估
   |         |
   +---------+
        |
        v
   最终响应
        |
        v
   用户反馈
```

若合理次数调查后仍证据不足，Agent 应停止并请求补充信息或人工协助。

---

## 2. 技术栈

| 组件 | 计划 | 现状 |
|---|---|---|
| 前端 | React + TypeScript | 零构建 HTML/CSS/JS + Electron 壳；下一步换 Flutter |
| 后端 | Python + FastAPI | Python 标准库 `http.server` |
| Agent 框架 | LangGraph | 手写工具循环 `agent/tool_loop.py`（最多 6 轮） |
| LLM 集成 | 提供商抽象 | 已完成：`llm/provider.py` + openai 兼容 + fake |
| RAG | 嵌入 + 向量搜索 | SQLite 向量库；未配 embedding 时走 BM25 词法检索 |
| 数据库 | PostgreSQL + pgvector | 单文件 SQLite（`.index/index.db`） |
| 部署 | Docker | 未做 |

### 2.1 LLM 提供商策略

支持 API 模型和本地模型。统一提供商接口，避免 Agent 依赖特定厂商。

需区分两类模型能力：

- Chat Model：对话、推理、工具调用。
- Embedding Model：文本转向量。

二者是独立接口，不可互换。

### 2.2 框架策略

学习与实现顺序：

1. 理解 Agent 底层机制。
2. 实现基础工具调用与执行逻辑。
3. 理解 RAG 流水线。
4. 集成 LangGraph。
5. 用 LangGraph 编排完整工作流。

首版使用单 Agent。多 Agent 架构明确不在范围内。

---

## 3. 最终项目架构

以下目录结构为约定架构。

```text
DevPilot/
│
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   │
│   │   ├── core/
│   │   │   ├── exceptions.py
│   │   │   └── logging.py
│   │   │
│   │   ├── llm/
│   │   │   ├── base.py
│   │   │   ├── provider.py
│   │   │   └── embeddings.py
│   │   │
│   │   ├── agent/
│   │   │   ├── state.py
│   │   │   ├── graph.py
│   │   │   ├── nodes.py
│   │   │   ├── prompts.py
│   │   │   └── runner.py
│   │   │
│   │   ├── tools/
│   │   │   ├── registry.py
│   │   │   ├── executor.py
│   │   │   ├── search_knowledge.py
│   │   │   └── lookup_issue.py
│   │   │
│   │   ├── rag/
│   │   │   ├── loader.py
│   │   │   ├── chunker.py
│   │   │   └── retriever.py
│   │   │
│   │   ├── database/
│   │   │   └── connection.py
│   │   │
│   │   ├── schemas/
│   │   │   ├── request.py
│   │   │   └── response.py
│   │   │
│   │   └── api/
│   │       └── routes/
│   │           └── chat.py
│   │
│   └── tests/
│       ├── test_executor.py
│       ├── test_tools.py
│       └── test_retriever.py
│
├── frontend/
│
├── docs/
│   ├── architecture.md
│   └── evaluation.md
│
├── README.md
├── .gitignore
└── docker-compose.yml
```

### 3.1 模块职责

| 模块 | 职责 |
|---|---|
| `core` | 共享基础设施、异常、日志 |
| `llm` | 模型提供商与嵌入接口 |
| `agent` | Agent 状态、工作流、决策、执行 |
| `tools` | 工具定义、注册、校验、执行 |
| `rag` | 文档加载、分块、检索 |
| `database` | 数据库连接与持久化 |
| `schemas` | API 请求与响应结构 |
| `api` | HTTP 端点 |
| `tests` | 自动化测试 |
| `frontend` | React 应用 |
| `docs` | 架构与评估文档 |

### 3.2 重要架构决策

1. Tool Executor 属于 `tools`；Agent Runner 属于 `agent`。
2. RAG 是逻辑独立模块，MVP 中不是独立微服务。
3. Agent 在整个工作流中使用单一共享 State。
4. 工具通过显式注册表注册；模型生成的工具名绝不能作为任意 Python 函数执行。
5. LangGraph 负责工作流编排，各模块保留自身职责。

---

## 4. 开发路线图

项目分 8 个阶段，约 7–10 天。

### Day 1 — 项目基础

**状态：已完成**

目标：

- 初始化 Python 与 FastAPI。
- 建立后端结构。
- 实现配置管理。
- 创建健康检查端点。
- 初始化 Git。
- 讨论初始 Agent 架构与 State 设计。
- 确定模型集成策略。

预期结果：

- FastAPI 后端可运行。
- 基础项目结构。
- 初始架构决策。

### Day 2 — Agent 基础与工具调用

**状态：已完成（2026-12-10）**

目标：

在引入 LangGraph 前理解并实现 Agent 底层机制。

主题：

- Agent State
- Node、Edge、Conditional Edge
- Tool Schema
- 工具调用机制
- 工具执行
- 工具调用循环
- 错误处理
- 迭代限制
- 进度检测

实现：

**1. 工具注册表**

文件：`backend/app/tools/registry.py`

注册工具并将名称映射到 Python 函数。

初始工具：

- `search_knowledge`
- `lookup_issue`

**2. 工具执行器**

文件：`backend/app/tools/executor.py`

实现：

- 工具名解析
- 参数校验
- 工具执行
- 错误处理
- 结构化执行结果

**3. 执行器测试**

文件：`backend/tests/test_executor.py`

测试：

- 成功执行
- 未知工具
- 无效参数名
- 无效参数类型
- 工具执行异常

**4. 工具调用循环**

理解完整交互：

```text
用户消息
   |
   v
LLM 请求
   |
   v
LLM 工具调用
   |
   v
应用执行工具
   |
   v
工具结果
   |
   v
LLM 继续
   |
   v
最终答案
```

预期结果：

基础 Tool Executor 可用，理解应用如何协调 LLM 工具调用。

### Day 3 — RAG 流水线

目标：

构建可用的知识检索系统。

主题：

- 文档加载
- 文档解析
- 文本分块
- 嵌入
- 向量搜索
- 相似度搜索
- 检索评估
- 来源跟踪与引用

实现：

**1. 文档加载器**

文件：`backend/app/rag/loader.py`

加载技术文档与知识库文件。

**2. 分块器**

文件：`backend/app/rag/chunker.py`

将文档切分为可管理文本块，保留上下文与来源元数据。

**3. 检索器**

文件：`backend/app/rag/retriever.py`

实现基于嵌入的检索并返回相关文档。

预期结果：

RAG 流水线可用，能检索相关技术文档并保留来源信息。

### Day 4 — LangGraph 集成

目标：

将已设计 Agent 工作流转为 LangGraph。

主题：

- StateGraph
- Nodes
- Edges
- Conditional Edges
- 工具集成
- Checkpoint
- 人在回路

实现：

**1. Agent State**

文件：`backend/app/agent/state.py`

定义共享状态结构。

初始候选字段：

- `conversation_id`
- `messages`
- `current_query`
- `retrieved_documents`
- `tool_results`
- `iteration_count`
- `decision`
- `final_answer`

最终字段在实现中确认。

**2. Agent 节点**

文件：`backend/app/agent/nodes.py`

实现：

- Receive
- Retrieve
- Evaluate
- Investigate
- Answer
- Human Review

**3. 图**

文件：`backend/app/agent/graph.py`

连接节点并定义条件转移。

**4. 运行器**

文件：`backend/app/agent/runner.py`

提供执行 Agent 工作流的接口。

预期结果：

LangGraph Agent 可用，能检索信息、调查证据不足并生成最终响应。

### Day 5 — 上下文与可靠性

目标：

让 Agent 可靠到可真实交互。

主题：

- 会话管理
- 状态持久化
- Checkpoint 恢复
- 工具错误处理
- 重试与回退
- 迭代限制
- 进度检测
- 人工审核

实现考虑：

- 防止重复相同工具调用。
- 区分临时工具失败与证据不足。
- 防止无限调查循环。
- 保留相关会话上下文。
- 处理不完整用户问题。
- 避免无依据答案。
- 必要时允许人工介入。

预期结果：

Agent 能处理常见失败情况，不进入失控循环，不编造无依据方案。

### Day 6 — 前端开发

目标：

构建可用的技术支持界面。

技术：React + TypeScript。

核心功能：

- 提交技术问题。
- 显示会话历史。
- 显示 Agent 执行状态。
- 显示检索证据。
- 显示来源引用。
- 显示最终答案。
- 显示补充信息请求。
- 显示人工升级状态。

预期结果：

前端可用并连接 FastAPI 后端。

### Day 7 — 评估

目标：

建立可重复评估流程。

准备约 30–50 个技术支持测试用例。

评估指标：

| 指标 | 目的 |
|---|---|
| Retrieval Recall@5 | 衡量检索质量 |
| Tool Selection Accuracy | 衡量是否选对工具 |
| Citation Accuracy | 衡量引用是否支持答案 |
| Task Completion Rate | 衡量成功解决率 |
| Latency | 衡量响应时间 |
| Token Cost | 衡量模型使用成本 |

评估类别：

- 可直接从文档回答的问题。
- 需多次检索的问题。
- 需查询问题库的问题。
- 证据不足的问题。
- 需澄清的模糊问题。
- 触发工具错误的问题。

在 `docs/evaluation.md` 记录实际结果。不要编造或假设性能数据。

预期结果：

可复现评估报告，记录系统优势与局限。

### Day 8–10 — 集成与交付

目标：

集成、测试、文档化并准备演示。

任务：

- 完成前后端集成。
- 修复关键 bug。
- 测试完整 Agent 工作流。
- 测试错误处理。
- 验证引用与来源跟踪。
- 配置 Docker。
- 准备 README。
- 完成架构文档。
- 完成评估报告。
- 录制简短演示视频。
- 整理 GitHub 仓库。

预期结果：

完整可演示的 AI 技术支持应用。

---

## 5. Agent 工作流设计

首版使用单 Agent 与受控工作流。

### 5.1 核心节点

| 节点 | 职责 |
|---|---|
| Receive | 处理用户问题 |
| Retrieve | 搜索知识库 |
| Evaluate | 评估证据质量与充分性 |
| Investigate | 决定是否需要额外工具 |
| Answer | 基于现有证据生成响应 |
| Human Review | 请求补充信息或升级 |

### 5.2 决策逻辑

检索证据后，Agent 评估三个维度：

1. 相关性：检索信息是否与问题相关？
2. 覆盖度：信息是否解决实际问题？
3. 证据质量：来源是否可靠充分？

可能决策：

- `answer`：证据充分。
- `investigate`：需要更多信息。
- `human_review`：无法安全解决。

LLM 生成的置信度不应自动视为校准概率。

### 5.3 初始工具

| 工具 | 职责 |
|---|---|
| `search_knowledge` | 搜索技术文档 |
| `lookup_issue` | 查询已知软件问题 |

基础工作流稳定后，可再引入工单创建。

---

## 6. 测试策略

多层级测试。

### 单元测试

测试单个组件：

- Tool Executor
- Tool Registry
- RAG Retriever
- 数据校验
- 错误处理

### 集成测试

测试交互：

- LLM 与 Tool Executor
- RAG 与 Agent
- Agent 与 LangGraph
- FastAPI 与 Agent Runner
- 前端与后端

### 端到端测试

测试完整用户场景：

1. 可从文档回答的问题。
2. 需额外调查的问题。
3. 需查询问题库的问题。
4. 模糊问题。
5. Agent 找不到充分证据。
6. 工具返回错误。

---

## 7. 范围控制

项目须在可用开发时间内完成。

### MVP 包含

- 单 Agent
- RAG
- 工具调用
- LangGraph
- 基础状态持久化
- 人工审核/澄清
- React 前端
- 评估
- Docker

### 明确不在范围

- 多 Agent 架构
- 模型训练或微调
- 复杂企业权限系统
- 大规模分布式微服务
- 复杂用户管理
- 大型生产知识库
- 高级分析仪表盘

MVP 完成后再考虑这些功能。

---

## 8. 最终交付物

| 交付物 | 描述 |
|---|---|
| 可运行应用 | 可用前后端 |
| Agent 工作流 | 基于 LangGraph 的 Agent |
| RAG 流水线 | 带来源跟踪的文档检索 |
| 工具系统 | 注册工具与受控执行 |
| 自动化测试 | 单元与集成测试 |
| Docker 配置 | 可复现环境 |
| README.md | 安装与使用说明 |
| 架构文档 | 系统架构与设计决策 |
| 评估报告 | 实际评估结果 |
| 演示视频 | 简短应用演示 |
| GitHub 仓库 | 组织良好、可公开展示的代码库 |

---

## 9. 开发原则

1. **先理解再集成。** 依赖框架前先学底层机制。
2. **增量构建可用组件。** 每阶段产出可测试内容。
3. **保持模块独立。** 分离职责，不提前引入微服务。
4. **不过度工程。** 优先完整可靠 MVP。
5. **把可靠性当核心功能。** Agent 应知道证据不足。
6. **用真实测试用例评估。** 性能声明须有实际测量支持。
7. **记录工程决策。** 仓库不仅说明做了什么，也说明为什么。

---

## 10. 当前进度

| 阶段 | 状态 |
|---|---|
| Day 1 — 项目基础 | 已完成 |
| Day 2 — Agent 基础与工具调用 | 已完成 |
| Day 3 — RAG 流水线 | 已完成（离线，已验证） |
| Day 4 — LangGraph 集成 | 未采用：保留手写 `tool_loop`，引入 LangGraph 收益不足 |
| Day 5 — 上下文与可靠性 | 部分完成（会话记忆、超轮次强制作答、拒答） |
| Day 6 — 前端开发 | 已完成（零构建网页 + Electron 桌面壳） |
| Day 7 — 评估 | 进行中（仅离线基线） |
| Day 8–10 — 集成与交付 | 待开始 |

**下一步：** 用 Flutter 重写桌面端（`desktop/` + `frontend/`），后端接口保持不变，跑通后再删旧界面。
---

**项目目标：** 构建完整、可靠、可演示的 Agentic AI 应用，展示实际 AI 工程能力，而非仅包装 LLM API。