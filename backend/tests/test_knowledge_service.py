"""KnowledgeService provider 选择测试。"""
import pytest
from unittest.mock import patch, MagicMock


class TestKnowledgeServiceFromSettings:
    def _mock_settings(self, provider="ragwebui"):
        mock = MagicMock()
        mock.knowledge_provider = provider
        mock.rag_base_url = "http://localhost:80"
        mock.rag_username = "admin"
        mock.rag_password = ""
        mock.rag_default_kb_id = "1"
        mock.knowledge_top_k = 4
        mock.knowledge_similarity_threshold = 0.25
        mock.knowledge_request_timeout = 60
        mock.knowledge_max_upload_mb = 10
        mock.knowledge_max_upload_files = 20
        mock.knowledge_base_url = "http://localhost:3001"
        mock.knowledge_api_key = ""
        mock.knowledge_workspace_slug = "ip-ops-kb"
        mock.knowledge_workspace_id = "1"
        return mock

    def test_selects_ragwebui_provider(self):
        with patch("modules.knowledge.service.get_settings", return_value=self._mock_settings("ragwebui")):
            from modules.knowledge.service import KnowledgeService
            svc = KnowledgeService.from_settings()
            assert svc.provider.name == "ragwebui"

    def test_selects_anythingllm_provider(self):
        with patch("modules.knowledge.service.get_settings", return_value=self._mock_settings("anythingllm")):
            from modules.knowledge.service import KnowledgeService
            svc = KnowledgeService.from_settings()
            assert svc.provider.name == "anythingllm"

    def test_unknown_provider_raises(self):
        with patch("modules.knowledge.service.get_settings", return_value=self._mock_settings("unknown")):
            from modules.knowledge.service import KnowledgeService
            with pytest.raises(ValueError, match="未知"):
                KnowledgeService.from_settings()
