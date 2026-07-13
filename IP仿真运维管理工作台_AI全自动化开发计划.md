# IP仿真运维管理工作台 — AI全自动化开发计划

**文档版本**：V3.0（集成工具插件标注）
**编制日期**：2026年6月14日
**文档性质**：历史参考与自动化测试素材库——不得作为 V6.0 主执行依据
**历史关联文档**：开发计划V4.1.md + 开发计划V4.1_补充.md + 工具使用指南.md
**当前执行依据**：`IP仿真运维管理工作台_AI Coding执行规范.md` + `IP仿真运维管理工作台_项目设计方案V6.0.md` + `IP仿真运维管理工作台_详细开发计划V6.0.md`

> **V6.0 执行声明**：本文档不废弃，但已降级为“历史参考与自动化测试素材库”。后续 Codex/Claude/Hermes 不得按本文档作为 V6.0 主开发路线执行，只能复用其中仍然有效的测试清单、自动化检查步骤、工具命令和验收模板。凡本文档与 V6.0 项目设计方案、V6.0 详细开发计划、AI Coding 执行规范存在冲突，一律以 V6.0 三份文档为准。
>
> **废弃内容声明**：本文档中曾出现的 SNMP/MIB/OID 监控路线、旧版 RAG Web UI 绑定方案、旧版阶段划分和旧版时间估算均不得直接作为 V6.0 执行依据。V6.0 统一采用 SSH 采集，知识库通过 KnowledgeProvider 抽象接入，AnythingLLM 仅作为过渡底座。

---

## 〇、工具插件说明

### 本计划使用的工具插件

| 工具 | 用途 | 自动/手动 |
|------|------|-----------|
| **ECC规则** | 编码风格、测试覆盖率、安全检查、Git规范 | 自动生效 |
| **superpowers** | TDD、代码审查、安全审查、调试、上下文保存 | 手动触发 |
| **gstack** | QA测试、计划评审、上下文恢复 | 手动触发 |
| **codegraph** | 代码索引、调用链追踪、模块关系分析 | 手动触发 |

### 标注格式说明

```
[ECR]     = ECC规则自动生效，无需手动操作
[SP:xxx]  = superpowers技能，需要触发
[GS:xxx]  = gstack技能，需要触发
[CG:xxx]  = codegraph命令，需要执行
[TEST]    = 运行测试
[COMMIT]  = Git提交
```

---

## 一、项目概要

### 1.1 项目定位
基于华为eNSP Pro网络仿真平台，构建IP仿真运维管理工作台。在沙箱环境中开发和验证工具/智能体，验证通过后平移到现网运维环境。

### 1.2 技术栈

| 层级 | 技术选型 |
|------|----------|
| 前端 | Vue 3 + Vite + Element Plus + AntV G6 + ECharts + Monaco Editor + Xterm.js |
| 后端 | FastAPI + SQLAlchemy + APScheduler + Netmiko + Paramiko + httpx |
| 数据库 | MySQL 8.0 + MinIO |
| AI/LLM | Ollama / OpenAI兼容API + sentence-transformers |
| 知识库 | RAG Web UI（独立Docker服务，OpenAPI接口） |
| 部署 | Docker Compose（6+1服务） |

### 1.3 关键约束

| 约束 | 说明 |
|------|------|
| 设备管理 | 全部通过SSH（eNSP REST API不可用） |
| 设备凭证 | 以 `.env` 或授权设备清单为准；需要时到设备清单查找，不在方案、日志、代码中记录明文用户名和密码 |
| 管理子网 | 192.168.100.0/24 |
| 用户权限 | 两级（管理员/用户） |
| 知识库 | RAG Web UI独立部署，另行管控 |
| 数据保留 | 监控数据30天 |

---

## 二、V1.0完成标准

### 2.1 功能完成标准

| 模块 | 完成标准 | 验证方式 |
|------|----------|----------|
| 认证权限 | 两级权限可用，JWT认证正常 | 登录→权限校验→审计日志 |
| 设备管理 | 设备CRUD+状态机+SSH连接 | 添加设备→查看状态→SSH连接 |
| 拓扑可视化 | AntV G6渲染+自动发现 | 查看拓扑→触发发现→节点着色 |
| WebSSH | 终端可连接+会话隔离+日志 | 多用户同时连接不同设备 |
| 配置下发 | 双通道+VRP校验+事务+回滚+双写 | 单台/批量下发→验证→回滚 |
| SSH监控 | CPU/内存/接口/协议状态采集+阈值告警 | 查看指标→触发告警 |
| AI知识库问答 | RAG对接+问答可用 | 提问→得到回答→引用来源 |
| AI配置审查 | 配置输入→审查结果 | 输入配置→查看问题列表 |
| AI自然语言转CLI | 自然语言→VRP CLI命令 | 输入描述→生成命令 |
| 实训训练 | 预定义故障+简单评分 | 故障注入→操作→评分 |
| Lab拓扑 | 独立Lab模式可用 | 创建Lab→添加设备 |

### 2.2 验收检查清单

```
功能验收：
[ ] 登录→设备列表→拓扑→WebSSH 全流程可用
[ ] 配置下发→VRP校验→事务→双写 全流程可用
[ ] 知识库问答→流式响应→引用来源 全流程可用
[ ] 配置审查→问题列表→人工确认 全流程可用
[ ] 自然语言→CLI命令→预览 全流程可用
[ ] SSH采集→指标展示→阈值告警 全流程可用
[ ] 故障注入→操作→评分 全流程可用
[ ] 3-5人同时使用无冲突

安全验收：
[ ] JWT过期自动跳转登录
[ ] SQL注入防护（参数化查询）
[ ] XSS防护（输入输出转义）
[ ] 凭证不明文存储
[ ] 高危命令拦截正常

文档验收：
[ ] 部署文档完整
[ ] 用户手册完整
[ ] API文档（Swagger）完整
```

---

## 三、开发执行计划

### 3.1 总体节奏

```
阶段1：基础骨架（第1周，4天）
阶段2：AI能力（第2周，3.5天）
阶段3：核心运维（第3-4周，4.5天）
阶段4：实训训练（第5周，1天）
阶段5：验收（第6周，0.5天）
总计：13.5天
```

### 3.2 执行规范

**每个任务的标准执行流程**：

```
Step 1: 读取任务描述
Step 2: 生成代码（models→schemas→service→router→tests）
  [ECR] ECC编码风格规则自动生效
  [ECR] ECC安全规则自动检查SQL注入/XSS
Step 3: 运行单元测试
  [TEST] python -m pytest tests/test_xxx/ -v
Step 4: 如果测试失败，修复代码并重新测试
  [SP:systematic-debugging] 复杂bug时使用
Step 5: 检查模块关系
  [CG:explore] codegraph explore "新模块名"
Step 6: 代码审查
  [SP:code-review] /code-review
Step 7: 更新进度文件
Step 8: 提交代码
  [COMMIT] git add . && git commit -m "feat: xxx"
```

---

## 四、阶段1：基础骨架（第1周，4天）

### Day 1：项目初始化与核心基础

#### 任务1.1：后端项目骨架

```
执行步骤：
1. 创建 backend/ 目录结构
2. 创建 pyproject.toml，包含依赖
3. 创建 backend/.venv 并安装依赖

工具标注：
  [ECR] ECC编码风格规则自动生效
  [TEST] pip list 验证依赖安装
  [COMMIT] git add . && git commit -m "chore: init backend skeleton"
```

#### 任务1.2：核心基础层

```
执行步骤：
1. 实现 core/config.py（Pydantic Settings）
2. 实现 core/database.py（SQLAlchemy异步引擎）
3. 实现 core/logger.py（structlog+脱敏）
4. 实现 core/exceptions.py（统一异常）
5. 实现 core/retry_engine.py（指数退避）
6. 实现 core/security.py（JWT+bcrypt+Fernet）
7. 实现 core/health.py（健康检查）

工具标注：
  [ECR] ECC编码风格规则自动生效
  [ECR] ECC安全规则自动检查（密码哈希/JWT/加密）
  [TEST] python -c "from core.config import get_settings; print(get_settings())"
  [CG:init] 代码写入后运行 codegraph init 建立索引
  [CG:explore] codegraph explore "core" 检查基础层依赖关系
  [COMMIT] git add . && git commit -m "feat: implement core infrastructure"
```

#### 任务1.3：Docker环境

```
执行步骤：
1. 创建 docker-compose.yml（6+1服务）
2. 创建 nginx/nginx.conf（API/SSE/WS转发）
3. 创建 .env.example
4. 创建 backend/Dockerfile

工具标注：
  [ECR] ECC编码风格规则自动生效
  [TEST] docker compose config 验证配置
  [COMMIT] git add . && git commit -m "chore: add Docker configuration"
```

**Day 1 结束**：
```
[TEST] python -m pytest tests/ -v（如有测试）
[SP:code-review] /code-review（审查Day 1代码）
[CG:init] codegraph init（索引后端代码）
[COMMIT] git add . && git commit -m "feat: complete Day 1 - project init"
[SP:context-save] /context-save（保存进度）
```

---

### Day 2：认证与设备管理

#### 任务2.1：认证模块

```
执行步骤：
1. 实现 modules/auth/models.py（User+AuditLog表）
2. 实现 modules/auth/schemas.py
3. 实现 modules/auth/service.py（AuthService+AuditService）
4. 实现 modules/auth/router.py（登录/登出/用户信息）
5. 实现 core/dependencies.py（get_current_user+权限校验）
6. 编写 tests/test_auth/（登录/JWT/权限测试）

工具标注：
  [ECR] ECC编码风格规则自动生效
  [ECR] ECC安全规则自动检查（JWT/密码哈希/SQL注入防护）
  [SP:test-driven-development] 核心认证逻辑使用TDD
  [TEST] python -m pytest tests/test_auth/ -v
  [CG:explore] codegraph explore "get_current_user" 检查认证链路
  [COMMIT] git add . && git commit -m "feat: implement auth module"
```

#### 任务2.2：设备管理

```
执行步骤：
1. 实现 modules/device/models.py（Device/Topology/TopologyLink/Site/DeviceGroup）
2. 实现 modules/device/schemas.py
3. 实现 modules/device/service.py（DeviceService+TopologyService）
4. 实现 modules/device/router.py
5. 编写 tests/test_device/

工具标注：
  [ECR] ECC编码风格规则自动生效
  [SP:test-driven-development] 设备状态机使用TDD
  [TEST] python -m pytest tests/test_device/ -v
  [CG:explore] codegraph explore "DeviceService" 检查设备管理调用链
  [COMMIT] git add . && git commit -m "feat: implement device management"
```

**Day 2 结束**：
```
[TEST] python -m pytest tests/ -v
[SP:code-review] /code-review（审查Day 2代码）
[CG:init] codegraph init（更新索引）
[COMMIT] git add . && git commit -m "feat: complete Day 2 - auth + device"
[SP:context-save] /context-save
```

---

### Day 3：拓扑发现与WebSSH

#### 任务3.1：拓扑发现引擎

```
执行步骤：
1. 实现 modules/device/topology_discovery.py
   - TopologyDiscovery类，BFS递归发现
   - LLDP→CDP→eNSP API三级降级
   - discover_from_subnet（子网扫描兜底）
2. 实现拓扑路由

工具标注：
  [ECR] ECC编码风格规则自动生效
  [SP:test-driven-development] 拓扑发现核心逻辑使用TDD
  [TEST] python -m pytest tests/test_topology/ -v
  [CG:explore] codegraph explore "TopologyDiscovery" 检查发现流程
  [COMMIT] git add . && git commit -m "feat: implement topology discovery"
```

#### 任务3.2：WebSSH终端

```
执行步骤：
1. 实现 modules/webssh/proxy.py（SSHProxySession+会话隔离）
2. 实现 modules/webssh/session_logger.py（JSON Lines日志）
3. 实现 modules/webssh/router.py（WebSocket端点）
4. 编写 tests/test_webssh/

工具标注：
  [ECR] ECC编码风格规则自动生效
  [ECR] ECC安全规则自动检查（WebSocket认证）
  [TEST] python -m pytest tests/test_webssh/ -v
  [CG:explore] codegraph explore "SSHProxySession" 检查会话隔离实现
  [COMMIT] git add . && git commit -m "feat: implement WebSSH terminal"
```

**Day 3 结束**：
```
[TEST] python -m pytest tests/ -v
[SP:code-review] /code-review（审查Day 3代码）
[CG:init] codegraph init（更新索引）
[COMMIT] git add . && git commit -m "feat: complete Day 3 - topology + WebSSH"
[SP:context-save] /context-save
```

---

### Day 4：前端骨架

```
执行步骤：
1. 创建 sim-frontend/（Vue3+Vite+Element Plus）
2. 实现 src/api/request.js（Axios封装）
3. 实现 src/views/LoginView.vue
4. 实现 src/views/LayoutView.vue
5. 实现 src/views/device/DeviceListView.vue
6. 实现 src/views/device/TopologyView.vue（AntV G6）
7. 实现 src/views/device/WebSSHView.vue（Xterm.js）
8. 前端联调

工具标注：
  [ECR] ECC编码风格规则自动生效
  [GS:qa] /qa（测试前端页面功能）
  [SP:code-review] /code-review（审查前端代码）
  [CG:init] codegraph init（更新索引，包含前端）
  [TEST] 浏览器访问 http://localhost:80 完成全流程测试
  [COMMIT] git add . && git commit -m "feat: complete frontend skeleton"
  [SP:context-save] /context-save
```

---

### 阶段1验收（Day 4.5）

```
验收步骤：
1. [TEST] python -m pytest tests/ -v --cov=modules
2. [SP:code-review] /code-review（全面审查阶段1代码）
3. [SP:security-review] /security-review（安全审查）
4. [CG:explore] codegraph explore "auth" 确认认证链路
5. [CG:explore] codegraph explore "device" 确认设备管理链路
6. [CG:explore] codegraph explore "topology" 确认拓扑发现链路
7. [CG:explore] codegraph explore "webssh" 确认WebSSH链路
8. 对照M1里程碑检查清单
9. [COMMIT] git add . && git commit -m "feat: Phase 1 complete - M1 milestone"
10. [SP:context-save] /context-save

M1里程碑检查清单：
[ ] Docker环境一键启动成功
[ ] /api/v1/health 返回 healthy
[ ] 登录API正常（POST /auth/login 返回JWT）
[ ] 设备CRUD可用
[ ] 拓扑发现可触发
[ ] WebSSH终端可连接（会话隔离正常）
[ ] 前端页面可访问
[ ] 单元测试全部通过
```

---

## 五、阶段2：AI能力（第2周，3.5天）

### Day 1：AI核心功能

```
执行步骤：
1. 实现 core/llm_provider.py（LLMProvider+OllamaProvider+OpenAICompatibleProvider+FallbackProvider）
2. 实现 modules/ai_text/rag_client.py（RAGWebUIClient）
3. 实现 modules/ai_text/llm_service.py（generate_cli_commands+review_config+ask_knowledge）
4. 实现 modules/ai_text/router.py
5. 实现 modules/ai_text/models.py（AILog表）

工具标注：
  [ECR] ECC编码风格规则自动生效
  [ECR] ECC安全规则自动检查（AI安全边界）
  [TEST] python -m pytest tests/test_ai_text/ -v
  [CG:explore] codegraph explore "LLMProvider" 检查Provider切换逻辑
  [CG:explore] codegraph explore "FallbackProvider" 确认降级链路
  [COMMIT] git add . && git commit -m "feat: implement AI core - LLM Provider + RAG client"
```

### Day 2：AI配置生成与日志

```
执行步骤：
1. 实现AI配置生成闭环（生成→人工确认→VRP校验→下发→双写验证）
2. 实现AI交互日志（AILog表）
3. 实现AI准确率评估（3型号×20场景=60用例）

工具标注：
  [ECR] ECC安全规则自动检查（AI配置必须人工确认）
  [SP:security-review] /security-review（检查AI安全边界）
  [TEST] python -m pytest tests/test_ai_text/ -v
  [CG:explore] codegraph explore "generate_cli_commands" 检查配置生成链路
  [COMMIT] git add . && git commit -m "feat: implement AI config generation + logging"
```

### Day 3-3.5：AI前端页面

```
执行步骤：
1. 实现 src/views/ai/AIAssistantView.vue（三模式：问答/审查/配置生成）
2. 实现 src/views/ai/KnowledgeView.vue
3. 实现AI组件（ChatMessage/ReviewResult/ConfigPreview/FeedbackButtons）
4. Prompt优化（few-shot+温度调优+RAG上下文优化）

工具标注：
  [ECR] ECC编码风格规则自动生效
  [GS:qa] /qa（测试AI助手页面）
  [SP:code-review] /code-review（审查AI前端代码）
  [TEST] 浏览器测试AI全流程
  [COMMIT] git add . && git commit -m "feat: implement AI frontend pages"
```

### 阶段2验收（Day 4）

```
验收步骤：
1. [TEST] python -m pytest tests/ -v --cov=modules
2. [TEST] 运行AI准确率测试集（60用例），确认>=70%
3. [SP:code-review] /code-review
4. [SP:security-review] /security-review（AI安全边界）
5. [CG:explore] codegraph explore "LLMProvider" 确认Provider链路
6. [CG:explore] codegraph explore "rag_client" 确认RAG对接
7. 对照M2里程碑检查清单
8. [COMMIT] git add . && git commit -m "feat: Phase 2 complete - M2 milestone"
9. [SP:context-save] /context-save

M2里程碑检查清单：
[ ] 知识库问答可用（提问得到合理回答+引用来源）
[ ] 配置审查可用（输入配置得到问题列表）
[ ] 自然语言转CLI可用
[ ] LLM降级策略可用
[ ] 流式响应正常
[ ] AI助手页面三模式切换正常
[ ] AI准确率>=70%
[ ] 单元测试全部通过
```

---

## 六、阶段3：核心运维（第3-4周，4.5天）

### Day 1：配置下发引擎

```
执行步骤：
1. 实现 modules/deploy/models.py（DeployTask/ConfigTemplate/ConfigVersion）
2. 实现VRP四层校验（VRPValidator+VRP_COMMAND_REGISTRY）
3. 实现 engines/netmiko_exec.py（NetmikoExecutor）
4. 实现 engines/ansible_exec.py（AnsibleExecutor）

工具标注：
  [ECR] ECC编码风格规则自动生效
  [ECR] ECC安全规则自动检查（SQL注入防护）
  [SP:test-driven-development] VRP四层校验使用TDD（20用例）
  [TEST] python -m pytest tests/test_deploy/ -v
  [CG:explore] codegraph explore "VRPValidator" 检查四层校验逻辑
  [COMMIT] git add . && git commit -m "feat: implement deploy engine + VRP validation"
```

### Day 2：事务与验证

```
执行步骤：
1. 实现 modules/deploy/deploy_transaction.py（事务管理器）
2. 实现 modules/deploy/config_verifier.py（双写验证）
3. 实现配置版本管理
4. 实现配置模板引擎（Jinja2）
5. 实现下发SSE推送

工具标注：
  [ECR] ECC编码风格规则自动生效
  [SP:test-driven-development] 事务管理器使用TDD（10用例，含回滚）
  [SP:test-driven-development] 双写验证使用TDD（5用例）
  [TEST] python -m pytest tests/test_deploy/ -v
  [CG:explore] codegraph explore "DeployTransaction" 检查事务+回滚链路
  [CG:explore] codegraph explore "ConfigVerifier" 检查验证流程
  [COMMIT] git add . && git commit -m "feat: implement deploy transaction + verification"
```

### Day 3：SSH监控

```
执行步骤：
1. 实现 modules/monitor/models.py（MetricRecord分区表/MetricAggregated/Alarm）
2. 实现 SSH 采集执行器（SSHMetricCollector+设备类型命令适配）
3. 实现 modules/monitor/service.py（MetricCollector+告警引擎+eNSP健康监控）
4. 实现分区表+数据聚合+数据清理（30天）

工具标注：
  [ECR] ECC编码风格规则自动生效
  [TEST] python -m pytest tests/test_monitor/ -v
  [CG:explore] codegraph explore "MetricCollector" 检查采集链路
  [CG:explore] codegraph explore "AlarmService" 检查告警逻辑
  [COMMIT] git add . && git commit -m "feat: implement SSH monitoring + alarm"
```

### Day 4-4.5：监控前端+联调

```
执行步骤：
1. 实现 src/views/deploy/DeployCenterView.vue（双TAB+Monaco Editor）
2. 实现 src/views/deploy/DeployProgress.vue（SSE实时更新）
3. 实现 src/views/deploy/ConfigVersionView.vue（Monaco Diff Editor）
4. 实现 src/views/monitor/MonitorDashboardView.vue（ECharts+SSE）
5. 实现 src/views/monitor/AlarmView.vue
6. 联调：配置下发全流程+监控数据展示+告警触发

工具标注：
  [ECR] ECC编码风格规则自动生效
  [GS:qa] /qa（测试配置下发+监控页面）
  [SP:code-review] /code-review（审查核心模块代码）
  [SP:security-review] /security-review（配置下发安全审查）
  [TEST] 浏览器完成配置下发→监控→告警全流程
  [CG:explore] codegraph explore "deploy" 确认下发→验证→告警完整链路
  [COMMIT] git add . && git commit -m "feat: implement deploy + monitoring frontend"
```

### 阶段3验收（Day 5）

```
验收步骤：
1. [TEST] python -m pytest tests/ -v --cov=modules
2. [SP:code-review] /code-review（全面审查阶段3代码）
3. [SP:security-review] /security-review（配置下发安全）
4. [CG:explore] codegraph explore "DeployTransaction" 确认事务链路
5. [CG:explore] codegraph explore "VRPValidator" 确认校验链路
6. [CG:explore] codegraph explore "MetricCollector" 确认采集链路
7. 对照M3里程碑检查清单
8. [COMMIT] git add . && git commit -m "feat: Phase 3 complete - M3 milestone"
9. [SP:context-save] /context-save

M3里程碑检查清单：
[ ] 配置下发全流程可用（VRP校验+事务+双写）
[ ] 事务回滚正常
[ ] SSH指标采集正常
[ ] 阈值告警正常
[ ] 配置版本管理可用（Monaco Diff对比+回滚）
[ ] 前端页面联调通过
[ ] 单元测试全部通过（VRP校验20用例+事务10用例+双写5用例）
```

---

## 七、阶段4：实训训练（第5周，1天）

### Day 1：实训模块

```
执行步骤：
1. 实现 modules/training/models.py（TrainingLab/TrainingSession/FaultInjection）
2. 实现故障注入服务（7种故障类型）
3. 实现简单评分引擎（操作规范60%+故障排除30%+用时10%）
4. 实现独立Lab模式
5. 实现操作日志（JSON Lines，不做回放）
6. 实现实训前端（TrainingLabView.vue）
7. 联调：故障注入→操作→评分全流程

工具标注：
  [ECR] ECC编码风格规则自动生效
  [SP:test-driven-development] 评分引擎使用TDD（10用例）
  [TEST] python -m pytest tests/test_training/ -v
  [GS:qa] /qa（测试实训页面）
  [CG:explore] codegraph explore "TrainingService" 检查评分流程
  [TEST] 浏览器完成实训全流程
  [COMMIT] git add . && git commit -m "feat: implement training module"
  [SP:context-save] /context-save
```

### 阶段4验收

```
验收步骤：
1. [TEST] python -m pytest tests/ -v --cov=modules
2. 对照M4里程碑检查清单
3. [COMMIT] git add . && git commit -m "feat: Phase 4 complete - M4 milestone"
4. [SP:context-save] /context-save

M4里程碑检查清单：
[ ] 实训预定义故障场景可用（7种场景）
[ ] 简单评分正常
[ ] 独立Lab模式可用
[ ] 单元测试全部通过（评分引擎10用例）
```

---

## 八、阶段5：验收（第6周，0.5天）

### Day 0.5：验收

```
执行步骤：
1. 实现系统管理路由+前端页面
2. 集成测试（端到端业务流）
3. 安全检查
4. 文档生成

工具标注：
  [ECR] ECC编码风格规则自动生效
  [SP:code-review] /code-review（全面代码审查）
  [SP:security-review] /security-review（OWASP Top 10检查）
  [GS:qa] /qa（端到端测试）
  [GS:benchmark] /benchmark（基础性能检查）
  [CG:explore] codegraph explore 关键模块（确认架构正确）
  [TEST] python -m pytest tests/ -v --cov=modules（全部测试+覆盖率>=80%）
  [COMMIT] git add . && git commit -m "feat: Phase 5 complete - V1.0 acceptance"
  [SP:context-save] /context-save
```

### 最终验收检查

```
功能验收：
[SP:verification-before-completion] 告诉AI"验证V1.0全部功能"

安全验收：
[SP:security-review] /security-review

文档验收：
[SP] 告诉AI"生成部署文档+用户手册+API文档"

最终提交：
[COMMIT] git add . && git commit -m "release: V1.0 complete"
```

---

## 九、单元测试要求

### 9.1 必须有单元测试的模块

| 模块 | 测试内容 | 最少用例数 | TDD要求 |
|------|----------|-----------|---------|
| VRP四层校验 | L1/L2/L3/L4校验 | 20 | [SP:test-driven-development] |
| 事务管理器 | 分批下发+锁+回滚 | 10 | [SP:test-driven-development] |
| 双写验证 | 回读+差异对比 | 5 | [SP:test-driven-development] |
| 评分引擎 | 操作规范+故障排除+用时 | 10 | [SP:test-driven-development] |
| LLM Provider | 三种Provider+降级 | 5 | [ECR] 自动检查 |
| RAG客户端 | ask/search/upload | 5 | [ECR] 自动检查 |

### 9.2 测试覆盖率目标

| 模块类型 | 覆盖率 |
|----------|--------|
| 核心业务逻辑 | >=80% |
| 工具类/辅助函数 | >=70% |
| 路由/API接口 | >=50% |

### 9.3 测试执行命令

```bash
# 运行全部测试 [TEST]
cd backend && python -m pytest tests/ -v

# 运行指定模块测试 [TEST]
python -m pytest tests/test_deploy/ -v

# 查看覆盖率 [TEST]
python -m pytest tests/ --cov=modules --cov-report=html
```

---

## 十、安全检查清单

```
[SP:security-review] 每个阶段验收时执行安全审查

认证安全：
[ ] JWT过期自动跳转登录
[ ] 无效JWT返回401
[ ] 权限不足返回403

配置下发安全：
[ ] SQL注入测试（参数化查询）
[ ] XSS测试（输入输出转义）
[ ] 高危命令拦截测试
[ ] 凭证明文存储检查

API安全：
[ ] 未认证访问返回401
[ ] 参数类型错误返回422
[ ] 超长输入返回400
[ ] 错误信息不泄露敏感数据
```

---

## 十一、备份策略

```bash
#!/bin/bash
# backup.sh - 每日备份脚本

BACKUP_DIR="/backup/$(date +%Y%m%d)"
mkdir -p $BACKUP_DIR

# MySQL备份
# 不在宿主机命令行、日志或文档中展开明文密码。
# 优先让容器从自身环境变量读取账号密码。
docker exec sim-mysql sh -c 'mysqldump -u"$MYSQL_USER" -p"$MYSQL_PASSWORD" sim_workspace' > "$BACKUP_DIR/mysql.sql"

# MinIO备份
mc mirror sim-minio/sim-workstation "$BACKUP_DIR/minio/"

# 清理7天前的备份
find /backup -type d -mtime +7 -exec rm -rf {} \;
```

---

## 十二、里程碑

| 里程碑 | 时间 | 交付物 | 验收标准 | 工具验证 |
|--------|------|--------|----------|----------|
| M1 | 第1周末 | Docker+认证+设备+拓扑+WebSSH | 登录→设备→终端 | [TEST]+[SP:code-review]+[CG:explore] |
| M2 | 第2周末 | RAG+问答+审查+配置生成 | AI全流程可用 | [TEST]+[SP:security-review]+[CG:explore] |
| M3 | 第4周末 | 配置下发+SSH监控+告警 | 下发→监控→告警 | [TEST]+[SP:code-review]+[CG:explore] |
| M4 | 第5周末 | 实训+Lab+系统管理 | 全功能可用 | [TEST]+[GS:qa] |
| M5 | 第6周末 | 文档+验收报告 | 全部验收通过 | [TEST]+[SP:security-review]+[GS:qa] |
