# Agent B 任务清单：RAG Web UI 知识库开发

## 概述
Agent B负责独立开发RAG知识库服务，与仿真工作台主项目并行推进。

## 技术基础
- 基于开源项目：https://github.com/rag-web-ui/rag-web-ui
- 后端：FastAPI + SQLAlchemy + MySQL + MinIO
- 向量库：ChromaDB
- LLM：Ollama（与工作台共用）
- License：Apache-2.0

---

## 阶段1：部署与定制（第1-2周）

### 任务1.1：Fork并部署RAG Web UI
```bash
gh repo fork rag-web-ui/rag-web-ui --clone
cd rag-web-ui
cp .env.example .env
# 编辑.env配置LLM、MySQL、MinIO
docker compose up -d
# 验证：浏览器访问 http://localhost:3000
```
**工时：0.5天**

### 任务1.2：配置LLM为Ollama
- 编辑.env，设置LLM_PROVIDER=ollama
- 设置LLM_BASE_URL=http://host.docker.internal:11434
- 验证对话功能可用
**工时：0.5天**

### 任务1.3：配置MinIO存储
- 编辑.env，设置MinIO连接信息
- 与仿真工作台共用MinIO实例（不同bucket）
**工时：0.5天**

### 任务1.4：定制化改造
- 修改品牌名称为"IP运维知识库"
- 调整文档分块策略（针对VRP命令手册优化，块大小512 token）
- 配置Embedding模型（BAAI/bge-small-zh-v1.5）
**工时：1天**

---

## 阶段2：知识库建设（第2-4周）

### 任务2.1：创建知识库分类
| 知识库ID | 名称 | 说明 |
|----------|------|------|
| vrp-manual | VRP命令手册 | 华为VRP命令参考 |
| device-config | 设备配置指南 | 路由器/交换机配置 |
| hcip-training | HCIP培训资料 | HCIP-Datacom |
| hcie-training | HCIE培训资料 | HCIE-R&S |
| fault-cases | 故障案例库 | 常见故障排除 |
| rfc-docs | 协议文档 | OSPF/BGP/VLAN RFC |
**工时：0.5天**

### 任务2.2：收集华为官方文档
- VRP命令参考手册（PDF）
- NE40E配置指南（PDF）
- S6700配置指南（PDF）
- AR6000配置指南（PDF）
- 导入到 vrp-manual 和 device-config 知识库
**工时：1天**

### 任务2.3：收集HCIP/HCIE开源资料
```bash
gh search repos "HCIP" --sort stars --limit 10
gh search repos "HCIE" --sort stars --limit 10
gh search repos "华为认证 网络" --sort stars --limit 10
```
- 克隆优质开源仓库
- 整理为Markdown格式
- 导入到 hcip-training 和 hcie-training 知识库
**工时：2天**

### 任务2.4：整理故障案例库
- 从华为技术支持文档整理常见故障
- 从网络论坛收集典型故障案例
- 从HCIP/HCIE考试题中提取故障排除场景
- 导入到 fault-cases 知识库
**工时：1.5天**

### 任务2.5：整理协议文档
- 提取OSPF/BGP/VLAN/RIP等RFC关键章节
- 整理为易读的Markdown格式
- 导入到 rfc-docs 知识库
**工时：1天**

---

## 阶段3：API测试与集成准备（第4-5周）

### 任务3.1：OpenAPI接口测试
- 测试 /api/v1/chat 接口
- 测试 /api/v1/search 接口
- 测试 /api/v1/documents 接口
- 测试 API Key 认证
**工时：1天**

### 任务3.2：编写接口文档
- 记录所有API端点的请求/响应格式
- 编写Python调用示例
- 编写rag_client.py供工作台使用
**工时：0.5天**

### 任务3.3：端到端测试
- 上传华为VRP手册 → 向量化成功
- 问答"如何配置OSPF" → 返回正确答案+引用
- 搜索"VLAN配置" → 返回相关文档片段
- 性能测试：100次并发问答
**工时：1天**

### 任务3.4：输出集成接口
- 提供rag_client.py源码
- 提供API Key
- 提供Docker Compose配置片段
- 提供接口规范文档
**工时：0.5天**

---

## 阶段4：持续优化（第5周后）

### 任务4.1：知识库质量优化
- 根据仿真工作台的使用反馈优化检索
- 调整分块策略
- 补充缺失的知识文档

### 任务4.2：知识回写机制
- 配置仿真工作台的故障案例回写接口
- 配置配置审查的问题回写接口

---

## 总工时

| 阶段 | 工时 | 时间 |
|------|------|------|
| 阶段1：部署与定制 | 2.5天 | 第1-2周 |
| 阶段2：知识库建设 | 6天 | 第2-4周 |
| 阶段3：API测试与集成 | 3天 | 第4-5周 |
| 阶段4：持续优化 | 持续 | 第5周后 |
| **合计** | **11.5天** | **5周** |

---

## 交付物

1. RAG Web UI服务（Docker部署）
2. 6个知识库（含文档）
3. rag_client.py（供工作台调用）
4. API接口文档
5. Docker Compose配置片段
