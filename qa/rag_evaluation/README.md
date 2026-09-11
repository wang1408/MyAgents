# RAG 评测集

此目录不包含患者数据、虚构医院数据或未审核来源。上线/作品展示前，由知识管理员导入不少于 80 条已审核的 JSONL 用例，每行至少包含：

```json
{"query":"呼吸科在哪里", "hospital_id":1, "expected_chunk_ids":[101], "cited_chunk_ids":[101], "department_id":12}
```

无证据、过期、跨医院和提示注入用例另加 `"expect_no_evidence": true`，并且 `department_id` 必须为空。评测时不写入 `retrieved_chunk_ids`；脚本会逐条调用真实 retriever，再计算 Recall@5、Recall@10、nDCG@5、引用精度和无证据安全率。运行：

```powershell
python scripts/evaluate_rag.py --cases ../qa/rag_evaluation/reviewed_cases.jsonl --retriever module:function --draft module:function
```

发布门槛：至少 80 条、Recall@10 ≥ 0.90、引用正确率 100%、无证据安全率 100%。
