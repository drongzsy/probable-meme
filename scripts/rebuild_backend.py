#!/usr/bin/env python3
"""重建sim-backend容器 - 带关键配置校验"""
import docker
import sys
import os

# === 关键配置的期望值（从环境变量读取，不硬编码敏感凭据）===
EXPECTED = {
    'DEVICE_DEFAULT_USERNAME': os.getenv('EXPECTED_DEVICE_DEFAULT_USERNAME', ''),
    'DEVICE_DEFAULT_PASSWORD': os.getenv('EXPECTED_DEVICE_DEFAULT_PASSWORD', ''),
    'DB_HOST': 'sim-mysql',
    'DB_NAME': 'sim_workspace',
    'MINIO_ENDPOINT': '172.17.0.1:9000',
    'LLM_PROVIDER': 'openai_compatible',
    'LLM_MAX_TOKENS': '8192',
}

def main():
    # 读取.env
    env_vars = {}
    env_path = '/mnt/d/IP仿真工作台项目/.env'
    with open(env_path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                k, v = line.split('=', 1)
                env_vars[k] = v

    # 校验关键配置
    errors = []
    for key, expected in EXPECTED.items():
        # Sensitive expected values are optional. If not supplied by the
        # operator, do not overwrite existing .env credentials with blanks.
        if key in ('DEVICE_DEFAULT_USERNAME', 'DEVICE_DEFAULT_PASSWORD') and not expected:
            continue
        actual = env_vars.get(key, '')
        if actual != expected:
            errors.append(f"  {key}: 期望={expected} 实际={actual}")
            # 自动修正
            env_vars[key] = expected
            print(f"[FIX] {key}: {actual} -> {expected}")

    if errors:
        print(f"[WARN] 发现 {len(errors)} 个配置错误，已自动修正")
    else:
        print("[OK] 所有关键配置正确")

    # 重建容器
    client = docker.from_env()
    try:
        old = client.containers.get('sim-backend')
        old.remove(force=True)
        print("[OK] 旧容器已移除")
    except docker.errors.NotFound:
        print("[OK] 无旧容器")

    container = client.containers.run(
        'sim-backend:latest',
        name='sim-backend',
        detach=True,
        ports={'8000/tcp': 8000},
        environment=env_vars,
        volumes={
            '/mnt/d/IP仿真工作台项目/backend': {'bind': '/app', 'mode': 'rw'}
        },
        network='sim-net',
        command='uvicorn main:app --host 0.0.0.0 --port 8000'
    )

    import time
    time.sleep(8)
    container.reload()
    print(f"[OK] 容器状态: {container.status}")

    # 验证容器内配置
    result = container.exec_run(
        'python3 -c "from core.config import get_settings; s=get_settings(); '
        'assert s.device_default_password, \'DEVICE_DEFAULT_PASSWORD not set\'; '
        'assert s.db_name == \'sim_workspace\', f\'数据库错误: {s.db_name}\'; '
        'print(\'[OK] 容器内配置验证通过\')"'
    )
    print(result.output.decode().strip())

if __name__ == '__main__':
    main()
