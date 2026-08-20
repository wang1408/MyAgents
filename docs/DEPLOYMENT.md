# 部署与回滚

## 上线前准备

1. 安装 Docker Engine 与 Compose v2。
2. 将 `.env.example` 复制为 `.env`，替换所有 `replace-with-...` 值。
3. JWT 密钥和健康资料加密密钥使用不同的随机值，均不少于 32 字符。
4. 确认后端容器可访问 DeepSeek、Embedding 和 PaddleOCR 地址；高德 Key 可选。
5. 不要将 `.env`、上传报告、数据库文件或向量数据提交到版本库。

## 启动与检查

```bash
docker compose config
docker compose build
docker compose up -d
docker compose ps
docker compose logs --tail=200 backend frontend
```

打开 `http://localhost:8080/healthz` 检查网关；应用健康端点通过内部 `/health` 检查。首次上线应依次执行注册登录、预问诊、选院推荐、医院问答、报告上传修订和复诊推荐两条完整用户旅程。

## 数据与迁移

- 后端入口在启动应用前执行 `alembic upgrade head`。
- `MEDIGUIDE_SEED_DEMO_DATA=true` 会幂等写入演示数据；真实环境建议设为 `false`。
- MySQL、Qdrant 和报告分别使用独立命名卷。上线前应建立卷级备份，并测试恢复。
- 数据库密码包含 `@`、`:`、`/` 等字符时，需要在数据库 URL 中进行百分号编码。

## 回滚

1. 停止接收新上传并备份 MySQL、Qdrant 与报告卷。
2. 将镜像版本切回上一已验证版本，不要使用 `latest`。
3. 仅当上一版本无法读取新 schema 且已验证 downgrade 脚本时，执行 `alembic downgrade <revision>`。
4. 启动旧版本并运行健康检查和完整用户旅程冒烟。

不要在未备份时执行卷删除或数据库降级。当前仓库迁移已验证可从 `0001` 升级至 `0005` 并回退至 `base`，但真实数据回滚仍应在预发布副本演练。

## 当前限制

- 本开发环境没有 Docker CLI，尚未实际构建生产镜像。
- 真实 MySQL、Qdrant、Embedding、PaddleOCR 和 DeepSeek 的容器级 E2E、压力测试及故障注入需在部署环境补做。
- 前端 Element Plus 组件供应商分块较大，但已与入口和业务路由分离，可独立长期缓存。

