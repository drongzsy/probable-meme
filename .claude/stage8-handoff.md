# V6.0 阶段8交接收口

## 一句话结论

阶段 8 的全量 API 回归、AnythingLLM 向量检索、eNSP 只读采集与训练闭环、
30 并发只读 API 和 10 并发 WebSSH 均已完成。运行态发现并修复了阶段 4/5
数据库迁移缺口和训练时间时区缺陷。

安全整改已完成 Provider 统一、运行配置私有化、本地服务凭据轮换、根 `.env`
停止跟踪和当前分支历史净化。

用户已明确 eNSP 设备密码无需轮换，因此设备密码轮换不再是安全验收项，阶段 8
安全验收通过。S-1 在此前轮换尝试回滚后不接受原默认密码，仍需通过控制台恢复，
作为运行态回归项保留。

## 完成内容

- 宿主 WSL `test_api_full.py`：`89 passed`。
- AnythingLLM 工作区 `ip-ops-kb`：`10793` 条文档记录、`31659` 条向量映射。
- AnythingLLM 向量检索：HTTP 200，`58.025s`，返回 4 个可追溯来源。
- AnythingLLM 聊天：HTTP 500，`37.727s`；云端模型仍不可用，业务降级路径正常。
- 30 并发 `/api/v1/devices`：30/30 HTTP 200，P95 `2401.15ms`。
- 30 并发健康检查：30/30 HTTP 200/degraded，P95 `41994.89ms`；
  同步探测不可用 LLM 是明确性能风险。
- eNSP 只读矩阵：21/21 SSH 成功。
- 正式监控采集：任务 1 success，20 成功、1 超时跳过、0 失败。
- 配置校验：ME60 已注册命令通过四层校验，未执行配置下发。
- 训练闭环：Lab 1 / Session 1，操作记录、降级提示、完成、复盘均通过。
- WebSSH：10/10 并发连接成功，未发送终端输入，最慢 `5361.06ms`。

## 运行态修复

- `init-sql/03-stage4-deploy.sql`
  - 改为幂等迁移。
  - 补齐确认字段和 `device_write_lock`。
- `init-sql/04-stage5-monitor.sql`
  - 新增幂等 `monitor_job` 建表脚本。
- `backend/modules/training/service.py`
  - MySQL 返回 naive `DATETIME` 时按 UTC 解释，避免完成训练时报时区相减错误。
- `backend/tests/conftest.py` / `backend/tests/test_api_full.py`
  - 修复测试数据库 lifespan 隔离、强密码测试数据和当前 WebSocket 断连断言。

## 验证结果

- 后端全套件：`385 passed, 49 warnings in 55.64s`。
- 全量 API 子集：`89 passed, 43 warnings in 42.87s`。
- 安全配置、KnowledgeProvider 与训练定向回归：`47 passed`。
- 训练与迁移：`52 passed`。
- KnowledgeProvider：`8 passed`。
- VRP 与监控定向回归：`38 passed`。
- 系统权限与 AI：`55 passed`。
- 前端类型检查与构建：`1776 modules transformed`，`built in 2m 29s`。
- Python compileall、`git diff --check`：通过。
- 敏感信息扫描：当前文件与当前分支历史精确值命中为 0；通用规则无未审查命中。

## 已知风险

1. S-1 当前无法使用应用默认设备密码认证，需要 eNSP 控制台恢复；这是运行态
   回归，不是安全验收要求。
2. AnythingLLM 历史批量导入出现 SQLite/Prisma 事务冲突；文档记录与
   vector-cache 文件数量不一致，需要后续做索引完整性治理。
3. AnythingLLM 向量检索接近默认 60 秒超时，运行配置已设置 90 秒。
4. 健康接口同步探测不可用 LLM，30 并发 P95 约 42 秒。

## 安全整改记录

- 工作树被跟踪 `.env`：内容为占位值；现已停止跟踪，当前分支可达历史为 0。
- 实际运行环境文件：迁移到 WSL 私有目录，权限 `0600`。
- Provider：统一为 AnythingLLM；RAGWebUI 仅保留可选实现/profile。
- AnythingLLM API Key：新 Key 验证通过，2 个旧 Key 已撤销。
- MySQL：root/业务账户已轮换，新凭据访问 21 条设备记录成功，旧业务凭据失效。
- MinIO：root 凭据已轮换，新凭据认证成功，旧凭据失效，数据卷未删除。
- JWT：已轮换。
- 已停用 RAGWebUI 的本地密码：已轮换。
- Git 历史：当前分支 78 个提交已净化，`refs/original` 已删除，复扫通过。
- 本地安全检查点：`b70442e`，不是最终阶段 8 收口提交。
- eNSP：S-3 canary 成功；批量阶段触发回滚，20 台恢复原凭据，S-1 需控制台恢复。
- 用户决策：eNSP 设备密码无需轮换，后续禁止继续批量轮换。

## 交接动作

- 通过 eNSP 控制台恢复 S-1，并验证 21/21 只读 SSH。
- Git 历史清理、敏感信息扫描、后端回归、KnowledgeProvider 联调和前端构建已完成。
- 安全验收已通过；S-1 恢复后创建阶段 8 无保留收口提交，绝不 push。
