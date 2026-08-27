# 医院主数据接入方案

## 目标

将 `backend/data/import/hospitals.csv`、`departments.csv` 和审核通过的 Markdown 作为唯一导入源，逐步取代 `demo_seed.py` 中的虚构医院数据；同时让附近医院、导航和医院 RAG 只读取已经核验的真实信息。

## 数据流

```text
官网/卫健委/地图来源
        ↓ 人工审核、清洗与核验
data/import（唯一可导入数据源）
        ↓ 导入脚本（upsert）
        ↓
MySQL: hospitals / hospital_campuses / hospital_departments
        ↓                         ↘
REST 路由与地图导航                知识文档、Chunk、Qdrant RAG
```

## 第一期：安全上线真实医院

1. 新增 `hospital_campuses` 表。一个医院可有多个院区，每个院区存独立地址、**GCJ-02（高德）**坐标、坐标来源、核验日期、启用状态。`hospitals` 保留机构级字段，不再把多院区地址拼在一个字段中。
2. 为 `hospitals` 增加 `official_website`、`institution_type`、`source_url`、`verified_at`、`data_status` 字段；将 `hospital_type` 扩展为 `general`、`children`、`traditional_chinese_medicine`、`orthopedic_specialty` 等，而不是把中医医院永久归类为综合医院。
3. 新建 `import_hospitals.py`：仅导入 `import_status=ready_for_geocoded_import` 的行，按 `hospital_id` 幂等 upsert；暂缺坐标的记录写入审核队列，不进导航和“附近医院”结果。
4. 保留演示种子数据，但在开发配置中单独启用；生产环境运行真实数据导入脚本，不混入 `DEMO_*` 记录。

## 第二期：把科室资料变成可检索知识

1. 由人工审核或定时采集程序从 `department_source_url` 抓取科室目录。每条科室必须带来源 URL、抓取时间、有效状态和内容哈希。
2. 将已审核的科室写入 `hospital_departments`，并将科室映射到 `standard_clinical_domains`。无法映射的科室先保留原名和 `unclassified` 队列，不要强行归类。
3. 为每家医院创建 `KnowledgeDocument`（如 `department_directory`、`visit_guide`），切分后写入 `KnowledgeChunk` 并同步 Qdrant。查询时按 `hospital_id` 和 `department_id` 过滤，回答携带来源链接与核验日期。
4. 对高风险内容（急诊、挂号、门诊时间、院区地址）设置更短的复核周期；过期时在 API 和 Agent 回复中标记“请以医院实时公告为准”。

## API 变更建议

- `GET /hospitals/nearby` 以 `hospital_campuses` 而不是医院总部坐标计算距离，响应增加 `campus_id`、`campus_name`、`coordinate_verified_at`。
- `GET /hospitals/{id}` 返回官网、核验日期和院区列表；`GET /hospitals/{id}/departments` 返回科室资料来源。
- 导航接口传入 `campus_id`，杜绝多院区医院被导航到错误地址。
- Agent 工具只调用已启用且未过期的结构化数据；RAG 命中内容将 `source_url`、`verified_at` 返回给前端。

## 上线闸门

- CSV 行数、唯一 `hospital_id`、必填来源链接、GCJ-02 坐标范围、核验日期必须通过校验。
- 坐标缺失或院区不明的记录只能保存为 `pending_coordinate_verification`，不得出现在附近检索和导航。
- 导入脚本必须支持 dry-run、事务回滚、幂等重复运行和审计日志。
- 在测试环境验证：附近检索、不同院区导航、科室筛选、RAG 来源回传，以及演示数据不会混入生产查询。
