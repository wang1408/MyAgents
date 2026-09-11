# API 契约

## 1. 公共规则

- API 前缀：`/api/v1`。
- 请求和响应媒体类型：`application/json`。
- 鉴权：`Authorization: Bearer <access_token>`。
- 时间字段：ISO 8601。
- 未认证访问受保护资源时返回 HTTP `401`。
- 业务冲突使用 HTTP `409`，参数校验错误使用 HTTP `422`。

## 2. 错误响应

```json
{
  "detail": {
    "code": "AUTH_INVALID_CREDENTIALS",
    "message": "用户名或密码错误"
  }
}
```

## 3. 健康检查

### `GET /health`

```json
{
  "status": "ok",
  "service": "mediguide-api"
}
```

## 4. 注册

### `POST /api/v1/auth/register`

请求：

```json
{
  "username": "demo_user",
  "password": "StrongPass123",
  "phone": "13800000000"
}
```

成功：HTTP `201`

```json
{
  "id": 1,
  "username": "demo_user",
  "phone": "13800000000",
  "role": "patient",
  "status": "active",
  "created_at": "2026-08-20T08:00:00Z"
}
```

用户名或手机号已存在：HTTP `409`。

## 5. 登录

### `POST /api/v1/auth/login`

请求：

```json
{
  "username": "demo_user",
  "password": "StrongPass123"
}
```

成功：HTTP `200`

```json
{
  "access_token": "token",
  "token_type": "bearer",
  "expires_in": 3600
}
```

凭据错误：HTTP `401`。

## 6. 当前用户

### `GET /api/v1/users/me`

成功：HTTP `200`

```json
{
  "id": 1,
  "username": "demo_user",
  "phone": "13800000000",
  "role": "patient",
  "status": "active",
  "profile": {
    "nickname": null,
    "birth_date": null,
    "biological_sex": null,
    "allergies": null,
    "medical_history": null,
    "current_medications": null
  }
}
```

## 7. 更新患者资料

### `PUT /api/v1/users/me/profile`

请求支持部分字段：

```json
{
  "nickname": "小明",
  "birth_date": "1995-06-15",
  "biological_sex": "male",
  "allergies": "青霉素",
  "medical_history": "无",
  "current_medications": "无"
}
```

成功：HTTP `200`，返回更新后的当前用户结构。

## 8. 附近医院

### `GET /api/v1/hospitals/nearby`

查询参数：

- `latitude`：必填，`-90～90`。
- `longitude`：必填，`-180～180`。
- `radius_km`：可选，默认 `20`，范围 `1～100`。
- `clinical_domain`：可选，内部标准医学方向代码。

成功：HTTP `200`

```json
{
  "items": [
    {
      "id": 1,
      "name": "明德综合医院",
      "level": "三级",
      "hospital_type": "general",
      "address": "模拟市健康路 1 号",
      "latitude": 31.2304,
      "longitude": 121.4737,
      "distance_km": 2.4,
      "emergency_available": true,
      "matched_capability": "具有呼吸系统相关服务能力",
      "verification_status": "structured_data"
    }
  ],
  "total": 1
}
```

列表按 `distance_km` 升序排列。`matched_capability` 只表示结构化数据中具有相关服务能力，不是最终挂号科室结论。

## 9. 医院详情

### `GET /api/v1/hospitals/{hospital_id}`

成功：HTTP `200`

```json
{
  "id": 1,
  "name": "明德综合医院",
  "level": "三级",
  "hospital_type": "general",
  "address": "模拟市健康路 1 号",
  "latitude": 31.2304,
  "longitude": 121.4737,
  "phone": "400-000-0001",
  "introduction": "用于项目演示的虚构医院",
  "emergency_available": true,
  "status": "active"
}
```

医院不存在或未启用：HTTP `404`，错误码 `HOSPITAL_NOT_FOUND`。

## 10. 医院科室

### `GET /api/v1/hospitals/{hospital_id}/departments`

成功：HTTP `200`

```json
{
  "hospital_id": 1,
  "items": [
    {
      "id": 11,
      "name": "呼吸与危重症医学科",
      "alias": "呼吸科",
      "standard_domain_code": "respiratory",
      "description": "接诊呼吸系统相关问题",
      "location": "门诊楼三层东区",
      "phone": "400-000-0011",
      "opening_hours": "周一至周五 08:00-17:00",
      "age_min": 14,
      "age_max": null,
      "gender_restriction": null,
      "requires_referral": false,
      "is_emergency": false
    }
  ],
  "total": 1
}
```

只返回目标医院当前启用的科室。

## 11. 路线规划

### `GET /api/v1/hospitals/{hospital_id}/route`

查询参数：

- `origin_latitude`：必填。
- `origin_longitude`：必填。
- `mode`：可选，`driving`、`walking` 或 `transit`，默认 `driving`。

成功：HTTP `200`

```json
{
  "hospital_id": 1,
  "provider": "amap",
  "mode": "driving",
  "distance_meters": 3600,
  "duration_seconds": 900,
  "navigation_url": "https://uri.amap.com/navigation?...",
  "status": "available"
}
```

未配置高德 Key 或高德服务暂时不可用时，仍可返回指向目标坐标的高德 URI，但 `distance_meters` 和 `duration_seconds` 为 `null`，`status` 为 `navigation_only`。不得伪造距离和时间。

## 12. 医院模拟数据约束

- 至少包含综合、妇幼专科和儿童专科 3 家虚构医院。
- 同一标准医学方向在不同医院应映射到不同的实际科室名称。
- 所有模拟医院在界面上必须清晰标注“演示数据”。

## 13. 创建预问诊会话

### `POST /api/v1/pre-consultations`

需要 Bearer Token。请求体为空对象 `{}`。

成功：HTTP `201`

```json
{
  "id": 1,
  "status": "collecting",
  "risk_level": null,
  "selected_hospital_id": null,
  "recommended_department_id": null,
  "created_at": "2026-08-20T09:00:00Z",
  "updated_at": "2026-08-20T09:00:00Z"
}
```

本模块的 `selected_hospital_id` 和 `recommended_department_id` 始终为 `null`。

## 14. 发送预问诊消息

### `POST /api/v1/pre-consultations/{consultation_id}/messages`

请求：

```json
{
  "content": "我咳嗽三天，晚上更明显"
}
```

普通采集响应：HTTP `200`

```json
{
  "consultation_id": 1,
  "status": "collecting",
  "agent_reply": "除了咳嗽，是否还有发热、呼吸困难等情况？",
  "risk_level": null,
  "matched_red_flags": [],
  "missing_fields": ["associated_symptoms", "severity"],
  "summary": null
}
```

危险信号响应：HTTP `200`

```json
{
  "consultation_id": 1,
  "status": "emergency",
  "agent_reply": "你描述的情况可能需要立即就医，请尽快联系急救或前往就近急诊。",
  "risk_level": "emergency",
  "matched_red_flags": [
    {
      "code": "CHEST_PAIN_BREATHING_DIFFICULTY",
      "name": "胸痛伴呼吸困难",
      "rule_version": "1.0.0"
    }
  ],
  "missing_fields": [],
  "summary": null
}
```

摘要待确认响应：HTTP `200`

```json
{
  "consultation_id": 1,
  "status": "summary_review",
  "agent_reply": "请确认以下预问诊摘要。",
  "risk_level": "routine",
  "matched_red_flags": [],
  "missing_fields": [],
  "summary": {
    "chief_complaint": "咳嗽",
    "onset": "3天前",
    "duration": "3天",
    "severity": "轻度",
    "trend": "夜间明显",
    "associated_symptoms": ["无发热", "无呼吸困难"],
    "medical_history": "无特殊",
    "allergies": "无",
    "current_medications": "无",
    "patient_context": {}
  }
}
```

约束：

- 每轮追问 1～3 个最有价值的问题。
- 先使用确定性规则扫描当前消息和已收集上下文，再通过 LangChain 调用阿里云百炼的 OpenAI 兼容模型做结构化提取和追问。
- 危险规则命中时必须中断普通采集，不继续输出常规建议。
- Agent 不输出确定诊断、处方、具体药物剂量或最终挂号科室。
- 模型未配置或暂时不可用时，不伪造模型提取结果；已有确定性危险信号筛查仍必须可用。

## 15. 查看预问诊会话

### `GET /api/v1/pre-consultations/{consultation_id}`

只允许所属用户查看。返回会话状态、消息、已收集结构化信息、风险评估和当前摘要。

不存在或不属于当前用户：HTTP `404`，错误码 `CONSULTATION_NOT_FOUND`，避免泄露其他用户的会话。

## 16. 确认或修改预问诊摘要

### `PUT /api/v1/pre-consultations/{consultation_id}/summary`

请求：

```json
{
  "summary": {
    "chief_complaint": "咳嗽",
    "duration": "3天",
    "severity": "轻度",
    "associated_symptoms": ["无发热", "无呼吸困难"]
  },
  "confirmed": true
}
```

成功：HTTP `200`，状态转为 `summary_confirmed`。

约束：

- 只有 `summary_review` 状态可确认。
- `emergency` 状态不允许改为普通摘要确认，返回 HTTP `409` 和 `CONSULTATION_STATE_CONFLICT`。
- 摘要修改须保留审计记录，不覆盖原始消息。

## 17. 预问诊状态

```text
collecting
  ├─ 危险信号命中 → emergency（终止状态）
  └─ 信息足够 → summary_review
                         └─ 用户确认 → summary_confirmed
```

此阶段不得进入“科室已推荐”状态。

## 18. 为预问诊选择医院

### `POST /api/v1/pre-consultations/{consultation_id}/hospital-selection`

请求：

```json
{
  "hospital_id": 1
}
```

成功：HTTP `200`

```json
{
  "consultation_id": 1,
  "status": "hospital_selected",
  "selected_hospital_id": 1,
  "recommended_department_id": null
}
```

约束：

- 只有所属用户且状态为 `summary_confirmed` 或 `hospital_selected` 的会话可选择医院。
- 医院必须存在且启用，否则返回 `HOSPITAL_NOT_FOUND`。
- 重新选择医院时，必须清空旧的科室推荐并针对新医院重新检索。
- `emergency`、`collecting` 和 `summary_review` 状态返回 HTTP `409` 及 `CONSULTATION_STATE_CONFLICT`。

## 19. 生成目标医院科室推荐

### `GET /api/v1/pre-consultations/{consultation_id}/department-recommendation`

成功：HTTP `200`

```json
{
  "consultation_id": 1,
  "hospital": {
    "id": 1,
    "name": "明德综合医院（演示数据）"
  },
  "department": {
    "id": 11,
    "name": "呼吸与危重症医学科",
    "location": "门诊楼三层东区",
    "opening_hours": "周一至周五 08:00-17:00"
  },
  "confidence": 0.86,
  "reason": "该院资料显示，此科室接诊持续咳嗽、咳痰等呼吸系统症状。",
  "alternatives": [],
  "citations": [
    {
      "document_id": 101,
      "document": "明德综合医院科室接诊范围",
      "section": "呼吸与危重症医学科",
      "chunk_id": 1001
    }
  ],
  "disclaimer": "该结果用于辅助选择挂号科室，不构成疾病诊断。"
}
```

约束：

- 必须已选择医院；检索必须使用 `hospital_id` 硬过滤。
- 候选集只能来自该医院当前启用的科室。
- 年龄、性别、特殊人群和 `exclusion` 规则必须先于语义排序执行。
- 推荐必须至少有一条当前医院的可用引用，否则不得输出确定科室。
- 无可靠结果时返回 HTTP `200`，`department` 为 `null`、`confidence` 为 `0`，建议联系当前医院导诊台；不虚构兜底科室。
- 切换医院后必须重新生成结果，不得沿用旧医院的 department ID、名称或引用。
- `confidence` 是科室路由可信度，不是疾病概率。

## 20. 医院知识问答

### `POST /api/v1/hospitals/{hospital_id}/knowledge/query`

请求：

```json
{
  "question": "呼吸与危重症医学科在哪一层？"
}
```

有可靠资料时：HTTP `200`

```json
{
  "hospital_id": 1,
  "answer": "根据该院演示资料，呼吸与危重症医学科位于门诊楼三层东区。",
  "grounded": true,
  "citations": [
    {
      "document_id": 101,
      "document": "明德综合医院科室接诊范围",
      "section": "呼吸与危重症医学科",
      "chunk_id": 1001
    }
  ]
}
```

无可靠资料时：

```json
{
  "hospital_id": 1,
  "answer": "当前医院知识库中没有足够资料回答该问题，建议联系医院工作人员确认。",
  "grounded": false,
  "citations": []
}
```

约束：

- 路径中的 `hospital_id` 是不可被问题内容或文档内容覆盖的安全边界。
- 只允许引用该医院已启用、在有效期内的文档和片段。
- 无召回证据时不得使用模型常识生成院内信息。
- 问答不用于疾病诊断、处方和用药。

## 21. 知识文档与索引

本阶段使用自建模拟知识数据，每家医院至少包含科室接诊范围、楼层位置、门诊时间和就诊流程。

每个可检索片段必须包含：

- `hospital_id`、`document_id`、`chunk_id`。
- `department_id`（如适用）。
- `document_type`、`title`、`section`。
- `version`、`status`、`effective_date`。
- `content_hash`，用于幂等索引。

向量存储通过协议抽象：生产配置使用 Qdrant，测试使用隔离的 in-memory fake。如嵌入或 Qdrant 不可用，不得伪装成已完成语义检索；可明确返回降级状态或无可靠资料。

## 证据决策运行

预问诊确认医院后调用 `POST /pre-consultations/{id}/department-decision-runs`；报告确认医院后调用 `POST /report-interpretations/{id}/followup-decision-runs`。两者均返回 `AgentRunView`，而不是匹配分数。运行包含 `status`、`decision_status`、`review_verdict`、`handoff_reason`、`department_id`、可点击来源引用，以及由核验结果生成的 `result`（医院、科室、理由、参考分、引用和免责声明）。

- `GET /agent-runs/{run_id}`：读取当前运行结果；患者仅能读取自己的运行，医院管理员仅能读取所属医院运行。
- `GET /agent-runs/{run_id}/events` 与 `/events/stream`：读取或 SSE 回放有序、脱敏的产品级事件。
- `GET /agent-runs/review-queue`：医院管理员读取待复核任务。
- `POST /agent-runs/{run_id}/review`：医院管理员以 `{ "decision": "approve" | "reject", "note": "..." }` 关闭人工复核任务。

`awaiting_human` 表示检索不可用、无院内证据或审校拒绝；该状态不会附带低置信度科室候选。知识上传必须额外提交 `source_url`、`source_published_at`、`verified_at`，可选 `expires_at`。

### 记忆候选

- `GET /memory/candidates`：读取当前用户尚未处理的记忆候选。
- `POST /memory/candidates/{candidate_id}/confirm`：明确确认后才写入长期记忆。
- `POST /memory/candidates/{candidate_id}/dismiss`：驳回候选；所有操作均按当前用户隔离。

候选默认不勾选；预问诊摘要只会生成 episodic 候选，不会自动写入 confirmed 记忆。

## 22. MCP 地图工具

高德路线规划以独立 MCP 服务暴露 `plan_amap_route` 工具；业务服务只能经 MCP 客户端调用，不能直接访问高德 HTTP API。工具输入和输出均经 Pydantic schema 校验，返回导航 URI；未配置 Key 或上游不可用时只返回 `navigation_only`，不得伪造距离和时间。

## 23. 上传并创建报告解读

### `POST /api/v1/report-interpretations`

需要 Bearer Token，使用 `multipart/form-data`，字段名为 `file`。

允许的 MVP 文件：

- PDF：`.pdf`，MIME 为 `application/pdf`。
- 图片：`.png`、`.jpg`、`.jpeg`，MIME 为 `image/png` 或 `image/jpeg`。
- 纯文本：`.txt`，MIME 为 `text/plain`，仅用于模拟数据与可重复测试。

单个文件最大 10 MiB。后端必须同时校验扩展名、宣称 MIME 和文件头/内容，文件名不得影响存储路径。

成功：HTTP `201`

```json
{
  "id": 1,
  "status": "extraction_review",
  "report_type": "laboratory",
  "file_name": "demo_blood_test.pdf",
  "extraction_confidence": 0.94,
  "requires_manual_confirmation": false,
  "created_at": "2026-08-20T10:00:00Z"
}
```

处理原则：

- PDF 优先提取文本层；无文本层时才进入 OCR 协议。
- 图片通过 OCR provider 处理；测试使用 fake，生产可配置 PaddleOCR 服务。
- OCR 未配置、失败或结果置信度过低时，不得伪造报告文本或指标。
- 原始文件必须存放在非公开路径，随机生成存储键，不使用用户文件名作为磁盘路径。

## 24. 查看报告提取结果

### `GET /api/v1/report-interpretations/{report_id}/extraction`

只允许所属用户查看。

```json
{
  "report_id": 1,
  "status": "extraction_review",
  "report_type": "laboratory",
  "raw_text": "血红蛋白 125 g/L 参考范围 115-150",
  "extraction_confidence": 0.94,
  "indicators": [
    {
      "id": 10,
      "name": "血红蛋白",
      "value": "125",
      "numeric_value": 125.0,
      "unit": "g/L",
      "reference_low": 115.0,
      "reference_high": 150.0,
      "reference_text": "115-150",
      "abnormal_flag": "normal",
      "extraction_confidence": 0.97,
      "source_text": "血红蛋白 125 g/L 参考范围 115-150"
    }
  ],
  "requires_manual_confirmation": false
}
```

约束：

- `source_text` 必须来自报告原文，不能是模型改写后的内容。
- 异常标记优先基于报告自身的参考范围和单位。参考范围或单位缺失时，`abnormal_flag` 为 `unknown`，不得用模型常识强行标异常。
- 数值解析失败时保留 `value` 原文，`numeric_value` 为 `null`。
- 低置信度的整份报告或任一关键指标必须要求人工确认。

不存在或不属于当前用户：HTTP `404`，错误码 `REPORT_NOT_FOUND`。

## 25. 确认或修正报告提取结果

### `PUT /api/v1/report-interpretations/{report_id}/extraction`

请求：

```json
{
  "raw_text": "血红蛋白 125 g/L 参考范围 115-150",
  "indicators": [
    {
      "name": "血红蛋白",
      "value": "125",
      "unit": "g/L",
      "reference_low": 115.0,
      "reference_high": 150.0,
      "reference_text": "115-150",
      "source_text": "血红蛋白 125 g/L 参考范围 115-150"
    }
  ],
  "confirmed": true
}
```

成功：HTTP `200`，状态转为 `extraction_confirmed`，不覆盖原始提取记录，而是保存修订版本和操作时间。

约束：

- `source_text` 必须是 `raw_text` 的子串或明确标记为用户修正，避免伪造原文来源。
- 确认后任何再次修改必须形成新版本。
- 非 `extraction_review` 或 `extraction_confirmed` 状态修改时返回 `REPORT_STATE_CONFLICT`。

## 26. 生成并查看报告解读

### `GET /api/v1/report-interpretations/{report_id}/result`

只有提取结果经用户确认后才能生成解读。

```json
{
  "report_id": 1,
  "status": "interpreted",
  "report_type": "laboratory",
  "critical_findings": [],
  "abnormal_findings": [],
  "interpretation": "本次提供的血红蛋白结果位于报告所列参考范围内。",
  "evidence": [
    {
      "indicator_id": 10,
      "source_text": "血红蛋白 125 g/L 参考范围 115-150"
    }
  ],
  "selected_hospital_id": null,
  "followup_department": null,
  "disclaimer": "该解读用于帮助理解报告文字，不构成诊断、处方或用药建议。"
}
```

约束：

- 先用确定性规则根据用户确认的指标、单位和参考范围计算异常标记，再调用报告 Agent 生成通俗说明。
- 解读中的具体数值和事实必须可以映射到用户确认的 `source_text`。
- 不得将异常指标直接表述为确定疾病，不输出处方、具体药名、剂量或擅自停药建议。
- 模型未配置、超时或输出越界时，必须使用只基于结构化数据的安全模板解释或返回契约化错误，不伪造医学结论。

### 危急结果

危急结果仅在以下信息有可靠来源时输出：

- 报告原文明确标记“危急值/危急/立即处理”等。
- 项目内已版本化的危急值规则与单位、人群条件完全匹配。

无法确定单位、人群或参考范围时，只能提示“请尽快请医生核对”，不得自行声称达到危急值。

## 27. 为报告复诊选择医院

### `POST /api/v1/report-interpretations/{report_id}/hospital-selection`

请求：

```json
{
  "hospital_id": 1
}
```

只有已完成安全解读的报告可选择医院。切换医院必须清空旧复诊科室和引用。

成功：HTTP `200`

```json
{
  "report_id": 1,
  "status": "hospital_selected",
  "selected_hospital_id": 1,
  "followup_department_id": null
}
```

## 28. 生成报告复诊科室建议

### `GET /api/v1/report-interpretations/{report_id}/followup-department`

使用第 19～22 节相同的医院硬边界、科室资格过滤、引用规则和 MCP 工具安全原则。

- 候选语义来自用户确认的报告类型、异常项和原文证据，不使用模型虚构的疾病名。
- 只能返回所选医院当前启用且符合资格的真实科室。
- 确定建议必须至少有一条所选医院的有效知识引用。
- 无证据时 `followup_department=null`、`confidence=0`，提示联系当前医院导诊台。

## 29. 报告 Agent 状态

```text
extraction_review
  └─ 用户确认/修正 → extraction_confirmed
                              └─ 生成解读 → interpreted
                                                   └─ 选择医院 → hospital_selected
                                                                      └─ 复诊科室 → department_recommended
```

任何状态都不允许转换为预问诊 Agent 的状态；两个 Agent 的模型提示词、状态、工具白名单和运行审计必须独立。
