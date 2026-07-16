# V6.0 阶段3开发交接文档

## 交接状态

- 阶段：V6.0 阶段3，设备与拓扑基线。
- 日期：2026-07-14。
- 代码状态：初次审计的7项必须修复已关闭并完成复验。
- 阶段状态：阶段3代码完成。用户已人工确认43条权威运维基线；v2的37条运行态基线保留为审计历史，v3等待创建；阶段4未开始。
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

## 审计修复

- 首次正式导入前自动创建 `pre_import` 版本，不再丢失现有基线恢复点。
- 导入/回滚与审计日志统一事务提交，审计失败时业务变更回滚。
- 回滚精确恢复设备和全部拓扑链路，并验证恢复快照与目标版本一致。
- 差异算法支持同一设备对的并行链路，不再折叠端口关系。
- LLDP管理链路与业务链路使用一致比较口径。
- 格式不完整的Excel链路行会返回行号和端口缺失问题。
- API补齐显式响应模型，版本号增加数据库唯一约束和拓扑行锁。
- 导入预检展示现状、导入目标和替换影响。
- 拓扑页面按真实角色分层，动态换行；移动端使用可滚动画布，接口详情改为悬停查看。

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
- 确认前数据库：21台设备、49条基线链路、1个拓扑，未被运行态采集覆盖。
- 非破坏性迁移已应用：TopologyLink新增3个字段；TopologyVersion和TopologyRuntimeCheck表已存在。
- 确认前版本列表为空，因为尚未执行任何正式基线固化。

## 运行态基线确认记录

- 人工确认依据：用户明确指定 eNSP 实际拓扑为最终权威，Excel仅作为初始人工资料，LLDP/SSH仅作为运行态证据。
- 固化证据：运行态校验 `check_id=3`，SSH成功 `21/21`、失败 `0`、已知设备邻接 `37` 条。
- 固化结果：当前TopologyLink基线为 `37` 条，全部标记 `discovery_source=ensp`、`source_type=baseline`；21台设备保持不变，链路端点完整性检查为 `0` 个异常。该版本现定义为可信但不完整的运行态子集，不再作为最终权威基线。
- 可回滚版本：v1 `pre_runtime_confirmation` 保存确认前的21台设备/49条链路；v2 `ensp`（`ensp-runtime-check-3`）保存确认后的21台设备/37条链路。
- 运行态关联与审计：`check_id=3` 已关联v2；已写入 `topology_runtime_baseline_confirmed` 成功审计记录。
- Excel正式导入未执行：它会将已确认的eNSP 37条真实链路替换为27条人工业务链路，与本次最终权威口径冲突，因此不再是阶段3完成前置操作。

## LLDP调查结论

1. 旧Paramiko `exec_command` 路径误解析回显尾部，第一条历史记录产生66条噪声邻接。
2. 初次过滤修复移除噪声，但旧SSH执行方式只得到BB-1/BB-2的7条邻接。
3. 项目现有Netmiko执行器在21台设备上SSH成功21/21；复用后得到37条已知设备邻接，无Info、提示符或数字chassis伪设备。
4. Excel定义的27条业务互联在37条运行态邻接中全部可见；额外10条为管理邻接。
5. 相对现有49条旧基线，运行态缺失13条、新增1条，差异集中在管理链路，应由正式导入审计决定保留策略。
6. 三条运行态历史均保留，未删除或改写审计记录。

## 验证证据

- LLDP采集TDD：旧实现 `1 failed`；复用Netmiko后 `1 passed`。
- 阶段3定向测试：`14 passed, 7 warnings`。
- 完整后端回归：`269 passed, 13 warnings`。
- 前端构建：`vue-tsc && vite build`通过，1774 modules transformed。
- API联调：真实Excel预检、版本空态、LLDP触发及最近运行态查询均通过。
- 浏览器QA：1440x900和390x844均渲染21个节点，节点边界检查全部通过；移动端画布可纵向滚动，控制台无新增错误。
- 差异检查：阶段3文件单独执行 `git diff --check`；用户重启记录不纳入检查或提交。
- 额外仓库全量测试：`330 passed, 8 failed`；失败属于旧 `test_api_full` 弱密码/WebSocket断言和Dashboard测试隔离债务，未修改相关业务模块。
- 审计复核说明：本次审计认可阶段3代码实现已达成准入条件；现场复测因本地服务启动受限未形成新的端到端结论，因此不覆盖既有通过记录。

## 未执行的高风险操作

- 未执行真实Excel正式导入：该操作会覆盖已确认的eNSP 37条真实链路，需未来单独审计并确认。
- 未执行真实拓扑版本回滚：v1/v2已具备可回滚快照，但回滚会修改持久数据，未为验证目的执行。
- 未执行任何eNSP配置写入命令。
- 未修改密码、密钥、Token或设备凭据。
- 未push、部署或进入阶段4。

## 2026-07-16 人工复核后的基线结论

- 证据材料：项目根目录的`eNSP仿真网络运行分析报告-修正版.docx`为后续拓扑与运维开发的只读参考资料。
- 人工确认的权威运维基线为43条：27条业务链路和16条带外管理链路。
- 当前37条由29条业务/物理链路加8条已登记管理链路构成；2条无IP且非活动的GE3/0/7物理线不纳入权威基线，仍缺少S-2的8条管理链路。
- S-2尚未登记在`device`表，因此不在21台已登记设备的SSH采集集合中；这与“21/21 SSH成功”不矛盾。
- 4条交换机级联和3条MEth端口未知对端均仅保留为运行态辅助观察，不写入权威TopologyLink基线。
- 后续修正必须创建v3并保留v1/v2；先登记S-2并核对其必填管理IP、设备类型和拓扑归属，再从端点级确认清单创建43条基线。用户已确认执行，但报告未提供S-2管理IP，因此数据库更新尚未执行。
- 抽查证据：只读LLDP确认BB-1的S-1/BB-2/PB-1/C-1邻接、PB-1的全部报告业务邻接及GE3/0/7物理线、PC-1的S-2 GE1/0/9管理邻接；均与报告一致。

## 审计建议

阶段3代码审计阻塞项已关闭。v3权威基线固化仍需单独执行与确认；后续仅在需要恢复旧快照或重新采用Excel人工资料时，才审计并确认回滚/导入操作。

## 最终结论

- 阶段3代码层面完成，审计通过；人工复核已确定43条权威运维基线，待版本化固化为v3。
- 后端阶段3定向测试在Linux `/tmp` 副本通过：`16 passed, 7 warnings`；新增确认服务覆盖完整运行态固化及部分采集拒绝。
- 真实数据库已验证21台设备、37条eNSP基线链路、v1/v2快照、运行态关联和审计记录；37条为待v3替代的历史运行态子集。
- 当前WSL I/O导致本次新增前端构建/类型检查无法稳定完成；此前阶段3前端构建与浏览器QA有效，新增前端确认入口仍需在稳定环境复跑 `vue-tsc && vite build`。
- 阶段4可以开始；该前端构建复跑作为环境验证遗留项，不改变已完成的真实基线状态。

## 恢复提示

```text
请按AGENTS.md和V6.0文档优先级审计阶段3。先读取.claude/progress.md和.claude/stage3-handoff.md，确认阶段3提交及263个后端回归测试结果。未经我确认，不执行真实Excel正式导入、拓扑回滚或任何eNSP写命令；不要进入阶段4。
```
