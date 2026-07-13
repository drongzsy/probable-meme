# V6.0 阶段3开发交接文档

## 交接状态

- 阶段：V6.0 阶段3，设备与拓扑基线。
- 日期：2026-07-14。
- 代码状态：开发和可安全执行的验证已完成。
- 阶段状态：等待用户审计真实Excel正式导入；阶段4未开始。
- Git基线：阶段2最终提交 `61e581f`。

## 完成范围

- 使用 openpyxl 解析设备、互联关系、端口和互联地址。
- 导入预检覆盖必填字段、重复设备/IP、端口缺失、链路不完整和数据库IP冲突。
- Device按设备名更新或创建，敏感列不进入模型、快照、日志或响应。
- TopologyLink支持 `source_type`、`source_ip`、`target_ip`，保留 `discovery_source`。
- TopologyVersion支持批次、版本、差异和确认回滚。
- TopologyRuntimeCheck独立保存LLDP运行态结果，不修改人工基线。
- 拓扑页面展示基线、运行态状态、差异高亮、Excel预检和版本记录。
- 只读命令按设备类型/型号选择，不包含配置写入命令。

## 主要文件

- `backend/modules/device/topology_import.py`：Excel解析、校验、拓扑差异和接口别名规范化。
- `backend/modules/device/baseline_service.py`：预检、导入、版本、差异和回滚服务。
- `backend/modules/device/lldp_parser.py`：LLDP brief解析、接口校验和邻接去重。
- `backend/modules/device/readonly_commands.py`：设备类型/型号只读命令矩阵。
- `backend/modules/device/service.py`：Netmiko运行态采集及独立校验记录。
- `backend/modules/device/models.py`、`schemas.py`、`router.py`：数据模型和API契约。
- `init-sql/02-stage3-topology.sql`：阶段3新增字段和表。
- `backend/tests/test_device/test_topology_baseline.py`：阶段3回归测试。
- `sim-frontend/src/api/device.ts`、`sim-frontend/src/views/device/TopologyView.vue`：前端契约和拓扑页。

## API摘要

- `POST /api/v1/topologies/{id}/imports/validate`：Excel只读预检。
- `POST /api/v1/topologies/{id}/imports?confirm=true`：确认后正式导入。
- `GET /api/v1/topologies/{id}/versions`：版本列表。
- `GET /api/v1/topologies/{id}/versions/{version}/diff`：版本差异。
- `POST /api/v1/topologies/{id}/versions/{version}/rollback?confirm=true`：确认回滚。
- `POST /api/v1/topologies/{id}/discover`：LLDP只读运行态校验，不导入链路。
- `GET /api/v1/topologies/{id}/runtime-checks/latest`：最近运行态校验。

## 真实数据验证

- Excel预检：21台设备、27条互联关系、27条互联地址、0个问题。
- 敏感列：账号、密码、串口密码均被忽略。
- 数据库：21台设备、49条基线链路、1个拓扑，未被运行态采集覆盖。
- 非破坏性迁移已应用：TopologyLink新增3个字段；TopologyVersion和TopologyRuntimeCheck表已存在。
- 版本列表当前为空，因为没有执行真实Excel正式导入。

## LLDP调查结论

1. 旧Paramiko `exec_command` 路径误解析回显尾部，第一条历史记录产生66条噪声邻接。
2. 初次过滤修复移除噪声，但旧SSH执行方式只得到BB-1/BB-2的7条邻接。
3. 项目现有Netmiko执行器在21台设备上SSH成功21/21；复用后得到37条已知设备邻接，无Info、提示符或数字chassis伪设备。
4. Excel定义的27条业务互联在37条运行态邻接中全部可见；额外10条为管理邻接。
5. 相对现有49条旧基线，运行态缺失13条、新增1条，差异集中在管理链路，应由正式导入审计决定保留策略。
6. 三条运行态历史均保留，未删除或改写审计记录。

## 验证证据

- LLDP采集TDD：旧实现 `1 failed`；复用Netmiko后 `1 passed`。
- 阶段3定向测试：`8 passed, 7 warnings`。
- 完整后端回归：`263 passed, 13 warnings`。
- 前端构建：`vue-tsc && vite build`通过，1774 modules transformed。
- API联调：真实Excel预检、版本空态、LLDP触发及最近运行态查询均通过。
- 浏览器QA：1440x900和375x812无横向溢出，拓扑非空、差异状态和版本空态正常，控制台无错误。
- 差异检查：阶段3文件单独执行 `git diff --check`；用户重启记录不纳入检查或提交。

## 未执行的高风险操作

- 未执行真实Excel正式导入：该操作会把现有49条持久链路替换为27条Excel业务链路。
- 未执行真实拓扑版本回滚：当前真实库没有导入版本，且回滚会修改持久数据。
- 未执行任何eNSP配置写入命令。
- 未修改密码、密钥、Token或设备凭据。
- 未push、部署或进入阶段4。

## 审计建议

阶段3代码可以审计。正式阶段验收仍需用户确认以下操作窗口：

1. 明确27条Excel业务链路与管理链路的持久化策略。
2. 备份现有49条TopologyLink。
3. 执行一次确认导入并核验21台设备、27条业务链路和互联地址。
4. 验证版本差异及一次受控回滚后，再决定是否进入阶段4。

## 恢复提示

```text
请按AGENTS.md和V6.0文档优先级审计阶段3。先读取.claude/progress.md和.claude/stage3-handoff.md，确认阶段3提交及263个后端回归测试结果。未经我确认，不执行真实Excel正式导入、拓扑回滚或任何eNSP写命令；不要进入阶段4。
```
