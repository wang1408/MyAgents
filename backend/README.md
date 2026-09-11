# MediGuide API

当前后端提供健康检查、患者注册登录、当前用户查询、患者资料更新、医院查询和预问诊信息采集状态机。
生产配置默认使用 MySQL，自动化测试使用临时 SQLite 数据库。

本目录是 `MyAgents` 项目中的普通后端源码目录；`mediguide-api` 是其 FastAPI
应用名，而不是额外项目。`business/`、`agent/` 和 `mcp_server/` 都是同一 FastAPI
进程内的分层目录，不是独立项目或独立部署服务。
新增代码不得将 Agent、模型或高德 HTTP 调用放进业务层。
高德地图仅由 MCP 的 `amap_plan_route` 工具访问；REST 路线接口和 Agent 都通过
该工具契约获得结果。

## 本地运行

```powershell
cd backend
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
python -m alembic upgrade head
python scripts/import_hospitals.py
python -m uvicorn app.main:create_app --factory --reload
```

启动后可访问：

- OpenAPI：`http://127.0.0.1:8000/docs`
- 健康检查：`http://127.0.0.1:8000/health`

JWT 密钥与患者资料加密密钥没有代码默认值，必须通过环境变量显式提供。`.env` 中的数据库密码和密钥仅为占位值，启动前必须分别更换。患者资料中的过敏史、既往病史和当前用药在写入数据库前会加密。

`scripts/import_hospitals.py` 只导入已审核的官方医院主数据；科室范围资料通过 `scripts/index_knowledge.py --hospital-code <CODE> --department-id <ID> --file <FILE>` 发布。`scripts/seed_data.py` 仅限自动化测试 fixture，开发和展示环境不能用它生成患者可见的虚构医院。若未配置 `MEDIGUIDE_AMAP_API_KEY`，路线接口只返回高德导航 URI，距离和时间保持为 `null`；高德请求失败时采用相同降级策略。

自动化测试环境使用进程内短期会话替身，避免依赖本地 Redis；开发和生产环境仍必须配置并连接 Redis，连接失败会阻止服务启动。

预问诊会在任何模型调用前，以版本化确定性规则扫描当前消息和已收集上下文。模型调用通过 LangChain `ChatOpenAI` 接入阿里云百炼的 OpenAI 兼容接口；危险信号命中后状态终止为 `emergency`。该阶段只采集和确认摘要，不输出诊断、处方、具体药物剂量或最终挂号科室。

预问诊 Agent 由 LangGraph 编排；同一应用将 MCP 端点挂载于 `http://127.0.0.1:8000/mcp`，无需单独启动服务。推荐前端调用 `POST /api/v1/pre-consultations/{id}/messages/stream` 并按 SSE 的 `accepted`、`token`、`done`、`error` 事件消费。

## 测试

```powershell
python -m pytest
```

## 数据库迁移

```powershell
python -m alembic upgrade head
python -m alembic downgrade -1
```
