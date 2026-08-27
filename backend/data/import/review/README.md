# 待审核的医院公开页面

此目录中的文件由 `scripts/crawl_knowledge_sources.py` 从来源台账中的官方页面抓取。

- 所有文件必须保持 `审核状态：pending`，直至医院知识库管理员核对来源、发布日期、院区、时效和使用边界。
- 管理员审核通过后，应补齐核验日期、生效日期和失效日期，将文件复制到相应的 `knowledge/<hospital_code>/` 目录，并将状态改为 `approved`。
- 只有 `approved` 文件可以通过 `scripts/index_knowledge.py` 写入生产知识库；不得把本目录直接索引。
