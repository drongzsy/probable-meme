#!/bin/bash
# Ollama启动脚本（D盘存储）

echo "=== 启动Ollama服务 ==="

# 停止旧容器
docker stop sim-ollama 2>/dev/null
docker rm sim-ollama 2>/dev/null

# 启动Ollama容器（模型存储在D盘）
docker run -d \
  --name sim-ollama \
  -v /mnt/d/ollama-models:/root/.ollama \
  -p 11434:11434 \
  ollama/ollama:latest

echo "等待Ollama启动..."
sleep 5

# 验证
curl -s http://127.0.0.1:11434/api/tags && echo "" && echo "Ollama启动成功" || echo "Ollama启动失败"

# 下载默认模型
echo ""
echo "=== 下载qwen2.5:7b模型 ==="
docker exec sim-ollama ollama pull qwen2.5:7b

echo ""
echo "=== 验证模型 ==="
docker exec sim-ollama ollama list
