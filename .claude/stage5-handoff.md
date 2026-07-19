# V6.0 阶段5交接（2026-07-17）

## 一句话结论

阶段 5 已完成并收口：监控告警、趋势、巡检、调度骨架、前端接入、测试与只读 eNSP 验证均已落地；当前无必须修复项，可进入下一阶段。

## 当前状态

- 阶段 5 代码已提交：`0e39d8e feat(monitor): complete stage 5 monitoring workflow`
- 阶段 5 代码、测试、前端已完成收口；本交接文档已整理为最终交接版。
- 未执行真实配置写入、数据库迁移、push 或任何非授权设备写操作。
- 只读 eNSP 验证仅用于 SSH 采集基线，不包含设备写操作。

## 已完成内容

### 后端监控链路

- `MonitorService`
  - 设备类型命令配置：路由器 / L3 交换机使用 OSPF 相关命令，L2 交换机使用 STP 命令，其余设备使用通用 LLDP 命令。
  - 趋势查询：按拓扑、设备、指标类型读取历史指标与告警，供前端趋势图使用。
  - 采集任务：支持手动采集与调度采集。
  - 巡检任务：复用采集结果生成巡检报告摘要。
  - 任务列表：支持按拓扑/任务类型查询监控任务。
- `MonitorJob`
  - 记录采集/巡检任务的状态、摘要、报告、失败原因和时间戳。
- 路由新增：
  - `GET /monitor/trends`
  - `POST /monitor/inspections/{topology_id}`
  - `GET /monitor/tasks`
- 既有告警接口增强：
  - `/alarms` 返回设备名、指标值、阈值和更多状态时间字段。

### 调度器

- `backend/scheduler/monitor_scheduler.py` 已加入。
- `backend/core/config.py` 新增 `monitor_scheduler_enabled`，默认关闭。
- 调度器采用 `AsyncIOScheduler`，仅在显式开启时运行，避免影响当前测试环境。

### 前端

- `sim-frontend/src/views/monitor/MonitorDashboardView.vue`
  - 改为读取后端真实趋势数据。
  - 新增巡检触发按钮与巡检任务表。
  - 告警与趋势展示改为使用后端返回结构。
- `sim-frontend/src/api/monitor.ts`
  - 补齐趋势、任务、巡检 API。

### 只读基线

- 已执行并刷新 `.claude/ensp-readonly-command-matrix.md`。
- 当前只读基线结果：`ssh_success=21/21`

## 验证结果

### 后端

- 命令：
  - `cd backend && LOG_DIR=/tmp/stage5-logs PYTEST_ADDOPTS='-p no:cacheprovider' /mnt/d/IP仿真工作台项目/backend/.venv/bin/python -m pytest tests/test_monitor/test_workflow.py tests/test_monitor/test_router.py -q`
- 结果：
  - `7 passed, 3 warnings in 4.58s`
- 静态检查：
  - `git diff --check` 通过
  - `backend/.venv/bin/python -m compileall modules scheduler main.py tests/test_monitor` 通过

### 前端

- 命令：
  - `cd sim-frontend && npm run build`
- 结果：
  - `1776 modules transformed`
  - `built in 2m 37s`

### 只读 eNSP

- 命令：
  - `bash -lc 'set -a; source /mnt/d/IP仿真工作台项目/.env; set +a; cd /mnt/d/IP仿真工作台项目/.worktrees/stage4a-vrp-risk && timeout 300s python3 scripts/ensp_readonly_matrix.py --timeout 8'`
- 结果：
  - `wrote .claude/ensp-readonly-command-matrix.md`
  - `ssh_success=21/21`

## 审计结论

- 必须修复：0 项
- 建议优化：2 项
  - `_parse_interfaces()` 的关键字匹配可继续收窄
  - 监控路由目前未显式返回 `response_model`
- 暂缓处理：1 项
  - `datetime.utcnow()` 的既有技术债，属于全局收口项，不阻塞阶段 5 完成
- 无问题确认：
  - 阶段 5 的 5.1 ~ 5.7 功能链路已完成
  - 越界检查未命中阶段 6 / V6.1 / AnythingLLM / KnowledgeProvider
  - 敏感信息扫描未见新增泄露

## 环境备注

- `pytest tests/test_api_full.py::TestMonitor::test_get_monitor_stats` 及同组 `client` 型 API 回归在当前工具环境下启动过慢。
- `import main` 实测约 `78.92s`。
- 因此本次用路由单测覆盖 `/monitor/trends`、`/monitor/inspections/{topology_id}` 和 `/monitor/tasks` 的转发与返回结构。

## 交接给下一阶段的建议

- 若继续增强监控能力，优先顺序建议为：
  1. 采集失败原因细分
  2. 监控任务列表与报告页面
  3. 正式环境按需开启 `monitor_scheduler_enabled`
- 阶段 6 开始前，先把阶段 5 的两项建议优化和 `datetime.utcnow()` 债务归档，不要回头扩阶段 5 范围。
