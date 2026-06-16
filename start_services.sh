#!/bin/bash
# 仿真工作台Docker服务启动脚本
# 用法: bash start_services.sh

echo "=== 步骤1: 检查Docker状态 ==="
docker info > /dev/null 2>&1 && echo "Docker运行中" || { echo "Docker未启动，请先: sudo service docker restart"; exit 1; }

echo ""
echo "=== 步骤2: 拉取缺失镜像 ==="
echo "拉取mysql:8.0..."
docker pull mysql:8.0 && echo "mysql OK" || echo "mysql拉取失败，检查网络"

echo "拉取nginx:1.25-alpine..."
docker pull nginx:1.25-alpine && echo "nginx OK" || echo "nginx拉取失败，检查网络"

echo ""
echo "=== 步骤3: 启动RAG知识库 ==="
cd /mnt/d/rag-web-ui && docker-compose up -d
sleep 10
echo "RAG状态:"
docker ps --format "{{.Names}}\t{{.Status}}" | grep rag

echo ""
echo "=== 步骤4: 修改仿真工作台MinIO端口（避免与RAG冲突）==="
cd /mnt/d/IP仿真工作台项目
# 备份原文件
cp docker-compose.yml docker-compose.yml.bak
# 修改MinIO端口: 9000->9002, 9001->9003
sed -i 's/"9000:9000"/"9002:9000"/' docker-compose.yml
sed -i 's/"9001:9001"/"9003:9001"/' docker-compose.yml
echo "MinIO端口已改为9002/9003"

echo ""
echo "=== 步骤5: 启动仿真工作台 ==="
cd /mnt/d/IP仿真工作台项目 && docker-compose up -d
sleep 15
echo "仿真工作台状态:"
docker ps --format "{{.Names}}\t{{.Status}}" | grep sim

echo ""
echo "=== 步骤6: 验证服务 ==="
echo "检查MySQL..."
mysql -h 127.0.0.1 -P 3307 -u sim_admin -p'SimMySQL@2026' -e "SELECT 1" 2>/dev/null && echo "MySQL OK" || echo "MySQL未就绪"

echo "检查后端..."
curl -s -o /dev/null -w "HTTP %{http_code}" http://localhost:8000/api/v1/health 2>/dev/null || echo "后端未就绪"

echo "检查RAG..."
curl -s -o /dev/null -w "HTTP %{http_code}" http://localhost:80/api/auth/token -X POST -d "username=admin&password=__REDACTED_RAG_PASSWORD__" 2>/dev/null || echo "RAG未就绪"

echo ""
echo "=== 完成 ==="
docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}" | grep -v CONTAINER
