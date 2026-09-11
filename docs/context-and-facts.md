# 上下文、事实与记忆契约

## 事实候选

模型抽取结果必须映射为 `FactProposal`：

```text
field
value
normalized_value
source_turn_id
source_span
polarity: affirmed | negated | unknown | declined
confidence
status: proposed | confirmed | rejected | superseded
```

每个非 `unknown` 值必须能映射到用户原话。字段名、类型、长度、枚举和数值范围先由
Pydantic 校验，再执行领域校验。无来源、类型错误或与原话相反的候选不能进入确认状态。

合并规则：

1. 当前轮明确纠正优先于当前运行中的旧值；旧值标记为 `superseded`，保留审计关系。
2. 新值与已确认值冲突时进入确认流程，不自动覆盖。
3. “没有”“不知道”“不想回答”分别映射为 negated、unknown、declined。
4. 短否定只应用到上一轮实际询问的字段。
5. 长期记忆只能生成待确认候选，不能直接成为当前运行的 confirmed fact。

## 上下文装配

每次模型请求由 `ContextAssembler` 生成，不传入 ORM 对象或完整数据库记录。优先级为：

```text
系统安全策略
-> 当前任务和允许动作
-> 当前用户输入
-> 当前运行确认事实
-> 当前运行待确认事实和冲突
-> 与当前问题有关的最近对话
-> 用户允许使用的长期记忆提示
-> 当前 Skill 契约
-> 当前 RAG EvidenceSet
-> 输出 Schema
```

上下文必须附带 provenance 清单，使测试能够确认某项事实、记忆或证据是否真正进入模型
请求。Prompt 日志只保存模板版本、输入哈希和资源 ID，不保存未脱敏的完整健康文本。

## 记忆

- 工作记忆：当前消息、事实、观察、证据和动作，默认 TTL 一小时；
- 情景记忆：用户确认保存的单次过程摘要；
- 语义记忆：用户确认的病史、过敏、长期用药等事实，带有效期和来源；
- 程序记忆：产品 Skill 及其版本，随代码发布。

记忆读取始终按 user_id 隔离。医院知识和用户记忆使用不同集合。撤回记忆后，数据库记录、
缓存和向量索引使用同一个记忆 ID 完成失效传播。

