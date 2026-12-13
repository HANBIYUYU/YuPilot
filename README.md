# YuPilot

只是想做出一个能用的Agent项目。

后端Python，前端Electron。

## Web端 本地启动

```powershell
$env:PYTHONPATH='backend'
python -m app.cli index --offline
python -m app.server --offline
```

浏览器打开 <http://127.0.0.1:8787>。同局域网设备也能使用。


## 命令行

```powershell
python -m unittest discover -s backend/tests -t backend    # 56 个测试
python backend/demo_loop.py                                 # 一次完整的工具调用循环
python -m app.cli index --offline                           # 建索引：6 篇文档 36 个片段
python -m app.cli search "docker MODEL_API_KEY missing" --offline
python -m app.cli doctor --offline                           # 查配置和索引宽度
```

## 桌面版（Electron）

```powershell
cd E:\Projects\YuPilot\desktop
pnpm install
pnpm start
```

窗口 430×840，启动时自己拉起 Python 后端（缺索引会先建），关窗口时后端一起退出。`PYTHON` 环境变量可以指定解释器，`YUPILOT_OFFLINE=0` 走真实模型。

### 两个必要的怪条件

`start` 脚本是 `electron --no-sandbox main.js`，不是 `electron .`。三条都是实测出来的，缺一不可：

1. **`--no-sandbox`**：这台机器（Windows 11 25H2 build 26200）Chromium 沙箱初始化失败，Electron 以 `0x80000003` 秒退。关掉能正常跑；代价是渲染进程不再隔离，加载本地自己的页面可以接受，但别用它打开不可信网页。
2. **开关必须在入口之前**：`electron . --no-sandbox` 里的参数会被当成传给应用的参数，Chromium 收不到。
3. **入口写成 `main.js` 而不是 `.`**：目录形式在这台机器上会在 `app.whenReady()` 阶段崩（`0xC0000005`），单文件入口正常。

还有一个坑：用户名是非 ASCII（`鱼`）时，`app.getPath("appData")` 传给 Node 的 `fs` 会被按 ANSI 码页转成 `楸糪`，`mkdir` 直接 EPERM。所以 `main.js` 把 userData 钉在 `desktop/.userdata`，不走 APPDATA。

`pnpm run start:secure` 是不带 `--no-sandbox` 的原始形式，换台机器可以用。`desktop/run.ps1` 是带日志的启动器，把每一步写进 `electron-startup.log`。

Electron 的二进制由安装脚本下载，pnpm 默认会拦掉构建脚本，所以 [desktop/pnpm-workspace.yaml](desktop/pnpm-workspace.yaml) 里用 `allowBuilds` 放行了 electron。pnpm 11 起 `onlyBuiltDependencies` 已被移除、改名成 `allowBuilds`；`package.json` 里的 `pnpm` 字段 pnpm 12 也不再读。装完仍报 `Electron failed to install correctly` 就跑 `pnpm rebuild electron`。


## 接入模型

```powershell
$env:MODEL_BASE_URL='https://api.siliconflow.cn/v1'
$env:MODEL_API_KEY='sk-...'
$env:MODEL_NAME='Qwen/Qwen2.5-72B-Instruct'
$env:EMBEDDING_BASE_URL='https://api.siliconflow.cn/v1'
$env:EMBEDDING_API_KEY='sk-...'
$env:EMBEDDING_MODEL_NAME='BAAI/bge-m3'
$env:EMBEDDING_DIMENSION='1024'

python -m app.cli index          # 去掉 --offline，重建索引
python -m app.server             # 去掉 --offline，界面状态从"演示模式"变"已连接"
python backend/eval/run_eval.py --report docs/evaluation.md
```

任何 OpenAI 兼容端点都能用（DeepSeek、硅基流动、DashScope）。换 embedding 模型必须重建索引：向量宽度变了，旧索引会直接报 dimension mismatch。

## 离线模式的边界

`--offline` 用的是本地 hashing 向量，只做词频匹配：

- 中文问题只有在含英文术语（`docker`、`token_expired`、`8000`）时才能命中英文文档；
- 纯中文问题（比如“怎么把索引换成别的模型”）会拒答，这是对的——本地模式没有跨语言能力。
- 接上 bge-m3 之后中英混查才成立。

## 结构

```
backend/
  app/
    agent/      tool_loop.py   手写的 agent 循环
                prompts.py     提示词
    tools/      registry/executor 工具注册与执行
    rag/        loader/chunker/store/retriever/evidence
    llm/        base/fake/provider/openai_compat
    cli.py      index / search / ask / doctor
    server.py   HTTP 接口 + 托管前端
  corpus/       6 篇虚构产品文档
  eval/         18 条评测题 + 评测脚本
  tests/        56 个测试
frontend/
  index.html / app.js / styles.css / manifest.webmanifest / icon.svg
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
| 网页版界面 | 完成，离线可跑 |
| 真实模型问答 | 代码完成，缺 key，未验证 |
| FastAPI 迁移 | 未做，现在是标准库 http.server |
| React / Vite | 未做，现在是零构建页面 |
| Docker / MCP | 未做 |
