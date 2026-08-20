# 第二阶段独立验收报告：医院、科室与地图

## 1. 最终结论

**结论：通过。**

医院检索、模拟数据、医院详情、启用科室隔离、无 Key/上游失败降级、前端流程及工程门禁全部通过。验收期间发现的高德负数距离/耗时校验缺陷已修复，原失败用例和后端全量回归均通过。

## 2. 验收基线与范围

- `docs/API_CONTRACT.md` 第 8～12 节。
- `qa/HOSPITAL_MAP_ACCEPTANCE.md`。
- `PROJECT_PLAN.md` 的医院确定前不产生最终科室推荐原则。

## 3. 后端自动化结果

命令：

```powershell
cd backend
python -m pytest
```

最终结果：

```text
58 passed, 1 warning
```

已通过覆盖：

- 经纬度 `-90/90`、`-180/180` 边界及越界拒绝。
- 半径 `1/100` 边界及越界拒绝、坐标必填。
- 默认 20 km 搜索、距离升序及同坐标距离为 0。
- `clinical_domain` 结构化过滤、未知方向返回空列表。
- 综合、妇幼和儿童三类虚构医院及显式演示数据声明。
- 同一呼吸方向映射到三家医院的三个不同实际科室名称。
- 禁用医院 404、禁用科室隐藏、跨医院科室 ID 隔离。
- 无高德 Key 时三种交通模式均返回 `navigation_only`。
- 上游连接错误、HTTP 错误、超时、拒绝、空路径、缺字段和非数值字段均安全降级。
- 导航 URL 为 HTTPS 高德 URI，目标坐标与所选医院一致。
- 认证模块全量回归。

## 4. 迁移与种子数据

在独立临时 SQLite 数据库执行：

```text
alembic upgrade head  -> passed（0001、0002 均成功）
python scripts/seed_data.py -> 连续执行两次均成功
```

自动化幂等断言通过：医院 3 家、医学方向 4 个、科室 6 个，重复 seed 不增加记录。

## 5. 前端结果

```text
npm run test       -> 5 files passed, 15 tests passed
npm run typecheck  -> passed
npm run build      -> passed, 1691 modules transformed
```

静态和自动化验收确认：

- 搜索页和详情页均清晰标注“演示数据”。
- 定位不支持、被拒绝或失败时提示用户手动输入坐标。
- 纬度、经度和半径控件限制在契约范围内。
- 搜索结果展示距离和候选服务能力，并明确它不是最终科室推荐。
- 医院详情只展示当前医院启用科室，文案明确“并非针对你的最终挂号建议”。
- `navigation_only` 时距离和时间显示“暂不可估算”，不展示伪造数值。
- 高德导航链接使用新标签页及 `noopener noreferrer`。

## 6. 缺陷与关闭记录

### HOSP-BE-001：畸形负数路线值被当作可用结果

- 级别：P1
- 位置：`backend/app/integrations/amap.py`
- 测试：`backend/tests/unit/test_amap_contract_qa.py::test_negative_provider_values_are_not_accepted_as_available`
- 前置条件：已配置高德 Key，上游响应 `status=1`。
- 上游数据：`distance=-100`、`duration=-20`。
- 期望：视为畸形响应，返回 `navigation_only`，距离和时间均为 null。
- 实际：返回 `available`，距离为 -100、时间为 -20。
- 风险：界面会把无效上游数据当成真实路线结果，违反不得伪造距离/时间的契约。
- 修复：在上游路线值转换后校验距离和耗时不得为负数；不合法时进入已有安全降级。
- 独立复测：原失败用例 `1 passed`；后端全量 `58 passed`。
- 状态：已关闭。

## 7. 非阻塞观察

- 前端主包约 1,069 kB，仍有 Vite 大 chunk 警告；不阻塞本阶段功能，但后续应进行按需导入/分包。
- 快速 API 测试使用 SQLite；MySQL 8 真实迁移和约束验证仍应在容器集成门禁中补充。

## 8. 最终门禁

1. 后端全量 pytest：通过（58 项）。
2. Alembic + seed 冒烟：通过。
3. 前端单测：通过（15 项）。
4. 前端类型检查和生产构建：通过。
