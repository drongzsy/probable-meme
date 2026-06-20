"""RAG Web UI API客户端"""
import time
from typing import Optional

import httpx

from core.config import get_settings
from core.logger import get_logger

logger = get_logger("ai")


class RAGWebUIClient:
    """RAG Web UI API客户端"""

    def __init__(
        self,
        base_url: Optional[str] = None,
        jwt_token: Optional[str] = None,
    ):
        settings = get_settings()
        self.base_url = (base_url or getattr(settings, "rag_base_url", "http://localhost:80")).rstrip("/")
        self.jwt_token = jwt_token or getattr(settings, "rag_jwt_token", "") or ""
        self._token_expires_at: float = 0
        self._client: Optional[httpx.AsyncClient] = None
        self._username = getattr(settings, "rag_username", "admin")
        self._password = getattr(settings, "rag_password", "")
        self._default_kb_id = getattr(settings, "rag_default_kb_id", "1")

    async def _ensure_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=60, follow_redirects=False)
        return self._client

    async def __aenter__(self):
        await self._ensure_client()
        return self

    async def __aexit__(self, *args):
        await self.close()

    async def close(self):
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    def _get_headers(self) -> dict:
        """获取认证头"""
        headers = {}
        if self.jwt_token:
            headers["Authorization"] = f"Bearer {self.jwt_token}"
        return headers

    async def _ensure_token(self) -> None:
        """确保JWT Token有效，过期自动重新登录"""
        # If we have a token but haven't parsed expiry yet, parse it now
        if self.jwt_token and self._token_expires_at == 0:
            try:
                import base64
                import json as _json
                payload_b64 = self.jwt_token.split(".")[1]
                payload_b64 += "=" * (-len(payload_b64) % 4)
                payload = _json.loads(base64.urlsafe_b64decode(payload_b64))
                self._token_expires_at = payload.get("exp", 0) - 300
            except Exception:
                self._token_expires_at = time.time() + 1500
        if self.jwt_token and time.time() < self._token_expires_at:
            return
        await self.login(self._username, self._password)

    async def _request(
        self,
        method: str,
        url: str,
        **kwargs,
    ) -> dict:
        """统一请求方法，自动处理认证和错误"""
        client = await self._ensure_client()
        await self._ensure_token()
        headers = self._get_headers()
        if "headers" in kwargs:
            headers.update(kwargs.pop("headers"))
        try:
            resp = await client.request(method, url, headers=headers, **kwargs)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            logger.error("rag_api_error", url=url, status=e.response.status_code)
            raise
        except httpx.RequestError as e:
            logger.error("rag_request_error", url=url, error=str(e))
            raise

    @property
    def default_kb_id(self) -> str:
        return self._default_kb_id

    async def health_check(self) -> bool:
        """检查RAG服务健康状态"""
        try:
            client = await self._ensure_client()
            resp = await client.get(f"{self.base_url}/api/health", timeout=5)
            return resp.status_code == 200
        except Exception as e:
            logger.warning(f"RAG health check failed: {e}")
            return False

    async def login(
        self, username: Optional[str] = None, password: Optional[str] = None
    ) -> dict:
        """登录获取JWT Token，自动解析过期时间"""
        client = await self._ensure_client()
        username = username or self._username
        password = password or self._password
        try:
            resp = await client.post(
                f"{self.base_url}/api/auth/token",
                data={"username": username, "password": password},
            )
            resp.raise_for_status()
        except httpx.HTTPStatusError as e:
            logger.error("rag_login_failed", status=e.response.status_code)
            raise RuntimeError(f"RAG login failed: {e.response.status_code}") from e

        data = resp.json()
        self.jwt_token = data.get("access_token", "")
        # 解析JWT过期时间（提前5分钟刷新）
        try:
            import base64
            import json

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
        kb_id: Optional[str] = None,
        top_k: int = 5,
    ) -> dict:
        """知识库问答 - 通过检索+LLM生成"""
        search_results = await self.search(
            query=question,
            kb_id=kb_id or self.default_kb_id,
            top_k=top_k,
        )
        context = "\n\n".join([r.get("content", "") for r in search_results])
        return {
            "question": question,
            "context": context,
            "sources": search_results,
        }

    async def search(
        self,
        query: str,
        kb_id: Optional[str] = None,
        top_k: int = 5,
    ) -> list:
        """语义检索 - 使用test-retrieval端点"""
        kb_id = kb_id or self.default_kb_id
        payload = {"query": query, "kb_id": int(kb_id), "top_k": top_k}
        data = await self._request(
            "POST",
            f"{self.base_url}/api/knowledge-base/test-retrieval",
            json=payload,
        )
        return data.get("results", [])

    async def list_knowledge_bases(self) -> list:
        """获取知识库列表"""
        data = await self._request("GET", f"{self.base_url}/api/knowledge-base")
        return data if isinstance(data, list) else data.get("items", [])

    async def get_knowledge_base(self, kb_id: str) -> dict:
        """获取知识库详情"""
        return await self._request("GET", f"{self.base_url}/api/knowledge-base/{kb_id}")

    async def upload_document(
        self,
        kb_id: str,
        filename: str,
        content: bytes,
    ) -> dict:
        """上传文档到知识库"""
        client = await self._ensure_client()
        await self._ensure_token()
        headers = self._get_headers()
        try:
            resp = await client.post(
                f"{self.base_url}/api/knowledge-base/{kb_id}/documents/upload",
                files={"file": (filename, content)},
                headers=headers,
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            logger.error("rag_upload_failed", status=e.response.status_code)
            raise

    async def list_documents(self, kb_id: Optional[str] = None) -> list:
        """获取文档列表"""
        kb_id = kb_id or self.default_kb_id
        data = await self._request(
            "GET", f"{self.base_url}/api/knowledge-base/{kb_id}/documents"
        )
        return data.get("items", [])

    async def delete_document(self, kb_id: str, doc_id: str) -> dict:
        """删除文档"""
        return await self._request(
            "DELETE", f"{self.base_url}/api/knowledge-base/{kb_id}/documents/{doc_id}"
        )

    async def create_chat(self, kb_id: Optional[str] = None) -> dict:
        """创建对话"""
        kb_id = kb_id or self.default_kb_id
        return await self._request(
            "POST",
            f"{self.base_url}/api/chat",
            json={"knowledge_base_id": int(kb_id)},
        )

    async def send_message(self, chat_id: str, message: str) -> dict:
        """发送消息到对话"""
        return await self._request(
            "POST",
            f"{self.base_url}/api/chat/{chat_id}/messages",
            json={"content": message},
        )

    async def query_external(
        self, kb_id: str, query: str, top_k: int = 3
    ) -> list:
        """外部API查询（OpenAPI端点）"""
        data = await self._request(
            "GET",
            f"{self.base_url}/openapi/knowledge/{kb_id}/query",
            params={"query": query, "top_k": top_k},
        )
        return data.get("results", [])
