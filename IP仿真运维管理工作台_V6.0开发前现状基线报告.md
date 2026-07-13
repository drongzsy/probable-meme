# IP仿真运维管理工作台 V6.0 开发前现状基线报告

**基线日期**：2026-07-12  
**验证范围**：本地服务、Docker 容器、MySQL 数据、Excel 设备清单、eNSP 设备 TCP/22 与 SSH 认证、OpenAPI。  
**验证原则**：只读验证，不修改代码，不下发配置，不输出设备明文密码。

---

## 1. 环境概况

| 项目 | 结果 |
|---|---|
| 项目路径 | `/mnt/d/ip仿真工作台项目` |
| 前端地址 | `http://127.0.0.1:3000` |
| 后端地址 | `http://127.0.0.1:8000` |
| API 文档 | `/docs` 可访问 |
| OpenAPI | `/openapi.json` 可访问 |
| 实际健康接口 | `/api/v1/health` |
| RAG 知识库 | 未启动 |
| LLM | 不可用，当前配置 provider 为 `ollama`，model 为 `qwen2.5:7b` |

## 2. 服务与容器状态

| 服务 | 状态 | 说明 |
|---|---|---|
| 前端 Vite | 可访问 | `3000` 端口返回页面。 |
| 后端 Uvicorn | 可访问 | `/docs` 与 OpenAPI 可访问。 |
| MySQL 容器 | healthy | Docker 层面健康。 |
| MinIO 容器 | healthy | Docker 层面健康。 |
| Docker Compose 命令 | `docker-compose` | 当前环境不是 `docker compose` 子命令。 |

注意事项：

- 当前环境应在文档和脚本中统一使用 `docker-compose`。
- 后续开发脚本不得混用 `docker compose` 和 `docker-compose`。

## 3. 后端健康状态

`/api/v1/health` 返回 `degraded`。

组件状态：

| 组件 | 状态 | 说明 |
|---|---|---|
| MySQL | 后端健康检查异常 | 错误为 `Lost connection to MySQL server during query`。 |
| LLM | unavailable | Ollama/model 当前不可用。 |

结论：

- MySQL 容器和直接查询均正常。
- 后端健康检查出现 MySQL 连接丢失，倾向于连接池陈旧连接或连接回收策略问题。
- V6.0 开发前必须将“数据库连接池健康修复/验证”列为第一阶段任务。

## 4. 数据库现状

直接查询 MySQL 结果：

| 数据项 | 数量 |
|---|---:|
| 设备 | 21 |
| 拓扑链路 | 49 |
| 拓扑 | 1 |

用户摘要：

| 用户 | 角色 | 状态 |
|---|---|---|
| admin | admin | active |
| test1 | user | active |
| test2 | user | active |
| test3 | user | active |
| test4 | user | active |

设备状态摘要：

- 数据库中 21 台设备均标记为 `online`。
- `last_seen_at` 时间为 2026-06-17 左右，已不是当前实时采集时间。
- V6.0 需要修正“设备状态在线但 last_seen 陈旧”的状态可信度问题。

## 5. OpenAPI 基线

当前 OpenAPI 路径数量约为 `68`。

关键接口范围包括：

- `/api/v1/health`
- `/api/v1/auth/login`
- `/api/v1/devices`
- `/api/v1/devices/health-check`
- `/api/v1/topologies`
- `/api/v1/topologies/{topology_id}/links`
- `/api/v1/topologies/{topology_id}/discover`
- `/api/v1/monitor/stats`
- `/api/v1/monitor/metrics/{device_id}`
- `/api/v1/monitor/collect/{topology_id}`
- `/api/v1/deploy`
- `/api/v1/deploy/validate`
- `/api/v1/ai/generate-cli`
- `/api/v1/ai/generate-and-validate`
- `/api/v1/ai/review-config`
- `/api/v1/ai/ask`
- `/api/v1/training/labs`
- `/api/v1/system/info`
- `/api/v1/system/config`
- `/api/v1/system/audit-logs`

开发要求：

- V6.0 开发必须以 OpenAPI 契约为准。
- 前端不得假设后端字段。
- 新增/修改接口必须同步 API 测试。

## 6. Excel 设备清单基线

文件：`D:\ensp设备信息表.xlsx`

工作表：

- `设备信息`
- `设备互联图`
- `Sheet1`
- `Sheet2`

识别结果：

| 项目 | 结果 |
|---|---|
| 设备数量 | 21 |
| 设备账号字段 | 存在 |
| 设备密码字段 | 存在 |
| 串口密码字段 | 部分存在 |
| 拓扑图片 | 存在 |
| 设备互联关系 | 存在 |
| 互联地址信息 | 存在 |

安全要求：

- 文档、日志、测试输出不得写入明文密码。
- Excel 原始文件不得直接提交到 Git，除非完成安全处理并确认允许。

## 7. Excel 设备清单

| 设备 | 管理地址 |
|---|---|
| S-1 | 192.168.100.254 |
| S-3 | 192.168.100.253 |
| S-5 | 192.168.100.252 |
| S-11 | 192.168.100.251 |
| S-12 | 192.168.100.250 |
| C-1 | 192.168.100.2 |
| C-2 | 192.168.100.3 |
| BB-1 | 192.168.100.4 |
| BB-2 | 192.168.100.5 |
| PB-1 | 192.168.100.6 |
| PB-2 | 192.168.100.7 |
| VPN_RR-1 | 192.168.100.8 |
| VPN_RR-2 | 192.168.100.9 |
| A_MB_1 | 192.168.100.10 |
| A_MB_2 | 192.168.100.11 |
| A-BRAS | 192.168.100.12 |
| B_MB_1 | 192.168.100.13 |
| B_MB_2 | 192.168.100.14 |
| B-BRAS | 192.168.100.15 |
| PC-1 | 192.168.100.16 |
| PC-2 | 192.168.100.17 |

## 8. 设备连通性验证

按 Excel 清单验证 TCP/22：

| 项目 | 结果 |
|---|---|
| TCP/22 可达 | 21/21 |
| SSH 认证成功 | 21/21 |
| 只读命令抽测 | 部分设备返回正常，部分设备无命令输出 |

抽测结论：

- `S-1` 可返回 `display version`。
- `BB-1` 可返回 `display version`。
- `C-1`、`PB-1`、`PC-1` 等设备 SSH 登录成功，但 `display version` 未返回内容。

开发要求：

- SSH 适配器必须区分设备类型、型号和命令能力。
- 只读命令无返回不得直接等同认证失败。
- WebSSH、监控采集、配置下发应采用不同通道策略和超时策略。

## 9. 设备数据不一致问题

发现 Excel 与数据库存在关键不一致：

| 来源 | 设备 | IP |
|---|---|---|
| Excel | S-3 | 192.168.100.253 |
| Excel | S-5 | 192.168.100.252 |
| 数据库 | S-2 | 192.168.100.253 |
| 数据库 | S-3 | 192.168.100.252 |

影响：

- 拓扑展示可能与模拟器实际拓扑不一致。
- LLDP 校验结果可能被错误映射。
- 配置下发和训练任务可能绑定错设备。
- AI 报告可能引用错误对象。

处理要求：

- V6.0 第一阶段必须执行“设备与拓扑基线校准”。
- Excel、数据库、前端展示、eNSP 实际登录结果必须对齐后再进入功能开发。

## 10. Excel 互联关系价值

Excel 不只是设备清单和图片，还包含 27 条设备互联关系，以及部分互联地址信息。

开发要求：

- V6.0 必须将 Excel 作为结构化拓扑基线导入源。
- 导入内容至少包括设备、端口互联、互联地址。
- 拓扑图片可作为视觉参考，但不应作为唯一数据源。

## 11. 开发前必须处理事项

| 优先级 | 事项 | 说明 |
|---|---|---|
| P0 | 数据库连接池健康问题 | 后端健康检查报 MySQL 连接丢失。 |
| P0 | 设备与拓扑基线校准 | Excel 与数据库设备名/IP 不一致。 |
| P0 | 敏感信息保护 | Excel 有凭据字段，禁止明文进入日志和 Git。 |
| P1 | Excel 导入标准化 | 设备、互联关系、端口、互联地址结构化导入。 |
| P1 | SSH 适配器基线 | 区分设备类型和命令返回差异。 |
| P1 | 启动命令规范 | 当前环境使用 `docker-compose`。 |
| P1 | 设备状态可信度 | `online` 与 `last_seen_at` 陈旧问题。 |
| P2 | RAG/LLM 降级验收 | RAG 未启动、LLM 不可用时核心功能不能阻塞。 |

## 12. 结论

当前环境已具备 V6.0 开发前的基础条件：

- 前后端可访问。
- MySQL 和 MinIO 容器健康。
- eNSP 21 台设备 TCP/22 全部可达。
- eNSP 21 台设备 SSH 认证全部成功。
- Excel 具备设备、拓扑、端口和互联地址基线价值。

但正式开发前必须先完成基线校准与环境治理，不能直接进入功能扩展。
