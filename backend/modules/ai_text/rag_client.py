"""RAG Web UI API客户端"""
import os
import time
import httpx
from pathlib import Path
from dotenv import load_dotenv
from core.logger import get_logger

logger = get_logger("ai")

# 加载 .env 文件
_env_path = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(_env_path)

# 从环境变量读取配置
RAG_BASE_URL = os.getenv("RAG_BASE_URL", "http://localhost:80")
RAG_USERNAME = os.getenv("RAG_USERNAME", "admin")
RAG_PASSWORD = os.getenv("RAG_PASSWORD", "")
RAG_JWT_TOKEN = os.getenv("RAG_JWT_TOKEN", "")
RAG_DEFAULT_KB_ID = os.getenv("RAG_DEFAULT_KB_ID", "1")


class RAGWebUIClient:
    """RAG Web UI API客户端"""

    def __init__(
        self,
        base_url: str = None,
        jwt_token: str = None,
    ):
        self.base_url = (base_url if base_url is not None else RAG_BASE_URL).rstrip("/")
        self.jwt_token = jwt_token if jwt_token is not None else RAG_JWT_TOKEN
        self._token_expires_at: float = 0
        self._client = httpx.AsyncClient(timeout=30, follow_redirects=True)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        await self._client.aclose()

    def _get_headers(self) -> dict:
        """获取认证头"""
        headers = {}
        if self.jwt_token:
            headers["Authorization"] = f"Bearer {self.jwt_token}"
        return headers

    async def _ensure_token(self) -> None:
        """确保JWT Token有效，过期自动重新登录"""
        if self.jwt_token and time.time() < self._token_expires_at:
            return
        await self.login(RAG_USERNAME, RAG_PASSWORD)

    async def health_check(self) -> bool:
        """检查RAG服务健康状态"""
        try:
            resp = await self._client.get(
                f"{self.base_url}/api/health",
                timeout=5
            )
            return resp.status_code == 200
        except Exception as e:
            logger.warning(f"RAG health check failed: {e}")
            return False

    async def login(self, username: str = None, password: str = None) -> dict:
        """登录获取JWT Token，自动解析过期时间"""
        username = username or RAG_USERNAME
        password = password or RAG_PASSWORD
        resp = await self._client.post(
            f"{self.base_url}/api/auth/token",
            data={"username": username, "password": password}
        )
        resp.raise_for_status()
        data = resp.json()
        self.jwt_token = data.get("access_token", "")
        # 解析JWT过期时间（提前5分钟刷新）
        try:
            import base64, json
            payload_b64 = self.jwt_token.split(".")[1]
            payload_b64 += "=" * (-len(payload_b64) % 4)
            payload = json.loads(base64.urlsafe_b64decode(payload_b64))
            self._token_expires_at = payload.get("exp", 0) - 300
        except Exception:
            # 无法解析时，30分钟后强制刷新
            self._token_expires_at = time.time() + 1500
        logger.info("RAG JWT token refreshed")
        return data

    async def ask(
        self,
        question: str,
        kb_id: str = None,
        top_k: int = 5
    ) -> dict:
        """知识库问答 - 通过检索+LLM生成"""
        # 先检索相关文档
        search_results = await self.search(
            query=question,
            kb_id=kb_id or RAG_DEFAULT_KB_ID,
            top_k=top_k
        )

        # 构建上下文
        context = "\n\n".join([
            r.get("content", "") for r in search_results
        ])

        return {
            "question": question,
            "context": context,
            "sources": search_results
        }

    async def search(
        self,
        query: str,
        kb_id: str = None,
        top_k: int = 5
    ) -> list:
        """语义检索 - 使用test-retrieval端点"""
        await self._ensure_token()
        kb_id = kb_id or RAG_DEFAULT_KB_ID
        payload = {
            "query": query,
            "kb_id": int(kb_id),
            "top_k": top_k
        }

        headers = self._get_headers()
        resp = await self._client.post(
            f"{self.base_url}/api/knowledge-base/test-retrieval",
            json=payload,
            headers=headers
        )
        resp.raise_for_status()
        return resp.json().get("results", [])

    async def list_knowledge_bases(self) -> list:
        """获取知识库列表"""
        await self._ensure_token()
        headers = self._get_headers()
        resp = await self._client.get(
            f"{self.base_url}/api/knowledge-base",
            headers=headers
        )
        resp.raise_for_status()
        # API直接返回list
        data = resp.json()
        return data if isinstance(data, list) else data.get("items", [])

    async def get_knowledge_base(self, kb_id: str) -> dict:
        """获取知识库详情"""
        await self._ensure_token()
        headers = self._get_headers()
        resp = await self._client.get(
            f"{self.base_url}/api/knowledge-base/{kb_id}",
            headers=headers
        )
        resp.raise_for_status()
        return resp.json()

    async def upload_document(
        self,
        kb_id: str,
        filename: str,
        content: bytes
    ) -> dict:
        """上传文档到知识库"""
        await self._ensure_token()
        headers = self._get_headers()
        resp = await self._client.post(
            f"{self.base_url}/api/knowledge-base/{kb_id}/documents/upload",
            files={"file": (filename, content)},
            headers=headers
        )
        resp.raise_for_status()
        return resp.json()

    async def list_documents(self, kb_id: str = None) -> list:
        """获取文档列表"""
        await self._ensure_token()
        kb_id = kb_id or RAG_DEFAULT_KB_ID
        headers = self._get_headers()
        resp = await self._client.get(
            f"{self.base_url}/api/knowledge-base/{kb_id}/documents",
            headers=headers
        )
        resp.raise_for_status()
        return resp.json().get("items", [])

    async def delete_document(self, kb_id: str, doc_id: str) -> dict:
        """删除文档"""
        await self._ensure_token()
        headers = self._get_headers()
        resp = await self._client.delete(
            f"{self.base_url}/api/knowledge-base/{kb_id}/documents/{doc_id}",
            headers=headers
        )
        resp.raise_for_status()
        return resp.json()

    async def create_chat(self, kb_id: str = None) -> dict:
        """创建对话"""
        await self._ensure_token()
        kb_id = kb_id or RAG_DEFAULT_KB_ID
        headers = self._get_headers()
        resp = await self._client.post(
            f"{self.base_url}/api/chat",
            json={"knowledge_base_id": int(kb_id)},
            headers=headers
        )
        resp.raise_for_status()
        return resp.json()

    async def send_message(
        self,
        chat_id: str,
        message: str
    ) -> dict:
        """发送消息到对话"""
        await self._ensure_token()
        headers = self._get_headers()
        resp = await self._client.post(
            f"{self.base_url}/api/chat/{chat_id}/messages",
            json={"content": message},
            headers=headers
        )
        resp.raise_for_status()
        return resp.json()

    async def query_external(
        self,
        kb_id: str,
        query: str,
        top_k: int = 3
    ) -> list:
        """外部API查询（OpenAPI端点）"""
        resp = await self._client.get(
            f"{self.base_url}/openapi/knowledge/{kb_id}/query",
            params={"query": query, "top_k": top_k}
        )
        resp.raise_for_status()
        return resp.json().get("results", [])
