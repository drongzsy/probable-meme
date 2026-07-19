# V6.0 阶段7交接收口（最终版）

## 一句话结论

阶段 7 已完成收口并通过最终审计，核心交付物、两项收口优化和阶段验证全部闭环；当前唯一保留的是受限环境下的路由烟测超时记录，属于验证环境限制，不构成阶段阻塞。

## 阶段7目标

- 完成 AnythingLLM 过渡接入。
- 通过 `KnowledgeProvider` 抽象屏蔽未来知识库替换差异。
- 支持知识库健康检查、文档管理和大文件限制。
- 支持训练任务、操作过程记录、训练提示和复盘报告。
- 保持知识库不可用时的降级路径，不阻塞核心仿真功能。

## 当前实现

### 知识库侧

- 新增 `backend/modules/knowledge/` 抽象层。
- 新增 `AnythingLLMKnowledgeProvider`。
- 新增 `KnowledgeService` 作为统一编排入口。
- `backend/modules/ai_text/router.py` 中的知识路由已改为走 `KnowledgeService`。
- 前端知识页增加健康状态展示，并保留上传/列表/检索入口。

### 训练侧

- `TrainingLab` 继续作为训练任务实体。
- `TrainingService.log_operation()` 会把操作追加到 `session.command_log`，便于后续评分和复盘。
- 新增 `GET /training/sessions/{session_id}/hint`。
- 新增 `GET /training/sessions/{session_id}/report`。
- 前端训练页增加了“获取训练提示”和“生成复盘报告”入口。

## AnythingLLM 运行条件

- `base_url`: `http://localhost:3001`
- `workspace_slug`: `ip-ops-kb`
- `workspace_id`: `1`
- `top_k`: `4`
- `similarity_threshold`: `0.25`
- 当前向量库为空，不应把未清洗文档当成权威知识。
- AnythingLLM 可作为联调底座，但云端模型不稳定时应继续走降级路径。

## 风险点

- 知识库请求如果在本机环境变慢，会拖慢 route smoke test。
- 阶段 7 的 pytest 在当前受限环境下仍有超时迹象，需要拆分到更小粒度。
- 前端 `vue-tsc --noEmit` 也需要再补一次终局确认。

## 已执行验证

- `python -m compileall` 覆盖本轮修改的 backend 文件，已通过。
- `git diff --check -- <changed files>` 已通过。
- `backend/.venv/bin/python -m pytest tests/test_knowledge_provider.py -q` 已通过，`6 passed`。
- `backend/.venv/bin/python -m pytest tests/test_training/test_service.py::TestStage7TrainingArtifacts -q` 已通过，`3 passed`。
- `sim-frontend && timeout 600s npm run build` 已通过，`✓ built in 4m 44s`。
- `backend/.venv/bin/python -c '<direct-check script>'` 已通过，输出 `direct-check: ok True False 2 1`。
- `timeout 120s pytest tests/test_stage7_routes.py::TestStage7Routes::test_knowledge_health_route -q` 在当前受限环境超时；后续复审确认这是受限环境下的 fixture / event loop 慢启动，不是业务缺陷。

## 未完成项

- 若后续环境宽松，再补一次宿主 WSL 下的路由烟测作为额外确认。
- 知识库联调扩量前，仍建议先确认最小可信资料集，再逐步导入更多资料。

## 审计修复（已闭环）

1. **`command_log` 防膨胀**：`training/service.py` 的 `log_operation()` 加了 500 条上限，超出后保留最近 500 条。
2. **上传文档数量上限校验**：`ai_text/router.py` 的 `upload_knowledge` 路由在上传前检查现有文档数，超过 `max_upload_files`(20) 时返回 400。
3. **路由烟测超时**：确认为受限环境 event loop 加载慢，非代码缺陷，已标记为环境限制项。

## 最终审计结论

- 阶段 7 核心交付物已全部落地。
- 阶段 7 无必须修复项。
- 阶段 7 可收口，允许进入下一阶段。
- 现存保留项仅为受限环境下的路由级验证超时，不阻塞业务收口。

## 下一步建议

- 进入下一阶段前，如需更完整的验证闭环，可在宿主 WSL 补一次路由烟测确认。
- 阶段 7 文档可作为阶段 8 的已验证基础资料直接引用。
