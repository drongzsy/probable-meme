# V6.0 阶段2开发交接文档

## 交接状态

- 阶段：V6.0 阶段2，首页运维指挥中心。
- 结论：已完成开发和验证，等待用户审计。
- 日期：2026-07-13。
- 阶段3状态：未开始。
- 进度源：`.claude/progress.md`。

## 完成范围

- 首页参考图已归档并用于布局、模块分布、信息密度和视觉风格验收。
- 登录后的默认入口从 `/devices` 调整为 `/dashboard`。
- 首页实现顶部运行状态、左侧导航、中央真实拓扑、右侧任务/风险、底部审计活动区。
- 新增受 JWT 保护的 `GET /api/v1/dashboard/summary` 聚合接口。
- 接口聚合设备、主拓扑、链路、配置任务、后台任务、实训会话、告警、LLM/知识库配置状态和审计活动。
- LLM/RAG 不在首页请求链路中执行健康探测或推理，外部服务不可用不会阻塞核心首页。
- 移动端侧栏改为抽屉，主内容保持完整宽度。

## 主要变更文件

- `backend/main.py`：注册 dashboard 路由。
- `backend/modules/dashboard/router.py`：定义聚合接口及鉴权依赖。
- `backend/modules/dashboard/schemas.py`：定义 OpenAPI 响应契约。
- `backend/modules/dashboard/service.py`：只读聚合现有业务表，不新增数据库结构。
- `backend/tests/test_dashboard/test_dashboard_api.py`：覆盖认证、真实聚合和任务全集计数。
- `sim-frontend/src/api/dashboard.ts`：定义前端聚合接口类型和请求。
- `sim-frontend/src/views/dashboard/DashboardView.vue`：实现运维指挥中心首页。
- `sim-frontend/src/router/index.ts`：新增 `/dashboard` 并设为默认入口。
- `sim-frontend/src/views/LayoutView.vue`：新增总览导航、深色运维壳层和移动抽屉。
- `sim-frontend/src/App.vue`：增加全局尺寸和盒模型重置。

## API 契约摘要

- 路径：`GET /api/v1/dashboard/summary`。
- 权限：有效 JWT 登录用户。
- 返回：环境状态、设备统计、主拓扑节点/链路、任务统计与最近任务、告警统计与最近告警、数据库/LLM/知识库状态、风险项、最近审计活动。
- 错误：无令牌或令牌无效返回 401/403；数据库查询失败由现有全局异常处理返回错误响应。
- 非阻塞约束：不调用 LLM、RAG 或 eNSP，不新增外部网络依赖。

## 验证证据

- TDD RED：接口未注册时认证测试返回 404；超过 10 条任务时旧实现只统计 10 条，测试得到 `10 >= 11` 失败。
- TDD GREEN：`cd backend && .venv/bin/python -m pytest tests/test_dashboard/test_dashboard_api.py -q`，3 passed，7 warnings。
- 后端回归：`cd backend && .venv/bin/python -m pytest tests/test_system tests/test_monitor tests/test_deploy tests/test_training tests/test_ai_text tests/test_rag_client.py tests/test_dashboard -q`，255 passed，13 warnings。
- 前端构建：`cd /tmp/ip-sim-frontend-build && npm run build`，1773 modules transformed，built in 1m 35s。
- 真实数据库：聚合接口 200，21 台设备全部在线，主拓扑 21 台设备、49 条链路。
- 浏览器：1440x900 和 375x812；无横向溢出，21 节点/49 链路非空渲染，干净会话控制台无错误。
- 交互：根路由进入 `/dashboard`；拓扑画布进入 `/topology`；KPI 和移动抽屉可进入对应业务页。

## 参考图对照

- 一致：深色运维指挥中心、左侧导航、顶部状态、中央拓扑、右侧工作流/风险、底部日志。
- 工程化调整：当前数据库没有任务、告警和审计数据，因此显示真实空态，不复制参考图中的静态工作流和告警数字。
- 工程化调整：拓扑按设备角色和类型动态分层，不写死参考图设备名或单一拓扑。

## 已知注意事项

- 当前运行库的任务、告警、审计均为空；填充状态通过 SQLite API 测试验证，尚未用生产式业务数据做浏览器截图。
- LLM 和知识库显示的是配置状态，不代表实时健康状态；这是阶段2的非阻塞降级设计。
- 既有 Pydantic V2 与 `datetime.utcnow()` 弃用 warning 共 13 条，不阻塞阶段2。
- `/mnt/d` 下最终前端构建两次受到外部 SIGTERM；复制源码到 `/tmp` 后完整构建通过，未修改依赖。
- 本阶段未登录 eNSP，未执行设备写命令，未新增数据库表或迁移。

## 审计建议

1. 对照 `docs/assets/homepage-ui-reference.jpg` 检查区域分布、信息层级和运维风格。
2. 检查 dashboard API 不返回设备凭据、配置正文、审计详情或密钥。
3. 检查任务统计使用全集，页面列表只截取最近 10 条。
4. 检查无 LLM/RAG 时首页仍可加载，且接口不发起外部健康探测。
5. 确认阶段3设备与拓扑基线工作尚未提前开发。

## 下一步边界

- 等待用户和审计智能体完成阶段2审计。
- 未经用户明确授权，不进入 V6.0 阶段3。
- 不提前部署 AnythingLLM，不实现 KnowledgeProvider 正式接入，不开发 V6.1 功能。
