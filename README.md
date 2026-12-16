# YuPilot

只是想做出一个能用的Agent项目。

后端Python，前端Electron。

## Web

```powershell
$env:PYTHONPATH='backend'
python -m app.cli index --offline
python -m app.server --offline
```

浏览器打开 <http://127.0.0.1:8787>。同局域网设备也能使用。


## 命令行

```powershell
python -m unittest discover -s backend/tests -t backend    # 62 个测试
python backend/demo_loop.py                                 # 一次完整的工具调用循环
python -m app.cli index --offline                           # 建索引：6 篇文档 36 个片段
python -m app.cli search "docker MODEL_API_KEY missing" --offline
python -m app.cli doctor --offline                           # 查配置和索引宽度
```


## 桌面版（Electron）

```powershell
cd desktop
pnpm install
pnpm start
```

`PYTHON` 环境变量可指定解释器。


## 知识库与检索

知识库目录可在设置面板里改（存 `CORPUS_DIR`），默认 `backend/corpus`。

检索分两种模式：

| 模式 | 用什么 | 拒答阈值 |
|---|---|---|
| 词法（未配 embedding） | **BM25 + 信息量加权覆盖率**，纯 Python，无依赖 | 覆盖率 0.45 |
| 向量（配了 embedding） | 余弦相似度 | 0.15 |


## 问答路径（agent）

问一句不是「检索一次 → 填模板 → 调一次 API」，而是模型自己决定查什么：

`
问题 → search_knowledge（可换关键词多次）
     → find_document / read_document（定位并通读某一篇）
     → 最多 6 轮，轮次用完带已检索证据强制作答
`

工具在 [app/tools/session.py](backend/app/tools/session.py) 里按请求现建，检索到的每一段都带 S1、S2 编号，模型引用这些编号作答，前端就显示对应的来源。模型不支持 tool calling（返回 4xx）时自动退回单次检索的老路径。

## 接入模型

将配置写入仓库根目录 `.env`文件。

```ini
MODEL_BASE_URL=https://api.deepseek.com/v1
MODEL_API_KEY=sk-...
MODEL_NAME=deepseek-flash
```

当前用的是 DeepSeek，它只有 chat、没有 embedding 接口。

- 回答：DeepSeek `deepseek-flash`，基于检索结果作答并标注引用，证据不足时拒答
- 检索：本地 hashing 词法向量（256 维），中文问句只有在带英文术语时才能命中英文文档

想换真实向量，补三个变量后重建索引。

```ini
EMBEDDING_BASE_URL=https://api.siliconflow.cn/v1
EMBEDDING_API_KEY=sk-...
EMBEDDING_MODEL_NAME=BAAI/bge-m3
EMBEDDING_DIMENSION=1024
```

```powershell
python -m app.cli index
python -m app.server
python backend/eval/run_eval.py --report docs/evaluation.md
```


## 结构

```
backend/                  后端（纯标准库，无第三方依赖）
  app/
    agent/      tool_loop.py   手写的 agent 循环
                prompts.py     提示词
                streaming.py   SSE 流式输出
    core/       config / paths / copy / exceptions / text
    tools/      registry / executor / session + 具体工具
    rag/        loader / chunker / store / retriever / evidence / bm25
    llm/        base / fake / provider / openai_compat / embeddings
    cli.py      index / search / ask / doctor
    server.py   HTTP 接口 + 托管前端
  copy/         zh-CN.json 界面文案
  corpus/       6 篇虚构产品文档
  eval/         18 条评测题 + 评测脚本
  tests/        62 个测试
frontend/       浏览器版（零构建）
  index.html / app.js / styles.css / manifest.webmanifest / icon.svg
desktop/        Electron 壳，只负责拉起后端并开窗
docs/           plan.md 路线图与进度
```

`.index/` 是运行时生成的向量库，`.env` 由设置面板写入，两者都不入库。

## 进度

| 阶段 | 状态 |
|---|---|
| Agent 循环 + 工具 | 完成，已接入问答路径（多步检索） |
| RAG（切片/向量库/检索） | 完成，离线可验证 |
| 评测脚本 | 完成，离线基线已跑 |
| 网页版界面 | 完成，可跑 |
| 桌面版（Electron） | 完成，`pnpm start` 可跑 |
| 真实模型问答 | 完成，DeepSeek 已接过并验证（含拒答） |
| 真实向量检索 | 未做，DeepSeek 没有 embedding 接口；词法已换成 BM25 |
| FastAPI 迁移 | 未做，现在是标准库 http.server |
| React / Vite | 未做，现在是零构建页面 |
| Docker / MCP | 未做 |
