#!/bin/bash
# Docker镜像源配置脚本
# 如果拉取镜像超时，运行这个脚本

echo "=== 配置Docker国内镜像源 ==="

# 创建或更新daemon.json
sudo tee /etc/docker/daemon.json > /dev/null << 'EOF'
{
  "registry-mirrors": [
    "https://docker.1ms.run",
    "https://docker.xuanyuan.me",
    "https://docker.rainbond.cc"
  ],
  "data-root": "/mnt/d/docker-data"
}
EOF

echo "重启Docker..."
sudo systemctl restart docker

echo "验证配置..."
docker info 2>/dev/null | grep -A 3 "Registry Mirrors"

echo ""
echo "=== 完成，现在可以运行 start_services.sh ==="
