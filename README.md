# YuPilot

一个技术支持 agent：先检索文档和已知问题，证据够了才回答，不够就拒答并要补充信息。

后端只用 Python 标准库，没有第三方依赖，装不装包都能跑。

## 现在能跑的三条命令

```powershell
cd E:\Projects\YuPilot
$env:PYTHONPATH='backend'

python -m unittest discover -s backend/tests -t backend     # 46 个测试
python backend/demo_loop.py                                  # 看一次完整的工具调用循环
python -m app.cli index --offline                            # 建索引：6 篇文档 36 个片段
python -m app.cli search "docker MODEL_API_KEY missing" --offline
```

## 接上真实模型

```powershell
$env:MODEL_BASE_URL='https://api.siliconflow.cn/v1'
$env:MODEL_API_KEY='sk-...'
$env:MODEL_NAME='Qwen/Qwen2.5-72B-Instruct'
$env:EMBEDDING_BASE_URL='https://api.siliconflow.cn/v1'
$env:EMBEDDING_API_KEY='sk-...'
$env:EMBEDDING_MODEL_NAME='BAAI/bge-m3'
$env:EMBEDDING_DIMENSION='1024'

python -m app.cli index
python -m app.cli ask "why does docker fail with MODEL_API_KEY missing" --show-sources
python backend/eval/run_eval.py --report docs/evaluation.md
```

任何 OpenAI 兼容端点都能用（DeepSeek、硅基流动、DashScope）。`index` 换模型后必须重建，向量宽度变了。

## 结构

```
backend/
  app/
    agent/      tool_loop.py      手写的 agent 循环
    tools/      registry/executor 工具注册与执行
    rag/        loader/chunker/store/retriever
    llm/        base/fake/provider/openai_compat
    cli.py      index / search / ask / doctor
  corpus/       6 篇虚构产品文档
  eval/         18 条评测题 + 评测脚本
  tests/        46 个测试
docs/
  plan.md           路线图与进度
  evaluation.md     评测结果与口径
  python-for-reading-this-repo.md   Python 对照表
```

## 进度

| 阶段 | 状态 |
|---|---|
| Agent 循环 + 工具 | 完成，有测试 |
| RAG（切片/向量库/检索） | 完成，离线可验证 |
| 评测脚本 | 完成，离线基线已跑 |
| 真实模型问答 | 代码完成，缺 key，未验证 |
| FastAPI 接口 | 未做 |
| 前端 | 未做 |
| Docker / MCP | 未做 |
