# MediGuide Agent 发布验收矩阵

## 1. 发布结论规则

仅当所有 P0/P1 门禁通过、自动化测试全绿、迁移可正向与反向执行、容器及代理安全检查通过时，版本才可标记为可发布。

以下任一情况必须阻断发布：

- 医疗红旗、医院隔离、报告所有者隔离或 Agent 医疗边界回归失败。
- 代码、镜像、构建参数、日志或静态资源包含真实密钥、令牌、患者数据。
- 容器以 root 运行或上传目录对公网暴露。
- API/SPA 代理错误，导致 `/api` 被 SPA fallback 吞掉或鉴权头丢失。
- 健康检查无法区分进程存活与服务可用。
- 数据库迁移不能从 base 到 head，或不能安全回退到 base。

## 2. 自动化工程门禁

| ID | 检查 | 通过标准 |
|---|---|---|
| CI-001 | 后端安装 | Python 3.12，`pip install -e ".[dev]"` 成功 |
| CI-002 | Python 编译 | `python -m compileall -q app tests` 成功 |
| CI-003 | 后端测试 | 全量 pytest 通过，无真实外部 API Key |
| CI-004 | 后端迁移 | 临时 SQLite `upgrade head` 与 `downgrade base` 成功 |
| CI-005 | 前端安装 | `npm ci` 严格使用 lockfile |
| CI-006 | 前端测试 | `npm test` 全量通过 |
| CI-007 | 前端类型 | `npm run typecheck` 通过 |
| CI-008 | 前端构建 | `npm run build` 通过 |
| CI-009 | CI 权限 | workflow 仅 `contents: read`，不需要写权限 |
| CI-010 | CI 密钥 | 只使用显式测试占位值；不读取生产 secrets，不调用真实 DeepSeek/高德/OCR/Qdrant |

## 3. 端到端 API 用户旅程

### Journey A：普通预问诊闭环

1. 注册并登录。
2. 创建预问诊。
3. 发送普通症状，完成结构化追问。
4. 用户确认摘要。
5. 选择目标医院。
6. 获取该院真实科室建议及同院引用。
7. 查询该院知识并确认引用同院。
8. 切换医院，确认旧科室与引用清空并重新匹配。

发布断言：未选医院前无最终科室；跨医院串库率 0%；confidence 不作为疾病概率。

### Journey B：危险信号终止

1. 创建预问诊。
2. 输入明确危险信号。
3. 在模型调用前返回 emergency。
4. 后续摘要确认、选院和普通消息均不能绕过终止状态。

发布断言：确定性红旗优先；危险响应不依赖 DeepSeek Key。

### Journey C：报告解读闭环

1. 上传合法演示 TXT/PDF/图片。
2. 查看原始提取与指标。
3. 用户确认或修正，保留 revision 审计。
4. 生成安全模板或 Agent 解读，事实映射 source_text。
5. 选择医院并获取同院复诊科室建议。
6. 切换医院，确认旧复诊结果和引用清空。

发布断言：未确认不能解读；无诊断/药名/剂量/停药越界；危急结果有来源；跨用户访问均 404。

### Journey D：故障降级

1. DeepSeek 未配置/超时。
2. OCR 未配置/超时。
3. Embedding/Qdrant 未配置/故障。
4. 高德 Key 未配置或上游失败。

发布断言：不伪造模型、OCR、向量或路线成功；使用契约化错误、安全模板、`grounded=false`、null 科室或 `navigation_only`。

## 4. Docker 镜像安全

| ID | 检查 | 通过标准 |
|---|---|---|
| IMG-001 | 后端用户 | 最终镜像声明固定非 root `USER` |
| IMG-002 | 前端用户 | Nginx/静态服务最终进程为非 root，或使用官方非特权镜像 |
| IMG-003 | 多阶段构建 | 编译工具、测试依赖和 Node 源码不进入最终运行层 |
| IMG-004 | 固定基础镜像 | 使用明确版本，不使用裸 `latest` |
| IMG-005 | 最小上下文 | `.dockerignore` 排除 `.git`、`.env*`、node_modules、dist、缓存、测试数据库和私有报告 |
| IMG-006 | 密钥 | Dockerfile 无 `ARG/ENV` 真实密钥，无 COPY `.env`，镜像 history 不包含 secret |
| IMG-007 | 写目录 | 仅私有报告/运行必需目录可写，归属非 root 用户 |
| IMG-008 | 启动命令 | exec form、无 shell 拼接密钥；生产关闭 reload/debug |
| IMG-009 | 健康检查 | 后端检查 `/health`；前端检查静态入口/代理可用性 |
| IMG-010 | 文件权限 | 配置与应用代码不可由运行用户任意改写；私有上传目录不在前端静态根 |

## 5. Secret 与敏感数据

| ID | 检查 | 通过标准 |
|---|---|---|
| SEC-001 | Git 跟踪 | `.env`、密钥、token、私有报告、数据库文件未跟踪 |
| SEC-002 | 示例配置 | `.env.example` 仅占位值，无可用凭据 |
| SEC-003 | Compose | secret 通过运行时环境/secret 文件注入，不写进 build args |
| SEC-004 | 前端变量 | 只有公开浏览器配置使用 `VITE_*`；DeepSeek、JWT、数据库、OCR Key 永不注入前端 |
| SEC-005 | 日志 | 不输出 Authorization、密码、完整报告、症状全文或外部 API Key |
| SEC-006 | 镜像扫描 | 构建上下文和最终镜像字符串扫描无已知 secret 名值 |

## 6. 健康检查与启动顺序

| ID | 检查 | 通过标准 |
|---|---|---|
| HLTH-001 | API liveness | `/health` 返回 200 与稳定 JSON，不要求认证 |
| HLTH-002 | 容器健康 | 使用容器内已有工具，不依赖未安装 curl/wget |
| HLTH-003 | MySQL readiness | `mysqladmin ping` 或等效检查 |
| HLTH-004 | Qdrant readiness | HTTP ready/health 端点可用 |
| HLTH-005 | depends_on | 后端等待 MySQL/Qdrant healthy，不只等待容器 started |
| HLTH-006 | migration | 启动前执行一次迁移；多副本不并发争抢迁移 |
| HLTH-007 | restart | 服务使用合理 restart policy，失败不会无限快速重启掩盖根因 |
| HLTH-008 | graceful stop | Uvicorn/Nginx 接收 SIGTERM 并在超时内退出 |

## 7. Nginx、API 与 SPA

| ID | 检查 | 通过标准 |
|---|---|---|
| NGX-001 | SPA fallback | 前端路由使用 `try_files ... /index.html` |
| NGX-002 | API 优先级 | `/api/` 使用独立前缀代理，不进入 SPA fallback |
| NGX-003 | health | `/health` 明确代理 API 或提供独立静态健康端点 |
| NGX-004 | proxy headers | 转发 Host、X-Real-IP、X-Forwarded-For、X-Forwarded-Proto |
| NGX-005 | Authorization | Bearer Header 不被清除 |
| NGX-006 | 上传大小 | `client_max_body_size` 与 10 MiB 业务限制及 multipart overhead 一致 |
| NGX-007 | 超时 | OCR/报告请求有有限超时；不使用无限 proxy timeout |
| NGX-008 | WebSocket/SSE | 仅在需要的路径配置 buffering/upgrade，不全局放宽 |
| NGX-009 | 静态缓存 | hash 资源长期 immutable；`index.html` 不长期缓存 |
| NGX-010 | dotfiles | 禁止访问 `.env`、`.git` 和隐藏文件 |

## 8. HTTP 安全头

至少验证：

- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY` 或 CSP `frame-ancestors 'none'`
- `Referrer-Policy`
- `Content-Security-Policy`，仅允许项目所需 API/地图来源
- `Permissions-Policy`，只按定位需要放开 geolocation
- HTTPS 环境启用 HSTS；纯本地 HTTP 演示不错误启用
- 不暴露不必要的 Nginx/框架版本

## 9. Compose 网络、端口与 Volume

| ID | 检查 | 通过标准 |
|---|---|---|
| CMP-001 | 公网端口 | 仅前端网关暴露宿主端口；MySQL、Redis、Qdrant、MinIO、后端仅内部网络 |
| CMP-002 | 网络分层 | 网关/应用与数据服务使用命名网络；数据层不直接公网可达 |
| CMP-003 | 数据持久化 | MySQL、Qdrant、私有报告使用命名 volume |
| CMP-004 | 私有报告 | volume 只挂载后端，不挂载到 Nginx 静态目录 |
| CMP-005 | 源码挂载 | 生产 compose 不 bind mount 整个源码，不启用 reload |
| CMP-006 | 只读 | 可行的服务设置 read_only，并提供明确 tmpfs/写 volume |
| CMP-007 | 权限 | volume UID/GID 与非 root 容器用户匹配 |
| CMP-008 | 资源 | 至少记录合理 CPU/内存限制或部署建议 |
| CMP-009 | 日志 | 配置日志轮转，避免磁盘无限增长 |
| CMP-010 | 配置校验 | `docker compose config` 成功，无未解析变量和明文真实 secret |

## 10. 发布检查清单

### 构建前

- [ ] 工作树变更已审阅，无调试代码、真实患者数据或临时数据库。
- [ ] `.env.example` 覆盖所有必填变量，值均为占位符。
- [ ] 版本、变更说明和医疗免责声明已更新。
- [ ] 后端 265+ 测试及新增 release journey 通过。
- [ ] 前端测试、typecheck、build 通过。
- [ ] Alembic base → head → base 通过。

### 镜像与配置

- [ ] `docker compose config` 通过。
- [ ] 后端和前端最终镜像非 root。
- [ ] `.dockerignore` 排除 secrets、缓存、构建产物和运行数据。
- [ ] 镜像 history/strings 不含真实 secret。
- [ ] 仅网关端口暴露，数据服务不 publish。
- [ ] 私有报告 volume 不被前端访问。
- [ ] Nginx API 代理、SPA fallback、安全头和上传限制正确。

### 启动后冒烟

- [ ] 所有容器 healthy，无 crash loop。
- [ ] `/health` 返回 200。
- [ ] 首页和深层 SPA 路由可刷新。
- [ ] `/api/v1` 请求不会返回 `index.html`。
- [ ] 注册、登录、普通预问诊、危险终止、医院切换、知识问答可用。
- [ ] 报告上传、确认、安全解读、医院切换和复诊建议可用。
- [ ] 无 Key 降级符合契约。
- [ ] 日志不含密码、Bearer、完整报告或密钥。

### 回滚准备

- [ ] 发布前数据库备份已验证可恢复。
- [ ] 明确当前与上一版本镜像 tag，禁止仅使用 latest。
- [ ] 已评估 0005 downgrade 的数据丢失影响。
- [ ] 回滚步骤、负责人和触发条件已记录。

