# 开发进度追踪

## 当前阶段

- 版本：V6.0
- 阶段：阶段 8 最终收口
- 状态：功能验收完成，安全整改部分完成，S-1 控制台恢复阻塞
- 最后更新：2026-07-19

## 阶段状态

| 任务 | 状态 | 结果 |
|---|---|---|
| 8.1 全链路回归 | 完成 | 宿主 WSL `test_api_full.py` 89 passed。 |
| 8.2 仿真环境实测 | 完成 | eNSP 21/21 只读 SSH；采集 20 成功、1 超时跳过；配置验证和训练闭环通过。 |
| 8.3 权限与审计 | 完成 | 系统权限、AI、写锁及审计测试通过；真实库迁移已补。 |
| 8.4 异常场景 | 完成 | LLM/聊天不可用降级已验证；AnythingLLM 向量检索成功。 |
| 8.5 性能与并发 | 完成 | 30 并发设备 API 全成功；10 并发 WebSSH 全成功。 |
| 8.6 文档更新 | 完成 | 用户、部署、API、验收、审计和交接文档已同步。 |
| 8.7 验收报告 | 阻塞 | Provider 和本地服务凭据已整改；S-1 设备密码需控制台恢复。 |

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

1. S-1 在设备密码批量轮换失败回滚后不再接受原默认密码；eNSP 管理页要求登录，
   项目没有该设备控制台端口或管理页凭据，需要人工控制台恢复。
2. 其余 20 台设备已回滚到原默认密码；在 S-1 恢复前禁止继续批量轮换。
3. AnythingLLM 历史导入存在事务冲突和索引完整性风险。
4. 健康接口及知识检索存在高延迟。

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
- eNSP S-3 canary 曾完整通过；批量阶段 C-1 保存超时触发回滚，S-1 回滚失败。
- 本地安全检查点：`b70442e`；因 S-1 未恢复，不作为最终阶段 8 收口提交。

## 下一步

- 先通过 eNSP 控制台把 S-1 恢复到受控凭据。
- 恢复后重新执行 21/21 只读认证；是否继续全量设备轮换需使用持久化恢复凭据方案，
  不再使用进程内一次性随机值。
- S-1 恢复且 21/21 只读认证通过后，才能创建最终收口提交。
