# IP仿真运维管理工作台 - API文档

## 基础信息

- **Base URL**: `http://localhost:8000/api/v1`
- **认证方式**: Bearer Token (JWT)
- **Content-Type**: `application/json`

## 认证接口

### POST /auth/login

用户登录获取Token。

**请求体**:
```json
{
  "username": "admin",
  "password": "password"
}
```

**响应**:
```json
{
  "access_token": "eyJ...",
  "token_type": "bearer",
  "user": { "id": 1, "username": "admin", "role": "admin" }
}
```

> 速率限制：5次/分钟/IP

### POST /auth/users

创建新用户（需管理员权限）。

### GET /auth/me

获取当前用户信息。

### PUT /auth/password

修改密码。

## 设备管理

### GET /devices

获取设备列表。

### POST /devices

创建设备。

### GET /devices/{id}

获取设备详情。

### PUT /devices/{id}

更新设备信息。

### DELETE /devices/{id}

删除设备（需管理员权限）。

## 拓扑管理

### GET /topology/discover

触发拓扑发现。

### GET /topology

获取拓扑数据。

## WebSSH

### WS /ws/ssh/{device_id}

WebSocket SSH连接。

## AI助手

### POST /ai/generate-cli

自然语言生成CLI命令。

### POST /ai/review-config

配置审查。

### POST /ai/ask

知识库问答。

### GET /ai/knowledge/health

知识库健康检查。

### POST /ai/stream

流式响应。

### POST /ai/generate-and-validate

生成并校验配置。

### GET /ai/logs

查询AI交互日志。

### POST /ai/logs/{id}/feedback

设置日志反馈。

### POST /ai/report

AI报告助手。

### POST /ai/coach

AI实训教练。

## 知识库

### POST /ai/knowledge/upload

上传文档到知识库。

**限制**:
- 单文件最大 10MB
- 单次最多 20 个文档
- 支持 `pdf`、`txt`、`md`、`docx`、`csv`、`json`、`xlsx`、`xls`、`pptx`、`png`、`jpg`、`jpeg`

### GET /ai/knowledge/documents

列出知识库文档。

### DELETE /ai/knowledge/documents/{doc_id}

删除知识库文档。

### POST /ai/knowledge/search

语义检索知识库。

## 配置下发

### POST /deploy

创建配置下发任务。

### POST /deploy/transaction

事务性配置下发（批量+自动回滚）。

### POST /deploy/transaction/stream

SSE推送下发进度。

### GET /deploy/tasks

获取下发任务列表。

### GET /deploy/tasks/{id}

获取任务详情。

### POST /deploy/tasks/{id}/verify

验证下发结果。

### POST /deploy/tasks/verify-batch

批量验证。

### POST /deploy/validate

校验VRP配置语法。

## 配置模板

### POST /config-templates

创建配置模板。

### GET /config-templates

获取模板列表。

### POST /config-templates/render

渲染模板。

### POST /config-templates/validate

校验模板语法。

## 配置版本

### GET /config-versions

获取配置版本列表。

### GET /config-versions/compare?version1=1&version2=2

对比两个配置版本。

### POST /config-versions/{id}/rollback

回滚到指定版本。

## 监控

### GET /monitor/metrics

获取监控指标数据。

### POST /monitor/collect

触发指标采集。

### GET /monitor/stats

获取监控统计。

### GET /monitor/stream

SSE实时监控流。

## 告警

### GET /alarms

获取告警列表。

### POST /alarms/{id}/acknowledge

确认告警。

### POST /alarms/{id}/close

关闭告警。

## 实训

### GET /training/labs

获取实训实验室列表。

### POST /training/labs

创建实训实验室。

### GET /training/labs/{id}

获取实验室详情。

### PUT /training/labs/{id}

更新实验室。

### DELETE /training/labs/{id}

删除实验室。

### POST /training/sessions

启动实训会话。

### GET /training/sessions/{id}

获取会话详情。

### POST /training/sessions/{id}/complete

完成实训会话。

### GET /training/sessions/{id}/hint

生成训练提示。

### GET /training/sessions/{id}/report

生成训练复盘报告。

### POST /training/sessions/{id}/inject

注入故障。

### POST /training/faults/{id}/resolve

解决故障。

### POST /training/sessions/{id}/score

评分。

### POST /training/sandbox/start

启动沙箱模式。

### POST /training/sessions/{id}/log

记录操作日志。

### GET /training/sessions/{id}/logs

获取操作日志。

### GET /training/sessions/{id}/logs/jsonl

导出JSONL日志。

## 系统管理

### GET /system/info

获取系统信息（版本、状态、统计）。

**响应**:
```json
{
  "app_name": "IP仿真运维管理工作站",
  "app_version": "1.0.0",
  "python_version": "3.12.3",
  "database_status": "healthy",
  "llm_status": "healthy",
  "llm_provider": "ollama",
  "llm_model": "qwen2.5:7b",
  "device_count": 10,
  "user_count": 2,
  "uptime_seconds": 3600.5,
  "log_level": "INFO",
  "fernet_configured": true,
  "jwt_configured": true
}
```

### GET /system/config

获取系统配置列表。

### GET /system/config/{key}

获取单个配置项。

### POST /system/config

创建配置项（需管理员）。

**请求体**:
```json
{
  "config_key": "app.maintenance_mode",
  "config_value": "false",
  "description": "维护模式开关"
}
```

### PUT /system/config/{key}

更新配置项（需管理员）。

### DELETE /system/config/{key}

删除配置项（需管理员）。

### GET /system/audit-logs

查询审计日志。

创建、更新、删除系统配置都会写入审计日志。

**查询参数**:
- `page` (int): 页码，默认1
- `page_size` (int): 每页条数，默认20，最大100
- `module` (string): 模块筛选（auth/device/deploy/monitor/ai/training）
- `user_id` (int): 用户ID筛选

**响应**:
```json
{
  "items": [
    {
      "id": 1,
      "user_id": 1,
      "username": "admin",
      "module": "deploy",
      "action": "create_deploy",
      "resource_type": "deploy_task",
      "resource_id": "42",
      "detail": "...",
      "ip_address": "192.168.1.100",
      "result": "success",
      "created_at": "2026-06-15T10:00:00Z"
    }
  ],
  "total": 100,
  "page": 1,
  "page_size": 20
}
```

### GET /system/logs

获取日志文件列表（需管理员）。

### GET /system/logs/{filename}

读取日志文件内容（需管理员）。

**查询参数**:
- `tail` (int): 返回最后N行，默认200，最大5000

### GET /system/tasks

获取后台任务列表。

### GET /system/tasks/{id}

获取任务详情。

### POST /system/health

健康检查（需认证）。

## 通用说明

### 错误响应格式

```json
{
  "detail": "错误描述"
}
```

### HTTP状态码

| 状态码 | 说明 |
|--------|------|
| 200 | 成功 |
| 400 | 请求参数错误 |
| 401 | 未认证 |
| 403 | 权限不足 |
| 404 | 资源不存在 |
| 409 | 资源冲突 |
| 422 | 数据验证失败 |
| 429 | 请求过于频繁 |
| 500 | 服务器内部错误 |

### 分页参数

支持分页的接口使用以下参数：
- `page`: 页码（从1开始）
- `page_size`: 每页条数（默认20）
