---
status: paused-safely
saved_at: 2026-07-19
recovery_worktree: /home/cmcc/ip-sim-workbench/.worktrees/stage8-recovery
source_commit: 95897c5
branch_state: detached HEAD at 95897c5 (equivalent development branch: stage4a-vrp-risk)
next_action: UI difference checklist only; do not implement new features
---

# V6.0 恢复检查点（2026-07-19）

## 恢复入口

- 固定在 WSL 工作树：`/home/cmcc/ip-sim-workbench/.worktrees/stage8-recovery`。
- 该工作树位于提交 `95897c5`，处于 detached HEAD；原始分支工作树在
  `/mnt/d/IP仿真工作台项目/.worktrees/stage4a-vrp-risk`。
- 不要切回主目录 `/home/cmcc/ip-sim-workbench` 继续 V6.0 后续工作；该目录仅到 `master` 的 `df90010`，并有用户原有未提交改动。

## 当前范围与中断位置

- V6.0 阶段 8 已有历史闭环记录；用户明确要求**不进入下一步开发**。
- 目前暂停在“前端设计初稿与当前运维总览的 UI/导航/拓扑差异清单”审阅，尚未开始实现。
- 后续先输出或核对清单，再由用户逐项确认是否实施。
- 禁止提前开发 V6.1、AI/RAG 功能，或对网络设备执行写操作。

## 设计与拓扑准则

- 结构与导航参考：`/mnt/d/前端设计初稿.png`（浅色 NetOps Copilot Lab 图）。
- 色彩、信息密度参考：`docs/assets/homepage-ui-reference.jpg`（深色图）。
- 真实拓扑以 eNSP / 当前 v3 基线为准：21 台已登记设备、35 条链路；不能照搬参考图中未在当前基线的设备（例如 S-2）。
- 后续设计应把“拓扑事实数据”和“可编辑展示坐标”分离；拖拽仅保存布局，不改设备、链路或 eNSP。

## 本次未提交工作（保留，勿覆盖）

恢复工作树：

- 已修改 `docker-compose.yml`：nginx 静态目录从不存在的 `./frontend/dist` 改为 `./sim-frontend/dist`。
- 新增未跟踪文档 `docs/V6.0测试执行与验收步骤.md`，为方案 6.0 的测试和验收步骤；`git diff --check` 已通过。
- `sim-frontend/node_modules` 是供构建复用的链接；`sim-frontend/node_modules.incomplete/` 是遗留的未跟踪目录。未获得用户确认前不要删除。

主目录也有大量用户既有未提交变更，严禁 reset、checkout、清理或覆盖。

## 运行时注意事项

- 前端 nginx 曾改为挂载本恢复工作树的 `sim-frontend/dist`。删除或移动恢复工作树前，必须先检查并迁移 nginx 挂载。
- 最后已确认核心服务用于非 AI/RAG 测试：nginx、后端、MySQL、MinIO；AI/RAG 服务不在本次测试范围。
- eNSP 的 21 台设备曾完成只读 SSH 登录验证；不可将只读验证改成设备写操作。
- 不要运行主目录的 `.env` 解析/打印命令，避免凭据再次进入终端日志；任何凭据轮换均须用户明确授权。
- Compose 失败尝试曾留下 `stage8-recovery_*` 空网络/卷；未获明确授权不得删除。

## 恢复时的最小检查顺序

1. 在恢复工作树执行 `git status --short`、`git diff --check`，仅确认状态。
2. 阅读 `.claude/progress.md`、本文件、`docs/V6.0测试执行与验收步骤.md`，并遵守根目录 `AGENTS.md` 的 P0–P4 文档优先级。
3. 若需确认服务，仅只读检查 docker 容器/挂载与 HTTP health；AI/RAG 不启动、不测试。
4. 先向用户提交 UI 差异清单，等待明确授权后才进行任何前端或数据模型改动。
