# 阶段4C：待确认任务、人工确认与设备写锁 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Do not use subagents: the current WSL environment is limited to 4GB.

**Goal:** 将配置请求变为可审计的待确认任务；在普通确认和高风险二次确认后持久化设备写锁，但绝不连接或下发设备。

**Architecture:** 在 `DeployTask` 增加两个确认状态和最小确认元数据；新增 `device_write_lock` 表并以 `device_id` 唯一约束作为跨请求并发锁。`POST /deploy` 只创建 `awaiting_confirmation` 任务，确认接口在同一数据库事务中写确认信息、创建锁并切换到 `confirmed`。WebSSH 在读取设备后、读取凭据前检查锁并拒绝新会话。

**Tech Stack:** FastAPI、SQLAlchemy async、MySQL、Pydantic、Vue既有任务列表、pytest。

## Global Constraints

- 仅执行阶段4C；不实现4D/4E、阶段5、V6.1、AnythingLLM/KnowledgeProvider。
- 不调用 Netmiko/Paramiko、`DeviceService.get_device_credentials`、执行器、配置备份、回读、回滚或真实 eNSP 写入。
- 写锁表仅含 `device_id`、`task_id`、`created_at`；不实现过期、释放或取消接口。
- `warning`/`dangerous` 必须完成普通确认和 `risk_confirm=true` 二次确认；`emergency` 不得绕过。
- 审计 detail 不得包含 `config_content`、模板正文、渲染文本、变量值或任何凭据。
- 不使用子智能体、不提交、不push；每个安全分支先执行最小失败测试。

---

## 文件结构

- 修改：`backend/modules/deploy/models.py` — 状态、确认字段、`DeviceWriteLock` ORM模型。
- 创建：`init-sql/03-stage4-deploy.sql` — 只新增确认列和写锁表/唯一约束。
- 修改：`backend/modules/deploy/schemas.py` — 确认请求和待确认任务响应模型。
- 修改：`backend/modules/deploy/service.py` — 无设备操作的任务创建与确认/加锁事务。
- 修改：`backend/modules/deploy/router.py` — 复用 `/deploy` 创建待确认任务，新增确认接口。
- 修改：`backend/modules/webssh/router.py` — 凭据读取前的锁只读拒绝。
- 修改：`backend/tests/test_deploy/test_models.py`、`test_deploy_transaction.py`、`test_api_full.py`、`backend/tests/test_webssh/test_router.py`（若无则创建）— 定向TDD。
- 修改：`sim-frontend/src/api/deploy.ts`、`sim-frontend/src/views/deploy/DeployCenterView.vue` — 展示待确认任务和显式确认操作；不新增下发入口。

## Task 1: 数据模型与迁移

**Files:**
- Modify: `backend/modules/deploy/models.py:10-64`
- Create: `init-sql/03-stage4-deploy.sql`
- Test: `backend/tests/test_deploy/test_models.py`

**Interfaces:**
- Produces: `DeployStatus.AWAITING_CONFIRMATION`、`DeployStatus.CONFIRMED` 和 `DeviceWriteLock`。

- [ ] **Step 1: 写失败模型测试**

```python
def test_confirmation_status_values():
    assert DeployStatus.AWAITING_CONFIRMATION.value == "awaiting_confirmation"
    assert DeployStatus.CONFIRMED.value == "confirmed"

def test_device_write_lock_has_only_phase4c_columns():
    names = set(DeviceWriteLock.__table__.columns.keys())
    assert {"device_id", "task_id", "created_at"}.issubset(names)
    assert "expires_at" not in names
    assert "release_reason" not in names
```

- [ ] **Step 2: 验证测试失败**

Run: `cd backend && pytest tests/test_deploy/test_models.py -q`

Expected: FAIL，因为状态和 `DeviceWriteLock` 尚不存在。

- [ ] **Step 3: 实现最小ORM模型与SQL迁移**

```python
class DeployStatus(str, enum.Enum):
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    CONFIRMED = "confirmed"
    # 保留已有状态

class DeviceWriteLock(Base):
    __tablename__ = "device_write_lock"
    device_id = Column(Integer, ForeignKey("device.id"), primary_key=True)
    task_id = Column(Integer, ForeignKey("deploy_task.id"), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
```

```sql
ALTER TABLE deploy_task
  ADD COLUMN confirmed_by INT NULL,
  ADD COLUMN confirmed_at DATETIME NULL,
  ADD COLUMN risk_confirmed_by INT NULL,
  ADD COLUMN risk_confirmed_at DATETIME NULL;

CREATE TABLE device_write_lock (
  device_id INT NOT NULL PRIMARY KEY,
  task_id INT NOT NULL,
  created_at DATETIME NOT NULL,
  CONSTRAINT fk_device_write_lock_device FOREIGN KEY (device_id) REFERENCES device(id),
  CONSTRAINT fk_device_write_lock_task FOREIGN KEY (task_id) REFERENCES deploy_task(id)
);
```

- [ ] **Step 4: 验证模型测试通过**

Run: `cd backend && pytest tests/test_deploy/test_models.py -q`

Expected: PASS。

## Task 2: 无设备操作的任务创建

**Files:**
- Modify: `backend/modules/deploy/service.py:29-123`
- Modify: `backend/modules/deploy/router.py:26-39`
- Modify: `backend/modules/deploy/schemas.py:8-37`
- Test: `backend/tests/test_api_full.py`

**Interfaces:**
- Produces: `DeployService.create_pending_tasks(...) -> dict`；返回每台任务的 `task_id`、`status`、`risk_level`。
- Consumes: `VRPValidator.assess()`。

- [ ] **Step 1: 写失败API测试**

```python
@pytest.mark.asyncio
async def test_create_deploy_creates_pending_tasks_without_device_execution(client, test_session_factory, monkeypatch):
    token, device_id = await create_online_device(test_session_factory)
    monkeypatch.setattr(DeployService, "_backup_config", AsyncMock(side_effect=AssertionError("must not backup")))
    resp = await client.post("/api/v1/deploy", json={
        "device_ids": [device_id], "config_content": "sysname R1", "change_level": "daily"
    }, headers=auth_header(token))
    assert resp.status_code == 200
    assert resp.json()["details"][0]["status"] == "awaiting_confirmation"
```

- [ ] **Step 2: 验证测试失败**

Run: `cd backend && pytest tests/test_api_full.py::TestDeploy::test_create_deploy_creates_pending_tasks_without_device_execution -q`

Expected: FAIL，因为当前路径会调用备份和执行器。

- [ ] **Step 3: 实现 `create_pending_tasks` 并改造路由**

```python
report = VRPValidator().assess(config_content, device.model or "unknown")
if not report["valid"]:
    raise ValueError(f"设备 {device.hostname} 配置被阻断: {report['errors']}")

task = DeployTask(
    transaction_id=transaction_id, device_id=device.id, config_content=config_content,
    template_id=template_id, status=DeployStatus.AWAITING_CONFIRMATION,
    engine=engine, change_level=change_level, operator_id=operator_id,
)
```

`POST /deploy` 仅调用 `create_pending_tasks`；不得调用 `_backup_config`、`get_settings`、`DeviceService.get_device_credentials` 或任一执行器。

- [ ] **Step 4: 验证测试通过**

Run: `cd backend && pytest tests/test_api_full.py::TestDeploy::test_create_deploy_creates_pending_tasks_without_device_execution -q`

Expected: PASS。

## Task 3: 确认、二次确认与唯一写锁

**Files:**
- Modify: `backend/modules/deploy/schemas.py`
- Modify: `backend/modules/deploy/service.py`
- Modify: `backend/modules/deploy/router.py`
- Test: `backend/tests/test_api_full.py`

**Interfaces:**
- Produces: `DeployConfirmRequest(risk_confirm: bool = False)` 和 `DeployService.confirm_task(db, task_id, user_id, is_admin, risk_confirm)`。
- Route: `POST /deploy/tasks/{task_id}/confirm`。

- [ ] **Step 1: 写失败API测试**

```python
@pytest.mark.asyncio
async def test_high_risk_task_requires_second_confirmation_before_lock(client, test_session_factory):
    token, task_id = await create_pending_task(client, test_session_factory, "ospf 1")
    first = await client.post(f"/api/v1/deploy/tasks/{task_id}/confirm", json={"risk_confirm": False}, headers=auth_header(token))
    assert first.status_code == 200
    assert first.json()["status"] == "awaiting_confirmation"
    second = await client.post(f"/api/v1/deploy/tasks/{task_id}/confirm", json={"risk_confirm": True}, headers=auth_header(token))
    assert second.status_code == 200
    assert second.json()["status"] == "confirmed"

@pytest.mark.asyncio
async def test_second_task_for_locked_device_returns_409(client, test_session_factory):
    token, first_task, second_task = await create_two_pending_tasks_for_device(client, test_session_factory)
    assert (await client.post(f"/api/v1/deploy/tasks/{first_task}/confirm", json={}, headers=auth_header(token))).status_code == 200
    conflict = await client.post(f"/api/v1/deploy/tasks/{second_task}/confirm", json={}, headers=auth_header(token))
    assert conflict.status_code == 409
```

- [ ] **Step 2: 验证测试失败**

Run: `cd backend && pytest tests/test_api_full.py -k 'second_confirmation or locked_device' -q`

Expected: FAIL，因为确认路由、确认字段和写锁尚不存在。

- [ ] **Step 3: 实现确认事务**

```python
if task.status != DeployStatus.AWAITING_CONFIRMATION:
    raise ValueError("任务不处于待确认状态")
if task.operator_id != user_id and not is_admin:
    raise PermissionError("无权确认此任务")

task.confirmed_by = user_id
task.confirmed_at = datetime.now(timezone.utc)
if task.change_level == ChangeLevel.HIGH_RISK or report["requires_confirmation"]:
    if not risk_confirm:
        await db.commit()
        return task
    task.risk_confirmed_by = user_id
    task.risk_confirmed_at = datetime.now(timezone.utc)

db.add(DeviceWriteLock(device_id=task.device_id, task_id=task.id))
task.status = DeployStatus.CONFIRMED
try:
    await db.commit()
except IntegrityError:
    await db.rollback()
    raise DeviceLockError(str(task.device_id))
```

路由必须显式映射锁冲突：

```python
except DeviceLockError as exc:
    raise HTTPException(status_code=409, detail=str(exc))
```

实现必须以4A `assess()` 的 `requires_confirmation` 为准，不得用 `ChangeLevel.EMERGENCY` 绕过；唯一约束冲突后重新读取任务，确认其仍为 `awaiting_confirmation`。

- [ ] **Step 4: 验证测试通过**

Run: `cd backend && pytest tests/test_api_full.py -k 'second_confirmation or locked_device' -q`

Expected: PASS。

## Task 4: 审计脱敏与WebSSH锁拒绝

**Files:**
- Modify: `backend/modules/deploy/service.py`
- Modify: `backend/modules/webssh/router.py:21-73`
- Test: `backend/tests/test_api_full.py`
- Test: `backend/tests/test_webssh/test_router.py`

**Interfaces:**
- Consumes: `DeviceWriteLock` 和 `AuditService.log`。
- Produces: 确认/锁审计事件；WebSSH锁冲突的关闭响应。

- [ ] **Step 1: 写失败测试**

```python
@pytest.mark.asyncio
async def test_confirmation_audit_excludes_config_content(client, test_session_factory):
    config = "sysname SecretRouter"
    token, task_id = await create_pending_task(client, test_session_factory, config)
    await client.post(f"/api/v1/deploy/tasks/{task_id}/confirm", json={}, headers=auth_header(token))
    audit = await latest_audit(test_session_factory, "deploy_task_confirmed")
    assert str(task_id) in audit.detail
    assert config not in audit.detail

@pytest.mark.asyncio
async def test_webssh_rejects_device_with_write_lock(websocket_client, locked_device_id):
    with pytest.raises(WebSocketDisconnect) as exc:
        await websocket_client.connect(f"/api/v1/webssh/{locked_device_id}")
    assert exc.value.code == 4009
```

- [ ] **Step 2: 验证测试失败**

Run: `cd backend && pytest tests/test_api_full.py -k confirmation_audit -q && pytest tests/test_webssh/test_router.py -k write_lock -q`

Expected: FAIL，因为审计事件和WebSSH锁检查尚不存在。

- [ ] **Step 3: 实现最小审计与只读锁检查**

```python
await AuditService.log(
    db, user_id, username, "deploy", "deploy_task_confirmed", "deploy_task", str(task.id),
    {"task_id": task.id, "device_id": task.device_id, "risk_level": risk_level, "result": "confirmed"},
)
```

在 `webssh_websocket` 获取 `device` 后、调用 `DeviceService.get_device_credentials(device)` 前执行：

```python
if await db.get(DeviceWriteLock, device_id):
    await websocket.send_text(json.dumps({"type": "error", "message": "设备存在待执行配置写任务"}))
    await websocket.close(code=4009)
    return
```

- [ ] **Step 4: 验证测试通过**

Run: `cd backend && pytest tests/test_api_full.py -k confirmation_audit -q && pytest tests/test_webssh/test_router.py -k write_lock -q`

Expected: PASS。

## Task 5: 前端确认入口、回归与停止

**Files:**
- Modify: `sim-frontend/src/api/deploy.ts`
- Modify: `sim-frontend/src/views/deploy/DeployCenterView.vue`
- Modify: `.claude/progress.md`

- [ ] **Step 1: 增加最小API封装与确认按钮**

```ts
export const confirmDeployTask = (taskId: number, riskConfirm = false) =>
  request.post(`/deploy/tasks/${taskId}/confirm`, { risk_confirm: riskConfirm })
```

仅当任务状态为 `awaiting_confirmation` 显示“确认”按钮；高风险的第二次操作显示“高风险二次确认”。按钮只调用确认接口并刷新任务列表，不能调用 `/deploy/transaction`、`/deploy/transaction/stream` 或设备接口。

- [ ] **Step 2: 运行定向后端回归**

Run: `cd backend && pytest tests/test_deploy/test_models.py tests/test_deploy/test_deploy_transaction.py tests/test_api_full.py tests/test_webssh -q`

Expected: PASS；若任何既有不相关测试失败，先确认是否由4C改动引入，再修复或登记。

- [ ] **Step 3: 构建与安全检查**

Run: `git diff --check && ! git diff -U0 -- backend/modules/deploy backend/modules/webssh sim-frontend/src/api/deploy.ts sim-frontend/src/views/deploy/DeployCenterView.vue | rg -n '(Netmiko|Paramiko|password|api[_-]?key)'`

Expected: diff通过；生产改动不得新增设备执行器或明文凭据。认证测试中的变量名 `token` 不作为敏感信息命中。使用既有 `/tmp` 隔离构建fallback运行 `cd sim-frontend && npm run build`。

- [ ] **Step 4: 更新进度并停止审计**

记录变更文件、迁移是否已应用、测试/构建结果、未执行的设备操作。完成后停止，提供4C实施停止点审计提示词；不得进入4D。

## Self-review

- 覆盖：状态、确认、唯一持久锁、WebSSH冲突、审计脱敏、前端确认入口与验证。
- 排除：执行器、凭据、设备写入、备份、回读、差异、回滚、报告、锁释放和过期策略。
- 计划中所有新增接口、模型和迁移均有明确文件、测试和命令；不包含占位项。
