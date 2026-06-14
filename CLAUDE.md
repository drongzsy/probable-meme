# IP仿真运维管理工作台

## 项目路径
D:\IP仿真工作台项目

## 技术栈
- 前端：Vue 3 + Vite + Element Plus + AntV G6 + ECharts + Monaco Editor + Xterm.js
- 后端：FastAPI + SQLAlchemy + APScheduler + Netmiko + Paramiko + httpx
- 数据库：MySQL 8.0 + MinIO
- AI/LLM：Ollama / OpenAI兼容API + sentence-transformers
- 知识库：RAG Web UI（独立Docker服务，OpenAPI接口）
- 监控采集：SSH采集（替代SNMP，因eNSP WEAKEA限制）

## 设备管理方式
- eNSP REST API不可用，全部通过SSH管理设备
- SimAdapter适配层以SSHAdapter为主实现
- 监控采集使用SSH命令（display cpu-usage/memory-usage/interface brief）
- 管理子网：192.168.100.0/24
- 交换机密码：__REDACTED_DEVICE_PASSWORD__
- 路由器密码：__REDACTED_DEVICE_PASSWORD__
- 用户名：Rfvbgt#123

## 知识库架构：双层架构（方案B）
- RAG Web UI独立部署，负责文档管理、向量化、语义检索
- 仿真工作台通过API调用知识库（rag_client.py）
- 知识库可被所有IP运维智能体复用

## 双Agent并行开发
- Agent A：仿真工作台主项目
- Agent B：RAG Web UI知识库（并行）

## 关键设计决策
- 设备管理全部通过SSH（eNSP API不可用）
- 监控采集使用SSH命令（SNMP受WEAKEA限制）
- 知识库双层架构（RAG Web UI独立 + 工作台API调用）
- LLM降级策略（不可用时切换RAG+静态模板）
- 契约驱动：后端先输出Swagger，前端基于Mock并行
