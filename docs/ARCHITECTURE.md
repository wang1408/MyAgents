# MediGuide 架构说明

## 总体结构

## 代码边界

```text
app/
├── api/                 # 前端 REST / SSE 契约适配
├── business/            # 传统领域服务、仓储、模型和数据契约
├── agent/               # LangChain、LangGraph、百炼模型、RAG 与 MCP Client
├── mcp_server/          # 标准 Streamable HTTP MCP 工具与 Provider
└── core/                # 配置、安全与日志
```

`MyAgents` 是完整项目根目录，`backend/` 是其中的普通源码目录。这些目录都属于
同一个 `mediguide-api` FastAPI 进程和同一代码仓库，不是附加项目或独立部署单元。
路由处理 HTTP；业务层处理传统领域逻辑；Agent 层处理受限智能工作流；
MCP Server 由同一个 FastAPI 应用挂载在 `/mcp`。它们可独立测试，但统一发布、
共享同一配置与数据库边界。

```mermaid
flowchart LR
    U[Vue 3 Web] --> A[FastAPI 模块化单体]
    A --> M[(MySQL)]
    A --> Q[(Qdrant)]
    A --> B[业务边界]
    A --> P[Agent 边界]
    P --> L[百炼 OpenAI 兼容接口]
    A --> O[PaddleOCR 服务]
    B --> T[MCP 工具客户端]
    P --> T
    T --> G[高德地图 MCP 工具]
    A --> F[(私有报告卷)]

    subgraph Agent
      P
      R[报告解读 Agent]
    end
```

后端采用模块化单体，认证、医院、预问诊、医院知识和报告解读共享数据库事务与权限边界；不同业务任务在同一最小 Agent Runtime 中使用独立状态、提示约束、审计记录和输入数据。报告原文不会注入预问诊流程，预问诊自由文本也不会作为报告解读流程的事实来源。

预问诊使用 `FastAPI async endpoint → Agent workflow → LangGraph → LangChain ChatOpenAI（百炼 OpenAI 兼容接口）`。Agent 只能通过 MCP Client 访问工具，不能直接导入高德 Provider 或业务仓储。RAG 使用百炼 Embeddings；发布知识后由 `scripts/index_knowledge.py` 写入 Qdrant，在线查询只检索。

## 证据决策 Runtime

医院科室匹配不是由单个提示词直接返回。纯 Python Core 定义任务、检索结果、审校结论和终态；Runtime 将它们保存为 `agent_runs` 和严格递增的 `agent_run_events`。同一个最小 Agent Loop 先使用 Qdrant 稠密结果与本地 BM25 词法结果做 RRF 融合，再把证据交给受限草稿端口，最后由确定性事实核验端口验证医院、科室、来源 URL、核验时间及有效期。审校不通过或基础设施不可用时，运行状态为 `awaiting_human`，并创建 `agent_review_tasks`，而不是产生低置信科室推荐。

知识摄取对 Markdown/PDF/DOCX 统一按标题、段落、列表和表格行切块。子块保留父标题路径和用于 embedding 的标题上下文；只有带来源、发布时间、核验时间和管理员审核记录的资料可发布。

## 科室推荐边界

```mermaid
flowchart TD
    S[确认预问诊摘要] --> H[用户选择目标医院]
    H --> K[仅检索该院有效知识切片]
    K --> F[年龄/性别/特殊人群/转诊/排除条件过滤]
    F --> C{有院内证据?}
    C -- 是 --> R[返回该院科室匹配与引用]
    C -- 否 --> D[不推荐具体科室，提示联系导诊台]
```

医院 ID 由工作流上下文注入，MCP 工具不接受模型自行指定医院。向量检索前后及工具输出均进行数据库归属复核；切换医院会清除旧推荐和引用。

## 安全与降级

- JWT 与健康资料加密密钥必须来自环境变量且彼此不同。
- 报告使用 UUID 私有存储键；扩展名、MIME、文件 magic 和 10 MiB 大小四层约束。
- 危险信号和危急值由版本化确定性规则优先处理，不依赖模型判断。
- 模型输出经过结构化 schema、医疗边界和数值证据二次验证。
- 百炼、Qdrant、MCP 工具或 OCR 不可用时返回明确失败或无证据结果，不伪造答案。
- 用户资源采用 owner-only 查询；跨用户资源统一按不存在处理。

## 展示范围

本仓库用于展示模块边界、交互流程与质量证据，不包含容器编排、反向代理或线上部署配置。私有报告文件只在运行时生成，不纳入版本控制。
