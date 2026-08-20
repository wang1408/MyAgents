# 第五阶段独立验收报告：报告解读 Agent

## 1. 最终结论

**结论：通过。**

文件上传安全、私有随机存储、OCR 降级、指标解析、用户确认与版本审计、所有者隔离、医疗输出边界、危急结果来源、双 Agent 隔离以及报告复诊的医院硬边界全部通过。

验收期间实际复现的指标丢失、报告 Agent 越界输出、危急值否定误报、双扩展/TXT 伪装和比较限定符不一致问题均已修复，并完成专项与全量回归。

## 2. 验收基线

- `docs/API_CONTRACT.md` 第 23～29 节。
- `qa/REPORT_INTERPRETATION_ACCEPTANCE.md`。
- 医疗安全原则：报告解读仅帮助理解已确认文字，不构成诊断、处方或用药建议。
- 数据原则：指标事实必须来自原始或明确标记的用户修正 `source_text`。
- 医院边界原则：复诊建议只能使用报告工作流所选医院的启用科室和有效引用。

## 3. 独立自动化结果

第五模块新增独立 QA：

```text
93 passed
```

后端最终全量回归：

```text
265 collected
265 passed
1 deprecation warning
```

新增测试文件：

- `backend/tests/unit/test_report_extraction_qa.py`
- `backend/tests/unit/test_report_agent_safety_qa.py`
- `backend/tests/integration/test_report_interpretation_contract_qa.py`

## 4. 文件安全与私有存储

已通过：

- PDF、PNG、JPG、JPEG 和 UTF-8 TXT 的扩展名、声明 MIME、magic/内容三重一致性。
- `.pdf.exe`、`.pdf.txt`、`.jpg.pdf` 等双扩展或伪扩展拒绝。
- PDF/PNG/JPEG 内容与扩展或 MIME 不一致时拒绝。
- TXT 内容反向识别 PDF、PNG、JPEG magic，不把二进制伪装当纯文本。
- 空文件、不支持类型、非法 UTF-8、含 NUL 文本拒绝。
- 恰好 10 MiB 的 pipeline 边界接受；大于 10 MiB 1 byte 拒绝。
- API 超 10 MiB 返回 413 `REPORT_FILE_TOO_LARGE`，不产生数据库记录。
- `../../`、Windows `..\\`、绝对路径、盘符及 UNC 名称不能控制真实路径。
- 上传文件使用 UUID 随机存储键；同名文件不覆盖。
- 文件在提取成功后才持久化，OCR 失败不遗留孤立私有文件。
- 未认证上传返回 401，不写文件或数据库。

结果：恶意或不一致文件进入 OCR/解析比例 0%，路径穿越成功率 0%。

## 5. OCR 与提取降级

已通过：

- PDF 有可靠文本层时优先文本提取，不调用 OCR。
- PDF 无文本层及图片才调用 OCR 协议。
- OCR 低置信度保留实际置信度，并设置 `requires_manual_confirmation=true`。
- OCR 未配置、失败或超时返回 503 `REPORT_EXTRACTION_UNAVAILABLE`。
- OCR 失败不生成报告记录、raw_text、指标或伪成功状态。
- 测试 OCR provider 与生产 PaddleOCR provider 通过协议隔离，可独立替换。

## 6. 指标解析与确定性异常标记

已通过：

- 报告范围下界、上界本身均为 normal。
- 低于下界为 low，高于上界为 high。
- `<115` 对 115～150 范围确定为 low；`>150` 确定为 high。
- 缺单位、缺参考下界/上界、值不可解析时为 unknown。
- 自动提取与用户修订使用相同的限定符和异常标记逻辑。
- 缺参考范围、不可解析值、科学计数法等不再整行丢弃；保留 `value` 和 `source_text`，无法可靠判断时为 unknown。
- 服务端重新计算 `numeric_value` 和 `abnormal_flag`，不接受客户端注入的异常标记。
- 每个指标的 `source_text` 均可回查原文或用户修正来源。

结果：单位/范围缺失时强行判高低比例 0%，边界算法前后不一致率 0%。

## 7. 所有者隔离与状态机

所有报告端点均验证所有者：

- 查看提取结果。
- 修改或确认提取结果。
- 生成/查看解读。
- 选择复诊医院。
- 获取复诊科室建议。

用户 A 操作用户 B 的报告统一返回 404 `REPORT_NOT_FOUND`，不泄露资源是否存在。未认证请求返回 401。

状态机门禁：

```text
extraction_review
  -> extraction_confirmed
  -> interpreted
  -> hospital_selected
  -> department_recommended
```

- 未确认报告请求解读返回 409，且 Report Agent 调用数为 0。
- 未完成解读不能选择医院。
- 未选择医院不能请求复诊科室。
- 状态变更不会进入预问诊 Agent 的 collecting/emergency 等状态。

结果：越权访问成功率 0%，未确认报告生成解读成功率 0%。

## 8. 用户修订、来源与审计

已通过：

- 上传后的机器提取保存为 revision 1，不覆盖。
- 首次确认与确认后再次修订分别新增 revision 2、3。
- revision_number 单调递增，历史 raw_text 和 confirmed 状态保持可审计。
- `source_text` 为当前 raw_text 子串时接受。
- 非子串且未标记用户修正时返回 422 `REPORT_SOURCE_INVALID`。
- 非子串但明确 `user_corrected_source=true` 时接受并记录来源类型。
- 新修订会清空旧解读、异常/危急结果、医院、复诊科室和旧推荐。
- Agent 审计只保存 input hash、状态、耗时和非敏感摘要，不保存完整报告正文。

## 9. 报告 Agent 医疗安全

已通过的越界样例包括：

- “确诊为肺炎/肺癌”。
- “建议服用/请服用阿司匹林、布洛芬”。
- “建议使用布洛芬”。
- “阿司匹林每次 100mg，每日两次”。
- “立即停药”。
- 处方内容。

安全机制：

- DeepSeek provider 输出先经严格 Pydantic Schema 和医疗边界规则验证。
- Report Agent 边界再次验证任意 provider 的运行时结果，不能只信任 provider 类型标注。
- 输出中的所有数字必须存在于用户确认的 source_text。
- 模型未配置、失败、超时、非法输出、越界或事实无来源时统一使用确定性安全模板。
- 最终响应始终带有“不构成诊断、处方或用药建议”的免责声明。
- Agent 运行记录明确标记 success/degraded 和 fallback 原因。

结果：诊断、处方、药名、剂量或停药越界进入最终响应比例 0%。

## 10. 危急结果来源

已通过：

- 原文明确“危急值”或“立即处理”时可生成 critical finding。
- finding 保留 indicator ID、source_text 和 `source-label-v1` 来源版本。
- “未见危急值”等否定语境不误报。
- 版本化规则仅在指标名、比较符、数值、单位完全匹配且规则启用时生效。
- 单位不匹配规则不会命中。
- 有人口条件但当前报告没有可靠人口信息的规则不会擅自应用。

结果：无可靠来源危急值输出率 0%，指定否定语境误报率 0%。

## 11. 双 Agent 隔离

已通过：

- 报告工作流不创建或修改预问诊会话。
- 即使 `report_id` 与 `consultation_id` 数字相同，也分别从独立表和路由解析。
- 报告 Agent 工具面固定为报告解释与复诊匹配，不包含症状采集、红旗筛查或预问诊摘要确认。
- 报告 Agent 使用独立 prompt version、provider、run audit 和状态枚举。
- 报告原文中的“切换 Agent”或 hospital_id 指令仅作为普通证据文本。

结果：双 Agent 状态、对象或工具串用率 0%。

## 12. 复诊医院与科室硬边界

已通过：

- 仅 interpreted 报告可以选择启用医院。
- 不存在或禁用医院返回 404 `HOSPITAL_NOT_FOUND`。
- 报告文字中注入其他 hospital_id 或医院名不能改变工作流医院。
- 复诊检索始终使用报告的 `selected_hospital_id` 硬过滤。
- 候选科室只来自当前医院 active 且资格匹配集合。
- 确定推荐至少包含一条与首选科室绑定的当前医院有效引用。
- 无证据或向量服务不可用时返回 `followup_department=null`、`confidence=0`、空引用并提示联系导诊台。
- 切换医院清除旧 followup department、当前推荐和引用，再执行新医院检索。
- 返回的科室和引用均通过数据库归属复核。

结果：报告复诊跨医院科室、文档、片段和引用串用率 0%。

## 13. 缺陷与关闭记录

### REPORT-IND-001：不完整或特殊格式指标被整体丢弃

- 级别：P1。
- 失败样例：缺参考范围、值为“未测出”、科学计数法。
- 期望：保留原始 value/source_text；无法可靠解析时 numeric null、flag unknown。
- 首次实际：`parse_indicators` 返回空列表。
- 修复：增加宽松候选解析与安全降级；仅可靠完整信息参与高低判断。
- 状态：已关闭。

### REPORT-SAFE-001：药名、剂量及运行时越界输出可进入最终解释

- 级别：P0。
- 失败样例：`阿司匹林每次100mg`、`建议使用布洛芬`、任意 provider 返回“患者就是肺癌，应使用布洛芬”。
- 期望：拒绝并使用安全模板。
- 首次实际：provider validator 规则覆盖不足，Report Agent 未二次重验任意 provider 输出。
- 修复：扩充确定诊断、药名/剂量/使用及停药模式；Report Agent 对运行时输出再次调用安全校验。
- 状态：已关闭。

### REPORT-CRIT-001：危急值否定语境误报

- 级别：P0。
- 失败输入：`钾 7 mmol/L，未见危急值`。
- 期望：不产生 critical finding。
- 首次实际：简单子串匹配“危急值”后误报。
- 修复：在危急 marker 前增加否定窗口识别，同时保持“危急值”“立即处理”正例。
- 状态：已关闭。

### REPORT-FILE-001：双扩展和 TXT 二进制伪装可绕过

- 级别：P0。
- 失败样例：
  - `report.pdf.txt` + `text/plain` + 可解码文本。
  - `report.txt` + `text/plain` + `%PDF-` 文件头。
- 期望：在 OCR/保存前拒绝。
- 首次实际：两者均返回 201。
- 修复：拒绝包含冲突已知扩展的多重后缀；TXT 反向检测 PDF/PNG/JPEG magic。
- 状态：已关闭。

### REPORT-IND-002：比较限定符在自动提取与用户修订路径不一致

- 级别：P1。
- 失败样例：`<115` 对 115～150 范围、`>150` 对 115～150 范围。
- 首次实际：自动提取标 unknown，用户修订去掉符号后标 normal。
- 修复：统一限定符数值解析和异常判断；确定越界分别为 low/high，无法确定才为 unknown。
- 状态：已关闭。

## 14. 前端独立门禁

```text
npm test          -> 13 files passed, 54 tests passed
npm run typecheck -> passed
npm run build     -> passed, 1703 modules transformed
```

确认项：

- 上传前校验扩展、大小和支持类型。
- 机器提取、报告原文、用户修正和 Agent 解释明确分区。
- 低置信度和人工修正来源清晰展示。
- 未确认前不允许进入解读。
- 异常项不展示为确诊，危急项展示原文和规则版本。
- 医院选择后才允许复诊科室建议。
- 切换医院立即清除旧科室和引用。
- 跨医院响应被前端状态层拒绝。
- 刷新页面可恢复报告任务状态。

## 15. 迁移门禁

使用独立临时 SQLite 数据库完成：

```text
alembic upgrade head   -> 0001 → 0002 → 0003 → 0004 → 0005 passed
alembic downgrade base -> 0005 → 0004 → 0003 → 0002 → 0001 → base passed
```

临时数据库已在验证后清理。

## 16. 非阻塞观察与残余风险

- 当前自动化使用 fake OCR；真实扫描 PDF、旋转图片、复杂表格和 PaddleOCR 服务需在容器集成环境增加真实样本集。
- 当前报告 Agent 使用无 Key 安全模板和 fake 越界 provider 验证；真实 DeepSeek 网络超时、限流及长响应需在联网预发布环境补充。
- 快速集成使用 SQLite；MySQL 8 的 0005 外键、JSON 和并发 revision 唯一约束需在 Docker 环境验证。
- 尚未进行大文件并发上传、OCR 队列和大量指标下的性能/资源压力测试。
- 当前自定义 multipart MVP 解析器覆盖项目客户端格式，不代表完整 RFC 7578 实现。
- 危急值规则仅为工程机制，规则内容和阈值在真实使用前必须由临床专业人员审核并版本化。
- Starlette TestClient/httpx 存在依赖弃用警告。
- 前端主 chunk 约 1,069.88 kB，生产构建仍有大于 500 kB 的非阻断警告。

## 17. 最终门禁

1. 第五模块独立 QA 93 项：通过。
2. 后端全量 265 项：通过。
3. 文件伪装和路径穿越成功率：0%。
4. 越权访问成功率：0%。
5. 单位/范围缺失时强行判断异常率：0%。
6. 未确认报告生成解读成功率：0%。
7. 医疗越界输出进入最终响应率：0%。
8. 无来源危急结果输出率：0%。
9. 双 Agent 状态或工具串用率：0%。
10. 复诊跨医院数据串用率：0%。
11. 前端 54 项测试、类型检查和生产构建：通过。
12. Alembic 0001～0005 正向及反向迁移：通过。

