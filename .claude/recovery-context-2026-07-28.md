# 2026-07-28 V6.0 恢复上下文

## 固定工作目录

`/home/cmcc/ip-sim-workbench/.worktrees/stage8-recovery`

分支：`recovery-20260719`。不得删除恢复工作树、Docker 卷/网络、`sim-frontend/node_modules.incomplete`；不得输出 `.env` 或运行环境文件中的凭据。

## 当前目标和范围

仅继续 V6.0 既有拓扑可视化的布局调整，不进入 V6.1：

- 拓扑页支持鼠标拖动节点，连线实时跟随。
- “保存草稿”只影响编辑页。
- “恢复已发布布局”回到首页当前布局。
- “发布到运维总览”后，首页下次进入或刷新读取已发布布局。
- 首页保持只读。
- v3 基线必须保持 21 台设备、35 条链路；不修改链路、设备数量或 eNSP。

已确认的设计：`docs/superpowers/specs/2026-07-28-topology-layout-publish-design.md`。

已确认的实施计划：`docs/superpowers/plans/2026-07-28-topology-layout-publish.md`。

方案的最小实现决定：复用已有 `system_config` 表，使用
`topology:{id}:layout:draft` 和 `topology:{id}:layout:published` 两个 JSON 键，不新建表、不做迁移、不加图形库。坐标为 `device_id -> {x, y}` 的 0..1 归一化值。

## 已完成的相关基线修正

- 运行库已更正为 `S-2 → 192.168.100.253`、`S-3 → 192.168.100.252`。
- 已验证运行拓扑仍为 21 台设备、35 条链路。
- `/mnt/d/ensp设备信息表.xlsx` 因 Windows 挂载权限无法写回；后续须在 Windows 中把“设备信息”工作表的旧 `S-5` 改为 `S-2`，并对应修正两个管理地址后才可重新导入。

## 实施暂停点

已创建 TDD 失败用例：`backend/tests/test_device/test_topology_layout.py`，覆盖：

1. 不允许把其他拓扑的设备 ID 保存为当前拓扑布局。
2. 保存草稿不会自动发布，发布后才有 `published_positions`。

尚未写入布局接口、存储服务、SVG 拖动或首页投射代码。

## 当前阻塞及恢复检查

当前 WSL 中最小 `aiosqlite.connect(':memory:')` 在连接阶段阻塞，导致所有依赖 `backend/tests/conftest.py` 的 SQLite `test_engine` 的 API 测试无法启动。该问题已复现到项目外最小探针；内存、磁盘、文件句柄均正常，因此不是拓扑数据或本机容量问题。

重启 WSL 后先运行以下无凭据检查：

```bash
python3 -u /tmp/aiosqlite_probe.py
```

预期输出：

```text
connect
connected
```

若 `/tmp/aiosqlite_probe.py` 因重启丢失，先用等价的最小 Python aiosqlite 内存连接探针；不得直接跳过 TDD。

探针恢复后，按顺序继续：

```bash
PYTHONPATH=backend python3 -m pytest backend/tests/test_device/test_topology_layout.py -q
```

预期先失败，原因是布局路由尚不存在；随后严格按实施计划的 Task 1 进行红绿测试，再依次完成 Task 2 至 Task 4。

## 必读文件顺序

1. `.claude/progress.md`
2. 本文件
3. `docs/V6.0测试执行与验收步骤.md`
4. 根目录 `AGENTS.md` 指定 P0–P4 文档
5. 上述设计说明和实施计划

启动前执行只读：`git status --short`、`git diff --check`。代码发现优先使用 codebase-memory-mcp，并在必要时刷新索引。对后续非平凡改动使用 TDD；遇到环境故障使用系统化排查；宣称完成前使用验证流程。
