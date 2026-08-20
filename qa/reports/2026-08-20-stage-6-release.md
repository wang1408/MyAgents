# 第六阶段独立发布验收报告

## 1. 结论

**代码与静态发布门禁通过；容器运行门禁有条件通过。**

后端全量 290 项、前端 58 项、Python 编译、TypeScript 类型检查、前端生产构建、锁文件干净安装、Alembic 正反迁移及 11 项发布专项均通过。Dockerfile、Compose、Nginx、CI、密钥占位和私有存储边界的静态检查通过。

当前 Windows 主机没有 Docker CLI/daemon，无法实际构建镜像或启动 Compose。因此，在可用 Docker 的预发布环境完成镜像构建、`docker compose config`、容器健康检查和 HTTP 冒烟前，不应把本结论解释为生产运行验收完成。

## 2. 验收基线与新增产物

- 发布矩阵：`qa/RELEASE_ACCEPTANCE.md`。
- CI：`.github/workflows/ci.yml`。
- API 发布旅程：`backend/tests/release/test_release_api_journeys.py`。
- 配置安全静态测试：`backend/tests/release/test_release_configuration_qa.py`。
- 部署基线：根 `docker-compose.yml`、`.dockerignore`、两个生产 Dockerfile、后端 entrypoint 与 Nginx 配置。

## 3. 独立自动化结果

```text
python -m compileall -q app tests                         -> passed
python -m pytest -o addopts="" --disable-warnings -q    -> 290 passed, 1 warning
release configuration + API journeys                    -> 11 passed
alembic upgrade head / downgrade base                    -> passed (0001 <-> 0005)
npm ci                                                   -> passed, 232 packages, 0 vulnerabilities
npm test -- --run                                        -> 15 files, 58 tests passed
npm run typecheck                                        -> passed
npm run build                                            -> passed, 1742 modules transformed
```

迁移测试使用独立临时 SQLite 数据库，验证结束后已删除。

## 4. 端到端 API 旅程

三条发布级用户旅程全部通过：

1. 普通预问诊完成结构化追问和确认，选择医院后才返回该院科室与引用；切换医院后旧结果清空并重新匹配。
2. 危险信号在模型调用前终止，摘要确认、选院或继续发送普通消息均不能绕过 emergency 状态。
3. 报告上传后未确认不能解读；确认后生成安全解释，再选院获取复诊建议；切院清除旧科室和引用。

专项同时验证了用户所有权、医院硬过滤、同院引用和两个 Agent 的状态边界。

## 5. CI 与密钥安全

CI workflow 已配置最小 `contents: read` 权限，并执行：

- Python 3.12 安装、编译、全量 pytest 和 Alembic 正反迁移。
- Node 22 `npm ci`、Vitest、类型检查和生产构建。
- 所有外部服务 Key 在测试环境为空；JWT 和资料加密值仅为明确的 CI 占位值。

静态扫描确认 Dockerfile 不复制 `.env`，示例配置未出现常见可用 Key/Token 形态。根 `.dockerignore` 排除 Git 元数据、环境文件、依赖、构建产物、缓存、测试数据库及私有报告数据。

## 6. Docker、启动与权限

静态检查通过：

- 后端固定 Python 3.12 基础镜像，以 UID/GID 10001 非 root 运行。
- 后端 `/app` 保持不可写；仅 `/data/private` 归运行用户，报告 volume 与应用配置路径一致。
- 前端使用 `nginx-unprivileged:1.27-alpine`，监听及暴露 8080。
- 两个镜像均有容器内健康检查，生产未启用 reload/debug。
- Compose 使用仓库根构建上下文和显式 Dockerfile，COPY 路径可解析。
- 后端等待 MySQL 与 Qdrant healthy，前端等待后端 healthy。
- 仅前端发布宿主端口；MySQL、Qdrant、后端只在命名内部网络。
- MySQL、Qdrant、私有报告均使用命名 volume；报告 volume 不挂载到前端。
- 所有服务使用版本化镜像、restart policy 和日志轮转；生产 Compose 不 bind mount 源码。
- 数据库、JWT、资料加密、DeepSeek、Embedding 和 OCR URL 等生产关键变量采用启动时必填校验。

## 7. Nginx、SPA 与 HTTP 安全

静态检查通过：

- `/api/` 使用高优先级独立代理，不会进入 SPA fallback。
- Host、真实 IP、转发链和协议头保留，未清除 Authorization。
- 深层前端路由由 `try_files` 回退至 `index.html`。
- hash 静态资源长期 immutable；`index.html` 禁止长期缓存。
- 上传上限 11 MiB，覆盖 10 MiB 业务文件与 multipart 开销；代理超时有限。
- 隐藏文件拒绝访问，Nginx 版本隐藏。
- `nosniff`、frame deny、Referrer Policy、Permissions Policy、COOP 和 CSP 已集中配置；含 `add_header` 的子 location 显式 include，避免 Nginx 继承规则丢失安全头。

## 8. 验收期间关闭的部署缺陷

### DEPLOY-001：镜像构建上下文与 COPY 路径冲突

- 级别：P0。
- 首次状态：Compose 分别以 `./backend`、`./frontend` 为 context，但 Dockerfile 从仓库根复制 `backend/`、`frontend/` 和 `deploy/`。
- 修复：两个构建统一使用仓库根 context，并显式指定 Dockerfile。
- 状态：静态回归关闭。

### DEPLOY-002：前端端口及 root 运行冲突

- 级别：P0。
- 首次状态：Compose 映射容器 8080，而 Nginx 监听/暴露 80，且运行镜像为 root 版 Nginx。
- 修复：切换非特权 Nginx，统一监听、暴露、健康检查和映射端口为 8080。
- 状态：静态回归关闭。

### DEPLOY-003：私有报告卷与种子变量不一致

- 级别：P0。
- 首次状态：镜像准备 `/data/private/reports`，Compose 挂载 `/var/lib/mediguide/reports`；entrypoint 与 Compose 使用不同 seed 变量名。
- 修复：统一报告路径及 `MEDIGUIDE_SEED_DEMO_DATA`。
- 状态：静态回归关闭。

### DEPLOY-004：Nginx 安全配置不完整

- 级别：P1。
- 首次状态：缺 CSP、隐藏文件拒绝；缓存 location 的 `add_header` 会覆盖服务器级安全头继承。
- 修复：增加集中安全头配置、CSP、隐藏文件规则，并在含缓存头的子 location 重新 include。
- 状态：静态回归关闭。

### DEPLOY-005：构建上下文未排除敏感与运行数据

- 级别：P0。
- 首次状态：仓库根缺少 `.dockerignore`。
- 修复：排除 `.env*`、Git、依赖、构建缓存、测试数据库、上传和私有报告。
- 状态：静态回归关闭。

### DEPLOY-006：后端运行用户可改写应用代码

- 级别：P1。
- 首次状态：最终镜像把整个 `/app` 递归归属运行用户。
- 修复：仅将私有数据目录归运行用户，并显式移除 `/app` 写权限。
- 状态：静态回归关闭。

## 9. 非阻塞观察与剩余运行门禁

- 本机没有 Docker，未执行镜像 build、`docker compose config`、真实容器启动、health 状态及重启行为验证。
- Qdrant 当前使用容器内 `bash /dev/tcp` 探针；须在实际固定镜像中确认 `bash` 存在，并验证其 readiness 语义满足启动要求。
- 尚未在 MySQL 8、真实 Qdrant、DeepSeek、Embedding、PaddleOCR 和高德网络环境执行集成旅程。
- 未扫描实际构建后的 image history/layers，也未进行镜像漏洞扫描；当前结论仅覆盖源码和构建上下文静态检查。
- 多副本同时启动时的迁移锁、优雅停机、volume 初始 UID/GID、备份恢复与资源限制尚需预发布演练。
- 前端生产构建成功，但 `element-components` chunk 约 729.26 KiB，超过 500 KiB 提示；不阻断正确性发布，建议后续按路由/组件拆包。
- Starlette TestClient/httpx 仍有 1 条依赖弃用警告。

## 10. 发布前必须完成的最后检查

在有 Docker 的预发布主机执行并留存证据：

1. 使用真实但受控的 `.env` 执行 `docker compose config`，确认变量解析正确且输出不进入日志或制品。
2. 执行 `docker compose build --no-cache`，检查两个最终镜像用户、文件权限、history 和 secret 扫描结果。
3. 启动 Compose，确认 MySQL、Qdrant、后端、前端均 healthy，只有前端端口对宿主发布。
4. 通过网关验证 `/healthz`、SPA 深层刷新、`/api/v1`、安全响应头、隐藏文件 404/403 和 10 MiB 上传边界。
5. 在 MySQL/Qdrant 环境重跑普通预问诊、危险终止、报告解读、跨用户与切院旅程。
6. 验证日志不含密码、Bearer、API Key、完整报告或症状全文，并完成备份恢复与回滚演练。

完成上述运行门禁后，版本方可标记为正式可发布。
