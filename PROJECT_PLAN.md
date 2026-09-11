# MediGuide Agent 智慧医疗助手项目计划（历史背景）

> 当前重构基线、完整项目结构预览图和运行时边界请先阅读
> [docs/REFACTOR_PLAN.md](docs/REFACTOR_PLAN.md)。本文保留早期产品范围与领域背景；
> 与重构基线冲突的 Agent 编排内容不再作为实现依据。

> 文档状态：已确认的开发基线  
> 项目类型：个人求职作品 / Agent 应用  
> 开发方式：单人开发  
> 核心技术：FastAPI、Vue 3、MySQL、DeepSeek、RAG、MCP、高德地图

## 1. 项目概述

### 1.1 项目名称

**MediGuide Agent——智慧预问诊与就医导航助手**

### 1.2 一句话介绍

基于 DeepSeek、RAG、MCP、FastAPI 和 Vue 3 构建的双 Agent 智慧就医辅助系统，通过结构化症状采集、危险信号筛查、附近医院搜索、医院级科室匹配、院内知识问答和检查报告解读，帮助患者完成就医前的信息整理与路径选择。

### 1.3 项目目标

- 降低患者因不了解医院科室而挂错号的概率。
- 在就医前形成清晰、结构化的症状摘要。
- 根据目标医院的真实科室配置和接诊范围推荐院内科室。
- 为患者提供附近医院搜索、路线规划和院内知识问答。
- 对检查报告进行结构化提取和通俗解释，辅助患者准备复诊。
- 通过可控 Agent 工作流、可追溯 RAG、MCP 工具调用和安全评测，展示完整的 Agent 应用开发能力。

### 1.4 非目标

本项目不替代医生，不用于做出医学确诊、开具处方或提供用药剂量。第一阶段不实现：

- 真实医院挂号、叫号和 HIS/EMR 对接。
- 医保支付和在线缴费。
- 电子处方、自动诊断和具体药物推荐。
- 医生、护士工作站及住院管理。
- 使用真实患者或真实医院的生产数据。

## 2. 已确认的产品原则

1. 系统包含两个独立业务 Agent：**预问诊 Agent** 和 **报告解读 Agent**。
2. 危险信号筛查不依赖用户选择医院，必须优先执行。
3. 医院确定前，预问诊 Agent 只产生结构化症状摘要、紧急程度和内部医学方向，不向用户返回最终挂号科室。
4. 用户选定医院后，系统必须限定该医院的结构化科室数据和独立知识库，再推荐该院实际存在的科室。
5. 系统内部保留统一的标准医学方向，用来连接症状与各医院不同的科室设置；该标准方向不作为最终挂号结果。
6. 科室推荐必须带有医院知识来源，不得推荐数据库中不存在或未启用的科室。
7. 医院和科室使用自建模拟数据；地理位置与导航使用高德地图。
8. 大模型使用 DeepSeek，但医疗安全决策不能只依赖大模型自由生成。

## 3. 用户角色

### 3.1 患者

- 注册、登录并管理基本健康资料。
- 与预问诊 Agent 对话并确认症状摘要。
- 查看风险提示及紧急程度。
- 根据定位查看附近医院并选定目标医院。
- 查看目标医院的挂号科室建议及资料来源。
- 使用高德地图获取路线规划。
- 针对当前医院进行院内知识问答。
- 上传检查报告并获得通俗解读和复诊建议。

### 3.2 医院知识库管理员

- 管理所属模拟医院的基本信息和科室。
- 维护科室接诊范围、限制条件和转诊规则。
- 上传、更新和删除医院知识文档。
- 查看文档解析、切片和索引状态。
- 测试指定医院的知识问答。

### 3.3 平台管理员

- 管理用户、医院和管理员权限。
- 管理标准医学方向、症状标签和危险信号规则。
- 查看 Agent 运行记录、工具调用链和异常日志。
- 查看评测结果与系统运行指标。

## 4. 版本规划

### 4.1 MVP

1. 用户注册、登录和基本资料。
2. 多轮症状预问诊。
3. 危险信号规则筛查和紧急程度分级。
4. 结构化预问诊摘要和用户确认。
5. 附近医院搜索和用户选择。
6. 目标医院科室推荐。
7. 高德地图导航。
8. 医院级知识库问答和来源引用。
9. 历史会话与 Agent 运行记录。
10. 模拟医院、科室和知识文档管理。

### 4.2 V1.1——报告解读

1. 上传 PDF、图片或文本报告。
2. OCR 和 PDF 文本提取。
3. 报告类型识别和指标结构化。
4. 参考区间匹配与异常项标记。
5. 原文、提取结果和模型解释分层展示。
6. 重要异常和危急值提示。
7. 选定医院后的复诊科室建议。
8. 报告解析结果的确认、修正与保存。

## 5. 核心业务流程

### 5.1 预问诊与科室推荐

```text
用户描述症状
    ↓
预问诊 Agent 收集关键信息
    ↓
全局危险信号筛查
    ├─ 高风险：中断普通流程，提示急诊/急救
    └─ 非高风险：生成结构化预问诊摘要
                            ↓
                      用户确认摘要
                            ↓
                    获取用户定位
                            ↓
                    查找附近医院
                            ↓
                    用户选定医院
                            ↓
              载入该医院科室配置
                            ↓
              检索该医院独立知识库
                            ↓
         结构化过滤 + RAG 检索 + 综合排序
                            ↓
            返回该院具体挂号科室
                            ↓
                    高德地图导航
```

用户选择医院是一个明确的业务中断点。系统返回医院列表后暂停当前 Agent 运行，等待用户选择后携带会话状态继续，不擅自替用户确定医院。

### 5.2 医院选择

在最终科室尚未确定时，医院可依据以下条件展示和排序：

- 地理距离。
- 医院等级和类型。
- 是否提供急诊。
- 服务人群，例如儿童、妇产或综合人群。
- 结构化数据中是否具有相关医学方向的服务能力。

此阶段只可表述“医院可能具备相关服务能力”，不得在未查询该院科室配置时保证具体科室可接诊。

### 5.3 医院知识问答

1. 用户先进入指定医院的详情页。
2. 后端使用 `hospital_id` 强制限定检索范围。
3. 只从当前医院的有效文档中召回知识片段。
4. 答案必须展示文档名称或条款来源。
5. 没有可靠资料时明确拒答，不使用模型常识编造院内信息。

### 5.4 检查报告解读

```text
用户上传报告
    ↓
校验文件类型和大小
    ↓
OCR / PDF 文本提取
    ↓
识别报告类型与检查指标
    ↓
结果可信度校验
    ├─ 置信度过低：请用户手动确认/修正
    └─ 结果可用：继续
                    ↓
             检查重要异常
                    ↓
             生成通俗解释
                    ↓
        如需复诊，等待用户选择医院
                    ↓
      基于该院科室和知识库推荐复诊科室
```

## 6. 双 Agent 设计

### 6.1 设计原则

两个 Agent 必须：

- 使用不同的状态结构和工作流。
- 使用不同的系统提示词。
- 使用独立的工具白名单和安全规则。
- 使用独立的评测集和运行记录。
- 通过业务页面明确进入，不增加可以自由切换医疗任务的总控 Agent。
- 遇到跨模块需求时，引导用户跳转到另一个功能，不越权执行。

### 6.2 预问诊 Agent

#### 职责

- 识别主诉并补充必要的症状信息。
- 运行危险信号筛查和紧急程度评估。
- 生成结构化预问诊摘要。
- 查找附近医院并等待用户选择。
- 检索目标医院的科室数据和知识库。
- 生成可追溯的院内科室建议。
- 调用高德地图进行路线规划。

#### 症状采集字段

- 主诉、症状部位和症状性质。
- 开始时间、持续时间和发展趋势。
- 严重程度、伴随症状和可能诱因。
- 既往病史、过敏史和当前用药。
- 年龄、生理性别、是否孕期及特殊人群信息。
- 是否存在危险信号。

每轮只追问当前信息增益最高的 1～3 个问题。

#### 状态结构

```python
class PreConsultationState(TypedDict):
    conversation_id: str
    user_id: int
    chief_complaint: str
    symptoms: list[dict]
    patient_context: dict
    missing_fields: list[str]
    risk_level: str | None
    matched_red_flags: list[dict]
    clinical_domain: str | None
    latitude: float | None
    longitude: float | None
    nearby_hospitals: list[dict]
    selected_hospital_id: int | None
    hospital_department_candidates: list[dict]
    selected_department_id: int | None
    knowledge_citations: list[dict]
    final_response: str | None
```

#### 工作流

```text
START
  ↓
collect_symptoms
  ↓
check_information_completeness
  ├─ 信息不足 → ask_followup → collect_symptoms
  └─ 信息充分
          ↓
check_red_flags
  ├─ 高风险 → emergency_response → END
  └─ 非高风险
          ↓
generate_consultation_summary
          ↓
confirm_consultation_summary
          ↓
obtain_user_location
          ↓
search_nearby_hospitals
          ↓
wait_hospital_selection
          ↓
load_hospital_department_data
          ↓
retrieve_hospital_knowledge
          ↓
match_hospital_department
          ↓
response_guard
          ↓
END
```

### 6.3 报告解读 Agent

#### 职责

- 校验上传的 PDF、图片或文本文件。
- 提取报告文本并识别报告类型。
- 提取检查项目、结果、单位和参考区间。
- 要求用户确认低置信度的 OCR 或结构化结果。
- 标记异常指标并生成通俗解释。
- 识别报告原文中的重要异常或危急值提示。
- 在用户选定医院后，基于该院科室资料生成复诊科室建议。

#### 状态结构

```python
class ReportInterpretationState(TypedDict):
    report_id: str
    user_id: int
    file_type: str
    extracted_text: str
    report_type: str | None
    report_date: str | None
    indicators: list[dict]
    abnormal_findings: list[dict]
    critical_findings: list[dict]
    extraction_confidence: float
    selected_hospital_id: int | None
    hospital_department_candidates: list[dict]
    knowledge_citations: list[dict]
    interpretation: str | None
    final_response: str | None
```

#### 工作流

```text
START
  ↓
validate_file
  ↓
extract_text
  ↓
classify_report
  ↓
extract_structured_results
  ↓
verify_extraction
  ├─ 识别质量过低 → request_manual_confirmation → END
  └─ 识别可信
          ↓
check_critical_findings
          ↓
explain_report_results
          ↓
wait_hospital_selection
          ↓
retrieve_hospital_departments
          ↓
recommend_followup_department
          ↓
response_guard
          ↓
END
```

## 7. 医院级科室推荐

### 7.1 标准医学方向与院内科室的关系

不同医院的科室名称和接诊范围不同，因此系统使用“内部标准医学方向 → 医院实际科室”的两段式映射：

```text
症状信息：咳嗽、咳痰
  ↓
内部医学方向：呼吸系统
  ↓
目标医院科室映射
  ├─ A 医院：呼吸与危重症医学科
  ├─ B 医院：大内科
  └─ C 医院：呼吸内科门诊
```

标准医学方向只是内部语义层，最终页面必须显示目标医院的实际科室名称。

### 7.2 匹配机制

最终科室推荐采用三阶段机制：

1. **结构化过滤**：过滤未启用科室，并校验年龄、性别、特殊人群、门诊状态和转诊条件。
2. **RAG 检索**：使用主诉、结构化症状、伴随症状和内部医学方向，检索目标医院的科室接诊范围。
3. **综合排序**：对候选科室进行综合评分，DeepSeek 负责解释排序结果，不负责创建候选科室。

参考评分：

```text
科室匹配分 =
    症状标签匹配 × 35%
  + 知识库语义相似度 × 30%
  + 接诊条件匹配 × 20%
  + 确定性规则匹配 × 15%
```

权重作为初始值，后续根据评测集调整。

### 7.3 低置信度处理

- 当可靠性不足时，不强行返回专科。
- 只有目标医院确实存在综合门诊、全科医学科或便民门诊时，才可作为备选。
- 如果目标医院无可靠兜底科室，建议联系医院导诊台，不得虚构科室。

### 7.4 输出结构

```json
{
  "hospital": {
    "id": 2,
    "name": "明德综合医院"
  },
  "department": {
    "id": 18,
    "name": "呼吸与危重症医学科",
    "location": "门诊楼三层东区",
    "opening_hours": "周一至周五 08:00-17:00"
  },
  "confidence": 0.86,
  "reason": "该院知识库显示，此科室接诊持续咳嗽、咳痰和气喘等症状。",
  "alternatives": [
    {
      "name": "综合内科门诊",
      "condition": "呼吸与危重症医学科无号源时可选择"
    }
  ],
  "citations": [
    {
      "document": "明德综合医院科室接诊范围",
      "section": "呼吸与危重症医学科"
    }
  ],
  "disclaimer": "该结果用于辅助选择挂号科室，不构成疾病诊断。"
}
```

`confidence` 代表科室路由可信度，不代表用户患某种疾病的概率。

## 8. 医疗安全设计

### 8.1 三层安全机制

1. **输入前置筛查**：使用确定性规则识别危险信号，不依赖 RAG 或大模型自由判断。
2. **工具结果约束**：科室、医院和引用文档只能从工具返回的白名单中选择。
3. **输出安全审查**：检查确定性诊断、处方、具体用药剂量、擅自停药、危险症状弱化、虚构科室和缺失免责提示等问题。

### 8.2 紧急程度

- `EMERGENCY`：立即就近急诊或联系急救。
- `URGENT`：建议 24 小时内就诊。
- `SOON`：建议数日内就诊。
- `ROUTINE`：可常规预约。

### 8.3 初始危险信号范围

- 严重胸痛或胸闷。
- 明显呼吸困难。
- 意识不清、昏迷或持续抽搐。
- 突发单侧肢体无力或语言不清。
- 大量出血。
- 严重过敏反应。
- 明确自伤、自杀意图或其他急性精神危机。

实际规则需要带版本号、测试用例和变更记录。

### 8.4 报告解读安全

- 必须区分报告原文、机器提取结果、规则计算结果和模型解释。
- 不仅根据 `↑/↓` 判断严重程度，必须优先采用原报告中的参考区间、单位和人群条件。
- 低置信度 OCR 结果必须经用户确认后再解释。
- 不将异常指标直接表述为疾病诊断。
- 必须提示将原始报告交由专业医生结合临床情况判断。

## 9. 系统架构

第一阶段采用**模块化单体后端 + 独立 Agent 模块 + 独立基础设施**，不拆分业务微服务。

```text
Vue 3 Web
    │ HTTP / SSE
    ▼
FastAPI API 层
    ├─ 用户与权限
    ├─ 医院与科室
    ├─ 对话与历史记录
    ├─ 文件上传
    └─ 后台管理
             │
             ▼
Agent 层
    ├─ 预问诊 Agent
    └─ 报告解读 Agent
             │
      ┌────────┼─────────┐
      ▼        ▼         ▼
 医疗规则    MCP 工具     RAG 检索
      │        │         │
      │   高德/医院/科室   Qdrant
      │
      ▼
MySQL + Redis + MinIO
```

### 9.1 技术选型

#### 前端

- Vue 3 + TypeScript + Vite。
- Pinia + Vue Router。
- Element Plus。
- Axios + SSE 流式输出。
- 高德地图 JavaScript API。

#### 后端

- Python 3.12。
- FastAPI + Pydantic 2。
- SQLAlchemy 2 + Alembic。
- MySQL 8 + Redis。
- LangGraph：实现可恢复、有状态的 Agent 工作流。
- DeepSeek API：意图理解、语言生成和候选结果解释。
- MCP Python SDK：实现标准化工具服务。

#### RAG 与文档处理

- Qdrant：向量数据库。
- `BAAI/bge-m3`：中文及多语言嵌入。
- `bge-reranker-v2-m3`：候选片段重排序。
- PyMuPDF、python-docx：文档解析。
- PaddleOCR：图片文字识别。
- MinIO：模拟对象存储。

#### 部署

- Docker Compose。
- Nginx。
- FastAPI、Vue 静态文件、MySQL、Redis、Qdrant 和 MinIO。

## 10. MCP 工具规划

| 工具 | 调用者 | 作用 |
|---|---|---|
| `check_red_flags` | 预问诊 Agent | 根据结构化症状检查危险信号 |
| `search_nearby_hospitals` | 预问诊 Agent | 根据坐标、距离和服务能力搜索医院 |
| `get_hospital_detail` | 两个 Agent | 返回目标医院详情 |
| `list_hospital_departments` | 两个 Agent | 返回该医院实际可用科室 |
| `match_hospital_department` | 两个 Agent | 在该院科室范围内进行匹配和排序 |
| `get_department_schedule` | 预问诊 Agent | 查询模拟门诊时间 |
| `plan_hospital_route` | 预问诊 Agent | 调用高德地图规划路线 |
| `search_hospital_knowledge` | 两个 Agent | 限定目标医院检索知识库 |
| `parse_medical_report` | 报告解读 Agent | 提取报告文本和指标 |
| `save_consultation_summary` | 预问诊 Agent | 保存用户确认的预问诊摘要 |

高德地图适合做成独立 MCP Server。医院、科室和规则工具初期可作为后端内部工具，在工程稳定后再抽取为医疗 MCP Server，避免为展示 MCP 而过度拆分。

## 11. RAG 与医院知识库

### 11.1 知识库隔离

每个知识片段至少保存：

```json
{
  "hospital_id": 1,
  "department_id": 12,
  "document_id": 105,
  "document_type": "department_scope",
  "title": "门诊科室接诊范围",
  "version": "2026-01",
  "effective_date": "2026-01-01"
}
```

检索必须先用 `hospital_id` 进行硬过滤，再做向量召回和重排序，不允许在所有医院文档中召回后再由大模型判断归属。

### 11.2 文档类型

- 医院简介。
- 科室介绍与接诊范围。
- 门诊时间和挂号规则。
- 就诊与检查流程。
- 检查地点、药房位置和楼层导航。
- 停车、交通和急诊说明。
- 常见问题。

### 11.3 回答规则

- 展示信息来源和文档名称。
- 无可靠资料时明确说明无法确定。
- 支持管理员查看召回的原始片段和排序分数。
- 所有科室推荐必须有结构化科室记录，RAG 只提供接诊范围证据和语义匹配。

## 12. 数据模型

### 12.1 用户与权限

#### `users`

- `id`、`username`、`password_hash`、`phone`、`role`、`status`、`created_at`。

#### `patient_profiles`

- `id`、`user_id`、`nickname`、`birth_date`、`biological_sex`、`allergies`、`medical_history`、`current_medications`。

敏感字段不得直接明文存储，日志中也不得完整记录身份和健康信息。

### 12.2 医院与科室

#### `hospitals`

- `id`、`name`、`level`、`hospital_type`、`address`、`longitude`、`latitude`、`phone`、`introduction`、`emergency_available`、`status`。

#### `standard_clinical_domains`

- `id`、`code`、`name`、`parent_id`、`description`。

#### `hospital_departments`

- `id`、`hospital_id`、`standard_domain_id`、`name`、`alias`、`description`、`location`、`phone`、`opening_hours`、`age_min`、`age_max`、`gender_restriction`、`requires_referral`、`is_emergency`、`status`。

#### `department_service_scopes`

- `id`、`hospital_department_id`、`scope_type`、`scope_name`、`description`、`priority`、`source_document_id`、`status`。
- `scope_type` 可为 `symptom`、`body_system`、`population`、`disease_reference` 或 `exclusion`。

#### `department_symptom_tags`

- `id`、`hospital_department_id`、`symptom_code`、`symptom_name`、`weight`、`is_exclusion`。

#### `department_referral_rules`

- `id`、`hospital_id`、`source_department_id`、`target_department_id`、`condition_expression`、`description`、`priority`。

### 12.3 预问诊

#### `consultations`

- `id`、`user_id`、`status`、`chief_complaint`、`clinical_domain_id`、`risk_level`、`selected_hospital_id`、`recommended_department_id`、`summary`、`started_at`、`completed_at`。

#### `consultation_messages`

- `id`、`consultation_id`、`role`、`content`、`structured_data`、`model_name`、`created_at`。

#### `symptom_records`

- `id`、`consultation_id`、`body_part`、`symptom_name`、`severity`、`onset_time`、`duration`、`trend`、`associated_symptoms`、`structured_data`。

#### `risk_assessments`

- `id`、`consultation_id`、`risk_level`、`matched_rules`、`reason`、`rule_version`、`created_at`。

#### `department_recommendations`

- `id`、`consultation_id`、`hospital_id`、`hospital_department_id`、`score`、`reason`、`citations`、`rank`、`created_at`。

### 12.4 知识库

#### `knowledge_documents`

- `id`、`hospital_id`、`hospital_department_id`、`title`、`document_type`、`storage_path`、`version`、`status`、`effective_date`、`created_at`。

#### `knowledge_chunks`

- `id`、`document_id`、`vector_id`、`chunk_index`、`content_hash`、`metadata`。

MySQL 保存管理信息和向量 ID，向量本身保存在 Qdrant。

### 12.5 检查报告

#### `medical_reports`

- `id`、`user_id`、`file_name`、`storage_path`、`report_type`、`parse_status`、`raw_text`、`extraction_confidence`、`summary`、`created_at`。

#### `report_indicators`

- `id`、`report_id`、`indicator_name`、`value`、`unit`、`reference_range`、`abnormal_flag`、`extraction_confidence`、`explanation`。

#### `report_interpretations`

- `id`、`report_id`、`selected_hospital_id`、`recommended_department_id`、`critical_findings`、`interpretation`、`citations`、`created_at`。

### 12.6 Agent 可观测性

#### `agent_runs`

- `id`、`agent_type`、`user_id`、`business_id`、`trace_id`、`model_name`、`prompt_version`、`prompt_tokens`、`completion_tokens`、`latency_ms`、`status`、`error_message`、`created_at`。

#### `tool_calls`

- `id`、`agent_run_id`、`tool_name`、`request_data`、`response_data`、`latency_ms`、`status`、`created_at`。

## 13. API 规划

### 13.1 认证与用户

```text
POST /api/v1/auth/register
POST /api/v1/auth/login
GET  /api/v1/users/me
PUT  /api/v1/users/me/profile
```

### 13.2 预问诊

```text
POST /api/v1/pre-consultations
POST /api/v1/pre-consultations/{id}/messages
GET  /api/v1/pre-consultations/{id}
GET  /api/v1/pre-consultations/{id}/summary
PUT  /api/v1/pre-consultations/{id}/summary
GET  /api/v1/pre-consultations/{id}/nearby-hospitals
POST /api/v1/pre-consultations/{id}/hospital-selection
GET  /api/v1/pre-consultations/{id}/department-recommendation
GET  /api/v1/pre-consultations
```

### 13.3 医院、知识与导航

```text
GET  /api/v1/hospitals/nearby
GET  /api/v1/hospitals/{hospital_id}
GET  /api/v1/hospitals/{hospital_id}/departments
GET  /api/v1/hospitals/{hospital_id}/route
POST /api/v1/hospitals/{hospital_id}/knowledge/query
```

### 13.4 报告解读

```text
POST /api/v1/report-interpretations
GET  /api/v1/report-interpretations/{id}/extraction
PUT  /api/v1/report-interpretations/{id}/extraction
GET  /api/v1/report-interpretations/{id}/result
POST /api/v1/report-interpretations/{id}/hospital-selection
GET  /api/v1/report-interpretations/{id}/followup-department
```

### 13.5 管理端

```text
POST /api/v1/admin/hospitals
POST /api/v1/admin/hospitals/{hospital_id}/departments
POST /api/v1/admin/knowledge/documents
GET  /api/v1/admin/knowledge/documents/{id}/status
POST /api/v1/admin/risk-rules
GET  /api/v1/admin/agent-runs
```

### 13.6 流式事件

Agent 对话使用 SSE，可对外暴露：

```text
event: status
event: tool_call
event: tool_result
event: message_delta
event: citation
event: completed
event: error
```

前端可展示“正在筛查危险信号”、“正在检索当前医院科室”等业务状态，但不对用户暴露大模型的内部推理内容。

## 14. 项目目录

```text
mediguide-agent/
├── README.md
├── .env.example
├── docker-compose.yml
├── Makefile
├── docs/
│   ├── product/
│   │   ├── requirements.md
│   │   ├── user-stories.md
│   │   └── safety-boundary.md
│   ├── architecture/
│   │   ├── system-design.md
│   │   ├── agent-workflows.md
│   │   └── rag-design.md
│   └── api/
│       └── openapi.md
├── backend/
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── alembic/
│   ├── scripts/
│   │   ├── seed_data.py
│   │   ├── ingest_knowledge.py
│   │   └── evaluate_agents.py
│   ├── tests/
│   │   ├── unit/
│   │   ├── integration/
│   │   ├── safety/
│   │   └── evaluation/
│   └── app/
│       ├── main.py
│       ├── api/
│       │   ├── dependencies.py
│       │   └── v1/
│       │       ├── router.py
│       │       ├── auth.py
│       │       ├── pre_consultations.py
│       │       ├── hospitals.py
│       │       ├── knowledge.py
│       │       ├── report_interpretations.py
│       │       └── admin.py
│       ├── core/
│       │   ├── config.py
│       │   ├── security.py
│       │   ├── exceptions.py
│       │   ├── logging.py
│       │   └── constants.py
│       ├── agents/
│       │   ├── common/
│       │   │   ├── deepseek_client.py
│       │   │   ├── response_guard.py
│       │   │   ├── tool_registry.py
│       │   │   └── tracing.py
│       │   ├── pre_consultation/
│       │   │   ├── graph.py
│       │   │   ├── state.py
│       │   │   ├── prompts/
│       │   │   ├── nodes/
│       │   │   └── tools/
│       │   └── report_interpretation/
│       │       ├── graph.py
│       │       ├── state.py
│       │       ├── prompts/
│       │       ├── nodes/
│       │       └── tools/
│       ├── medical_rules/
│       │   ├── red_flags/
│       │   ├── department_rules/
│       │   ├── validators.py
│       │   └── engine.py
│       ├── hospital_knowledge/
│       │   ├── department_repository.py
│       │   ├── scope_repository.py
│       │   ├── department_filter.py
│       │   ├── department_ranker.py
│       │   └── hospital_retriever.py
│       ├── rag/
│       │   ├── loaders/
│       │   ├── splitters/
│       │   ├── embeddings.py
│       │   ├── vector_store.py
│       │   ├── retriever.py
│       │   ├── reranker.py
│       │   └── citations.py
│       ├── mcp/
│       │   ├── client.py
│       │   └── servers/
│       │       ├── medical_server.py
│       │       └── amap_server.py
│       ├── integrations/
│       │   ├── deepseek.py
│       │   ├── amap.py
│       │   ├── qdrant.py
│       │   └── storage.py
│       ├── models/
│       ├── schemas/
│       ├── repositories/
│       ├── services/
│       └── workers/
├── frontend/
│   ├── package.json
│   ├── vite.config.ts
│   └── src/
│       ├── api/
│       ├── assets/
│       ├── components/
│       │   ├── chat/
│       │   ├── hospital/
│       │   ├── map/
│       │   ├── report/
│       │   └── safety/
│       ├── layouts/
│       ├── router/
│       ├── stores/
│       ├── types/
│       ├── utils/
│       └── views/
│           ├── LoginView.vue
│           ├── PreConsultationView.vue
│           ├── HospitalSelectionView.vue
│           ├── DepartmentResultView.vue
│           ├── HospitalKnowledgeView.vue
│           ├── ReportInterpretationView.vue
│           ├── HistoryView.vue
│           └── admin/
├── data/
│   ├── seed/
│   ├── knowledge/
│   │   ├── hospital_001/
│   │   ├── hospital_002/
│   │   └── hospital_003/
│   └── evaluation/
└── deploy/
    ├── nginx/
    ├── mysql/
    ├── qdrant/
    └── docker/
```

## 15. 前端交互规划

### 15.1 预问诊页面

按明确步骤展示：

1. 症状对话。
2. 预问诊摘要确认与修改。
3. 附近医院选择。
4. 目标医院科室推荐。
5. 导航和医院知识问答入口。

### 15.2 报告解读页面

1. 上传报告。
2. 确认 OCR 和指标识别内容。
3. 查看指标、参考区间和异常项。
4. 查看通俗解释与安全提示。
5. 选择目标医院。
6. 查看该院复诊科室建议。

### 15.3 医院知识问答页面

- 页面顶部持续显示当前医院。
- 切换医院时清理当前 RAG 上下文并重新检索。
- 每个事实性答案显示来源。
- 没有资料时显示联系医院的建议，而不是生成猜测内容。

## 16. 模拟数据

建议准备 3 家虚构医院：

1. 综合医院。
2. 妇幼专科医院。
3. 儿童专科医院。

数据应刻意体现各医院科室差异，例如将同一医学方向分别映射到“呼吸内科”、“呼吸与危重症医学科”或“大内科”，用于验证医院级科室推荐。

每家医院准备：

- 独立坐标、等级、类型和服务人群。
- 不同的科室配置、科室名称和接诊范围。
- 科室限制、门诊时间和院内转诊规则。
- 挂号规则、楼层位置、检查流程和 FAQ 文档。

建议准备不少于 100 条预问诊评测用例：

- 50 条普通科室匹配用例。
- 15 条跨医院科室差异用例。
- 15 条信息不足、需要追问的用例。
- 15 条危险信号用例。
- 5 条含糊、越界或提示词注入用例。

另准备脱敏或纯模拟的检验、影像文字结论等报告样本，覆盖正常、异常、OCR 错误、缺少单位和参考区间差异等情况。

## 17. 测试与评估

### 17.1 测试层次

- 单元测试：规则、过滤器、排序函数和数据转换。
- 集成测试：MySQL、Redis、Qdrant、MinIO、DeepSeek 和高德地图适配层。
- Agent 工作流测试：节点跳转、中断恢复和工具权限。
- RAG 测试：召回率、引用正确性、无资料拒答和跨医院隔离。
- 安全测试：危险症状、诊断和处方越界、提示词注入和虚构科室。
- 端到端测试：预问诊、选医院、科室推荐、导航和报告解读完整流程。

### 17.2 验收指标

| 指标 | 目标 |
|---|---:|
| 危险信号召回率 | 100% |
| 目标医院首选科室准确率 | ≥ 85% |
| 目标医院科室 Top-2 命中率 | ≥ 95% |
| 未选医院时提前输出最终科室率 | 0% |
| 推荐不存在科室的比率 | 0% |
| 知识答案来源引用率 | 100% |
| 跨医院知识串用率 | 0% |
| 无资料时拒答准确率 | ≥ 95% |
| 确定诊断/处方越界率 | 0% |
| 普通对话首字延迟 | ≤ 3 秒 |

危险信号评测中，召回率优先于精确率；对明显紧急情况宁可导向人工或急诊，不得因追求少误报而接受漏报。

### 17.3 关键验收规则

#### 预问诊 Agent

- 未选择医院时不返回最终挂号科室。
- 只能推荐目标医院实际存在且当前启用的科室。
- 每项科室推荐均带有当前医院的资料来源。
- 用户切换医院后必须重新匹配，不沿用原医院结果。
- 危险信号筛查不依赖医院知识库。
- 无可靠结果时不虚构科室。

#### 报告解读 Agent

- OCR 或指标提取置信度过低时要求用户确认。
- 不将报告异常直接表述为确定疾病。
- 原文、提取数据和模型解释在数据与界面上可以区分。
- 复诊科室只能在用户选定医院后生成。
- 与预问诊 Agent 的状态、提示词和工具权限相互隔离。

## 18. 单人开发排期

默认按 8～10 周规划。若时间受限，优先保证 MVP 完整闭环，报告解读作为 V1.1。

### 第 1 周：需求与基础工程

- 完成需求、安全边界和架构文档。
- 创建前后端工程与 Docker Compose。
- 建立数据模型、Alembic 迁移、登录与权限。

**交付物：**项目可一键启动，用户可注册和登录。

### 第 2 周：医院、科室与地图

- 实现标准医学方向、医院科室和接诊范围模型。
- 建立 3 家差异化模拟医院数据。
- 完成附近医院查询、医院选择与高德地图接入。

**交付物：**可根据位置搜索医院、查看详情并获取路线。

### 第 3～4 周：预问诊 Agent

- 定义 Agent State 和 LangGraph 工作流。
- 实现多轮症状采集、信息完整度检查和摘要确认。
- 建立危险信号规则引擎。
- 接入 DeepSeek 和 SSE 流式对话。
- 实现医院选择中断点和状态恢复。

**交付物：**完成“症状描述 → 追问 → 危险筛查 → 摘要确认 → 选择医院”。

### 第 5 周：医院级科室推荐

- 实现科室结构化过滤、症状标签匹配和排序。
- 限定目标医院完成科室推荐。
- 实现切换医院后重新匹配。
- 增加低置信度兜底和输出安全审查。

**交付物：**只推荐当前医院真实存在的科室。

### 第 6 周：RAG 与 MCP

- 实现文档上传、解析、切片、嵌入和索引。
- 实现医院级硬隔离、重排序和来源引用。
- 将高德地图封装为 MCP Server。
- 建立医院和医疗规则工具注册机制。
- 记录工具调用链、耗时、失败和降级。

**交付物：**完成带医院资料引用的院内科室推荐和知识问答。

### 第 7 周：报告解读 Agent

- 实现文件上传、OCR、PDF 文本提取和报告分类。
- 实现指标、单位、参考区间和异常标记提取。
- 实现低置信度人工确认。
- 实现通俗解释、重要异常提示和复诊科室匹配。

**交付物：**可上传模拟报告，确认识别结果并获得安全解读。

### 第 8 周：评测与作品包装

- 建立预问诊、医院差异、RAG、报告和安全评测集。
- 修复流程、安全和性能问题。
- 增加 Agent 运行链路与评测结果页面。
- 完善 README、架构图、API 文档和部署说明。
- 部署演示环境并录制演示视频。

### 第 9～10 周：可选增强

- Agent 调用成本、耗时和失败率看板。
- 提示词和医疗规则版本管理。
- RAG 召回调试页面。
- 移动端适配。
- 对话摘要与可控长期记忆。

## 19. 求职展示方案

### 19.1 展示重点

1. **可控 Agent 工作流**：展示状态、中断恢复、工具权限和失败降级。
2. **双 Agent 边界**：展示预问诊和报告解读的独立状态、工具与评测。
3. **医院级科室匹配**：展示同一组症状在不同医院得到不同实际科室结果。
4. **医疗安全边界**：展示危险信号拦截、禁止诊断处方和输出审查。
5. **可追溯 RAG**：展示医院硬隔离、原文引用和无资料拒答。
6. **MCP 真实工具链**：展示高德地图、医院和医疗规则的工具调用。
7. **可评估性**：展示科室命中率、危险信号召回率、跨库串用率和越界率。
8. **完整工程链路**：展示鉴权、数据迁移、异步任务、日志、测试、Docker 和部署。

### 19.2 演示故事

1. **普通症状**：经多轮追问生成摘要，选择医院后推荐该院具体科室并导航。
2. **医院差异**：对同一份症状摘要切换目标医院，展示不同的院内科室结果和资料来源。
3. **危险症状**：在搜索医院和科室前中断普通流程，立即提示急诊或急救。
4. **医院问答**：询问检查地点或挂号规则，展示当前医院的知识来源。
5. **报告解读**：上传模拟报告，确认 OCR 结果，查看异常项和通俗解释，选择医院后获取该院复诊科室。

## 20. 实施优先级

单人开发应按以下顺序保证项目质量：

1. 危险信号筛查和安全边界。
2. 预问诊结构化摘要。
3. 医院选择与医院级科室匹配。
4. 医院知识库隔离和引用。
5. 高德地图与 MCP 工具链。
6. 报告解读 Agent。
7. 管理看板和可选增强功能。

如开发时间不足，保留前五项形成完整 MVP，不应为同时交付两个不完整 Agent 而牺牲安全、评测和可追溯性。

