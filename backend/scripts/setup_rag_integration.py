#!/usr/bin/env python3
"""RAG知识库对接准备脚本

自动完成：
1. 检查RAG服务是否在运行
2. 登录RAG获取JWT Token
3. 确保默认知识库存在
4. 创建API Key（如果需要）
5. 更新.env配置
"""
import os
import sys
import httpx
from pathlib import Path

# RAG服务配置
RAG_BASE_URL = os.getenv("RAG_BASE_URL", "http://localhost:80")
RAG_USERNAME = os.getenv("RAG_USERNAME", "admin")
RAG_PASSWORD = os.getenv("RAG_PASSWORD", "")

# 项目根目录
PROJECT_ROOT = Path(__file__).parent.parent.parent
ENV_FILE = PROJECT_ROOT / ".env"


def print_status(message: str, success: bool = True):
    """打印状态信息"""
    status = "✓" if success else "✗"
    print(f"  [{status}] {message}")


def check_rag_service() -> bool:
    """步骤1：检查RAG服务是否在运行"""
    print("\n步骤1: 检查RAG服务状态...")
    try:
        resp = httpx.get(f"{RAG_BASE_URL}/api/health", timeout=5, follow_redirects=True)
        if resp.status_code == 200:
            print_status("RAG服务运行正常")
            return True
        else:
            print_status(f"RAG服务返回状态码: {resp.status_code}", False)
            return False
    except Exception as e:
        print_status(f"RAG服务连接失败: {e}", False)
        return False


def login_rag() -> str:
    """步骤2：登录RAG获取JWT Token"""
    print("\n步骤2: 登录RAG获取JWT Token...")
    try:
        resp = httpx.post(
            f"{RAG_BASE_URL}/api/auth/token",
            data={"username": RAG_USERNAME, "password": RAG_PASSWORD},
            follow_redirects=True
        )
        resp.raise_for_status()
        data = resp.json()
        token = data.get("access_token", "")
        if token:
            print_status("登录成功，已获取Token")
            return token
        else:
            print_status("登录响应中没有access_token", False)
            return ""
    except Exception as e:
        print_status(f"登录失败: {e}", False)
        return ""


def ensure_knowledge_base(token: str) -> str:
    """步骤3：确保默认知识库存在"""
    print("\n步骤3: 检查默认知识库...")
    headers = {"Authorization": f"Bearer {token}"}

    try:
        # 获取知识库列表
        resp = httpx.get(
            f"{RAG_BASE_URL}/api/knowledge-base",
            headers=headers,
            follow_redirects=True
        )
        resp.raise_for_status()
        # API直接返回list，不是dict
        kb_list = resp.json()

        if isinstance(kb_list, list) and kb_list:
            # 使用第一个知识库
            kb = kb_list[0]
            kb_id = str(kb.get("id", "1"))
            kb_name = kb.get("name", "未知")
            print_status(f"找到知识库: {kb_name} (ID: {kb_id})")
            return kb_id
        else:
            # 创建默认知识库
            print("  未找到知识库，正在创建默认知识库...")
            resp = httpx.post(
                f"{RAG_BASE_URL}/api/knowledge-base",
                json={
                    "name": "IP运维知识库",
                    "description": "IP仿真运维管理工作台默认知识库"
                },
                headers=headers,
                follow_redirects=True
            )
            resp.raise_for_status()
            data = resp.json()
            kb_id = str(data.get("id", "1"))
            print_status(f"创建默认知识库成功 (ID: {kb_id})")
            return kb_id
    except Exception as e:
        print_status(f"知识库操作失败: {e}", False)
        return "1"


def create_api_key(token: str) -> str:
    """步骤4：创建API Key（如果需要）"""
    print("\n步骤4: 检查API Key...")
    # RAG Web UI可能不支持API Key创建，使用JWT Token作为认证
    print_status("使用JWT Token作为认证方式")
    return ""


def update_env_file(token: str, kb_id: str):
    """步骤5：更新.env配置"""
    print("\n步骤5: 更新.env配置...")

    # 读取现有.env内容
    env_content = ENV_FILE.read_text() if ENV_FILE.exists() else ""

    # 准备新的RAG配置
    rag_config = f"""# ===== RAG知识库对接配置（自动生成） =====
RAG_BASE_URL={RAG_BASE_URL}
RAG_USERNAME={RAG_USERNAME}
RAG_PASSWORD={RAG_PASSWORD}
RAG_DEFAULT_KB_ID={kb_id}
RAG_JWT_TOKEN={token}
RAG_API_KEY=
# ===== END RAG配置 ====="""

    # 移除旧的RAG配置部分
    lines = env_content.split("\n")
    new_lines = []
    in_rag_section = False

    for line in lines:
        if "RAG知识库对接配置" in line:
            in_rag_section = True
            continue
        if "END RAG配置" in line:
            in_rag_section = False
            continue
        if not in_rag_section:
            new_lines.append(line)

    # 添加新的RAG配置
    new_lines.append(rag_config)
    new_env_content = "\n".join(new_lines)

    # 写入.env文件
    ENV_FILE.write_text(new_env_content)
    print_status(f"已更新 {ENV_FILE}")


def verify_connection(token: str, kb_id: str) -> bool:
    """步骤6：验证连接"""
    print("\n步骤6: 验证RAG连接...")
    headers = {"Authorization": f"Bearer {token}"}

    try:
        # 测试检索（增加超时时间）
        resp = httpx.post(
            f"{RAG_BASE_URL}/api/knowledge-base/test-retrieval",
            json={"query": "测试", "kb_id": int(kb_id), "top_k": 1},
            headers=headers,
            follow_redirects=True,
            timeout=60
        )
        if resp.status_code == 200:
            print_status("RAG检索测试成功")
            return True
        else:
            print_status(f"RAG检索测试返回: {resp.status_code}", False)
            return False
    except Exception as e:
        print_status(f"RAG连接验证失败: {e}", False)
        return False


def main():
    """主函数"""
    print("=" * 60)
    print("RAG知识库对接准备脚本")
    print("=" * 60)
    print(f"RAG服务地址: {RAG_BASE_URL}")
    print(f"项目路径: {PROJECT_ROOT}")

    if not RAG_PASSWORD:
        print("\n错误: RAG_PASSWORD 未设置，不能使用脚本内置默认密码")
        sys.exit(1)

    # 步骤1: 检查服务
    if not check_rag_service():
        print("\n错误: RAG服务未运行，请先启动RAG服务")
        sys.exit(1)

    # 步骤2: 登录
    token = login_rag()
    if not token:
        print("\n错误: 无法登录RAG服务")
        sys.exit(1)

    # 步骤3: 确保知识库存在
    kb_id = ensure_knowledge_base(token)

    # 步骤4: API Key
    api_key = create_api_key(token)

    # 步骤5: 更新配置
    update_env_file(token, kb_id)

    # 步骤6: 验证
    verify_connection(token, kb_id)

    # 完成
    print("\n" + "=" * 60)
    print("RAG对接准备完成!")
    print("=" * 60)
    print(f"  RAG_BASE_URL: {RAG_BASE_URL}")
    print(f"  RAG_DEFAULT_KB_ID: {kb_id}")
    print("  RAG_JWT_TOKEN: 已写入本地.env，未在输出中显示")
    print("\n请重启后端服务以加载新配置。")

    return 0


if __name__ == "__main__":
    sys.exit(main())
