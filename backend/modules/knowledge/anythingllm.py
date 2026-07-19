"""AnythingLLM KnowledgeProvider 实现。"""
from __future__ import annotations

from typing import Any, Optional

import httpx

from core.logger import get_logger
from modules.knowledge.provider import KnowledgeProvider

logger = get_logger("knowledge")


def _first_list(data: Any, keys: tuple[str, ...] = ("items", "documents", "results", "sources", "data", "workspaces")) -> list[dict[str, Any]]:
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict):
        for key in keys:
            value = data.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
            if isinstance(value, dict):
                nested = value.get("items") or value.get("documents") or value.get("results")
                if isinstance(nested, list):
                    return [item for item in nested if isinstance(item, dict)]
    return []


class AnythingLLMKnowledgeProvider(KnowledgeProvider):
    """AnythingLLM 过渡接入实现。"""

    name = "anythingllm"

    def __init__(
        self,
        base_url: str,
        api_key: str = "",
        workspace_slug: str = "ip-ops-kb",
        workspace_id: str = "1",
        top_k: int = 4,
        similarity_threshold: float = 0.25,
        request_timeout: int = 60,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.workspace_slug = workspace_slug
        self.workspace_id = workspace_id
        self.top_k = top_k
        self.similarity_threshold = similarity_threshold
        self.request_timeout = request_timeout
        self._client: httpx.AsyncClient | None = None

    async def _ensure_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self.request_timeout, follow_redirects=True)
        return self._client

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def __aenter__(self) -> "AnythingLLMKnowledgeProvider":
        await self._ensure_client()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    def _workspace(self, workspace_id: str | None = None) -> str:
        if not workspace_id:
            return self.workspace_slug
        if workspace_id in {self.workspace_slug, self.workspace_id}:
            return self.workspace_slug
        return workspace_id

    def _headers(self) -> dict[str, str]:
        headers: dict[str, str] = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    async def _request(self, method: str, path: str, **kwargs) -> Any:
        client = await self._ensure_client()
        headers = self._headers()
        extra_headers = kwargs.pop("headers", None)
        if extra_headers:
            headers.update(extra_headers)
        resp = await client.request(method, f"{self.base_url}{path}", headers=headers, **kwargs)
        resp.raise_for_status()
        if not resp.content:
            return {}
        return resp.json()

    @staticmethod
    def _normalize_document(raw: dict[str, Any]) -> dict[str, Any]:
        doc_id = (
            raw.get("docpath")
            or raw.get("location")
            or raw.get("id")
            or raw.get("document_id")
            or raw.get("doc_id")
            or raw.get("name")
            or raw.get("title")
        )
        filename = raw.get("filename") or raw.get("name") or raw.get("title") or str(doc_id or "")
        return {
            "id": str(doc_id or filename or ""),
            "filename": filename,
            "title": raw.get("title") or filename,
            "size": raw.get("size") or raw.get("bytes") or raw.get("file_size"),
            "status": raw.get("status") or raw.get("state") or "ready",
            "created_at": raw.get("created_at") or raw.get("createdAt") or raw.get("updated_at"),
            "metadata": raw.get("metadata") or {},
            "raw": raw,
        }

    @staticmethod
    def _normalize_source(raw: dict[str, Any]) -> dict[str, Any]:
        metadata = raw.get("metadata") or {}
        return {
            "text": raw.get("text") or raw.get("content") or raw.get("snippet") or raw.get("chunk") or "",
            "title": (
                raw.get("title")
                or metadata.get("title")
                or raw.get("document_name")
                or raw.get("filename")
                or raw.get("source")
                or "unknown"
            ),
            "score": raw.get("score") or raw.get("similarity") or raw.get("confidence") or 0,
            "page": raw.get("page") or raw.get("page_number") or raw.get("pageNumber"),
            "metadata": metadata,
            "raw": raw,
        }

    async def health_check(self) -> dict[str, Any]:
        try:
            workspaces = await self._request("GET", "/api/v1/workspaces")
            return {
                "available": True,
                "workspace_count": len(_first_list(workspaces, ("workspaces", "items", "data"))),
                "provider": self.name,
                "base_url": self.base_url,
            }
        except Exception as exc:
            logger.warning("knowledge_health_check_failed", error=str(exc))
            return {
                "available": False,
                "provider": self.name,
                "base_url": self.base_url,
                "error": str(exc),
            }

    async def get_workspace(self, workspace_id: str | None = None) -> dict[str, Any]:
        workspace = self._workspace(workspace_id)
        data = await self._request("GET", f"/api/v1/workspace/{workspace}")
        items = _first_list(data, ("workspace",))
        result = items[0] if items else data
        if not isinstance(result, dict):
            return {"id": workspace, "raw": result}
        result.setdefault("id", workspace)
        return result

    async def list_documents(self, workspace_id: str | None = None) -> list[dict[str, Any]]:
        data = await self.get_workspace(workspace_id)
        return [self._normalize_document(item) for item in _first_list(data, ("documents",))]

    async def upload_document(
        self,
        workspace_id: str | None,
        filename: str,
        content: bytes,
        content_type: str | None = None,
    ) -> dict[str, Any]:
        workspace = self._workspace(workspace_id)
        client = await self._ensure_client()
        headers = self._headers()
        data = await client.post(
            f"{self.base_url}/api/v1/document/upload",
            headers=headers,
            files={"file": (filename, content, content_type or "application/octet-stream")},
            data={"addToWorkspaces": workspace},
        )
        data.raise_for_status()
        payload = data.json() if data.content else {}
        if isinstance(payload, dict):
            payload.setdefault("filename", filename)
        return payload

    async def delete_document(self, workspace_id: str | None, document_id: str) -> dict[str, Any]:
        workspace = self._workspace(workspace_id)
        data = await self._request(
            "POST",
            f"/api/v1/workspace/{workspace}/update-embeddings",
            json={"deletes": [document_id]},
        )
        if isinstance(data, dict):
            data.setdefault("deleted", [document_id])
        return data if isinstance(data, dict) else {"deleted": [document_id], "raw": data}

    async def search(
        self,
        query: str,
        workspace_id: str | None = None,
        top_k: int = 4,
    ) -> list[dict[str, Any]]:
        workspace = self._workspace(workspace_id)
        payload = {
            "query": query,
            "topN": top_k,
            "scoreThreshold": self.similarity_threshold,
        }
        data = await self._request("POST", f"/api/v1/workspace/{workspace}/vector-search", json=payload)
        sources = _first_list(data, ("sources", "results", "items", "data"))
        if not sources and isinstance(data, dict):
            raw_text = data.get("text") or data.get("response") or data.get("answer")
            if raw_text:
                return [{
                    "text": raw_text,
                    "title": workspace,
                    "score": 0,
                    "metadata": {},
                    "raw": data,
                }]
        return [self._normalize_source(item) for item in sources]

    async def ask(
        self,
        question: str,
        workspace_id: str | None = None,
        top_k: int = 4,
    ) -> dict[str, Any]:
        workspace = self._workspace(workspace_id)
        payload = {
            "message": question,
            "mode": "chat",
        }
        data = await self._request("POST", f"/api/v1/workspace/{workspace}/chat", json=payload)
        sources = [self._normalize_source(item) for item in _first_list(data, ("sources", "results", "items", "data"))]
        answer = ""
        if isinstance(data, dict):
            answer = (
                data.get("textResponse")
                or data.get("text")
                or data.get("response")
                or data.get("answer")
                or data.get("message")
                or ""
            )
        return {
            "question": question,
            "answer": answer,
            "sources": sources,
            "workspace": workspace,
            "provider": self.name,
            "raw": data,
        }
