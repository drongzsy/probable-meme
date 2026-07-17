# V6.0 阶段4E：回读、差异、回滚与报告设计

## 范围

完成阶段4的4.6-4.9：对4D已执行任务回读结果进行差异判定、失败回滚、释放写锁并生成脱敏验证报告。复用既有`DeployTask`和`ConfigVersion`字段；不新增表、迁移、依赖或路由，不进入阶段5/V6.1/AnythingLLM/KnowledgeProvider。

## 状态与数据

- 仅`deploying`且锁归属当前任务的任务可进入验证。
- 真实执行路径把回读正文仅写入既有`result_output`；审计和报告不含正文、变量值或凭据。
- 4E使用`ConfigVerifier._compare_config()`比较任务配置和回读文本：一致则`success`、`verified=True`；不一致则写`verify_diff`并进入受控回滚。
- 模拟执行没有设备回读：报告明确`mode=simulated`、`verification=not_performed`，保持`deploying`，不伪造成功、差异或回滚。

## 失败与回滚

- 只对真实执行且已有`backup_config`的差异/回读失败任务调用既有执行器回滚；调用前再次核验白名单、任务状态和当前任务写锁。
- 真实设备动作还必须同时匹配授权基线：`device.id=39`、`topology_id=1`、`mgmt_ip=192.168.100.253`以及`topology_version.id=5/version=3`。默认模拟模式不读取凭据或连接设备。
- 回滚成功写`rollback_output`、状态`rolled_back`；回滚失败写错误类别、状态`failed`。两种终态均释放当前任务的锁。
- 无备份、白名单/锁不匹配、连接或回读异常均不执行设备写入；记录脱敏错误并保持锁，交由人工处置。

## 报告与审计

- 报告返回任务/设备ID、模式、步骤、结果、风险等级、差异摘要和回滚结论；不返回配置正文、回读正文、密码或Token。
- 验证、回滚和锁释放分别写审计，仅记录ID、模式、结果和错误类别。
- 旧的`/deploy/transaction`、`/deploy/transaction/stream`和`/config-versions/{id}/rollback`在阶段4内返回409，不能绕过确认、写锁、白名单和服务端模拟开关。

## 最小测试

1. 只有当前任务写锁的`deploying`真实任务可以验证。
2. 一致回读标记成功、保存版本并释放锁。
3. 差异且有备份时仅mock验证回滚、标记`rolled_back`并释放锁。
4. 无备份或锁不匹配时不调用凭据/执行器，保留锁并返回409。
5. 模拟任务报告明确未验证，且不调用凭据、执行器或回滚。
6. 报告和审计不含配置/回读正文或凭据。
