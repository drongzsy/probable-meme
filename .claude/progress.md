# 开发进度追踪

## 当前阶段

- 版本：V6.0
- 阶段：阶段 8 最终收口
- 状态：阶段 8 功能与安全验收通过
- 最后更新：2026-07-19

## 阶段状态

| 任务 | 状态 | 结果 |
|---|---|---|
| 8.1 全链路回归 | 完成 | 宿主 WSL `test_api_full.py` 89 passed。 |
| 8.2 仿真环境实测 | 完成 | 验收时 eNSP 21/21 只读 SSH；采集 20 成功、1 超时跳过；配置验证和训练闭环通过。 |
| 8.3 权限与审计 | 完成 | 系统权限、AI、写锁及审计测试通过；真实库迁移已补。 |
| 8.4 异常场景 | 完成 | LLM/聊天不可用降级已验证；AnythingLLM 向量检索成功。 |
| 8.5 性能与并发 | 完成 | 30 并发设备 API 全成功；10 并发 WebSSH 全成功。 |
| 8.6 文档更新 | 完成 | 用户、部署、API、验收、审计和交接文档已同步。 |
| 8.7 验收报告 | 完成 | 代码、设计、测试、文档和安全整改均通过。 |

## 本轮新增修复

- `backend/modules/training/service.py`
  - 兼容 MySQL naive `started_at`。
- `backend/tests/test_training/test_service.py`
  - 增加训练完成时区回归。
- `backend/tests/conftest.py`
  - 测试 lifespan 不再销毁会话级 SQLite 引擎。
- `backend/tests/test_api_full.py`
  - 使用符合策略的密码数据，更新 WebSocket 断连断言。
- `init-sql/03-stage4-deploy.sql`
  - 改为幂等，补阶段 4 确认字段和写锁表。
- `init-sql/04-stage5-monitor.sql`
  - 新增阶段 5 `monitor_job` 幂等迁移。
- `backend/tests/test_deploy/test_migration.py`
- `backend/tests/test_monitor/test_migration.py`

## 验证结果

- 后端全套件：`385 passed, 49 warnings in 55.64s`。
- 全量 API 子集：`89 passed, 43 warnings in 42.87s`。
- 阶段 8 安全配置、KnowledgeProvider 与训练定向回归：`47 passed`。
- 训练与迁移：`52 passed`。
- AnythingLLM 向量检索：HTTP 200，`58.025s`，4 个来源。
- AnythingLLM 聊天：HTTP 500，已验证降级。
- 30 并发设备 API：P95 `2401.15ms`，30/30 成功。
- 30 并发健康接口：P95 `41994.89ms`，30/30 degraded。
- eNSP 监控采集：任务 1 success，20 成功、1 超时跳过。
- WebSSH：10/10 connected，最大 `5361.06ms`。
- 训练：Lab 1 / Session 1 完成，提示与复盘返回 200。
- 前端类型检查与构建：1776 modules，`built in 2m 29s`。
- Python compileall、`git diff --check`：通过。
- 敏感信息扫描：当前文件与当前分支历史精确值命中均为 0；2 条通用规则命中
  已核实为动态数据库 URL 和测试夹具。

## 未解决项

1. AnythingLLM 历史导入存在事务冲突和索引完整性风险。
2. 健康接口及知识检索存在高延迟。

## 安全整改进展

- Git 中被跟踪的工作树 `.env` 经核查为占位值，但违反 P0 的 `.env` 禁止提交规则；
  已停止跟踪，当前分支可达历史中不再存在根 `.env`。
- 实际运行 `.env` 从 DrvFS 迁移到 WSL 私有目录，权限 `0600`，项目根目录通过
  被忽略的软链接兼容现有启动方式。
- 最终 `KNOWLEDGE_PROVIDER=anythingllm`；RAGWebUI 实现保留但不作为 V6.0 默认。
- AnythingLLM Developer API Key 已执行先创建、验证、再撤销，2 个旧 Key 已失效。
- MySQL root/业务账户、MinIO root 凭据和 JWT secret 已轮换；新凭据验证通过，
  旧 MySQL 业务凭据和旧 MinIO 凭据验证失效，数据卷未删除。
- 已停用 RAGWebUI 的本地密码已轮换；当前分支 78 个提交完成历史净化，
  自动生成的 `refs/original` 已删除，旧运行值历史复扫命中为 0。
- eNSP 是外部仿真系统；项目不负责设备密码治理，也不得自动修改设备密码。
- 设备凭据只允许通过本地安全配置注入，不进入代码、测试、文档或提交历史。

## 下一步

- V6.0 阶段 8 已收口，可进入 V6.1 预留评审。
- AnythingLLM 与 RAG Web UI 的选择作为独立技术评估处理，不回改 V6.0 功能验收。

## 2026-08-01 仿真配置管理闭环：Task 1 完成

- 范围：V6.0 配置下发预检简化；未连接设备、未执行 SSH 下发、未改动运行变量。
- 修改：`backend/modules/deploy/vrp_validator.py` 不再以固定命令注册表阻断模拟器配置；`aaa`、`local-user` 等未注册 VRP 命令交由模拟器设备校验。`display` / `dis` 查询仍不能作为配置下发内容；重启、格式化、删除等破坏性命令仍为硬保护。
- 修改：`backend/tests/test_deploy/test_vrp_validator.py` 与 `backend/tests/test_api_full.py` 更新为无变更级别的基础预检契约。
- 验证：`PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_api_full.py::TestDeploy::test_task_needs_one_confirmation_even_with_legacy_change_level backend/tests/test_deploy/test_vrp_validator.py -q` 为 `36 passed`；`git diff --check` 通过。全量 `test_api_full.py` 在当前低内存普通/PTY 输出通道均未返回完整摘要，未记为通过，留待 Task 8 回归时复核。
- 下一步：Task 2，增量引入具名父任务与每设备执行项；开始前先写 API 失败测试和幂等迁移测试。

## 2026-08-01 仿真配置管理闭环：Task 2–3 完成

- 修改：新增 `DeployBatch` 父任务和 `DeployTask.batch_id`，`POST /api/v1/deploy/batches` 可一次建立具名任务与每设备独立脚本；`GET /api/v1/deploy/batches`、`GET /api/v1/deploy/batches/{id}` 提供任务管理列表、状态汇总、阶段和配置管理深链接。
- 迁移：`init-sql/03-stage4-deploy.sql` 以幂等方式创建父任务表、`batch_id` 和索引；未执行真实 MySQL 迁移，不影响现有卷或数据。
- 验证：新父任务 API、详情聚合、迁移静态检查及配置差异定向回归为 `9 passed`；未连接设备、未执行 SSH 下发。
- 下一步：Task 4，补配置快照采集、三类比对和导出 API，再接前端配置管理页面。

## 2026-08-01 仿真配置管理闭环：进行中

- 配置管理页面已改名为“配置管理 · 配置快照”，补齐快照、差异导出以及人工触发的 AI 差异分析（复用现有 AI 报告接口）。
- 配置下发页面已改为“新建任务 / 任务管理 / 配置模板 / AI配置助手”；手工任务与 AI 方案均创建为待人工确认的父任务和每设备子项，未自动执行 SSH。
- 新增 `/api/v1/ai/config-plans`，要求模型返回每设备独立脚本；模型异常时不创建任务。
- 配置比对核心已增加结构化 `added/removed/changed` 差异输出；定向验证为 `9 passed`，Python 编译与差异检查通过。前端完整构建仍需在最终 Task 8 以低内存环境轮询方式取得完整摘要。

## 2026-07-23 运行时修复记录

- 问题：拓扑页 `GET /api/v1/topologies/1/runtime-checks/latest` 返回 500；基础设备和链路请求正常。
- 根因：历史运行态记录的 `errors_json` 存为对象，而 API 响应契约要求字符串列表，触发 FastAPI 响应校验失败。
- 修改：`backend/modules/device/service.py` 将非列表的历史错误 JSON 规范为单元素字符串列表；`backend/pyproject.toml` 补齐已使用的 `openpyxl` 运行时依赖；新增对应回归用例。
- 验证：定向回归 `1 passed`；`compileall`、`git diff --check` 通过；用户浏览器验证该接口从 500 恢复为 200；后端健康接口返回 200。
- 注意：本次只修复拓扑运行态读取，不重导或回滚 v3 基线（21 台设备、35 条链路），不涉及 eNSP 写操作。

## 2026-07-27 RAG Web UI 运行时接入修复

- 用户授权将现有 RAG Web UI 作为知识库提供方；未启动 AnythingLLM，未删除任何 RAG、数据库、MinIO 卷或网络。
- 根因一：后端仍指向不可用的 AnythingLLM 地址；已切换到现有 RAG Web UI 的健康端点，并完成认证验证。
- 根因二：服务层将 AnythingLLM 的工作区 slug 传给 RAG Web UI 的数字知识库 ID；`KnowledgeService` 现为 RAG Web UI 使用 `RAG_DEFAULT_KB_ID`。
- 根因三：RAG Web UI 将文档列表嵌在知识库详情响应的 `documents` 字段中；`RAGWebUIProvider.list_documents` 已按真实 API 适配。
- 验证：知识库相关定向测试 `12 passed`；真实 RAG 健康、认证、知识库详情和检索接口均返回 200。文档计数为 25；本次测试检索请求成功但无匹配结果。
- 安全：凭据仅写入运行环境文件，未写入代码、测试、文档或本进度记录。

## 2026-07-27 AI 配置验证响应兼容修复

- 范围：V6.0 功能测试修正；不进入 V6.1，不变更 UI、拓扑或设备配置。
- 根因：思考型模型首次响应未给出可解析对象时，重试可能只返回 JSON 命令数组；原服务假定 JSON 必为对象并调用 `.get()`，导致配置验证无法返回可展示结果。
- 修改：`LLMService.generate_cli_commands` 将数组式 JSON 规范为包含 `commands`、`explanation`、`warnings` 的结果对象；重试提示统一要求完整对象格式。
- 测试：新增“思考文本后返回命令数组”的回归用例；`PYTHONPATH=backend python3 -m pytest backend/tests/test_ai_text/test_llm_service.py -q` 结果为 `22 passed`（另有既有 Pydantic 弃用警告）。
- 运行：`sim-backend` 已保留卷、网络和日志并重新启动，以只读挂载本次服务层修复；未执行任何设备连接或配置下发。
- 运行时纠正：首次重建误用了主机网络，导致 `sim-mysql` 不能通过 Compose 服务名解析，配置验证接口返回 500；已将 `sim-backend` 加入既有 `ip-sim-workbench_default` 网络。容器内 DNS 解析成功，`GET /api/v1/health` 返回 200。

## 2026-07-28 LLM 运行时切换与连通性修复

- 原 Qwen 服务的模型列表和认证可用，但聊天请求只返回思考字段、最终内容为空，配置生成在两次请求后超时，不能满足 V6.0 AI 功能测试。
- DNS 使用本地代理的虚拟地址；绕过代理会导致 DeepSeek TLS 超时。通过既有 HTTP/HTTPS 代理访问 DeepSeek 后，无密钥请求返回 401，确认网络链路恢复。
- 临时验证通过后，运行时 LLM 已切换为 DeepSeek 的 `deepseek-v4-flash`；模型列表、目标模型检查和非思考 JSON 聊天均返回 200，最小响应为有效 JSON。
- `sim-backend` 已重启并继承现有代理环境；后端健康状态显示 LLM 组件 healthy，最小运行时生成请求返回 200 和有效 JSON。
- 已将基础地址、模型名和密钥从本地临时安全文件合并至实际运行环境文件；未在代码、测试、文档或本记录中写入任何密钥。

## 2026-07-28 配置审查输入修复

- 问题：AI 助手页面将“配置审查”请求错误绑定到“需求描述”，没有可粘贴 VRP 配置的独立输入框。
- 修改：`sim-frontend/src/views/ai/AIAssistantView.vue` 新增“待审查配置”多行输入；审查提交改为使用独立 `reviewForm.config_text`，空值提示同步修正。
- 验证：前端类型检查与 Vite 打包完成；新构建资源已确认包含“待审查配置”；`git diff --check` 通过。Nginx 已挂载 `sim-frontend/dist`，无需重建容器。
- 范围：仅 V6.0 基础功能修复，不涉及首页、导航、拓扑或 V6.1。

## 2026-07-28 拓扑设备名称基线更正

- 用户确认设备信息表中历史标注 `S-5` 应更正为 `S-2`；后续核正管理地址后，运行拓扑为 `S-2` → `192.168.100.253`、`S-3` → `192.168.100.252`。
- 影响核查：原 `S-5` 设备没有任何链路端点；更正后运行基线仍为 21 台设备、35 条链路，`S-2` 唯一存在、`S-5` 不存在。
- 未使用 Excel 重导：现有导入器按设备名称匹配，直接重导会新增 `S-2` 而保留 `S-5`，不适用于本次更名。
- 来源文件：`/mnt/d/ensp设备信息表.xlsx` 当前仍为旧名称；尝试写回时被宿主挂载权限拒绝，原文件未改动。后续必须在 Windows 侧将“设备信息”工作表的唯一 `S-5` 改为 `S-2`，再用于导入。

## 2026-07-28 V6.0 拓扑布局草稿与发布实施暂停点

- 用户已确认采用“草稿与发布分离”：拓扑编辑页可拖动节点并提供“保存草稿 / 恢复已发布布局 / 发布到运维总览”；首页只读取已发布布局。坐标按 `device_id -> {x, y}` 的 0..1 归一化值保存；不改动 21 台设备、35 条链路或 eNSP。
- 设计与计划已完成：`docs/superpowers/specs/2026-07-28-topology-layout-publish-design.md`、`docs/superpowers/plans/2026-07-28-topology-layout-publish.md`。
- 实施已按 TDD 开始：新增尚未通过的 `backend/tests/test_device/test_topology_layout.py`，用于覆盖异拓扑设备拒绝、草稿与发布分离。尚未新增任何布局业务接口或前端拖动代码。
- 阻塞：当前 WSL 的最小 `aiosqlite.connect(':memory:')` 在建立连接阶段持续阻塞；因此所有依赖 SQLite `test_engine` 的 API 测试无法启动，不能完成红绿测试循环。内存、磁盘和文件句柄检查正常，问题不是项目拓扑或业务数据。
- 已尝试：临时调整 pytest-asyncio 的会话循环配置，无效且已撤销；保留失败用例，未绕过测试直接写业务代码。
- 恢复顺序：重启 WSL 后先运行最小 aiosqlite 探针；若输出 `connected`，执行 `PYTHONPATH=backend python3 -m pytest backend/tests/test_device/test_topology_layout.py -q` 观察预期路由缺失失败，再按计划 Task 1 实现后端接口。
- 保护：不得删除此恢复工作树、Docker 卷/网络或 `sim-frontend/node_modules.incomplete`；不要打印根运行环境文件中的凭据；不进入 V6.1。

## 2026-07-28 aiosqlite 测试依赖诊断

- WSL 重启后，最小 `aiosqlite.connect(':memory:')` 仍在 10 秒内超时。
- 已验证同步 `sqlite3`、普通 Python 线程和直接 asyncio 跨线程回调均正常；但队列工作线程向 asyncio Future 回传结果时会超时。该最小复现不依赖项目代码。
- 已在项目局部虚拟环境验证 `aiosqlite` 0.22.1、0.21.0、0.20.0 和 0.19.0，结果一致；不固定错误版本，也不修改系统 Python。
- 当前 WSL 未安装 Python 3.11。下一步需要用户明确授权安装 Python 3.11 并创建仅供后端测试使用的 `backend/.venv`，再重新验证 aiosqlite 和拓扑布局 TDD。

## 2026-07-28 测试依赖修复与拓扑布局 Task 1

- 根因更正：项目测试夹具使用 `sqlite+aiosqlite`，但 `aiosqlite` 未列入开发依赖；WSL Python 3.12 默认事件循环与其线程回调超时，而已安装的 `uvloop` 正常。
- 修改：开发依赖显式声明 `aiosqlite` 与非 Windows 的 `uvloop`；测试夹具通过 `pytest_asyncio_loop_factories` 使用 `uvloop`。局部 `backend/.venv` 已安装 `aiosqlite 0.22.1` 并清理一次中断安装遗留的无效元数据。
- 验证：最小 `:memory:` 连接输出 `connected`；`pip check` 无损坏依赖；布局测试从超时恢复为预期 404，再完成 Task 1 后通过。
- Task 1 完成：新增归一化布局请求/响应契约及 `GET /layout`、`PUT /layout/draft`、`POST /layout/publish`；布局仅写入 `system_config` 的草稿/发布键并记录成功审计，不改动设备、链路或 eNSP。
- 测试：`PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_device/test_topology_layout.py backend/tests/test_device/test_topology_baseline.py -q` 结果 `19 passed`（仅既有 Pydantic 弃用警告）。
- 下一步：Task 2，在 dashboard summary 中只增加 `published_positions` 字段及其定向回归测试；不进入前端拖动或 V6.1。

## 2026-07-28 拓扑布局 Task 2 完成

- 首页运维总览摘要的 topology 数据新增只读 `published_positions`，值由 Task 1 的 `TopologyService.get_layout` 提供；未发布时为 `{}`。
- 未改变节点、链路、设备计数或自动布局回退数据；不写入任何设备、链路、eNSP 或布局配置。
- 新增 dashboard 回归用例，验证预置已发布坐标会原样出现在摘要中。
- 验证：`PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_device/test_topology_layout.py backend/tests/test_dashboard/test_dashboard_api.py -q` 结果 `6 passed`（仅既有 Pydantic 弃用警告）。
- 下一步：Task 3，为现有拓扑编辑页增加布局 API 调用、原生 SVG 拖动与三项已确认操作；不改变导航或增加其他拓扑能力。

## 2026-07-28 拓扑布局 Task 3 完成

- 拓扑编辑页已接入布局读取、草稿保存与发布 API；载入草稿优先，未保存时保持原分层自动布局。
- 既有原生 SVG 节点支持 pointer 拖动；移动时同步更新节点图元、标签、归一化草稿坐标以及所有相连线段。未引入图形库、缩放、吸附或自动保存。
- 已增加“保存草稿 / 恢复已发布布局 / 发布到运维总览”三个明确操作；恢复仅在编辑器丢弃未保存改动，发布先保存完整草稿再提升为已发布快照。
- 验证：`cd sim-frontend && npm run build` 通过；布局后端定向测试 `2 passed`；`git diff --check` 通过。未启动 sim-backend，浏览器手工验收待 Task 4 后在用户运行环境中执行。
- 下一步：Task 4，首页 SVG 仅在存在 `published_positions` 时投射已发布坐标，否则保留既有自动布局。

## 2026-07-28 拓扑布局 Task 4 完成

- 运维总览首页维持只读；其 SVG 仅在摘要存在 `published_positions` 时按 `x * 1000`、`y * 560` 投射节点，否则继续使用既有四层自动坐标。
- 首页未增加拖动、保存、发布或任何导航功能；连接线继续读取同一只读节点坐标。
- 验证：前端 `npm run build` 通过；`PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_device/test_topology_layout.py backend/tests/test_device/test_topology_baseline.py backend/tests/test_dashboard/test_dashboard_api.py -q` 结果 `23 passed`（仅既有 Pydantic 弃用警告）；`git diff --check` 通过。
- 未启动 sim-backend 或浏览器服务，未执行需要运行态的手工验收。下一步仅剩按计划进行浏览器验收；不进入 V6.1。

## 2026-07-28 暂缓问题记录

- 已将“已固化运行态校验仍显示确认 eNSP 基线按钮、重复确认返回 400”记录至 `.claude/issue-list.md`。
- 当前不修改确认逻辑或基线数据；已核对基线仍为 21 台设备、35 条链路。

## 2026-07-28 首页配置变更指挥台 Task 1

- 范围：用户已授权的 V6.0 首页重组准备工作；不实现 V6.1，不修改后端、数据库、Docker、拓扑基线或设备配置。
- 修改：新增 `sim-frontend/src/components/WebSSHConsole.vue`，将既有 xterm、WebSocket、尺寸同步和清理生命周期封装为可复用的单设备终端；`WebSSHView.vue` 保留设备选择和连接/断开入口，改为复用该组件。
- 验证：`cd sim-frontend && npm run build && git diff --check` 通过。
- 安全：未打开 SSH 连接，未向任何设备发送命令。首页操作抽屉尚未接入。
- 下一步：实施首页节点选择与同页即时命令抽屉；仅在用户明确确认发送动作后才允许经 WebSSH 直发多行命令。

## 2026-07-28 首页配置变更指挥台实现进度

- 范围：用户确认的 V6.0 首页结构与单设备即时命令入口；不实现 V6.1、批量下发、模板、任务审批或新的后端接口。
- 已实现：首页拓扑节点可在同一路由内打开右侧操作抽屉；抽屉以已选设备为唯一目标，复用 WebSSH，并在完整多行命令与设备名展示后要求二次确认才发送。
- 已实现：AI 配置助手在抽屉内只调用既有生成/校验接口，并只可将结果填入命令输入框；没有自动发送路径。
- 已实现：左侧导航按工作台、设备与变更、监控与智能分组；首页日志区改为“配置差异 / 执行日志”，未显示任何虚构数据。
- 安全修复：复用终端在设备切换时先断开旧 WebSocket；旧连接的异步事件不会覆盖新连接状态，避免命令误发到前一设备。
- 验证：多次执行 `cd sim-frontend && npm run build && git diff --check` 均通过。
- 待验收：需要已登录用户在浏览器内验证独立 WebSSH 回归、节点抽屉、取消确认不发送、AI 仅填入，以及由用户自行确认的安全显示命令实时回显；尚未建立设备连接或下发命令。

## 2026-07-28 首页拓扑节点点击跳转修复

- 现象：用户点击首页拓扑网元仍跳转到“拓扑可视化”。
- 根因：`DashboardView.vue` 已有节点 `@click.stop` 源码，但 `npm run build` 的 TypeScript 阶段因 `getDevice` 被推断为 Axios 响应而失败；因此 `dist` 仍为旧 bundle，浏览器加载的旧代码只存在画布级“进入完整拓扑”点击事件。
- 修改：`sim-frontend/src/api/device.ts` 为 `getDevice` 补齐与既有 `getDevices` 一致的 `request.get<DeviceRecord, DeviceRecord>` 返回类型。
- 验证：完整前端构建通过（2287 modules，`built in 1m 22s`）；新 `DashboardView` bundle 已包含 `selectDevice`、`确认即时下发` 和节点 `withModifiers(..., ["stop"])`；`git diff --check` 通过。
- 待用户验证：浏览器执行硬刷新后，点击节点应打开同页右侧抽屉而不跳转。未连接设备或下发命令。

## 2026-07-28 首页拓扑与操作面板布局调整

- 用户确认采用“右侧双面板”：即时命令抽屉在右上，AI 配置助手独立在右下；不再将 AI 输入与命令/终端堆叠在同一框。
- 修改：桌面端拓扑画布从 450px 缩至 330px，右栏从 340px 调整为 380px；SSH 回显最小高度缩至 150px，AI 面板最大高度为 250px。
- 结果：拓扑仍是首页主视图，但不会挤占命令与 AI 的操作空间；AI 结果仍只能填入上方命令输入框，不能自动发送。
- 验证：`cd sim-frontend && npm run build` 完整通过（2287 modules，`built in 2m 35s`）；`git diff --check` 通过。未连接设备或发送命令。

## 2026-07-30 首页操作区重排

- 用户确认布局：拓扑保持当前大小；即时命令抽屉移动到拓扑正下方；右栏保留自动化工作流和风险建议，并在其下新增独立 AI 配置助手；底部配置差异/执行日志结构不变。
- 修改：`DashboardView.vue` 改为左侧“拓扑 + 条件命令抽屉”列和右侧固定状态列。未选择设备时命令抽屉不展示；选择设备后，右侧 AI 助手获得该设备上下文并可将结果填入下方抽屉。
- 验证：`cd sim-frontend && npm run build` 完整通过（2287 modules，`built in 1m 33s`）；`git diff --check` 通过。未连接设备或下发命令。

## 2026-08-02 配置下发任务创建失败修复

- 现象：模板验证通过，但“配置下发”创建任务请求失败。
- 根因：运行数据库的 `deploy_task.status` 枚举未包含代码已使用的 `awaiting_confirmation`，插入任务时 MySQL 返回 `Data truncated for column 'status'`。
- 修复：将该状态迁移补入 `init-sql/03-stage4-deploy.sql`，并通过后端受保护连接对现有数据库完成幂等枚举扩展；未读取、打印或修改已有任务内容。
- 验证：运行态枚举检查通过；`PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_api_full.py -q -k 'batch and (create or detail)'` 结果为 `2 passed`。
- 下一步：用户可重新选择模板并创建下发任务；确认后才会实际下发，当前未由本次修复触发任何设备操作。

## 2026-08-02 配置管理三子模块补齐

- 按已确认设计将导航和路由文案从“配置版本”改为“配置管理”。
- `ConfigVersionView.vue` 现固定为“配置快照 / 配置差异比对 / 配置变更日志”三个标签：快照支持勾选多设备、全量设备、批量采集保存及导出；比对支持快照和浏览器本地 A/B 文件、差异导出与 AI 分析；日志读取下发审计记录并可按任务项筛选。
- 新建批次任务现在自动产生 `deploy_task_created` 配置变更日志；未改变人工确认后才实际下发的安全边界。
- 验证：`npx vite build` 成功（2287 modules）；批次任务定向测试 `2 passed`；后端健康检查 `mysql=healthy`；`git diff --check` 通过。未连接设备、未采集配置、未下发配置。

## 2026-08-03 AI 配置助手多设备脚本解析修复

- 现象：DeepSeek 请求返回 HTTP 200，但多设备配置脚本因使用设备名称或 Markdown 分段而被严格 JSON/数字 ID 校验整体丢弃，页面显示“LLM输出格式异常”。
- 修复：`LLMService.generate_config_plan` 现接受已选设备的数字 ID、设备名称、`device_name`、`hostname` 等字段；名称比较忽略连字符、下划线和大小写差异；当模型以 Markdown 设备标题输出脚本时，按标题提取独立脚本。仍仅生成供人工审核的草稿，不增加自动连接或自动下发。
- 验证：先运行两条新增用例并确认分别失败；修复后 `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_ai_text/test_llm_service.py -q` 结果为 `25 passed`，`git diff --check` 通过。运行中 `sim-backend` 已更新服务文件并重启，编译检查通过。
- 注意：Docker 完整镜像重建在依赖安装阶段未完成；当前容器内更新会跨普通重启保留，但下次显式“重新创建容器”前应完成镜像构建以固化此修复。未执行设备连接或配置下发。

## 2026-08-03 AI 配置助手连接失败提示修复

- 现象：DeepSeek TLS 连接失败时，`FallbackProvider` 返回“当前AI服务不可用”，配置计划接口又将其误显示为“LLM输出格式异常”。
- 修复：配置计划接口识别该降级响应，并返回“AI服务连接失败，请稍后重试。”；不再把网络故障误归因于脚本格式。
- 验证：先新增并确认回归用例失败；修复后 `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_ai_text/test_llm_service.py -q` 为 `26 passed`，`git diff --check` 通过。已更新并重启 `sim-backend`，容器内编译检查通过。

## 2026-08-04 配置变更日志详情补齐

- 范围：配置管理的既有“配置变更日志”仅补充查看能力；不变更任务创建、确认、SSH、实际下发或数据库结构。
- 修改：日志行新增“查看变更”详情，展示对应任务的下发脚本、设备回读结果、失败原因和校验差异；当任务存在关联的后快照且可找到同设备的较早快照时，同时展示两份快照的实际差异；缺少前后快照时明确提示，仅展示脚本与结果。
- 后端：`ConfigVersionResponse` 暴露已有的 `source` 和 `deploy_task_id`，供前端关联任务后快照；未新增、修改或删除任何数据。
- 验证：新增 Schema 回归测试先失败后通过；`PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_deploy/test_config_version_schema.py backend/tests/test_deploy/test_config_verifier.py -q` 结果为 `8 passed`；`npx vite build` 结果为 `built in 27.26s`；`git diff --check` 通过。`sim-backend` 已更新 Schema 并重启，未连接设备或执行下发。

## 2026-08-05 Git 历史凭据脱敏

- 处理：重写所有可达 Git 历史，移除旧版 `.env.example`；随后以仅含占位符的安全模板重新提交。
- 清理：移除 6 条仍指向旧树对象的 Codex 内部捕获引用，过期所有 reflog 并立即回收对象；未修改运行 `.env`、Docker 数据、恢复工作树或依赖目录。
- 验证：历史中 `.env.example` 仅保留当前安全版本；高置信度密钥、私钥和含凭据 URL 扫描均无命中；`git fsck --unreachable` 无输出。
- 发布状态：尚未配置 Git 远端，未推送。后续需要用户提供 GitHub 仓库地址，并再次明确授权添加远端和推送。
