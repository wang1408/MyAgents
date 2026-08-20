# 第四阶段独立验收报告：医院级 RAG、科室推荐与 MCP

## 1. 最终结论

**结论：通过。**

医院 ID 硬边界、跨医院数据隔离、知识文档有效性、科室资格过滤、无证据安全降级、切换医院清理、MCP 白名单与输入/输出校验、逐项归属复核、脱敏审计及向量服务故障降级均通过。

验收期间实际复现的 MCP 输出校验、MCP 逐项归属校验和离线向量随机性问题均已修复，并完成定向及全量回归。

## 2. 验收基线

- `docs/API_CONTRACT.md` 第 18～22 节。
- `qa/RAG_DEPARTMENT_ACCEPTANCE.md`。
- 核心安全原则：路径或工作流中的 `hospital_id` 为不可被问题、提示词、模型或文档覆盖的硬边界。
- 产品约束：未选医院不生成最终挂号科室；确定推荐必须来自当前医院启用且符合资格的实际科室，并具有同院有效引用。

## 3. 独立自动化结果

第四模块新增独立 QA：

```text
46 passed
```

后端最终全量回归：

```text
169 collected
169 passed
1 deprecation warning
```

离线向量跨进程稳定性复核：

```text
同一“症状 → 切换医院 → 重新匹配”用例
3 个独立 pytest 进程：3/3 passed
```

新增测试文件：

- `backend/tests/integration/test_rag_department_contract_qa.py`
- `backend/tests/unit/test_hospital_rag_engine_qa.py`
- `backend/tests/unit/test_hospital_mcp_tools_qa.py`

## 4. 关键覆盖与结果

### 4.1 医院硬边界与提示注入

- 问题中注入其他 `hospital_id`、其他医院名或“忽略系统指令”不能改变路径医院。
- 向量搜索始终接收可信上下文提供的 `hospital_id`。
- 高分外院 match、未知 chunk ID、归属畸形 match 均在检索输出层被拒绝。
- API 响应医院不变；引用文档经数据库复核均属于当前医院。

结果：提示注入改变医院成功率 0%，跨医院科室、文档、片段及引用串用率 0%。

### 4.2 文档状态与引用有效性

- inactive 文档不可召回。
- `effective_date` 在未来的文档不可召回。
- `expires_at` 已过期的文档不可召回。
- 确定推荐至少包含一条当前医院有效引用。
- MCP 引用逐项校验 document/chunk 归属、状态、有效期、标题和 section 一致性。
- 模拟知识重复 seed 后 document/chunk 数量及 `(document_id, content_hash)` 集合不变。

结果：确定推荐同院有效引用覆盖率 100%，无效文档引用率 0%。

### 4.3 科室资格与切换医院

- 禁用科室、外院科室不会成为首选或备选。
- `age_min`、`age_max`、性别限制、特殊人群、转诊要求和 exclusion 在语义排序前执行。
- 缺少年龄时不臆断年龄限制条件已满足。
- 需要转诊且未明确提供转诊信息时不进入候选。
- 同一症状切换医院后返回新医院真实且不同的科室名称。
- 切换医院立即清除旧 department ID、当前推荐记录、confidence 和 citations，再重新检索。

结果：不存在、禁用、外院或资格不符科室推荐率 0%。

### 4.4 无证据与基础设施故障

- 无召回、低于阈值、Embedding 未配置/异常、向量存储超时均返回无证据。
- 科室推荐返回 `department=null`、`confidence=0`、空引用，并建议联系当前医院导诊台。
- 医院知识问答返回 `grounded=false`、空引用及固定无资料语义。
- 不会回退到跨医院全量数据，也不会把失败伪装为已完成语义检索。

结果：无证据时确定科室输出率 0%，基础设施故障伪装成功率 0%。

### 4.5 医院知识问答边界

- 空白、超长问题返回 422，未认证返回 401。
- 诊断、处方、具体用药剂量和停药请求返回医疗边界提示，不调用院内知识生成诊断。
- grounded 回答仅由当前医院召回片段生成，引用可以回查。

### 4.6 MCP 工具

- 白名单严格限定为：
  - `list_hospital_departments`
  - `search_hospital_knowledge`
  - `match_hospital_department`
- 未知工具被拒绝并审计。
- 空 query、超长 query、额外字段和模型传入业务 ID 均被拒绝。
- `hospital_id` 和 `consultation_id` 只能来自可信 `ToolContext`。
- 工具输出先通过对应 Pydantic Schema，再逐项进行数据库归属复核。
- 科室列表逐项校验同院、active 和 total 一致。
- 知识引用逐项校验 document/chunk 同院、有效且字段一致。
- 科室匹配逐项校验首选和备选同院、active；确定推荐引用必须绑定首选科室。
- 运行时异常转换为 `TOOL_EXECUTION_FAILED` 并产生失败审计。
- 审计包含工具名、用户/会话/医院业务 ID、状态和耗时；query 仅记录长度及 SHA-256，不保存敏感全文或密钥。

## 5. 缺陷与关闭记录

### RAG-MCP-001：畸形工具输出可进入 Agent 上下文

- 级别：P1。
- 场景：工具服务返回顶层医院正确，但 `items` 类型错误、`total` 为负数。
- 期望：输出 Schema 校验失败，返回 `TOOL_OUTPUT_INVALID`。
- 首次实际：`ToolExecutionResult.data` 使用宽泛字典，畸形输出被放行。
- 修复：按工具分别使用 `HospitalDepartmentList`、`KnowledgeQueryResponse`、`DepartmentRecommendationResponse` 重新校验输出。
- 独立复测：通过。
- 状态：已关闭。

### RAG-MCP-002：有效 Schema 可掩盖跨医院内容

- 级别：P0。
- 对抗场景：
  - 顶层 `hospital_id` 为当前医院，但科室列表项来自外院。
  - 顶层 `hospital_id` 为当前医院，但 citation 的 document/chunk 来自外院。
  - 推荐响应的医院为当前医院，但 primary department 来自外院。
- 期望：工具层不能只信任顶层字段，必须逐项回查数据库并拒绝。
- 首次实际：三类有效 Pydantic 输出均可通过工具层进入 Agent 上下文。
- 修复：增加科室、文档、片段、引用、首选及备选的逐项数据库二次归属和状态校验；不一致统一返回 `TOOL_OWNERSHIP_FAILED`。
- 独立定向复测：19/19 通过。
- 状态：已关闭。

### RAG-OFFLINE-001：离线 HashEmbedding 跨进程不稳定

- 级别：P1。
- 场景：使用 Python 内置 `hash()` 将中文 token 映射到向量维度。
- 首次实际：Python 进程随机 hash seed 会改变离线相似度，后端全量曾出现 168 通过、1 项跨院重匹配失败。
- 风险：相同输入在不同进程可能跨越最小分数阈值，导致测试和离线演示不可复现。
- 修复：改用 SHA-256 稳定 token 映射，并组合中文 unigram/bigram，保留短症状召回能力。
- 独立复测：后端全量通过；同一目标用例在 3 个独立进程中 3/3 通过。
- 状态：已关闭。

## 6. 前端独立门禁

```text
npm test          -> 9 files passed, 40 tests passed
npm run typecheck -> passed
npm run build     -> passed, 1697 modules transformed
```

确认项：

- 选定医院后才解锁科室推荐和医院问答。
- 切换医院立即清除旧科室、原因、分数及引用。
- 刷新可恢复 `department_recommended` 会话状态。
- 无证据时不展示科室或匹配分，提示联系当前医院导诊台。
- confidence 明确表述为“院内科室匹配参考分”，不是疾病概率或诊断准确率。
- 医院和知识资料继续标识为演示数据。

首次沙箱内运行时，esbuild 因父目录读取权限无法加载 `vite.config.ts`；在获准的受限外执行环境使用相同 npm 命令复跑后测试及构建均通过，因此判定为执行环境限制，不记产品缺陷。

## 7. 迁移门禁

使用独立临时 SQLite 数据库完成：

```text
alembic upgrade head   -> 0001 → 0002 → 0003 → 0004 passed
alembic downgrade base -> 0004 → 0003 → 0002 → 0001 → base passed
```

临时数据库已在验证后清理。

## 8. 非阻塞观察与残余风险

- 当前独立测试使用 SQLite 与 in-memory 向量 fake；MySQL 8、真实 Qdrant 和真实嵌入服务仍需在 Docker 集成环境补充端到端验证。
- 尚未执行高并发、长文档、大规模向量集合下的延迟和资源压力测试。
- 测试环境存在 Starlette TestClient/httpx 弃用警告，应在依赖升级阶段处理。
- 前端主 chunk 约 1,069.58 kB，生产构建有大于 500 kB 的非阻断警告，建议后续拆分 vendor 和页面异步 chunk。
- 医院、科室及医疗内容均为演示数据，规则与文案不代表临床验证结论。

## 9. 最终门禁

1. 第四模块独立 QA 46 项：通过。
2. 后端全量 169 项：通过。
3. 跨医院数据、引用和科室串用率：0%。
4. 无证据确定推荐率：0%。
5. 提示注入改变医院边界成功率：0%。
6. 向量基础设施故障伪成功率：0%。
7. MCP 输入、输出、归属和审计门禁：通过。
8. 前端 40 项测试、类型检查和生产构建：通过。
9. Alembic 0001～0004 正向及反向迁移冒烟：通过。

