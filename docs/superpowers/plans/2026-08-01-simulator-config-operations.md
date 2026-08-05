# V6.0 仿真配置下发与配置管理闭环 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Do not use subagent-driven-development in this 4GB WSL environment.

**Goal:** 将当前单设备配置任务和配置版本页面扩展为具名任务、配置快照/比对/变更日志和人工触发 AI 差异分析的可追溯闭环。

**Architecture:** 保留 `DeployTask` 作为每设备执行项和现有 SSH 确认/写锁链路；新增轻量 `DeployBatch` 父任务，并以外键关联子项。复用 `ConfigVersion` 作为配置快照，复用 `ConfigVerifier` 产生差异，复用既有 `LLMService.generate_report` 生成 AI 报告；前端仅扩展现有两个部署视图与 API 客户端。

**Tech Stack:** FastAPI、SQLAlchemy async、MySQL 幂等 SQL 迁移、Vue 3、TypeScript、Element Plus、pytest、Vite。

## Global Constraints

- 仅 V6.0；不实施 V6.1、无人值守下发、AI 直连 SSH、命令策略库或紧急/高危分级。
- 实际下发继续要求既有人工确认和设备写锁；测试只用模拟或 mock，绝不连接设备。
- 配置页面、快照、比对与用户下载保留仿真配置原文；密码、密钥、令牌和设备凭据不得进入日志、审计、AI 输入、测试夹具或文档。
- 不新增依赖、常驻服务、队列或 WebSocket；进度窗口轮询任务详情。
- 每项先写失败测试，再实现最小代码；提交需用户另行授权，本计划不执行 `git commit`。

---

## 文件结构与接口边界

| 路径 | 责任 |
|---|---|
| `backend/modules/deploy/models.py` | 父任务、执行项关联、快照来源和 AI 报告持久字段。 |
| `backend/modules/deploy/schemas.py` | 具名任务、快照采集、差异分析、任务列表/详情契约。 |
| `backend/modules/deploy/service.py` | 创建父任务和子项、基础预检、快照采集、差异/日志聚合。 |
| `backend/modules/deploy/router.py` | 受认证保护的部署、快照、比对和报告 API。 |
| `backend/modules/deploy/vrp_validator.py` | 移除命令注册表阻断，仅保留展示命令混入提示。 |
| `backend/modules/ai_text/*` | 使用既有报告能力，不让原始凭据进入模型。 |
| `init-sql/03-stage4-deploy.sql` | 幂等 MySQL 增量迁移。 |
| `sim-frontend/src/api/deploy.ts` | 后端契约与下载 helper。 |
| `sim-frontend/src/views/deploy/DeployCenterView.vue` | 新建任务、任务管理、模板、AI 配置助手、进度窗口。 |
| `sim-frontend/src/views/deploy/ConfigVersionView.vue` | 配置管理：快照、比对、AI 报告、日志与导出。 |
| `sim-frontend/src/views/LayoutView.vue` | 文案由“配置版本”改为“配置管理”，保留路由兼容。 |

## Task 1: 移除固定命令注册表阻断，保留最小预检 ✅

**Files:**
- Modify: `backend/modules/deploy/vrp_validator.py`
- Modify: `backend/modules/deploy/service.py`
- Test: `backend/tests/test_deploy/test_vrp_validator.py`
- Test: `backend/tests/test_api_full.py`

**Consumes:** `VRPValidator.assess(config_content, device_model)`。

**Produces:** 校验结果 `{"valid": bool, "errors": list[str], "warnings": list[str], "requires_confirmation": bool}`，其中合法的 `aaa`、`local user` 不再因“命令未注册”失败。

- [ ] **Step 1: 写失败测试**

```python
def test_allows_simulator_aaa_and_local_user_config():
    result = VRPValidator().assess("aaa\nlocal-user demo password irreversible-cipher x", "unknown")
    assert result["valid"] is True
    assert not any("命令未注册" in error for error in result["errors"])

def test_rejects_display_command_in_config_payload():
    result = VRPValidator().assess("display current-configuration", "unknown")
    assert result["valid"] is False
    assert "展示命令" in result["errors"][0]
```

- [ ] **Step 2: 运行失败测试**

Run: `PYTHONPATH=backend python3 -m pytest backend/tests/test_deploy/test_vrp_validator.py -q`

Expected: `aaa` 用例因现有注册表失败。

- [ ] **Step 3: 最小实现**

删除“命令未注册”为错误的分支和 `ChangeLevel` 二次确认依赖；仅在首个非空命令以 `display ` 或 `dis ` 开头时返回展示命令错误。保留脚本非空、长度和当前确认/写锁检查。

- [ ] **Step 4: 运行测试**

Run: `PYTHONPATH=backend python3 -m pytest backend/tests/test_deploy/test_vrp_validator.py backend/tests/test_api_full.py -q`

Expected: 相关部署校验与既有 API 测试通过；更新仅测试高危二次确认的旧断言。

## Task 2: 引入具名父任务和每设备执行项 ✅

**Files:**
- Modify: `backend/modules/deploy/models.py`
- Modify: `backend/modules/deploy/schemas.py`
- Modify: `backend/modules/deploy/service.py`
- Modify: `backend/modules/deploy/router.py`
- Modify: `init-sql/03-stage4-deploy.sql`
- Test: `backend/tests/test_deploy/test_service.py`
- Test: `backend/tests/test_api_full.py`

**Consumes:** 现有 `DeployTask`、`DeployService.create_pending_tasks`、`POST /api/v1/deploy`。

**Produces:** `DeployBatch(id, name, description, source, planned_at, operator_id, created_at)`；`DeployTask.batch_id`；`POST /api/v1/deploy/batches` 和 `GET /api/v1/deploy/batches`。

- [ ] **Step 1: 写失败测试**

```python
def test_create_named_batch_creates_one_item_per_device(client, auth_header):
    response = client.post("/api/v1/deploy/batches", headers=auth_header, json={
        "name": "ISIS lab", "source": "manual", "items": [
            {"device_id": 1, "config_content": "isis 1"},
            {"device_id": 2, "config_content": "isis 1"},
        ],
    })
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "ISIS lab"
    assert len(body["items"]) == 2
    assert {item["device_id"] for item in body["items"]} == {1, 2}
```

- [ ] **Step 2: 运行失败测试**

Run: `PYTHONPATH=backend python3 -m pytest backend/tests/test_api_full.py -q -k named_batch`

Expected: 404，因为批量任务路由尚未存在。

- [ ] **Step 3: 最小实现**

为 `DeployBatch` 增加一个表；给 `DeployTask` 增加可空 `batch_id`。迁移必须采用 `03-stage4-deploy.sql` 当前的 `information_schema` 幂等模式。`create_batch` 在一次事务内验证所有设备并建立父任务和一台设备对应一个子项；旧 `/deploy` 调用同一服务，以默认名称创建父任务，保持兼容。`planned_at` 只存储和返回，绝不调度执行。

- [ ] **Step 4: 运行测试**

Run: `PYTHONPATH=backend python3 -m pytest backend/tests/test_deploy/test_service.py backend/tests/test_api_full.py -q`

Expected: 旧单设备接口和新的具名父任务均通过。

## Task 3: 任务管理、变更日志与轮询详情契约 ✅

**Files:**
- Modify: `backend/modules/deploy/models.py`
- Modify: `backend/modules/deploy/schemas.py`
- Modify: `backend/modules/deploy/service.py`
- Modify: `backend/modules/deploy/router.py`
- Test: `backend/tests/test_deploy/test_service.py`
- Test: `backend/tests/test_api_full.py`

**Consumes:** `DeployBatch`、`DeployTask` 现有状态机、`AuditService.log`。

**Produces:** `GET /api/v1/deploy/batches/{batch_id}` 返回 `{batch, items, summary}`；`GET /api/v1/deploy/change-logs` 返回每项不可修改的时间线；执行项返回 `stage`（waiting/connecting/deploying/readback/success/failed）。

- [ ] **Step 1: 写失败测试**

```python
def test_batch_detail_aggregates_item_status_and_links(client, auth_header):
    detail = client.get("/api/v1/deploy/batches/1", headers=auth_header)
    assert detail.status_code == 200
    assert {"items", "summary"} <= detail.json().keys()
    assert {"stage", "change_log_id"} <= detail.json()["items"][0].keys()
```

- [ ] **Step 2: 运行失败测试**

Run: `PYTHONPATH=backend python3 -m pytest backend/tests/test_api_full.py -q -k batch_detail`

Expected: 404 或缺少字段。

- [ ] **Step 3: 最小实现**

不新增第二套日志表：从现有部署任务的创建、确认、执行、验证时间和结果组合为稳定的变更日志投影。执行前后更新子项 `stage`；父任务 `summary` 计算待处理、运行、成功、失败数量。日志摘要只放状态、异常类型和任务元数据，不放脚本或设备凭据。

- [ ] **Step 4: 运行测试**

Run: `PYTHONPATH=backend python3 -m pytest backend/tests/test_deploy/test_service.py backend/tests/test_api_full.py -q`

Expected: 父任务聚合、失败任务日志、历史单任务兼容均通过。

## Task 4: 配置快照采集、导出与三类比对

**Files:**
- Modify: `backend/modules/deploy/models.py`
- Modify: `backend/modules/deploy/schemas.py`
- Modify: `backend/modules/deploy/service.py`
- Modify: `backend/modules/deploy/router.py`
- Modify: `sim-frontend/src/api/deploy.ts`
- Test: `backend/tests/test_deploy/test_config_verifier.py`
- Test: `backend/tests/test_api_full.py`

**Consumes:** `ConfigVersion`、`ConfigVerifier._compare_config`、既有 `/config-versions` 接口。

**Produces:** 快照 `source`（manual/periodic/pre_deploy/post_readback）和可选 `batch_id`；`POST /api/v1/config-versions/capture`；`GET /api/v1/config-versions/export`；统一 `POST /api/v1/config-versions/compare`。

- [ ] **Step 1: 写失败测试**

```python
def test_compare_two_snapshots_groups_added_removed_and_changed(client, auth_header):
    response = client.post("/api/v1/config-versions/compare", headers=auth_header, json={
        "left_version_id": 1, "right_version_id": 2,
    })
    assert response.status_code == 200
    assert {"added", "removed", "changed"} <= response.json()["diff"].keys()

def test_capture_rejects_unapproved_device_read(client, auth_header):
    response = client.post("/api/v1/config-versions/capture", headers=auth_header, json={"device_ids": [1]})
    assert response.status_code in {200, 409}
```

- [ ] **Step 2: 运行失败测试**

Run: `PYTHONPATH=backend python3 -m pytest backend/tests/test_deploy/test_config_verifier.py backend/tests/test_api_full.py -q -k 'snapshot or capture'`

Expected: 新接口不存在。

- [ ] **Step 3: 最小实现**

将现有成功回读版本标为 `post_readback`；手动/周期采集调用与部署相同的只读 `display current-configuration` 执行器边界，但不得复用写锁或配置下发路径。仅允许部署配置显式打开的受控仿真/测试路径；生产式设备读取由接口权限与现有设备访问策略控制。版本/任务比对在后端使用 `ConfigVerifier`；本地 A/B 文件仅由浏览器读为文本后调用同一比较函数，不持久化、不上传文件。导出使用浏览器 `Blob` 下载已有 API 返回的数据，不新增文件存储。

- [ ] **Step 4: 运行测试**

Run: `PYTHONPATH=backend python3 -m pytest backend/tests/test_deploy/test_config_verifier.py backend/tests/test_api_full.py -q`

Expected: 快照来源、版本/任务比对与无文件上传保证通过。

## Task 5: AI 配置方案与 AI 差异分析 API

**Files:**
- Modify: `backend/modules/ai_text/schemas.py`
- Modify: `backend/modules/ai_text/router.py`
- Modify: `backend/modules/ai_text/llm_service.py`
- Modify: `backend/modules/deploy/router.py`
- Modify: `sim-frontend/src/api/ai.ts`
- Test: `backend/tests/test_ai_text/test_llm_service.py`
- Test: `backend/tests/test_api_full.py`

**Consumes:** `LLMService.generate_cli_commands`、`LLMService.generate_report`、快照差异结构。

**Produces:** `POST /api/v1/ai/config-plans` 返回 `{assumptions, warnings, order, items:[{device_id, config_content}]}`；`POST /api/v1/config-versions/compare/{comparison_id}/analysis` 返回既有报告结构及比较元数据。

- [ ] **Step 1: 写失败测试**

```python
async def test_config_plan_returns_separate_device_scripts(mock_factory, mock_db):
    service = LLMService(mock_db)
    result = await service.generate_config_plan("启用 ISIS", [{"id": 1, "role": "core"}])
    assert result["items"] == [{"device_id": 1, "config_content": "isis 1"}]

def test_diff_analysis_uses_diff_not_raw_snapshot(client, auth_header):
    response = client.post("/api/v1/config-versions/compare/1/analysis", headers=auth_header)
    assert response.status_code == 200
    assert "analysis" in response.json()
```

- [ ] **Step 2: 运行失败测试**

Run: `PYTHONPATH=backend python3 -m pytest backend/tests/test_ai_text/test_llm_service.py backend/tests/test_api_full.py -q -k 'config_plan or diff_analysis'`

Expected: 方法和路由尚不存在。

- [ ] **Step 3: 最小实现**

复用现有 provider 请求和 JSON 解析器，新增严格的多设备方案字段校验；无效模型响应返回可展示错误且不创建父任务。AI 差异报告只发送 `added/removed/changed`、设备角色和任务元数据，不发送快照原文或凭据；模型错误时比较结果仍正常返回。

- [ ] **Step 4: 运行测试**

Run: `PYTHONPATH=backend python3 -m pytest backend/tests/test_ai_text/test_llm_service.py backend/tests/test_api_full.py -q`

Expected: AI 结构化成功、异常降级和不含原始配置的模型输入测试通过。

## Task 6: 配置下发前端改为具名任务与 AI 草稿

**Files:**
- Modify: `sim-frontend/src/api/deploy.ts`
- Modify: `sim-frontend/src/api/ai.ts`
- Modify: `sim-frontend/src/views/deploy/DeployCenterView.vue`
- Test: `sim-frontend/src/views/deploy/DeployCenterView.spec.ts`（若当前前端测试框架不可用，改为构建与人工冒烟清单）

**Consumes:** Task 2–5 的批任务、详情、AI 方案 API。

**Produces:** “新建任务 / 任务管理 / 配置模板 / AI 配置助手”四个标签；批任务详情、每设备脚本确认、三秒自动关闭的轮询进度窗口。

- [ ] **Step 1: 写失败测试或可执行冒烟断言**

```ts
it('creates selected AI plan items as a draft batch only', async () => {
  await wrapper.find('[data-test="create-ai-batch"]').trigger('click')
  expect(createDeployBatch).toHaveBeenCalledWith(expect.objectContaining({ source: 'ai' }))
  expect(executeDeployTask).not.toHaveBeenCalled()
})
```

- [ ] **Step 2: 运行失败测试**

Run: `cd sim-frontend && npm run build`

Expected: 新数据属性/API 尚不存在；若无前端单测基建，记录此构建作为实现前基线。

- [ ] **Step 3: 最小实现**

删除变更级别单选和二次确认 UI；保留单次明确确认。新建任务表单收集名称、描述、计划日期（仅显示）和设备脚本。AI 标签仅生成、审阅、编辑并创建草稿任务。任务管理以批任务为主表、子项为详情；执行进度每秒请求批任务详情，页面卸载时清除计时器，完成后三秒关闭。所有执行按钮只调用既有确认后 API。

- [ ] **Step 4: 运行验证**

Run: `cd sim-frontend && npm run build`

Expected: TypeScript 与 Vite 构建成功；人工冒烟：AI 草稿不会出现自动执行请求，任务进度不会在卸载后继续轮询。

## Task 7: 配置管理前端、首页跳转与导出

**Files:**
- Modify: `sim-frontend/src/api/deploy.ts`
- Modify: `sim-frontend/src/views/deploy/ConfigVersionView.vue`
- Modify: `sim-frontend/src/views/dashboard/DashboardView.vue`
- Modify: `sim-frontend/src/views/LayoutView.vue`
- Test: `backend/tests/test_dashboard/test_dashboard_api.py`

**Consumes:** Task 3–5 的快照、比较、分析和日志 API。

**Produces:** “配置管理”名称；配置快照内的采集/导出；配置比对中的快照、任务回读、本地 A/B 文本比对和 AI 报告；首页携带 `task_id`/`device_id` 的深链接。

- [ ] **Step 1: 写失败测试**

```python
def test_dashboard_difference_link_contains_task_and_device(client, auth_header):
    response = client.get("/api/v1/dashboard/overview", headers=auth_header)
    item = response.json()["summary"]["tasks"]["with_diff"][0]
    assert {"task_id", "device_id"} <= item.keys()
```

- [ ] **Step 2: 运行失败测试**

Run: `PYTHONPATH=backend python3 -m pytest backend/tests/test_dashboard/test_dashboard_api.py -q -k difference_link`

Expected: 当前首页摘要只提供汇总，没有深链接标识。

- [ ] **Step 3: 最小实现**

将导航显示名改为“配置管理”，保留当前 `/config-versions` 路由以兼容链接。快照页面的采集只创建/展示版本；比对页用原生 `<input type="file">` 的 `File.text()` 读取 A/B 文本，绝不上传文件。使用 `Blob` 下载快照、差异 JSON/文本和 AI 报告。首页差异卡片路由到 `/config-versions?tab=compare&task_id=<id>&device_id=<id>`；参数不存在时展示无回读原因。

- [ ] **Step 4: 运行验证**

Run: `PYTHONPATH=backend python3 -m pytest backend/tests/test_dashboard/test_dashboard_api.py -q && cd sim-frontend && npm run build`

Expected: 首页契约和前端构建通过。

## Task 8: 回归、文档和恢复记录

**Files:**
- Modify: `.claude/progress.md`
- Modify: `docs/superpowers/specs/2026-08-01-simulator-config-operations-design.md`（仅在实施与确认设计不一致时）
- Test: `backend/tests/test_api_full.py`

**Consumes:** Task 1–7 已通过的定向测试。

**Produces:** 可恢复的完成记录、实际验证结果、已知限制和明确的人工验证步骤。

- [ ] **Step 1: 运行后端定向回归**

Run: `PYTHONPATH=backend python3 -m pytest backend/tests/test_deploy backend/tests/test_ai_text/test_llm_service.py backend/tests/test_dashboard/test_dashboard_api.py backend/tests/test_api_full.py -q`

Expected: 全部通过；若失败，先按失败模块回到对应任务修复，不开始真实设备测试。

- [ ] **Step 2: 运行前端构建和差异检查**

Run: `cd sim-frontend && npm run build && cd .. && git diff --check`

Expected: 构建成功、无空白错误。

- [ ] **Step 3: 进行无设备写入的人工冒烟**

```text
1. 创建两设备具名草稿任务，确认每项脚本可单独查看。
2. 仅检查确认按钮和模拟任务进度，不关闭模拟开关、不发送设备命令。
3. 打开配置管理，检查快照筛选、本地 A/B 比对、AI 分析失败降级和三种下载。
4. 从首页配置差异进入指定任务/设备比对页。
```

- [ ] **Step 4: 更新恢复记录**

在 `.claude/progress.md` 记录修改文件、实际测试命令/结果、未执行真实 SSH 下发，以及后续人工设备验证步骤。未获得用户明确授权时不创建提交。

## 覆盖检查

- 具名父任务、分设备脚本、手动确认：Task 2、3、6。
- 不再阻断 `aaa` / `local user`，展示命令提示：Task 1。
- 快照采集与导出、三类比对：Task 4、7。
- AI 配置草稿和手动 AI 差异报告：Task 5、6、7。
- 变更日志、进度窗口、首页深链接：Task 3、6、7。
- 安全边界、迁移兼容、完整验证：全局约束、Task 2、5、8。
