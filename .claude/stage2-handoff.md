# V6.0 阶段2开发交接文档

## 交接状态

- 阶段：V6.0 阶段2，首页运维指挥中心。
- 结论：已完成开发、审计修复和验证；阶段2审计通过，必须修复项为 0。
- 日期：2026-07-13。
- 阶段3状态：未开始。
- 阶段3准入：技术准入通过；先提交当前阶段2审计修复，形成清晰 Git 边界后再开始。
- 进度源：`.claude/progress.md`。

## Git 交接基线

- 阶段2主体提交：`7b40802 feat: complete V6.0 stage 2 dashboard`。
- 阶段1交接提交：`5241da4 docs: update stage 1 handoff review status`。
- 本文记录的阶段2审计修复当前仍在工作区，尚未形成新的本地提交。
- 提交阶段2审计修复时仅纳入 Dashboard 代码、测试和阶段文档；不得混入用户重启记录或自动生成的代码图谱文件。

## 完成范围

- 首页参考图已归档并用于布局、模块分布、信息密度和视觉风格验收。
- 登录后的默认入口从 `/devices` 调整为 `/dashboard`。
- 首页实现顶部运行状态、左侧导航、中央真实拓扑、右侧任务/风险、底部审计活动区。
- 顶部运行状态明确展示由设备 SSH 健康检查落库状态汇总的 SSH 可达数。
- 新增受 JWT 保护的 `GET /api/v1/dashboard/summary` 聚合接口。
- 接口聚合设备、主拓扑、链路、配置任务、后台任务、实训会话、告警、LLM/知识库配置状态和审计活动。
- 后台任务保留 `task_type`，首页可区分巡检、AI和其他后台任务；配置任务返回差异标记及差异总数。
- 风险项包含基于已落库状态生成的可执行建议；不读取或返回 AI 日志中的提示词、响应正文或配置内容。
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
- 补充字段：`devices.ssh_reachable`、`tasks.with_diff`、后台任务原始类型和风险 `recommendation`。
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
- 审计修复 TDD：修复前 `1 failed, 2 passed`；修复后 Dashboard `3 passed, 7 warnings`。
- 审计修复阶段回归：255 passed，13 warnings；前端 `vue-tsc && vite build` 通过，1773 modules transformed，built in 1m 9s。
- 审计修复浏览器 QA：桌面/移动端均显示 SSH 可达、配置差异、审计报告和建议状态；无横向溢出、无控制台错误；审计报告进入 `/system/audit`。

## 参考图对照

- 一致：深色运维指挥中心、左侧导航、顶部状态、中央拓扑、右侧工作流/风险、底部日志。
- 工程化调整：当前数据库没有任务、告警和审计数据，因此显示真实空态，不复制参考图中的静态工作流和告警数字。
- 工程化调整：拓扑按设备角色和类型动态分层，不写死参考图设备名或单一拓扑。

## 已知注意事项

- 当前运行库的任务、告警、审计均为空；填充状态通过 SQLite API 测试验证，尚未用生产式业务数据做浏览器截图。
- LLM 和知识库显示的是配置状态，不代表实时健康状态；这是阶段2的非阻塞降级设计。
- 首页建议为已落库设备、任务和告警状态的规则化建议，不冒充实时 LLM 推理结果；AI响应正文不进入首页聚合接口。
- 既有 Pydantic V2 与 `datetime.utcnow()` 弃用 warning 共 13 条，不阻塞阶段2。
- `/mnt/d` 下最终前端构建两次受到外部 SIGTERM；复制源码到 `/tmp` 后完整构建通过，未修改依赖。
- 本阶段未登录 eNSP，未执行设备写命令，未新增数据库表或迁移。

## 审计建议

阶段2复审已确认：

1. 首页区域分布、信息层级和运维风格符合 `docs/assets/homepage-ui-reference.jpg`。
2. Dashboard API 不返回设备凭据、配置正文、AI响应正文或密钥。
3. 任务统计使用全集，页面列表只展示最近 10 条。
4. 无 LLM/RAG 时首页仍可加载，接口不发起外部健康探测。
5. SSH 可达、任务类型、配置差异和风险建议缺口已经修复并有自动化测试覆盖。
6. 阶段3功能尚未提前开发。

审计结论：阶段2通过，必须修复项 0；现有 warning 和数据规模优化属于非阻塞技术债。

## 下一步边界

- 先为当前阶段2审计修复创建独立本地提交，保持阶段边界可恢复、可审计。
- 获得用户阶段3开发指令后，再按 P0-P4 文档确认阶段3任务范围并开始实施。
- 不提前部署 AnythingLLM，不实现 KnowledgeProvider 正式接入，不开发 V6.1 功能。

## 后续恢复提示

```text
请按 AGENTS.md 和 V6.0 文档优先级恢复开发。先读取 .claude/progress.md 和 .claude/stage2-handoff.md，确认阶段2审计修复已独立提交且工作区无混入用户文件，再只执行《IP仿真运维管理工作台_详细开发计划V6.0.md》的阶段3，不进入阶段4或V6.1。
```
