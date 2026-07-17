# V6.0 阶段4C：待确认任务、人工确认与设备写锁设计

## 目标与范围

阶段4C只实现配置任务的持久化状态机、人工确认和设备写锁。流程止于已确认且已加锁的任务，绝不连接设备、读取凭据、执行 Netmiko/Paramiko、回读、回滚或生成报告；这些均属4D/4E。

4C还将把既有 `POST /deploy` 从直接下发入口改为“创建待确认任务”入口，消除该路径在4D前仍可能触发设备操作的风险。

## 采用方案

采用持久化任务状态与独立 `device_write_lock` 表：

- 仅用 `SELECT FOR UPDATE` 的锁会在请求结束时释放，不能覆盖4D，拒绝采用。
- 仅查询活动任务的软锁没有唯一约束，不能防止并发重复锁，拒绝采用。
- `device_write_lock.device_id` 的数据库唯一约束是跨请求并发安全的最终保证。

## 数据模型与迁移

### DeployTask

- `DeployStatus` 新增 `awaiting_confirmation` 和 `confirmed`；4C只能创建或变更到这两个状态，不得进入 `deploying`、`verifying`、`success` 或回滚状态。
- 新增确认元数据：`confirmed_by`、`confirmed_at`、`risk_confirmed_by`、`risk_confirmed_at`，均为可空；只保存用户ID和时间。
- 任务创建前仍复用4A的 `VRPValidator.assess()`。`blocked` 直接拒绝；`safe`、`warning`、`dangerous` 都可创建待确认任务。`warning`/`dangerous` 必须完成风险二次确认后才可确认和获取锁。
- `config_content` 仅保留在任务原有字段，不进入新增审计 detail。

### DeviceWriteLock

新增最小表 `device_write_lock`：

| 字段 | 约束 | 用途 |
|---|---|---|
| `device_id` | 外键 `device.id`，唯一，非空 | 每台设备只能有一把写锁 |
| `task_id` | 外键 `deploy_task.id`，非空 | 锁所属任务 |
| `created_at` | 非空 | 审计与4D接管依据 |

4C不增加 `expires_at`、`release_reason` 或释放策略；锁释放和过期治理由4D的执行/失败处理设计。

## 状态机与接口

```text
POST /deploy
  └─ 创建每台设备的 awaiting_confirmation 任务（不连接设备）

POST /deploy/tasks/{task_id}/confirm
  ├─ 普通任务：记录普通确认 → confirmed → 创建设备写锁
  └─ warning/dangerous：首次请求只记录普通确认；
                       要求 risk_confirm=true 的第二次请求 → confirmed → 创建设备写锁
```

- 创建任务：校验设备存在且在线；创建后返回任务ID和每台任务风险等级。不得调用 `DeployService._backup_config`、执行器或凭据服务。
- 确认接口：仅任务创建人或管理员可确认；状态不是 `awaiting_confirmation` 时返回409。
- 普通确认：记录确认人和时间。若没有风险二次确认要求，在同一数据库事务内创建锁并切换 `confirmed`。
- 风险二次确认：仅当已存在普通确认时接受 `risk_confirm=true`；记录二次确认人和时间，然后在同一事务内创建锁并切换 `confirmed`。
- 写锁冲突：唯一约束冲突返回409，任务保持 `awaiting_confirmation`，不得将其标记为 `confirmed`。
- 取消：4C不新增取消或解锁接口，避免提前实现4D释放语义。

## WebSSH 冲突

WebSSH 建连前只查询 `device_write_lock`：存在锁时拒绝新会话并返回明确提示。此检查不得改动认证、凭据读取或 `SSHProxySession` 连接逻辑。4C不主动中断既有 WebSSH 会话；4D再定义执行时的冲突策略。

## 审计与安全

- 创建任务、普通确认、风险确认、写锁成功和写锁冲突均复用 `AuditService.log`。
- 审计只记录任务ID、设备ID、操作人ID、风险级别和结果；不得记录配置正文、渲染文本、变量值、密码、Token或设备凭据。
- 高风险命令不可通过 `change_level=emergency` 绕过确认。
- 4C测试和实现均不得调用 Netmiko、Paramiko 或真实eNSP写命令。

## 最小测试计划

先写失败测试，再实现：

1. 创建安全任务只生成 `awaiting_confirmation` 记录，不调用备份/设备执行器。
2. `warning`/`dangerous` 任务普通确认后仍不能获得锁，风险二次确认后才变为 `confirmed`。
3. 同一设备的第二个确认请求因唯一写锁返回409，原任务保持待确认。
4. 确认和锁审计不包含配置正文或凭据。
5. WebSSH 在已有写锁时拒绝建连，且不创建 `SSHProxySession`。

定向验证覆盖 deploy 模型、服务、路由、事务锁回归和 WebSSH 入口；完成4C编码后停止，等待独立审计。

## 明确排除

- 不进入4D：不执行真实下发、设备连接、配置备份、回读或锁释放。
- 不进入4E：不做差异、回滚或报告。
- 不进入阶段5、V6.1、AnythingLLM/KnowledgeProvider。
- 不修改设备凭据、不执行真实eNSP写入、不提交或push。
