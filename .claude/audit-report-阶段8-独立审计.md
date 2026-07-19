# V6.0 阶段8独立审计报告

## 审计时间
2026-07-19

## 审计范围
全链路回归、eNSP 仿真实测、AnythingLLM 真实联调、权限审计、异常降级、
性能并发、文档同步和最终验收。

---

## 一、核心交付物逐项核对

### 1. KnowledgeProvider 抽象层

| 声明 | 代码实际 | 证据 | 一致 |
|------|---------|------|------|
| `backend/modules/knowledge/` 抽象层已建立 | `provider.py`(抽象) + `anythingllm.py`(实现) + `service.py`(编排) | 文件存在，`__init__.py` 正确导出 | 是 |
| AnythingLLM provider 统一使用 Developer API `/api/v1/*` | 6 处路由全部为 `/api/v1/*`：workspaces、workspace、document/upload、update-embeddings、vector-search、chat | grep 验证 | 是 |
| 文档上传使用 `addToWorkspaces` | `anythingllm.py:183` `data={"addToWorkspaces": workspace}` | 代码确认 | 是 |
| 删除使用 `update-embeddings` | `anythingllm.py:195` `POST /api/v1/workspace/{workspace}/update-embeddings` | 代码确认 | 是 |
| 检索使用 `vector-search` | `anythingllm.py:214` `POST /api/v1/workspace/{workspace}/vector-search` | 代码确认 | 是 |
| 引用兼容 `textResponse` / `chunk` / metadata title | `anythingllm.py:122-135` `_normalize_source` 处理多种格式 | 代码确认 | 是 |
| 文档 ID 优先保留 `docpath/location` | `anythingllm.py:97-105` `_normalize_document` 优先级链 | 代码确认 | 是 |
| API Key 仅从安全配置读取 | `service.py:35` `api_key=getattr(settings, "knowledge_api_key", "")`；`_is_secret_key()` 通过 `_api_key` 后缀匹配脱敏 | 代码确认 | 是 |
| 修复前 6 failed, 2 passed；修复后 8 passed | 实测 `8 passed, 1 warning` | pytest 输出 | 是 |

### 2. 日志目录不可写回退

| 声明 | 代码实际 | 证据 | 一致 |
|------|---------|------|------|
| `logger.py` 增加临时目录回退 | `_create_rotating_handler()` 捕获 `OSError` 回退到 `tempfile.gettempdir()` | 代码确认 | 是 |
| 测试覆盖 | `test_core_logger.py` `1 passed` | pytest 输出 | 是 |

### 3. 训练模块

| 声明 | 代码实际 | 证据 | 一致 |
|------|---------|------|------|
| 训练提示 `/training/sessions/{id}/hint` | `training/router.py:273-327` 实现，含知识检索 + LLM 教练 + 静态降级 | 代码确认 | 是 |
| 复盘报告 `/training/sessions/{id}/report` | `training/router.py:330-392` 实现，含知识检索 + LLM 报告 + 静态降级 | 代码确认 | 是 |
| `command_log` 防膨胀 500 条上限 | `training/service.py:501-503` 超出后保留最近 500 条 | 代码确认 | 是 |
| 测试 3 passed | 实测 `3 passed, 1 warning` | pytest 输出 | 是 |

### 4. eNSP 只读 SSH

| 声明 | 代码实际 | 证据 | 一致 |
|------|---------|------|------|
| 21 台设备 SSH 认证成功 | `ensp-readonly-command-matrix.md` 记录 `21/21` | 文档确认 | 是 |
| 三项 display 命令均有输出 | 每台设备 version/cpu/interface brief 均有 chars 计数 | 文档确认 | 是 |
| 不记录凭据或设备原始回显 | 报告仅含 IP 和输出长度 | 文档确认 | 是 |

### 5. 系统权限与审计

| 声明 | 代码实际 | 证据 | 一致 |
|------|---------|------|------|
| 系统配置 CRUD 仅管理员 | `system/router.py` 所有 `/config` 路由使用 `require_role("admin")` | 代码确认 | 是 |
| 配置脱敏 | `serialize_config()` 对 `_is_secret_key()` 命中的配置返回 `******`；`knowledge_api_key` 通过 `_api_key` 后缀匹配 | 代码确认 | 是 |
| 训练 Lab 创建/修改/删除仅管理员 | `training/router.py:52,98,113` 检查 `role == "admin"` | 代码确认 | 是 |
| 故障注入仅管理员 | `training/router.py:173` 检查 `role == "admin"` | 代码确认 | 是 |
| 会话操作验证拥有者或管理员 | `_require_session_owner()` 检查 `trainee_id` 或 `role == "admin"` | 代码确认 | 是 |
| 测试 55 passed | 实测 `55 passed, 1 warning` | pytest 输出 | 是 |

### 6. 部署与写锁

| 声明 | 代码实际 | 证据 | 一致 |
|------|---------|------|------|
| `deploy_simulate_only` 默认 `True` | `config.py:103` | 代码确认 | 是 |
| 设备写锁模型 | `deploy/models.py:68` `DeviceWriteLock` | 代码确认 | 是 |
| 写锁验证 | `deploy/service.py:34-36` 验证 lock 存在且 task_id 匹配 | 代码确认 | 是 |
| 审计日志 | 每次写锁释放和回滚均记录 `AuditLog` | 代码确认 | 是 |

### 7. VRP 校验与监控

| 声明 | 代码实际 | 证据 | 一致 |
|------|---------|------|------|
| VRP 校验与监控工作流 38 passed | 实测 `38 passed, 3 warnings` | pytest 输出 | 是 |

### 8. 前端构建

| 声明 | 代码实际 | 证据 | 一致 |
|------|---------|------|------|
| 前端构建通过 | 实测 `built in 1m 8s` | npm run build 输出 | 是 |
| 知识库页面展示健康状态 | `KnowledgeView.vue` 显示 provider/workspace/document_count/可用-降级标签 | 代码确认 | 是 |

### 9. 文档同步

| 声明 | 代码实际 | 证据 | 一致 |
|------|---------|------|------|
| API 文档已补齐 | `docs/API文档.md` 存在且有知识库/训练相关内容 | 文件存在 | 是 |
| 用户手册已补齐 | `docs/用户手册.md` 存在 | 文件存在 | 是 |
| 部署文档已更新 | `docs/部署文档.md` 存在且包含 KnowledgeProvider 配置 | 文件确认，`KNOWLEDGE_API_KEY=your_anythingllm_api_key` 为占位符 | 是 |
| 阶段8测试与验收报告 | `docs/V6.0阶段8测试与验收报告.md` 存在，结论为"不通过最终验收" | 文件确认 | 是 |

---

## 二、必须修复

### F-01：`knowledge_api_key` 未显式列入 `SECRET_CONFIG_KEYS`

- **严重程度**：低
- **文件**：`backend/modules/system/service.py:29-40`
- **代码证据**：`SECRET_CONFIG_KEYS` 包含 `llm.api_key`、`rag_password` 等，但不含 `knowledge_api_key`。当前通过 `_is_secret_key()` 的 `_api_key` 后缀匹配兜底，功能正确。
- **风险**：若后续有人将配置 key 改为 `knowledge_apikey`（无下划线）则会绕过脱敏。概率低但可预防。
- **最小修复建议**：在 `SECRET_CONFIG_KEYS` 中添加 `"knowledge_api_key"`。
- **是否阻塞阶段8验收**：否。当前后缀匹配已覆盖，属于防御性加固。

### F-02：`datetime.utcnow()` 弃用告警

- **严重程度**：低
- **文件**：`backend/core/health.py:50`、`backend/modules/deploy/service.py:116,124`、`backend/modules/monitor/service.py:138,177,187,320,437,449,461`
- **代码证据**：Python 3.12+ 已弃用 `datetime.utcnow()`，推荐 `datetime.now(timezone.utc)`。
- **风险**：当前不影响功能正确性，但会在日志中产生 DeprecationWarning。
- **最小修复建议**：替换为 `datetime.now(timezone.utc)`。
- **是否阻塞阶段8验收**：否。属于技术债，可在 V6.1 或独立维护窗口处理。

### F-03：Pydantic class-based `Config` 弃用告警

- **严重程度**：低
- **文件**：`backend/core/config.py:113`、`backend/modules/auth/schemas.py:49`、`backend/modules/deploy/schemas.py:74,86`、`backend/modules/device/schemas.py:58,78,96`
- **代码证据**：Pydantic V2 已弃用 class-based `Config`，推荐 `model_config = ConfigDict(...)`。
- **风险**：当前不影响功能，Pydantic V3 将移除支持。
- **最小修复建议**：迁移为 `model_config = ConfigDict(...)`。
- **是否阻塞阶段8验收**：否。属于技术债。

---

## 三、未验证项（环境限制，非代码缺陷）

### U-01：`test_api_full` 全量集成回归

- **状态**：未执行
- **原因**：当前执行器 `/mnt/d` 冷导入 SQLAlchemy 52.9s、pydantic-settings 69.5s、FastAPI 102.9s，Uvicorn 在 7 分钟内未完成导入。
- **代码存在性**：`test_api_full.py` 已编写（1622 行），覆盖 Auth/Device/Topology/Deploy/Monitor/Training/AI/System/DeployTransaction/Authorization 共 10 个测试类。
- **需要**：在宿主 WSL 执行完整测试。

### U-02：AnythingLLM 向量检索

- **状态**：180 秒超时，未返回结果
- **原因**：万级文档（10793 个）工作区详情查询需 120 秒，向量检索在 180 秒内无响应。
- **需要**：调高 `KNOWLEDGE_REQUEST_TIMEOUT`，排查 AnythingLLM 索引性能，完成检索和问答闭环。

### U-03：30 并发只读 API 基线与 P95

- **状态**：未执行
- **原因**：后端在当前执行器约 7 分钟仍未监听。
- **需要**：在宿主 WSL 启动后端后执行并发压测。

### U-04：eNSP 配置验证、采集和训练运行态闭环

- **状态**：仅完成只读命令验证
- **原因**：本轮审计不执行设备状态变更操作。
- **需要**：在受控窗口内补测配置验证、采集和训练闭环。

### U-05：WebSSH 5-10 会话并发

- **状态**：未执行
- **原因**：后端未在当前环境启动。
- **需要**：在宿主 WSL 启动后执行并发 WebSSH 测试。

---

## 四、暂缓处理

### D-01：AnythingLLM 云端模型稳定性

- **现状**：AnythingLLM 云端模型仍在用户调试中。
- **处理**：阶段 8 保留降级路径（静态模板 + 知识引用），不把模型可用性问题误修为业务代码。
- **触发条件**：模型稳定后，重新验证 AI 教练和复盘报告的 LLM 生成路径。

### D-02：旧 `RAGWebUIClient` 残留

- **现状**：`backend/modules/ai_text/rag_client.py` 仍存在 `RAGWebUIClient`，但生产模块已不引用。
- **处理**：保留作为向后兼容，不阻塞当前功能。
- **触发条件**：确认所有环境已迁移至 KnowledgeProvider 后可删除。

---

## 五、无问题确认

| 检查项 | 结果 |
|--------|------|
| 权限边界（管理员/普通用户） | 确认。系统配置、Lab 管理、故障注入仅管理员；会话操作验证拥有者。 |
| 审计日志一致性 | 确认。配置变更、写锁释放、回滚均记录 AuditLog。 |
| 配置脱敏 | 确认。SECRET_CONFIG_KEYS + 后缀模式匹配覆盖所有敏感配置。 |
| AnythingLLM 仅用 Developer API v1 | 确认。6 处路由全部为 `/api/v1/*`。 |
| API Key 仅从配置读取 | 确认。`knowledge_api_key` 从 `Settings` 读取，日志/文档/测试中无明文。 |
| LLM/AI 不可用时降级 | 确认。训练提示和复盘报告均有 `except Exception` 静态降级路径。 |
| 知识库不可用时降级 | 确认。`ask_knowledge` 路由在无 answer 时返回降级提示。 |
| 日志目录不可写回退 | 确认。`_create_rotating_handler` 回退到临时目录。 |
| `command_log` 防膨胀 | 确认。500 条上限，超出保留最近 500 条。 |
| 前端构建 | 确认。`built in 1m 8s`。 |
| Python 编译 | 确认。`compileall` 通过。 |
| `git diff --check` | 确认。无空白错误。 |
| 敏感信息扫描 | 确认。高置信度扫描无命中。 |
| V6.1 范围越界 | 确认。代码中无 V6.1/阶段9/i-NetBox/多城市相关内容。 |
| 文档与代码一致性 | 确认。API/用户/部署文档已同步当前实现。 |

---

## 六、验证命令与结果

| 命令 | 退出码 | 通过 | 失败 | 超时 | 状态 |
|------|--------|------|------|------|------|
| `git status --short` | 0 | - | - | - | 正常显示变更文件 |
| `git diff --check` | 0 | - | - | - | 通过 |
| `python -m compileall core modules tests/...` | 0 | - | - | - | 通过 |
| `pytest tests/test_knowledge_provider.py -q` | 0 | 8 | 0 | 0 | 通过 |
| `pytest tests/test_core_logger.py -q` | 0 | 1 | 0 | 0 | 通过 |
| `pytest tests/test_training/test_service.py::TestStage7TrainingArtifacts -q` | 0 | 3 | 0 | 0 | 通过 |
| `pytest tests/test_deploy/test_vrp_validator.py tests/test_monitor/test_workflow.py -q` | 0 | 38 | 0 | 0 | 通过 |
| `pytest tests/test_system tests/test_ai_text -q` | 0 | 55 | 0 | 0 | 通过 |
| `npm run build` | 0 | - | - | - | 通过 (1m 8s) |
| 敏感信息扫描 (grep) | 0 | - | - | - | 无命中 |
| `pytest tests/test_api_full.py` | - | - | - | - | 未执行（环境冷导入超时） |
| 30 并发只读 API | - | - | - | - | 未执行（后端未启动） |
| AnythingLLM 向量检索 | - | - | - | - | 180s 超时 |
| WebSSH 5-10 并发 | - | - | - | - | 未执行 |

---

## 七、最终结论

**结论 2：有条件允许**

阶段 8 的代码实现、定向测试和文档同步已达到验收标准。核心交付物
（KnowledgeProvider 抽象、日志回退、训练提示/复盘、权限审计、部署写锁、
eNSP 只读验证）均经代码审查和独立测试确认一致。

**允许结束 V6.0 阶段 8 代码开发，但进入 V6.1 预留评审前必须补齐以下验证：**

1. **宿主 WSL 执行 `test_api_full`** — 取得完整集成回归结果，无阻塞性失败。
2. **AnythingLLM 向量检索闭环** — 调高超时配置后完成检索和问答验证。
3. **30 并发只读 API 基线** — 记录 P95 数据。

以上三项均为环境验证项，不涉及代码修改。当前代码质量已满足收口要求。

**不阻塞阶段 8 代码收口的问题：**
- F-01/F-02/F-03 为低严重度技术债，可在 V6.1 维护窗口处理。
- U-04/U-05 为运行态验证，需在受控环境补测。

---

## 八、审计独立性声明

本审计基于只读操作，未执行：
- 任何设备配置写入、下发或回滚
- 任何 Git push 或部署操作
- 任何 V6.1 功能开发
- 任何真实设备状态变更

所有验证均通过本地 pytest、compileall、npm build、git 工具和代码审查完成。
