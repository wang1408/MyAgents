# MediGuide 重构计划（Python / FastAPI / LangChain / LangGraph）

本文是当前实现的权威基线；仓库根目录的旧 `PROJECT_PLAN.md` 保留历史产品背景，
与本文冲突的 Agent 编排描述以本文为准。

## 1. 第一性原理

MediGuide 的核心不是“让模型自己决定下一步”，而是把一次就医辅助任务拆成可验证的
信息转换：用户输入 → 结构化事实 → 约束内检索 → 有证据草稿 → 独立核验 → 用户可理解的结果。

因此，模型只能提出候选事实、问题或答案草稿；它不能直接改变会话、医院选择、数据库、
记忆或审计日志。所有外部结果先归一化为 Observation，再由确定性 reducer 更新状态。

产品运行时采用一个主 Agent Loop，技能是可加载的流程说明与能力声明；预问诊采集、科室
路由、报告解读是不同的任务技能/工作流，不是互相递归调用的 Supervisor 多智能体系统。
开发工具不属于产品运行时；运行时边界只在代码与产品契约中显式定义。

## 2. 最小 Agent Loop

```text
Task
  → load_context
  → model Decision / typed proposal
  → validate decision
  → optional ToolIntent
  → tool / retriever / human observation
  → deterministic reducer
  → progress + safety + budget gate
  → Result 或下一轮
```

Core 不依赖 FastAPI、SQLAlchemy、LangChain 或 LangGraph；Runtime 负责预算、超时、取消、
重试、事件、checkpoint 和恢复。LangChain 只在模型、Embedding、结构化输出适配器出现；
LangGraph 负责真实的条件边、循环、人工中断和检查点，而不是单节点包装器。

## 3. 完整项目结构预览

```text
MediGuide/
├─ backend/
│  ├─ pyproject.toml
│  ├─ .env.example
│  ├─ alembic/
│  │  ├─ env.py
│  │  └─ versions/
│  │     ├─ ...基础用户/医院/知识库迁移
│  │     ├─ 20260907_0010_agent_runtime_and_knowledge_review.py
│  │     ├─ 20260907_0011_default_official_hospital_data.py
│  │     └─ 20260911_0012_agent_memory.py
│  ├─ app/
│  │  ├─ main.py                         # FastAPI composition root
│  │  ├─ api/
│  │  │  ├─ dependencies.py
│  │  │  └─ v1/
│  │  │     ├─ router.py
│  │  │     ├─ pre_consultations.py      # 预问诊 API + SSE
│  │  │     ├─ hospitals.py
│  │  │     ├─ knowledge_base.py
│  │  │     ├─ memory.py                 # 记忆确认/驳回
│  │  │     ├─ agent_runs.py             # 运行事件与人工复核
│  │  │     └─ report_interpretations.py
│  │  ├─ agent/
│  │  │  ├─ core/                        # 纯 Python，不依赖框架/ORM
│  │  │  │  ├─ task.py                   # Task / RunBudget
│  │  │  │  ├─ state.py                  # 不可变 AgentState
│  │  │  │  ├─ decisions.py              # Decision / ToolIntent
│  │  │  │  ├─ observations.py           # 唯一状态输入
│  │  │  │  ├─ evidence.py               # 医院作用域 EvidenceSet
│  │  │  │  ├─ reducer.py                # 确定性归约与 no-progress
│  │  │  │  ├─ ports.py                  # Model/Tool/Retriever/Memory ports
│  │  │  │  ├─ results.py / errors.py
│  │  │  │  └─ engine.py
│  │  │  ├─ runtime/
│  │  │  │  ├─ executor.py               # 最小循环、预算、重试、取消
│  │  │  │  ├─ events.py                 # 产品事件与序列号
│  │  │  │  ├─ tools.py                  # 工具白名单
│  │  │  │  ├─ cancellation.py
│  │  │  │  └─ langgraph/
│  │  │  │     └─ loop.py                # StateGraph + checkpoint + cycle
│  │  │  ├─ context/
│  │  │  │  ├─ models.py                 # ContextEnvelope / provenance
│  │  │  │  └─ assembler.py              # 有限、可审计上下文组装
│  │  │  ├─ skills/
│  │  │  │  ├─ manifest.py               # 能力/工具/记忆策略声明
│  │  │  │  ├─ loader.py                 # allowlist + hash + size limit
│  │  │  │  └─ registry.py               # metadata 与显式 handler 配对
│  │  │  ├─ memory/
│  │  │  │  ├─ models.py                 # working/episodic/semantic
│  │  │  │  ├─ policy.py                 # TTL、敏感字段、确认策略
│  │  │  │  └─ service.py                # in-memory + SQL 密文适配器
│  │  │  ├─ pre_consultation/
│  │  │  │  ├─ graph.py                  # LangGraph 多节点采集图
│  │  │  │  ├─ facts.py                  # 类型化事实账本/来源/极性
│  │  │  │  ├─ provider.py               # 提取输出契约
│  │  │  │  ├─ safety.py                 # 确定性危险信号
│  │  │  │  └─ service.py                # Redis 短期会话业务边界
│  │  │  ├─ department_route.py          # 草稿模型 + 引用事实核验
│  │  │  ├─ decision/                    # 科室路由持久化运行适配
│  │  │  ├─ llm/bailian.py               # LangChain/Bailian 适配器
│  │  │  ├─ rag/
│  │  │  │  ├─ ingestion.py              # 结构感知切分
│  │  │  │  ├─ engine.py                 # Embedding + 向量存储
│  │  │  │  ├─ hybrid.py                 # dense + lexical + RRF
│  │  │  │  └─ qdrant.py
│  │  │  ├─ report_interpretation/
│  │  │  └─ mcp/                         # 外部工具协议适配
│  │  ├─ business/
│  │  │  ├─ models/                      # ORM 持久化模型
│  │  │  ├─ repositories/                # 查询/写入边界
│  │  │  ├─ schemas/                     # API Pydantic 契约
│  │  │  └─ services/                    # 非 Agent 业务服务
│  │  ├─ core/                           # 配置、鉴权、日志、数据库
│  │  └─ mcp_server/
│  ├─ skills/                            # 产品技能包，不是开发智能体配置
│  │  ├─ preconsult-collect/
│  │  │  ├─ manifest.toml
│  │  │  └─ SKILL.md
│  │  ├─ department-route/
│  │  └─ evidence-review/
│  ├─ scripts/
│  │  ├─ index_knowledge.py
│  │  ├─ seed_data.py
│  │  └─ evaluate_rag.py                 # 调用真实 retriever 的评测入口
│  └─ tests/
│     ├─ unit/                            # Core、facts、RAG、memory、Runtime
│     ├─ integration/                     # API + 数据库 + Redis/Qdrant doubles
│     └─ release/                         # 完整用户旅程与发布门
├─ frontend/
│  └─ src/
│     ├─ api/                             # HTTP/SSE 客户端
│     ├─ stores/                          # 会话与运行状态
│     ├─ types/                           # API/event 类型
│     ├─ components/
│     │  ├─ AgentRunPanel.vue
│     │  ├─ ToolExecutionStatus.vue
│     │  ├─ EvidenceReferences.vue
│     │  └─ MemoryConfirmation.vue
│     └─ views/
├─ docs/
│  ├─ REFACTOR_PLAN.md                    # 本文
│  ├─ agent-loop.md
│  ├─ context-and-facts.md
│  ├─ rag-pipeline.md
│  └─ contracts/
│     ├─ agent-events.schema.json
│     └─ tool-call.schema.json
└─ qa/
   └─ rag_evaluation/                    # 仅放审核后的评测集
```

仓库中不创建 `.codex/agents`、开发角色 TOML、开发团队说明或子智能体调度文件。

## 4. 预问诊链路

`PreConsultationGraph` 的节点职责固定如下：

1. `load_context` 从 SkillLoader 加载产品技能，并按优先级组装系统安全政策、当前输入、
   已确认事实、待确认事实和有限历史。
2. `safety_scan` 先于模型执行危险信号规则；命中时直接急救提示并结束普通采集。
3. `extract_facts` 调用 LangChain structured output，只允许模型输出约定字段。
4. `validate_facts` 将字符串规范化为 `DurationValue`、`SeverityValue`、`Trend`、
   `PatientContextValue` 等类型；无法转换的值进入缺失/冲突，不以字符串冒充事实。
5. `reconcile_facts` 合并带 `turn_id/source_span/confidence/polarity/status` 的事实账本；
   已确认值不可被后续模型覆盖。
6. `choose_action` 由服务端计算缺失字段，最多生成一个当前信息增益最高的问题；字段齐全
   才进入摘要复核，模型的 `ready_for_summary` 不能越权关闭采集。
7. 用户确认摘要后才产生 episodic memory 候选，并再次等待用户确认长期保存。

## 5. RAG 切分、召回和事实核验

知识导入先解析标题层级和内容块，不按固定字符硬切：H2/H3 形成 `parent_section`，
列表/表格/编号条目保持原子性，目标 450 字符、上限 700 字符，长段按句切并保留最多
80 字符上下文。每个 chunk 保存 `hospital_id/document_id/department_id/document_type/`
`version/effective_date/expires_at/content_hash/embedding_text`。

召回顺序是：

```text
hospital_id 硬过滤 + 文档 active/effective/expiry 过滤
  → dense vector top-40
  + lexical BM25-like top-40
  → Reciprocal Rank Fusion (k=60)
  → parent_section 去重/多样性
  → top evidence pack
```

不得先跨医院召回再让模型判断归属。科室路由还要先用结构化科室条件过滤（启用状态、
年龄、性别、转诊、排除规则），RAG 只在合法候选内提供接诊范围证据。

召回结果会被序列化为包含 `citation_id/content/department_id/source_url/verified_at/score`
的 evidence pack，明确进入 LangChain 路由模型的 prompt。模型只生成 `department_id、reason、
citation_ids、confidence`；`DepartmentRouteFactChecker` 再验证每个 ID 是否真实召回、同院、
同科室且文档已审核。失败则转人工/安全降级，不输出“看似有证据”的答案。

`scripts/evaluate_rag.py` 不再读取 JSONL 中预填的 retrieved IDs，而是对每条用例调用注入的
真实 retriever，再可选调用 draft 函数，计算 Recall@5、Recall@10、nDCG@5、引用精度和无证据
安全率。发布门槛为 Recall@5 ≥ 0.85、引用精度 100%、无证据安全率 100%，评测集至少 80 条。

## 6. 记忆策略

| 层 | 内容 | 生命周期 | 写入条件 |
|---|---|---|---|
| working | 当前消息、临时事实、待确认摘要 | Redis/session TTL | 运行时自动更新 |
| episodic | 已确认的一次预问诊/报告事件 | 默认 365 天 | 用户确认候选后 |
| semantic | 稳定偏好或长期健康事实 | 默认长期 | 用户明确确认；敏感字段需策略开启 |

所有长期写入先产生 `MemoryCandidate`，前端默认不勾选；用户确认或驳回后才改变状态。
SQL 适配器按用户隔离并用资料密钥加密 value；任何 `MemoryPort.write` 不得绕过确认策略。

## 7. 技能加载与复用

技能包只包含声明式 `manifest.toml` 和 `SKILL.md`：输入/输出契约、允许工具、所需上下文、
记忆策略和安全政策。`SkillLoader` 只从 allowlist 根目录加载，限制文件大小、校验目录与 ID、
计算内容 hash，不执行技能文件中的 Python。`SkillRegistry` 只把已审核 metadata 与应用代码中
显式注册的 handler 配对；模型只能看到当前任务允许的技能摘要。

## 8. 交付顺序和质量门

1. Core 契约与 reducer：不可变、医院隔离、预算/no-progress 单测。
2. Context/Skills/typed facts：来源哈希、字段校验、确认保护。
3. LangGraph 预问诊图：危险信号、追问、摘要复核、checkpoint。
4. RAG ingestion/retrieval/evidence pack/事实核验：真实评测入口。
5. Memory SQL adapter/API/UI：候选确认、加密、用户隔离。
6. Report workflow 与 MCP/地图适配器沿用相同 Core/Runtime 端口。
7. Frontend SSE、工具状态、引用、错误/取消/人工复核状态全覆盖。

发布前必须同时通过后端单元/集成/发布测试、前端 typecheck/build/test、RAG 质量门和安全回归；
任何跨医院引用、未授权工具、未经确认的敏感记忆或未核验模型草稿均为阻断缺陷。
