"""RAG Web UI API客户端"""
import httpx
from core.config import get_settings
from core.logger import get_logger

logger = get_logger("ai")


class RAGWebUIClient:
    """RAG Web UI API客户端"""

    def __init__(self, base_url: str = None, api_key: str = None):
        settings = get_settings()
        self.base_url = base_url or "http://127.0.0.1:8080"
        self.api_key = api_key or ""
        self._client = httpx.AsyncClient(timeout=30)

    async def ask(self, question: str, kb_id: str = None, top_k: int = 5) -> dict:
        """知识库问答"""
        payload = {"question": question, "top_k": top_k}
        if kb_id:
            payload["kb_id"] = kb_id
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        resp = await self._client.post(f"{self.base_url}/api/v1/chat", json=payload, headers=headers)
        resp.raise_for_status()
        return resp.json()

    async def search(self, query: str, kb_id: str = None, top_k: int = 10) -> list:
        """语义检索"""
        payload = {"query": query, "top_k": top_k}
        if kb_id:
            payload["kb_id"] = kb_id
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        resp = await self._client.post(f"{self.base_url}/api/v1/search", json=payload, headers=headers)
        resp.raise_for_status()
        return resp.json().get("results", [])

    async def upload(self, file_path: str, kb_id: str) -> dict:
        """上传文档"""
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        with open(file_path, "rb") as f:
            resp = await self._client.post(
                f"{self.base_url}/api/v1/documents",
                files={"file": f},
                data={"kb_id": kb_id},
                headers=headers
            )
        resp.raise_for_status()
        return resp.json()

    async def list_knowledge_bases(self) -> list:
        """获取知识库列表"""
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        resp = await self._client.get(f"{self.base_url}/api/v1/knowledge", headers=headers)
        resp.raise_for_status()
        return resp.json().get("knowledge_bases", [])

    async def health_check(self) -> bool:
        try:
            resp = await self._client.get(f"{self.base_url}/api/v1/health", timeout=5)
            return resp.status_code == 200
        except Exception:
            return False
