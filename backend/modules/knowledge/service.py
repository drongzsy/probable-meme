"""知识库服务编排层。"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from core.config import get_settings
from modules.knowledge.provider import KnowledgeProvider


@dataclass(slots=True)
class UploadPolicy:
    allowed_extensions: list[str]
    allowed_content_types: list[str]
    max_file_size_mb: int
    max_upload_files: int


class KnowledgeService:
    """知识库能力入口，封装 provider 选择和统一降级信息。"""

    def __init__(self, provider: KnowledgeProvider, policy: UploadPolicy) -> None:
        self.provider = provider
        self.policy = policy

    @classmethod
    def from_settings(cls) -> "KnowledgeService":
        settings = get_settings()
        provider_name = getattr(settings, "knowledge_provider", "anythingllm").lower()
        if provider_name == "ragwebui":
            from modules.knowledge.ragwebui import RAGWebUIProvider
            provider = RAGWebUIProvider(
                base_url=getattr(settings, "rag_base_url", "http://localhost:80"),
                username=getattr(settings, "rag_username", "admin"),
                password=getattr(settings, "rag_password", ""),
                workspace_id=getattr(settings, "rag_default_kb_id", "1"),
                top_k=getattr(settings, "knowledge_top_k", 4),
                similarity_threshold=getattr(settings, "knowledge_similarity_threshold", 0.25),
                request_timeout=getattr(settings, "knowledge_request_timeout", 60),
            )
        elif provider_name in {"anythingllm", "rag"}:
            from modules.knowledge.anythingllm import AnythingLLMKnowledgeProvider
            provider = AnythingLLMKnowledgeProvider(
                base_url=getattr(settings, "knowledge_base_url", "http://localhost:3001"),
                api_key=getattr(settings, "knowledge_api_key", ""),
                workspace_slug=getattr(settings, "knowledge_workspace_slug", "ip-ops-kb"),
                workspace_id=getattr(settings, "knowledge_workspace_id", "1"),
                top_k=getattr(settings, "knowledge_top_k", 4),
                similarity_threshold=getattr(settings, "knowledge_similarity_threshold", 0.25),
                request_timeout=getattr(settings, "knowledge_request_timeout", 60),
            )
        else:
            raise ValueError(f"未知的 knowledge_provider: {provider_name}")
        policy = UploadPolicy(
            allowed_extensions=[".pdf", ".txt", ".md", ".docx", ".csv", ".json", ".xlsx", ".xls", ".pptx", ".png", ".jpg", ".jpeg"],
            allowed_content_types=[
                "application/pdf",
                "text/plain",
                "text/markdown",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                "text/csv",
                "application/json",
                "image/png",
                "image/jpeg",
            ],
            max_file_size_mb=getattr(settings, "knowledge_max_upload_mb", 10),
            max_upload_files=getattr(settings, "knowledge_max_upload_files", 20),
        )
        return cls(provider=provider, policy=policy)

    def resolve_workspace_id(self, workspace_id: str | None = None) -> str:
        settings = get_settings()
        if self.provider.name == "ragwebui":
            kb_id = settings.rag_default_kb_id
            if not workspace_id or workspace_id in {settings.knowledge_workspace_slug, settings.knowledge_workspace_id, kb_id}:
                return kb_id
            return workspace_id
        if not workspace_id:
            return settings.knowledge_workspace_slug
        if workspace_id in {settings.knowledge_workspace_slug, settings.knowledge_workspace_id}:
            return settings.knowledge_workspace_slug
        return workspace_id

    def policy_dict(self) -> dict[str, Any]:
        return asdict(self.policy)

    async def health_check(self) -> dict[str, Any]:
        settings = get_settings()
        try:
            provider_health = await self.provider.health_check()
        except Exception as exc:
            provider_health = {
                "available": False,
                "provider": self.provider.name,
                "base_url": getattr(settings, "knowledge_base_url", ""),
                "error": str(exc),
            }
        workspace_id = self.resolve_workspace_id()
        workspace_data: dict[str, Any] = {}
        documents: list[dict[str, Any]] = []
        if provider_health.get("available"):
            try:
                workspace_data = await self.provider.get_workspace(workspace_id)
            except Exception as exc:
                workspace_data = {"id": workspace_id, "error": str(exc)}
            try:
                documents = await self.provider.list_documents(workspace_id)
            except Exception as exc:
                documents = []
                provider_health.setdefault("warnings", []).append(str(exc))

        return {
            "available": bool(provider_health.get("available")),
            "provider": self.provider.name,
            "base_url": provider_health.get("base_url") or getattr(settings, "knowledge_base_url", ""),
            "workspace_slug": settings.knowledge_workspace_slug,
            "workspace_id": settings.knowledge_workspace_id,
            "document_count": len(documents),
            "documents": documents[:5],
            "workspace": workspace_data,
            "upload_policy": self.policy_dict(),
            "top_k": settings.knowledge_top_k,
            "similarity_threshold": settings.knowledge_similarity_threshold,
            "warnings": provider_health.get("warnings", []),
            "error": provider_health.get("error"),
        }

    async def list_documents(self, workspace_id: str | None = None) -> list[dict[str, Any]]:
        workspace = self.resolve_workspace_id(workspace_id)
        return await self.provider.list_documents(workspace)

    async def upload_document(
        self,
        filename: str,
        content: bytes,
        content_type: str | None = None,
        workspace_id: str | None = None,
    ) -> dict[str, Any]:
        workspace = self.resolve_workspace_id(workspace_id)
        return await self.provider.upload_document(workspace, filename, content, content_type)

    async def delete_document(self, document_id: str, workspace_id: str | None = None) -> dict[str, Any]:
        workspace = self.resolve_workspace_id(workspace_id)
        return await self.provider.delete_document(workspace, document_id)

    async def search(
        self,
        query: str,
        workspace_id: str | None = None,
        top_k: int | None = None,
    ) -> list[dict[str, Any]]:
        workspace = self.resolve_workspace_id(workspace_id)
        return await self.provider.search(query, workspace, top_k or get_settings().knowledge_top_k)

    async def ask(
        self,
        question: str,
        workspace_id: str | None = None,
        top_k: int | None = None,
    ) -> dict[str, Any]:
        workspace = self.resolve_workspace_id(workspace_id)
        result = await self.provider.ask(question, workspace, top_k or get_settings().knowledge_top_k)
        result.setdefault("status", "ok" if result.get("answer") else "degraded")
        result.setdefault("upload_policy", self.policy_dict())
        return result
