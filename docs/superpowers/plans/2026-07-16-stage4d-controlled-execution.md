# 阶段4D：受控下发与回读 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans task-by-task; do not use subagents in the 4GB WSL environment.

**Goal:** 为4C已确认且持锁的任务实现服务端默认模拟执行，并保留仅mock测试的真实下发/回读路径。

**Architecture:** 执行接口只接受锁归属当前任务的 `confirmed` 任务。服务端 `DEPLOY_SIMULATE_ONLY=true` 默认使请求在凭据读取前返回模拟结果；真实路径仅通过执行器mock测试下发、保存、回读顺序，任务停在 `deploying`。

**Tech Stack:** FastAPI、SQLAlchemy async、现有 NetmikoExecutor、pytest、Vue 3。

## Global Constraints

- 客户端不得传递或覆盖模拟开关；默认模拟。
- 不执行真实eNSP写入；真实路径只用mock测试。
- 仅允许 `confirmed` 且 `DeviceWriteLock.device_id == task.device_id`、`task_id == task.id` 的任务执行。
- 4D不进入 verifying/success/failed，不做差异、回滚、报告、锁释放或过期。
- 审计不得包含配置正文、回读正文、变量值或凭据；不提交、不push。

## Task 1: 服务端配置与安全拒绝

**Files:** `backend/core/config.py`, `backend/modules/deploy/service.py`, `backend/tests/test_api_full.py`

- [ ] 写失败测试：非confirmed任务、无锁或锁属于其他任务调用执行接口均返回409；请求体 `simulate:false` 不改变服务端默认模拟。
- [ ] 运行：`cd backend && pytest tests/test_api_full.py -k 'execute_rejects or simulate_override' -q`；预期失败。
- [ ] 增加 `deploy_simulate_only: bool = True` 服务端配置；执行服务加载任务和锁，先验证双锁归属，再将状态置为deploying。
- [ ] 重跑同一命令；预期通过。

## Task 2: 模拟执行与审计

**Files:** `backend/modules/deploy/service.py`, `backend/modules/deploy/router.py`, `backend/tests/test_api_full.py`

- [ ] 写失败测试：默认执行返回 `mode=simulated`，并用mock断言 `get_device_credentials`、`RetryEngine`、`NetmikoExecutor` 均未调用；审计不含配置正文。
- [ ] 运行：`cd backend && pytest tests/test_api_full.py -k 'simulate_execution or simulated_audit' -q`；预期失败。
- [ ] 在双锁检查后、任何凭据读取前实现模拟返回；写受限结果和 `deploy_task_executed` 审计，任务保持deploying。
- [ ] 重跑同一命令；预期通过。

## Task 3: 真实路径的mock顺序测试

**Files:** `backend/modules/deploy/service.py`, `backend/tests/test_deploy/test_deploy_transaction.py`

- [ ] 写失败测试：仅将服务端配置mock为 `deploy_simulate_only=False`，断言既有执行器依次 connect、send_config_set、save_config、send_command('display current-configuration')、disconnect；不得连接真实设备。
- [ ] 运行：`cd backend && pytest tests/test_deploy/test_deploy_transaction.py -k controlled_execution -q`；预期失败。
- [ ] 实现真实分支，捕获异常并写错误类别/受限结果；仍停在deploying，不回滚、不释放锁。
- [ ] 重跑同一命令；预期通过。

## Task 4: 前端模拟执行入口与验证

**Files:** `sim-frontend/src/api/deploy.ts`, `sim-frontend/src/views/deploy/DeployCenterView.vue`, `.claude/progress.md`

- [ ] 仅对confirmed任务显示“执行模拟”按钮，调用 `POST /deploy/tasks/{id}/execute`；不发送simulate字段、不调用transaction或设备接口。
- [ ] 后端定向回归：`cd backend && pytest tests/test_api_full.py tests/test_deploy/test_deploy_transaction.py -k 'execute or simulate or controlled_execution' -q`。
- [ ] 前端隔离构建：复制源码到`/tmp`、复用主工作区依赖并运行 `npm run build`。
- [ ] `git diff --check`及生产diff敏感信息扫描；更新progress，停止等待4D审计，不进入4E。
