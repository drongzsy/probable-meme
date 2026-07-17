# V6.0 阶段4恢复上下文

## 当前状态

- 分支/worktree：`stage4a-vrp-risk`。
- 阶段4A、4B、4C代码与既有审计均已完成。
- 阶段4D代码已完成待最终验证：服务端默认模拟、当前任务双锁检查、模拟执行、mock真实执行顺序、脱敏执行审计和前端“执行模拟”入口。
- 4D曾有定向证据：`6 passed, 76 deselected, 18 warnings`；前端隔离构建通过（1775 modules，1m46s）。

## 受控执行授权

- 脱敏授权记录：`.claude/stage4-execution-authorization.md`。
- 唯一设备范围：`topology_id=1`、`version=3`、`topology_version.id=5`；设备39（S-3，192.168.100.253）。
- 数据库迁移不允许；本地 commit允许；push不允许。
- 真实eNSP写入仅在测试、配置摘要、任务状态、写锁归属、设备/基线预检全部通过后才允许。

## 当前阻塞

受限运行环境中，测试夹具的内存 SQLite 初始化在 `Base.metadata.create_all` 内被 aiosqlite worker 阻塞。工作tree、`/tmp`副本和主工作区虚拟环境均出现超时；该问题尚未进入4D业务代码或真实MySQL/eNSP。按授权停止条件，真实设备写入、4E和阶段4收口均暂停。

## 恢复顺序

1. 在可用WSL环境运行单用例探针：

   ```bash
   cd "/mnt/d/IP仿真工作台项目/.worktrees/stage4a-vrp-risk/backend"
   mkdir -p /tmp/stage4d-logs
   LOG_DIR=/tmp/stage4d-logs PYTEST_ADDOPTS='-p no:cacheprovider' \
   /mnt/d/IP仿真工作台项目/backend/.venv/bin/python -m pytest \
   tests/test_api_full.py::TestDeploy::test_execute_rejects_non_confirmed_task -vv -s
   ```

2. 探针通过后运行4D定向回归：

   ```bash
   LOG_DIR=/tmp/stage4d-logs PYTEST_ADDOPTS='-p no:cacheprovider' \
   /mnt/d/IP仿真工作台项目/backend/.venv/bin/python -m pytest tests/test_api_full.py \
   -k 'execute_rejects or simulate_override or simulate_execution or simulated_audit or controlled_real_execution' -q
   ```

3. 重新运行4D安全扫描、`git diff --check`，再进入4E设计、TDD实现、验证和自审计。
4. 未通过所有测试门槛前，不执行真实eNSP写入、迁移或push。
