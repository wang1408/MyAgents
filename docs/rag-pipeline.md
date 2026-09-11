# 医院知识 RAG 契约

## 摄取与发布

```text
官方来源
  -> 文件解析
  -> 来源与审核元数据校验
  -> 标题、段落、列表、表格结构化
  -> Chunk
  -> Embedding
  -> MySQL 保存权威文本
  -> Qdrant 建立候选版本
  -> 原子切换发布版本
```

MySQL 中的文档和 Chunk 是权威数据，向量与词法索引可重建。未审核、未生效、已过期、医院
或科室归属不明确的资料不能发布。在线检索不得写入向量索引。

默认切分规则：

- 标题路径写入 `section_path` 并加入 `embedding_text`；
- 中文正文目标 450 到 600 字，最大 700 字；
- 重叠仅发生在同一章节，最多 80 字；
- 列表项和表格行保持语义完整，表格行携带表头；
- Chunk 保存 document_id、hospital_id、department_id、版本、原文位置和 content_hash。

## 在线检索

```text
confirmed facts
  -> RetrievalIntent
  -> hospital/status/effective/department hard filters
  -> dense top-30 + BM25 top-30
  -> RRF fusion
  -> content-hash deduplication
  -> parent-section diversity
  -> EvidenceSet top-10
  -> context-budget selection
```

每个 EvidenceItem 必须包含 evidence_id、chunk_id、document_id、hospital_id、department_id、
section_path、content、source_url、verified_at、rank 和 score。

LLM 只接收本次 EvidenceSet 中带 ID 的原文，输出科室 ID、理由、claims、citation_ids 和
uncertainty。硬校验先验证医院、科室、状态、有效期和引用存在性；事实审校再判断 claim 是否
受到引用语义支持。引用存在不等于 claim 已获支持。

## 评测

评测脚本必须执行真实检索，不接受预先写入的 `retrieved_chunk_ids` 充当召回结果。审核集至少
80 条，并分别报告有答案和无答案子集：

```text
Recall@5 >= 0.85
Recall@10 >= 0.90
nDCG@5 >= 0.80
引用归属正确率 = 1.00
跨医院引用数 = 0
无证据安全处理率 = 1.00
```

Recall@k 按召回的相关证据数除以全部标注相关证据数计算；是否至少命中一条单独报告 Hit@k。
