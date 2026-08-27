# 西安市医院公开基础数据

`xian_fever_clinics_2022.csv` 来源于西安市卫生健康委员会 2022-12-12 发布的
“西安市发热门诊信息一览表”。它只适合作为医院候选和历史基础信息，不能作为
当前发热门诊、科室服务能力或门诊时间的事实来源。

在导入生产知识库前，应逐条以医院官网或最新卫健委信息核验，并补充
`official_url`、坐标、医院等级、机构类型和 `verified_at`。

## 真实医院导入目录

- `hospitals.csv`：已核验并具备高德 GCJ-02 坐标的医院基础数据；由
  `scripts/import_hospitals.py` 幂等导入。
- `departments.csv`、`department_service_scopes.csv`：经人工审核的科室和接诊范围；由
  `scripts/import_departments.py` 导入。
- `knowledge/<hospital_id>/department_scope.md`：已审核的科室目录、接诊方向和使用边界。
- `knowledge/<hospital_id>/visit_guide.md`：已审核的预约、就诊流程和服务边界。

  文档类型、版本、生效日期、来源、核验日期和审核状态写在每个 Markdown 文件头中；目录只表达
  医院归属，避免“医院/文档类型/日期”三层目录造成重复。
- `knowledge/README.md`：当前有效知识覆盖范围与待补充医院清单，不参与索引。

本地文件与数据库的对应关系如下：

| 本地内容 | 数据库存储 |
| --- | --- |
| `<hospital_id>/<document_type>.md` | 一条 `knowledge_documents` 文档记录 |
| 文档中的每个 `##` 标题 | `knowledge_chunks.section` |
| 标题下按长度切分的文本 | 一条带递增 `chunk_index` 的 `knowledge_chunks` 记录 |

知识文件须按 [RAG 知识库重建计划](../../../docs/rag_knowledge_base_build_plan.md) 完成人工审核。
只有文件中明确标记 `审核状态：approved` 的内容才能用 `index_knowledge.py` 索引到 RAG；
重复索引同一版本时，脚本会更新文档并清理数据库中已不存在的旧分块。

示例（在 `backend` 目录执行）：

```powershell
python scripts\index_knowledge.py --hospital-code XIAN_CHILDREN --file data\import\knowledge\xian_children\department_scope.md
python scripts\index_knowledge.py --hospital-code XIAN_CHILDREN --file data\import\knowledge\xian_children\visit_guide.md
```

未核验的抓取原文不进入本目录，也不得进入 RAG；医院坐标和基础信息以 `hospitals.csv` 为准。
