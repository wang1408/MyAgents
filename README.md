# MediGuide Agent

MediGuide Agent 是一个用于求职展示的双 Agent 智慧就医辅助项目：预问诊 Agent 负责结构化症状和危险信号，报告解读 Agent 负责解释检查指标。系统只有在用户选定医院并检索该院知识库后，才给出院内科室匹配建议。

> 本项目只提供信息整理、院内科室匹配和导航辅助，不进行医学确诊，不生成处方、药名或用药剂量。遇到危险信号或危急值时，界面会优先提示及时就医。

## 已实现能力

- 注册、登录、患者健康资料及敏感字段加密存储。
- 附近医院、医院详情、启用科室、高德驾车/步行/公交导航。
- 预问诊状态机、确定性危险规则、DeepSeek 结构化追问与摘要确认。
- 按医院隔离的 RAG 检索、院内科室资格过滤、可信引用及 MCP 工具审计。
- TXT/PDF 报告上传、文本层/OCR 降级、指标修订、危急值规则及报告解读 Agent。
- 跨用户、跨医院数据隔离；无证据、模型或向量服务不可用时诚实降级。

## 技术栈

- 后端：FastAPI、SQLAlchemy 2、Alembic、MySQL、DeepSeek、Qdrant。
- 前端：Vue 3、TypeScript、Pinia、Element Plus、Vite。
- 部署：Docker Compose、非 root 应用容器、Nginx 反向代理。

## Docker Compose 启动

1. 复制 `.env.example` 为 `.env`。
2. 替换数据库密码、两个不同的 32 字符以上应用密钥，以及 DeepSeek、Embedding、PaddleOCR 服务配置。
3. 执行 `docker compose up --build -d`。
4. 打开 `http://localhost:8080`（可通过 `APP_PORT` 修改）。

后端启动时会先执行 Alembic 迁移；`MEDIGUIDE_SEED_DEMO_DATA=true` 时会幂等写入演示医院和知识数据。生产环境必须使用真实随机密钥，`.env` 不应提交到版本库。

当前开发机未安装 Docker，因此仓库内完成的是 Dockerfile、Compose 与 Nginx 的静态契约验证；首次部署仍应在安装 Docker 的环境执行真实镜像构建和完整用户旅程冒烟。

## 本地开发与测试

```bash
python -m pip install -e "./backend[dev]"
npm --prefix frontend ci
make test
make build
```

后端也可按 [backend/README.md](./backend/README.md) 单独启动。前端开发服务器使用 `npm --prefix frontend run dev`。

## 工程结构

```text
backend/       FastAPI、Agent、RAG、迁移与后端测试
frontend/      Vue 3 界面、状态管理与前端测试
deploy/        后端镜像入口与 Nginx 生产配置
docs/          API 契约和开发文档
qa/            验收矩阵与各阶段独立测试报告
docker-compose.yml
```

## 设计与质量证据

- [完整项目计划](./PROJECT_PLAN.md)
- [API 契约](./docs/API_CONTRACT.md)
- [架构说明](./docs/ARCHITECTURE.md)
- [部署与回滚](./docs/DEPLOYMENT.md)
- [开发协作规范](./docs/DEVELOPMENT.md)
- [发布验收矩阵](./qa/RELEASE_ACCEPTANCE.md)
- [阶段测试报告](./qa/reports/)
