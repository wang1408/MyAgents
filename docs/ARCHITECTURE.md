# MediGuide 架构说明

## 总体结构

```mermaid
flowchart LR
    U[Vue 3 Web] --> N[Nginx /api 代理]
    N --> A[FastAPI 模块化单体]
    A --> M[(MySQL)]
    A --> Q[(Qdrant)]
    A --> D[DeepSeek]
    A --> E[Embedding 服务]
    A --> O[PaddleOCR 服务]
    A --> G[高德地图]
    A --> F[(私有报告卷)]

    subgraph Agents
      P[预问诊 Agent]
      R[报告解读 Agent]
    end
    A --> P
    A --> R
```

后端采用模块化单体，认证、医院、预问诊、医院知识和报告解读共享数据库事务与权限边界，但两个 Agent 使用独立状态、提示约束、审计记录和输入数据。报告原文不会注入预问诊 Agent，预问诊自由文本也不会作为报告 Agent 的事实来源。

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
- DeepSeek、Embedding、Qdrant 或 OCR 不可用时返回明确失败或无证据结果，不伪造答案。
- 用户资源采用 owner-only 查询；跨用户资源统一按不存在处理。

## 部署拓扑

Compose 只向宿主机暴露前端 `8080`，MySQL、Qdrant 与后端仅连接内部网络。前端为非 root Nginx，后端为 UID/GID 10001；报告卷挂载到 `/data/private/reports`。启动顺序为数据库健康检查、迁移、可选幂等演示数据、应用健康检查和前端入口。

