# V6.0 阶段4D：受控下发与回读设计

## 范围

4D为4C已确认任务实现受控执行代码路径：默认模拟执行；在后续单独用户授权前，绝不执行真实eNSP写入。4D不做差异判定、回滚、报告、锁过期或释放治理，状态机在 `deploying` 记录结果后停止，不进入 `verifying`。

## 服务端执行开关

- 新增服务端配置 `DEPLOY_SIMULATE_ONLY=true`，默认值为真。
- 客户端请求体、查询参数和前端均不得传递或覆盖该开关。
- 当开关为真，只允许模拟路径；真实执行路径不可达。
- 将来仅在4D实施完成、独立审计通过且用户单独明确授权真实eNSP写入后，才可在受控环境将开关设为假并运行真实验证。

## 准入与锁归属

执行接口只接受 `confirmed` 任务。它必须读取 `DeviceWriteLock` 并同时满足：

```text
lock.device_id == task.device_id
lock.task_id == task.id
```

任一条件不满足返回409，不读取凭据、不连接设备、不改变任务状态。任何其他任务持有的设备锁都不能作为本任务的执行许可。

## 共同状态机

```text
confirmed + 当前任务写锁
  → deploying
  → 模拟：写入模拟结果，停止于 deploying
  → 真实授权：Netmiko下发、保存、running-config回读，写入结果，停止于 deploying
```

- 执行开始和结果均写审计，审计只含任务ID、设备ID、模式、结果和错误类别；不含配置正文、回读正文或凭据。
- 4D不把任务置为 `verifying`、`success`、`failed` 或回滚状态；4E接管差异、结果判定、回滚、报告及锁释放策略。

## 模拟路径

模拟路径在锁归属检查后直接生成结构化结果，例如 `{"mode":"simulated","steps":["validate confirmed task","would send config","would read running-config"]}`，写入任务结果和审计后返回。

模拟路径必须在任何 `DeviceService.get_device_credentials()`、`RetryEngine` 或 `NetmikoExecutor` 调用前返回；测试须断言三者均未调用。

## 真实路径

仅当服务端开关关闭且后续用户另行授权运行时：

1. 获取任务设备和凭据；
2. 使用既有 Netmiko 执行器连接、下发配置、保存配置；
3. 通过同一连接读取 `display current-configuration`；
4. 仅保存受限执行摘要、错误类别和回读文本到既有任务字段，停止于 `deploying`。

连接、命令和回读异常必须记录明确错误类别，但4D不回滚、不比较差异、不释放锁。

## 最小测试

1. 非 `confirmed` 任务或锁不属于当前任务返回409，且不读凭据。
2. 默认模拟模式返回模拟结果，断言不调用凭据服务、RetryEngine或Netmiko执行器。
3. 服务端模拟开关不接受客户端覆盖字段。
4. 真实路径以执行器mock验证下发、保存和回读顺序；不连接真实eNSP。
5. 模拟和真实路径的审计detail均不含配置正文、回读正文或凭据。

## 明确排除

- 不执行真实eNSP写入；该操作需要4D实施后的单独用户确认。
- 不实现4E差异、回滚、报告、锁释放或过期。
- 不进入阶段5、V6.1、AnythingLLM/KnowledgeProvider。
