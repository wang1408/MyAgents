# MediGuide API

当前后端纵向切片提供健康检查、患者注册登录、当前用户查询、患者资料更新、医院查询和高德导航适配，以及预问诊信息采集状态机。
生产配置默认使用 MySQL，自动化测试使用临时 SQLite 数据库。

代码按边界组织：`api/` 为路由层、`services/` 为传统业务编排、`crud/` 为
数据库读写、`models/` 与 `schemas/` 为数据契约；所有智能体实现统一位于
`agents/`，其中 `pre_consultation/` 和 `report_interpretation/` 相互隔离，
共用 RAG 与工具仅放在 `agents/shared/`。

## 本地运行

```powershell
cd backend
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
python -m alembic upgrade head
python scripts/seed_data.py
python -m uvicorn app.main:create_app --factory --reload
```

启动后可访问：

- OpenAPI：`http://127.0.0.1:8000/docs`
- 健康检查：`http://127.0.0.1:8000/health`

JWT 密钥与患者资料加密密钥没有代码默认值，必须通过环境变量显式提供。`.env.example` 中的数据库密码和密钥仅为占位值，启动前必须分别更换。患者资料中的过敏史、既往病史和当前用药在写入数据库前会加密。

`scripts/seed_data.py` 会幂等写入 3 家带“演示数据”标识的虚构医院，以及差异化的院内科室和服务范围。重复执行不会重复创建数据。若未配置 `MEDIGUIDE_AMAP_API_KEY`，路线接口只返回高德导航 URI，距离和时间保持为 `null`；高德请求失败时采用相同降级策略。

预问诊会在任何 DeepSeek 调用前，以版本化确定性规则扫描当前消息和已收集上下文。危险信号命中后状态终止为 `emergency`；普通采集在未配置或无法访问 DeepSeek 时返回 `MODEL_UNAVAILABLE`，不会伪造提取结果。该阶段只采集和确认摘要，不输出诊断、处方、具体药物剂量或最终挂号科室。

预问诊 Agent 由 LangGraph 编排，DeepSeek 调用采用异步 HTTP。推荐前端调用 `POST /api/v1/pre-consultations/{id}/messages/stream` 并按 SSE 的 `accepted`、`token`、`done`、`error` 事件消费；原非流式消息端点为兼容旧客户端继续保留。

## 测试

```powershell
python -m pytest
```

## 数据库迁移

```powershell
python -m alembic upgrade head
python -m alembic downgrade -1
```
