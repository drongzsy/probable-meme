# V6.0 阶段8最终自审计报告

## 范围边界

1. eNSP 是外部仿真系统，设备密码管理不属于本项目开发和验收范围。
2. 项目只验证连接配置、安全注入、失败降级及功能与设计一致性。
3. 禁止项目自动修改 eNSP 设备密码。

## 建议优化

1. `/api/v1/health` 不应在每次请求同步等待不可用 LLM；30 并发 P95 约 42 秒。
2. AnythingLLM 向量检索耗时约 58 秒，接近默认 60 秒超时。
3. AnythingLLM 历史导入事务冲突需要索引完整性核查。
4. Pydantic class-based Config、`datetime.utcnow()` 和 Starlette TestClient
   兼容告警留待维护窗口处理。

## 已修复

1. 宿主 API 全回归中的弱密码测试数据、WebSocket 断连断言和测试 DB lifespan。
2. 阶段 4 确认字段及写锁表迁移缺失。
3. 阶段 5 `monitor_job` 迁移缺失。
4. 训练完成接口 MySQL naive 时间兼容。
5. 最终 Provider 统一为 AnythingLLM，RAGWebUI 不再是 V6.0 默认。
6. 实际运行 `.env` 迁移到 WSL 私有目录并落实 `0600` 权限。
7. AnythingLLM API Key 完成无中断轮换，2 个旧 Key 已撤销。
8. MySQL root/业务账户、MinIO root 凭据和 JWT secret 已轮换。
9. Git 中 `.env` 核查为占位配置；已停止跟踪并完成当前分支历史清理。
10. 当前分支历史中的旧设备默认值和 RAGWebUI 密码已净化，历史复扫命中为 0；
    RAGWebUI 本地密码已轮换。

## 暂缓处理

1. AnythingLLM 云端聊天模型返回 HTTP 500；向量检索可用，业务降级正常。
2. 默认 asyncio 事件循环在当前 WSL 出现线程唤醒异常；验收使用现有 uvloop。
3. 健康接口和 AnythingLLM 检索性能优化不在阶段 8 最小修复范围内。

## 无问题确认

- 后端全套件：385 passed。
- 全量 API 子集：89 passed。
- 安全配置、KnowledgeProvider 与训练定向回归：47 passed。
- 训练与迁移：52 passed。
- KnowledgeProvider：8 passed。
- VRP 与监控：38 passed。
- 系统权限与 AI：55 passed。
- eNSP 验收时只读 SSH：21/21；外部设备后续状态不属于代码验收。
- 30 并发设备 API：30/30 HTTP 200。
- 10 并发 WebSSH：10/10 connected。
- Python compileall、前端构建和 `git diff --check` 通过。
- 当前文件和当前分支历史敏感值扫描通过；根 `.env` 未跟踪且无可达历史。
- 未执行远端 Git 操作、push 或 V6.1 开发。

## 是否允许进入下一阶段

允许。阶段 8 功能、安全、测试和文档验收通过，可进入 V6.1 预留评审。
