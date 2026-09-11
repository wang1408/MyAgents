# MediGuide 最小 Agent Loop

## 真实任务

给定用户当前预问诊对话、用户确认的结构化事实、目标医院和该院已审核知识，
系统需要继续收集缺失信息或给出带来源的科室路由建议。一次运行只有在下列结果之一
被明确记录时才算结束：继续追问、等待用户确认、完成、部分完成、失败或取消。

## 循环

```text
Task
  -> Context
  -> Decision
  -> optional ToolIntent
  -> Observation
  -> deterministic State update
  -> Result or next iteration
```

模型只能产生 `Decision` 或结构化候选。模型不能直接写入状态、数据库、记忆或运行日志。
工具、检索、模型输出和人工输入必须先归一化为 `Observation`，再由确定性 reducer 更新
`AgentState`。

## Core 与 Runtime

Core 是纯 Python 领域层，不导入 FastAPI、SQLAlchemy、LangChain 或 LangGraph。它定义：

- `Task`：本次运行的目标、主体、用户和医院边界；
- `AgentState`：消息、事实、观察、证据、当前阶段和迭代号；
- `Decision`：`ask_user`、`call_tool`、`draft_answer`、`request_human`、`complete`；
- `ToolIntent` 与 `Observation`：动作和动作结果；
- `AgentResult`：完整、部分、等待人工、失败或取消结果；
- 模型、工具、检索、记忆和事实审校端口。

Runtime 使用 LangGraph 执行条件边、循环、checkpoint 和人工中断，并负责：

- Run/Session 标识和隔离；
- 迭代、模型调用、工具调用、重试和时间预算；
- 取消、超时、恢复和无进展保护；
- append-only 产品事件、SSE 投影和 usage；
- 适配器错误到稳定错误码的映射。

LangChain 只出现在模型、Embedding、Retriever 和结构化输出适配器。产品 API 不暴露
LangChain 或 LangGraph 原始对象和回调。

## 预问诊图

```text
START
  -> load_context
  -> safety_scan
  -> extract_facts
  -> validate_facts
  -> reconcile_facts
  -> choose_action
       -> ask_user -> END
       -> summary_review -> interrupt
       -> retrieve_evidence
            -> package_evidence
            -> draft_answer
            -> verify_claims
            -> output_gate
                 -> repair_once
                 -> request_human
                 -> complete
```

危险信号、字段完成条件、医院隔离、文档有效期和引用归属是确定性规则。模型不能覆盖这些
规则。草稿最多修复一次；仍不满足证据要求时输出部分结果或请求人工核实。

## 运行事件

事件使用 `docs/contracts/agent-events.schema.json`。每个 Run 的 `sequence` 从 1 开始严格
递增。事件日志保存产品语义，原始模型回调仅用于适配器内部诊断。

终态为：

```text
completed | partial | awaiting_human | failed | cancelled
```

默认预算：预问诊单轮最多 6 次图循环、3 次模型调用和 45 秒；科室路由最多 10 次图循环、
4 次模型调用和 90 秒。用户取消不重试；临时网络或限流错误最多重试一次。一次迭代没有
新增 Observation、里程碑或终态时，以 `no_progress` 失败。

