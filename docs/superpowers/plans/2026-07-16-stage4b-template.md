# 阶段4B 模板与配置生成 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为既有 Jinja2 模板补齐变量契约、只读预览和脱敏审计，不触发任何配置下发。

**Architecture:** 在既有模板引擎增加声明校验，创建和渲染路由复用 `AuditService.log` 记录受限元数据。前端只在既有部署中心模板区增加预览输入和结果弹窗。

**Tech Stack:** FastAPI、Pydantic、Jinja2、Vue 3、Element Plus、pytest。

## Global Constraints

- 仅执行4B；不实现4C–4E、阶段5、V6.1、AnythingLLM/KnowledgeProvider。
- 不新增表、迁移、依赖或路由；不调用 Netmiko/Paramiko，不读取凭据或操作设备。
- 变量声明格式固定为 `{"name":{"required":true}}`；声明键必须等于模板提取变量集合。
- 审计只包含模板 ID/名称和变量名；不包含正文、渲染文本、变量值；detail 序列化后最多 1000 字符。
- 当前 worktree 有4A未提交改动；本轮不提交或 push，不使用并行子智能体。

---

### Task 1: 为变量声明校验写失败测试

**Files:**
- Modify: `backend/tests/test_deploy/test_config_template_engine.py`
- Modify: `backend/modules/deploy/config_template_engine.py`

**Interfaces:**
- Produces: `validate_variables(template_content: str, declarations: dict | None, values: dict | None = None) -> list[str]`。

- [ ] **Step 1: 写失败测试**

```python
def test_rejects_declarations_that_do_not_match_template_variables(self):
    errors = self.engine.validate_variables("sysname {{ hostname }}", {"ip": {"required": True}})
    assert errors == ["变量声明与模板变量不一致: hostname"]

def test_requires_non_blank_required_variable(self):
    errors = self.engine.validate_variables(
        "sysname {{ hostname }}", {"hostname": {"required": True}}, {"hostname": " "}
    )
    assert errors == ["缺少必填变量: hostname"]
```

- [ ] **Step 2: 验证 RED**

Run: `cd backend && .venv/bin/python -m pytest tests/test_deploy/test_config_template_engine.py -k 'declarations or required_variable' -q`

Expected: FAIL，`validate_variables` 尚不存在。

- [ ] **Step 3: 最小实现**

`validate_variables` 用 `extract_variables()` 比较声明键；无声明时返回空列表。声明一致且提供 `values` 时，逐个检查 `required is True` 的键是否缺失、`None` 或 `str.strip()==""`，按变量名排序返回错误。

- [ ] **Step 4: 验证 GREEN**

Run: `cd backend && .venv/bin/python -m pytest tests/test_deploy/test_config_template_engine.py -q`

Expected: PASS。

### Task 2: 将变量契约和脱敏审计接入既有模板 API

**Files:**
- Modify: `backend/modules/deploy/schemas.py`
- Modify: `backend/modules/deploy/router.py`
- Modify: `backend/tests/test_api_full.py`

**Interfaces:**
- Consumes: `validate_variables()`；`AuditService.log()`。
- Produces: 现有创建/渲染路由；渲染成功返回 `rendered`、`variables_used` 和 `validation_errors: []`。

- [ ] **Step 1: 写失败 API 测试**

```python
assert create_response.status_code == 422  # 声明与模板变量不一致
assert render_response.status_code == 422  # 缺少必填变量 hostname
assert audit.detail and "hostname" in audit.detail
assert "Router01" not in audit.detail
```

- [ ] **Step 2: 验证 RED**

Run: `cd backend && .venv/bin/python -m pytest tests/test_api_full.py -k 'create_template or render_template' -q`

Expected: FAIL；当前路由不校验变量声明，也不写模板审计。

- [ ] **Step 3: 最小接线实现**

在 `TemplateCreate`/`TemplateRenderRequest` 保持现有字段；路由调用引擎校验，错误以 422 返回。创建成功与渲染成功后调用：

```python
detail = json.dumps({"template_name": name, "variable_names": sorted(variable_names)}, ensure_ascii=False)[:1000]
await AuditService.log(db, current_user["user_id"], current_user["username"], "deploy", action, "config_template", str(template_id), {"summary": detail})
```

渲染请求没有持久模板 ID 时，resource_id 为 `None`；不得把 `content`、`rendered` 或 `variables` 写入审计。

- [ ] **Step 4: 验证 GREEN**

Run: `cd backend && .venv/bin/python -m pytest tests/test_api_full.py -k 'create_template or render_template' -q`

Expected: PASS。

### Task 3: 在既有模板区域加入只读预览

**Files:**
- Modify: `sim-frontend/src/api/deploy.ts`
- Modify: `sim-frontend/src/views/deploy/DeployCenterView.vue`

- [ ] **Step 1: 写失败前端检查**

在前端测试/可运行检查中断言预览处理函数只调用 `renderTemplate`，不引用 `createDeploy` 或 `/deploy`。

- [ ] **Step 2: 最小实现**

添加 `renderTemplate(data)` API 封装。模板弹窗增加“渲染预览”按钮、变量 JSON 输入和只读 `el-dialog` 结果；解析 JSON 失败显示“变量格式必须为有效的JSON”，API 422 显示后端错误。预览不改变 `deployForm`，不切换到下发页。

- [ ] **Step 3: 验证**

Run: `cd sim-frontend && npm run build`

Expected: Vue 类型检查与 Vite 构建通过。

### Task 4: 4B 回归与停止

- [ ] **Step 1: 后端回归**

Run: `cd backend && .venv/bin/python -m pytest tests/test_deploy/test_config_template_engine.py tests/test_api_full.py -k 'template' -q`

- [ ] **Step 2: 安全与差异检查**

Run: `git diff --check && rg -n '(password|token|api[_-]?key)' backend/modules/deploy sim-frontend/src/views/deploy -g '*.*'`

Expected: diff 通过；不得新增明文凭据。

- [ ] **Step 3: 进度与停止**

更新 worktree `.claude/progress.md`，记录文件、测试、审计脱敏和未执行设备操作。完成后停止，自动提供4B停止点审计提示词；不进入4C。

## Self-review

- 覆盖变量契约、渲染预览、错误、脱敏审计和前端边界。
- 未包含设备、下发、锁、回读、回滚或报告功能。
- 所有接口、文件和验证命令均已列明，无占位步骤。
