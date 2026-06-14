# IP仿真运维管理工作台 — 开发计划 V4.0

**文档版本**：V4.0（最终版）
**编制日期**：2026年6月14日
**文档来源**：IP仿真运维管理工作台_开发方案设计文档V5.0.docx
**开发模式**：AI Coding全自动化 + 人工审核验证
**目标工期**：6周（AI Coding模式）

---

## 一、项目定位

### 1.1 项目背景
基于华为eNSP Pro网络仿真平台，构建IP仿真运维管理工作台。在沙箱环境中开发和验证工具/智能体，验证通过后平移到现网运维环境。

### 1.2 核心价值
- 仿真环境验证工具和智能体，降低"未经验证的东西上生产"的风险
- 在沙箱中训练运维人员，不碰真实设备
- 面向全省地市运维人员，特别是运维基础薄弱的新人

### 1.3 用户规模
- 初期：3-5人并发
- 后续：可能增加

---

## 二、技术架构

### 2.1 技术栈

| 层级 | 技术选型 |
|------|----------|
| 前端 | Vue 3 + Vite + Element Plus + AntV G6 + ECharts + Monaco Editor + Xterm.js |
| 后端 | FastAPI + SQLAlchemy + APScheduler + Netmiko + Paramiko + httpx |
| 数据库 | MySQL 8.0 + MinIO（对象存储） |
| AI/LLM | Ollama / OpenAI兼容API + sentence-transformers |
| 知识库 | RAG Web UI（独立Docker服务，OpenAPI接口） |
| 部署 | Docker Compose（6+1服务） |

### 2.2 Docker Compose服务清单

| 服务 | 镜像 | 端口 | 必选 |
|------|------|------|------|
| sim-backend | sim-backend:latest | 8000 | 是 |
| mysql | mysql:8.0 | 3306 | 是 |
| minio | minio/minio:latest | 9000/9001 | 是 |
| nginx | nginx:1.25-alpine | 80/443 | 是 |
| rag-web-ui | rag-web-ui:latest | 8080/3000 | 是 |
| ollama | ollama/ollama:latest | 11434 | 可选 |

### 2.3 关键架构决策

| 决策 | 内容 |
|------|------|
| 设备管理 | 全部通过SSH（eNSP REST API不可用） |
| SimAdapter | 以SSHAdapter为主实现 |
| 知识库 | 双层架构：RAG Web UI独立部署+API调用 |
| LLM降级 | 不可用时切换RAG+静态模板 |
| 契约驱动 | 后端先输出Swagger，前端基于Mock并行 |

---

## 三、功能模块与V5.0对齐度

| 模块 | V5.0要求 | 本计划实现 | 对齐度 |
|------|----------|------------|--------|
| 认证权限 | RBAC四级 | 两级（管理员/用户） | 80% |
| 设备管理 | 状态机+拓扑发现+多拓扑 | 完整实现 | 100% |
| 配置下发 | 双通道+VRP校验+事务+双写+变更窗口 | 完整实现 | 100% |
| 监控巡检 | SNMP+分区表+聚合+告警+eNSP监控 | 完整实现 | 100% |
| AI语言 | LLM+RAG+自然语言转CLI+配置审查+知识库问答 | 完整实现 | 100% |
| 实训考核 | 故障注入+评分+Lab拓扑 | 简单评分+Lab拓扑 | 90% |
| WebSSH | Xterm.js+WebSocket+会话日志 | 完整实现+会话隔离 | 100% |

**总体对齐度：96%**

---

## 四、开发计划

### 4.1 工时汇总

| 阶段 | 周期 | 纯人工工时 | AI Coding工期 | 核心交付 |
|------|------|-----------|--------------|----------|
| 阶段1：基础骨架 | 第1周 | 9天 | 4天 | 认证+设备+拓扑+WebSSH |
| 阶段2：AI能力 | 第2周 | 10.5天 | 4天 | RAG知识库+AI全功能 |
| 阶段3：核心运维 | 第3-4周 | 14天 | 5天 | 双通道配置下发+SNMP监控 |
| 阶段4：实训训练 | 第5周 | 9天 | 3天 | 故障注入+评分+Lab拓扑 |
| 阶段5：验收 | 第6周 | 5天 | 2天 | 系统管理+集成测试+文档 |
| **总计** | **6周** | **47.5天** | **18天** | |

---

### 4.2 阶段1：基础骨架（第1周）

**目标**：完成项目初始化、认证、设备管理、拓扑可视化、WebSSH终端。

#### Sprint 1.1：项目初始化与核心基础（Day 1）

| 序号 | 任务 | 详细内容 | 工时 |
|------|------|----------|------|
| 1.1.1 | 后端项目骨架 | 创建backend/目录结构，配置pyproject.toml，安装依赖 | 0.5天 |
| 1.1.2 | 数据库初始化 | core/database.py（SQLAlchemy异步引擎+会话管理），Alembic迁移 | 0.5天 |
| 1.1.3 | 全局配置 | core/config.py（Pydantic Settings，加载.env） | 0.5天 |
| 1.1.4 | 日志系统 | core/logger.py（structlog+RotatingFileHandler+敏感字段脱敏） | 0.5天 |
| 1.1.5 | 异常处理 | core/exceptions.py（统一异常+全局处理器） | 0.5天 |
| 1.1.6 | 重试引擎 | core/retry_engine.py（指数退避，3次重试） | 0.5天 |
| 1.1.7 | 健康检查 | core/health.py + GET /api/v1/health | 0.5天 |
| 1.1.8 | Docker Compose | docker-compose.yml（6+1服务） | 0.5天 |
| 1.1.9 | Nginx配置 | nginx.conf（API/SSE/WS转发） | 0.5天 |
| 1.1.10 | .env模板 | .env.example + Dockerfile | 0.5天 |

**Sprint 1.1 小计：5天（AI Coding：1天）**

#### Sprint 1.2：认证与设备管理（Day 2）

| 序号 | 任务 | 详细内容 | 工时 |
|------|------|----------|------|
| 1.2.1 | 认证数据模型 | User表+AuditLog表（关键操作记录） | 0.5天 |
| 1.2.2 | JWT认证 | core/security.py（hash/verify/create_token/decode_token） | 0.5天 |
| 1.2.3 | 权限依赖注入 | core/dependencies.py（get_current_user+两级权限） | 0.5天 |
| 1.2.4 | 认证路由 | POST /auth/login, /auth/logout, GET /auth/me | 0.5天 |
| 1.2.5 | 设备数据模型 | Device/Topology/TopologyLink/Site/DeviceGroup表 | 0.5天 |
| 1.2.6 | 设备状态机 | DeviceStatus枚举+VALID_TRANSITIONS流转矩阵 | 0.5天 |
| 1.2.7 | 设备CRUD服务 | DeviceService+TopologyService | 0.5天 |
| 1.2.8 | 设备管理路由 | /devices, /topologies, /devices/groups | 0.5天 |

**Sprint 1.2 小计：4天（AI Coding：1天）**

#### Sprint 1.3：拓扑发现与WebSSH（Day 3）

| 序号 | 任务 | 详细内容 | 工时 |
|------|------|----------|------|
| 1.3.1 | 拓扑发现引擎 | TopologyDiscovery类，BFS递归发现，并发控制，超时保护 | 1天 |
| 1.3.2 | LLDP/CDP/eNSP三级降级 | 三级降级发现机制 | 1天 |
| 1.3.3 | 拓扑刷新与导出 | refresh_topology+export_topology_json（AntV G6格式） | 0.5天 |
| 1.3.4 | WebSSH代理 | SSHProxySession（WebSocket↔SSH双向转发）+会话隔离 | 1天 |
| 1.3.5 | 会话日志 | TerminalSessionLogger（JSON Lines格式） | 0.5天 |
| 1.3.6 | WebSSH路由 | WebSocket端点/ws/ssh/{device_id} | 0.5天 |

**Sprint 1.3 小计：4.5天（AI Coding：1天）**

#### Sprint 1.4：前端骨架（Day 4）

| 序号 | 任务 | 详细内容 | 工时 |
|------|------|----------|------|
| 1.4.1 | 前端初始化 | Vue3+Vite+Element Plus+Vue Router+Pinia | 0.5天 |
| 1.4.2 | Axios封装 | 请求拦截器+响应拦截器 | 0.5天 |
| 1.4.3 | 登录页面 | LoginView.vue | 0.5天 |
| 1.4.4 | 主布局 | LayoutView.vue（四区域布局） | 1天 |
| 1.4.5 | 设备列表 | DeviceListView.vue | 1天 |
| 1.4.6 | 拓扑页面 | TopologyView.vue（AntV G6） | 1天 |
| 1.4.7 | WebSSH页面 | WebSSHView.vue（Xterm.js） | 1天 |
| 1.4.8 | 前端联调 | 登录→设备→拓扑→终端 | 1天 |

**Sprint 1.4 小计：6.5天（AI Coding：1天）**

**阶段1合计：19.5天（AI Coding：4天）**

---

### 4.3 阶段2：AI能力（第2周）

**目标**：完成LLM Provider、RAG知识库、知识库问答、配置审查、自然语言转CLI。

#### Sprint 2.1：RAG知识库部署（Day 1）

| 序号 | 任务 | 详细内容 | 工时 |
|------|------|----------|------|
| 2.1.1 | RAG Web UI部署 | Fork+部署+配置Ollama+配置MinIO | 0.5天 |
| 2.1.2 | 知识库创建 | 创建6个知识库分类 | 0.5天 |
| 2.1.3 | 华为文档导入 | VRP命令手册+设备配置指南 | 0.5天 |
| 2.1.4 | HCIP/HCIE资料导入 | 从GitHub开源仓库收集+导入 | 1天 |
| 2.1.5 | 故障案例导入 | 常见故障排除案例 | 0.5天 |

**Sprint 2.1 小计：3天（AI Coding：0.5天）**

#### Sprint 2.2：AI核心功能（Day 2）

| 序号 | 任务 | 详细内容 | 工时 |
|------|------|----------|------|
| 2.2.1 | LLM Provider | 抽象层+OllamaProvider+OpenAICompatibleProvider | 1天 |
| 2.2.2 | LLM降级策略 | FallbackProvider（LLM不可用→RAG+静态模板） | 0.5天 |
| 2.2.3 | RAG客户端 | rag_client.py（ask/search/upload/list） | 0.5天 |
| 2.2.4 | 知识库问答 | 调用RAG API+流式响应SSE | 1天 |
| 2.2.5 | 配置审查 | RAG检索+LLM审查+结果展示 | 1天 |
| 2.2.6 | 自然语言转CLI | 用户自然语言→LLM→VRP CLI命令JSON | 1天 |
| 2.2.7 | AI配置生成闭环 | 生成→人工确认→VRP校验→下发→双写验证 | 1天 |
| 2.2.8 | AI交互日志 | AILog表+用户反馈 | 0.5天 |

**Sprint 2.2 小计：6.5天（AI Coding：1.5天）**

#### Sprint 2.3：AI前端页面（Day 3-4）

| 序号 | 任务 | 详细内容 | 工时 |
|------|------|----------|------|
| 2.3.1 | AI助手页面 | AIAssistantView.vue（问答+审查+配置生成三模式） | 2天 |
| 2.3.2 | 知识库管理页面 | KnowledgeView.vue（上传+列表+检索测试） | 1天 |
| 2.3.3 | AI组件 | ChatMessage/ReviewResult/ConfigPreview/FeedbackButtons | 0.5天 |
| 2.3.4 | AI API封装 | ai.js, knowledge.js | 0.5天 |
| 2.3.5 | AI前端联调 | 问答+审查+配置生成全流程 | 1天 |

**Sprint 2.3 小计：5天（AI Coding：1天）**

#### Sprint 2.4：AI准确率验证（Day 4）

| 序号 | 任务 | 详细内容 | 工时 |
|------|------|----------|------|
| 2.4.1 | 准确率评估框架 | 统计问答质量+审查检出率+配置生成准确率 | 0.5天 |
| 2.4.2 | 测试集 | 3型号×20场景=60用例 | 1天 |
| 2.4.3 | Prompt优化迭代 | few-shot+温度调优+RAG上下文优化 | 1天 |
| 2.4.4 | 人工反馈机制 | 审查结果确认/修正/反馈 | 0.5天 |
| 2.4.5 | 回归测试脚本 | 自动化回归 | 0.5天 |

**Sprint 2.4 小计：3.5天（AI Coding：0.5天）**

**阶段2合计：18天（AI Coding：3.5天）**

---

### 4.4 阶段3：核心运维（第3-4周）

**目标**：完成双通道配置下发（含VRP四层校验+事务+双写验证+变更窗口）、SNMP监控（含分区表+数据聚合+告警）。

#### Sprint 3.1：配置下发引擎（Day 1-2）

| 序号 | 任务 | 详细内容 | 工时 |
|------|------|----------|------|
| 3.1.1 | 下发数据模型 | DeployTask/ConfigTemplate/ConfigVersion表 | 0.5天 |
| 3.1.2 | VRP四层校验 | L1命令存在+L2视图匹配+L3参数合法+L4型号匹配 | 1天 |
| 3.1.3 | Netmiko执行器 | SSH连接+配置下发+保存配置 | 0.5天 |
| 3.1.4 | Ansible执行器 | Playbook执行+分页规避+save force | 1天 |
| 3.1.5 | 变更窗口控制 | 紧急/日常/高危三级窗口 | 0.5天 |
| 3.1.6 | 事务管理器 | 分批下发+设备级锁+自动回滚+任务隔离 | 1.5天 |
| 3.1.7 | 双写验证 | 回读running-config+差异对比 | 1天 |
| 3.1.8 | 配置版本管理 | 版本列表+diff对比+回滚 | 0.5天 |
| 3.1.9 | 配置模板引擎 | Jinja2模板渲染+变量注入 | 0.5天 |
| 3.1.10 | 下发SSE推送 | 下发进度实时推送 | 0.5天 |
| 3.1.11 | 下发路由 | /deploy, /deploy/tasks, /config-versions, /config-templates | 0.5天 |

**Sprint 3.1 小计：8天（AI Coding：2天）**

#### Sprint 3.2：SNMP监控（Day 3）

| 序号 | 任务 | 详细内容 | 工时 |
|------|------|----------|------|
| 3.2.1 | 监控数据模型 | MetricRecord（分区表）/MetricAggregated/Alarm表 | 0.5天 |
| 3.2.2 | SNMP采集引擎 | pysnmp+华为MIB OID映射 | 1天 |
| 3.2.3 | 监控指标采集 | 分批采集+SNMP/SSH错开+并发控制 | 1天 |
| 3.2.4 | 分区表+数据聚合 | RANGE BY TO_DAYS分区+小时/天级聚合+数据清理（30天） | 1.5天 |
| 3.2.5 | 告警引擎 | 阈值告警+设备角色覆盖+自动恢复+告警生命周期 | 1天 |
| 3.2.6 | eNSP健康监控 | 假死检测+自动重启 | 0.5天 |
| 3.2.7 | 监控SSE推送 | 指标实时推送+告警实时推送 | 0.5天 |
| 3.2.8 | 监控路由 | /monitor/metrics, /alarms | 0.5天 |

**Sprint 3.2 小计：6.5天（AI Coding：1.5天）**

#### Sprint 3.3：前端联调（Day 4-5）

| 序号 | 任务 | 详细内容 | 工时 |
|------|------|----------|------|
| 3.3.1 | 配置下发页面 | DeployCenterView.vue（双TAB+Monaco Editor） | 1.5天 |
| 3.3.2 | 下发进度组件 | DeployProgress.vue（SSE实时更新） | 0.5天 |
| 3.3.3 | 配置版本页面 | ConfigVersionView.vue（Diff Editor） | 1天 |
| 3.3.4 | 监控大盘页面 | MonitorDashboardView.vue（ECharts+SSE） | 1.5天 |
| 3.3.5 | 告警管理页面 | AlarmView.vue（告警列表+生命周期） | 1天 |
| 3.3.6 | 前端联调 | 下发+监控+告警全流程 | 1天 |

**Sprint 3.3 小计：6.5天（AI Coding：1.5天）**

**阶段3合计：21天（AI Coding：5天）**

---

### 4.5 阶段4：实训训练（第5周）

**目标**：完成预定义故障场景、简单评分、Lab拓扑管理。

#### Sprint 4.1：实训模块（Day 1-2）

| 序号 | 任务 | 详细内容 | 工时 |
|------|------|----------|------|
| 4.1.1 | 实训数据模型 | TrainingLab/TrainingSession/FaultInjection表 | 0.5天 |
| 4.1.2 | 预定义故障场景 | 7种故障类型（接口DOWN/IP错误/OSPF/ACL/VLAN/路由/自定义） | 1天 |
| 4.1.3 | 故障注入服务 | SSH注入故障+记录回滚命令 | 1天 |
| 4.1.4 | 简单评分引擎 | 操作规范为主+故障排除为辅+用时效率 | 1天 |
| 4.1.5 | Lab拓扑管理 | 三种模式（独立/扩展/引用）+复用主拓扑设备 | 2天 |
| 4.1.6 | 操作录制 | 命令日志JSON Lines+操作回放 | 1天 |
| 4.1.7 | 实训路由 | /training/labs, /training/sessions | 0.5天 |

**Sprint 4.1 小计：7天（AI Coding：1.5天）**

#### Sprint 4.2：实训前端（Day 3）

| 序号 | 任务 | 详细内容 | 工时 |
|------|------|----------|------|
| 4.2.1 | 实训页面 | TrainingLabView.vue（Lab列表+实训操作+成绩看板） | 1.5天 |
| 4.2.2 | 实训API封装 | training.js | 0.5天 |
| 4.2.3 | 实训联调 | 故障注入→操作→评分全流程 | 1天 |

**Sprint 4.2 小计：3天（AI Coding：0.5天）**

**阶段4合计：10天（AI Coding：2天）**

---

### 4.6 阶段5：验收（第6周）

**目标**：完成系统管理、集成测试、文档。

#### Sprint 5.1：系统管理与验收（Day 1-3）

| 序号 | 任务 | 详细内容 | 工时 |
|------|------|----------|------|
| 5.1.1 | 系统管理路由 | 系统信息+日志查询+任务中心+设置 | 1天 |
| 5.1.2 | 系统管理页面 | SystemManageView+AuditLogView+SettingsView | 1天 |
| 5.1.3 | 任务中心页面 | TaskCenterView.vue | 0.5天 |
| 5.1.4 | 集成测试 | 端到端业务流测试+安全检查 | 1.5天 |
| 5.1.5 | 文档 | 部署文档+用户手册+API文档 | 1天 |
| 5.1.6 | 问题修复 | 验收问题修复+回归测试 | 0.5天 |

**Sprint 5.1 小计：5.5天（AI Coding：1天）**

**阶段5合计：5.5天（AI Coding：1天）**

---

## 五、里程碑

| 里程碑 | 时间 | 交付物 | 验收标准 |
|--------|------|--------|----------|
| M1：基础可运行 | 第1周末 | Docker环境+认证+设备+拓扑+WebSSH | 登录→查看设备→打开终端 |
| M2：AI能力 | 第2周末 | RAG知识库+AI问答+配置审查+自然语言转CLI | 问答可用+审查可用+配置生成可用 |
| M3：核心运维 | 第4周末 | 双通道配置下发+SNMP监控+告警 | 批量下发→验证→监控实时展示 |
| M4：全功能 | 第5周末 | 实训+Lab拓扑+系统管理 | 全部功能端到端可用 |
| M5：验收通过 | 第6周末 | 文档+验收报告 | 全部验收通过 |

---

## 六、风险与应对

| 风险 | 概率 | 影响 | 应对措施 |
|------|------|------|----------|
| eNSP环境稳定性 | 高 | 中 | SSH直连设备，不依赖eNSP API |
| LLDP在eNSP中不稳定 | 高 | 中 | CDP/eNSP API/子网扫描三级降级 |
| AI准确率不达标 | 中 | 中 | 允许人工修正，通过反馈迭代优化 |
| LLM服务不可用 | 中 | 中 | FallbackProvider降级为RAG+静态模板 |
| 单人精力瓶颈 | 高 | 中 | AI Coding+后端优先+Swagger契约 |
| Docker资源不足 | 中 | 中 | 后续迁移高配主机 |

---

## 七、AI Coding边界指导

### AI擅长的任务
- CRUD模块骨架代码（models/schemas/router/service）
- 单元测试生成
- 前端页面布局与组件模板
- API接口封装
- 配置文件编写（Dockerfile/docker-compose/nginx.conf）
- 文档生成

### 必须自写的任务
- eNSP环境搭建与设备调试
- VRP命令输出解析验证（需要真实VRP输出样本）
- 拓扑自动发现实地调试
- SNMP OID确认与采集验证
- AI Prompt工程调优（需要准确率数据反馈）
- 前端拓扑图交互体验调优

---

## 八、版本规划

| 版本 | 功能范围 | AI准确率目标 |
|------|----------|-------------|
| V1.0 | 全部核心功能（本计划） | >=80% |
| V1.5 | + 自然语言转CLI增强 + 变更风险评估 | >=85% |
| V2.0 | + 高阶AI智能体 + 生产环境迁移 | >=95% |

---

## 九、参考文档

| 文档 | 路径 |
|------|------|
| 设计文档V5.0 | IP仿真运维管理工作台_开发方案设计文档V5.0.docx |
| 知识库架构参考 | docs/知识库与智能体架构参考.md |
| Agent B任务清单 | docs/Agent_B_RAG知识库开发任务清单.md |
| 开发操作手册 | 开发操作手册.md |
