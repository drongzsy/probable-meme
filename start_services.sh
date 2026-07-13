#!/bin/bash
# 仿真工作台Docker服务启动脚本
# 用法: bash start_services.sh

echo "=== 步骤1: 检查Docker状态 ==="
docker info > /dev/null 2>&1 && echo "Docker运行中" || { echo "Docker未启动，请先: sudo service docker restart"; exit 1; }

WORKBENCH_DIR="${WORKBENCH_DIR:-/mnt/d/IP仿真工作台项目}"
RAG_DIR="${RAG_DIR:-/mnt/d/rag-web-ui}"

load_workbench_env() {
  if [ -f "$WORKBENCH_DIR/.env" ]; then
    set -a
    # shellcheck disable=SC1091
    . "$WORKBENCH_DIR/.env"
    set +a
  fi
}

echo ""
echo "=== 步骤2: 拉取缺失镜像 ==="
echo "拉取mysql:8.0..."
docker pull mysql:8.0 && echo "mysql OK" || echo "mysql拉取失败，检查网络"

echo "拉取nginx:1.25-alpine..."
docker pull nginx:1.25-alpine && echo "nginx OK" || echo "nginx拉取失败，检查网络"

echo ""
echo "=== 步骤3: 启动RAG知识库 ==="
cd "$RAG_DIR" && docker-compose up -d
sleep 10
echo "RAG状态:"
docker ps --format "{{.Names}}\t{{.Status}}" | grep rag

echo ""
echo "=== 步骤4: 修改仿真工作台MinIO端口（避免与RAG冲突）==="
cd "$WORKBENCH_DIR"
# 备份原文件
cp docker-compose.yml docker-compose.yml.bak
# 修改MinIO端口: 9000->9002, 9001->9003
sed -i 's/"9000:9000"/"9002:9000"/' docker-compose.yml
sed -i 's/"9001:9001"/"9003:9001"/' docker-compose.yml
echo "MinIO端口已改为9002/9003"

echo ""
echo "=== 步骤5: 启动仿真工作台 ==="
cd "$WORKBENCH_DIR" && docker-compose up -d
sleep 15
echo "仿真工作台状态:"
docker ps --format "{{.Names}}\t{{.Status}}" | grep sim

echo ""
echo "=== 步骤6: 验证服务 ==="
load_workbench_env
echo "检查MySQL..."
MYSQL_PWD="${MYSQL_PASSWORD:-}" mysql -h 127.0.0.1 -P "${MYSQL_PORT:-3307}" -u "${MYSQL_USER:-sim_admin}" -e "SELECT 1" 2>/dev/null && echo "MySQL OK" || echo "MySQL未就绪"

echo "检查后端..."
curl -s -o /dev/null -w "HTTP %{http_code}" http://localhost:8000/api/v1/health 2>/dev/null || echo "后端未就绪"

echo "检查RAG..."
curl -s -o /dev/null -w "HTTP %{http_code}" "${RAG_BASE_URL:-http://localhost:80}" 2>/dev/null || echo "RAG未就绪"

echo ""
echo "=== 完成 ==="
docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}" | grep -v CONTAINER
