"""RAG客户端测试"""
import pytest
import httpx
from unittest.mock import AsyncMock, patch, MagicMock


class TestRAGWebUIClient:
    """RAG Web UI客户端测试"""

    @pytest.fixture
    def mock_settings(self, monkeypatch):
        """模拟配置"""
        monkeypatch.setenv("LLM_PROVIDER", "ollama")
        monkeypatch.setenv("LLM_BASE_URL", "http://localhost:11434")
        monkeypatch.setenv("LLM_MODEL", "qwen2.5:7b")
        monkeypatch.setenv("JWT_SECRET_KEY", "test-jwt-secret")
        from core.config import get_settings
        get_settings.cache_clear()

    @pytest.fixture
    def client(self, mock_settings):
        """创建测试客户端"""
        from modules.ai_text.rag_client import RAGWebUIClient
        return RAGWebUIClient(
            base_url="http://localhost:80",
            jwt_token="test-token",
        )

    def test_client_init_default(self, client):
        """测试默认初始化"""
        assert client.base_url == "http://localhost:80"
        assert client.jwt_token == "test-token"

    def test_client_init_custom(self, mock_settings):
        """测试自定义初始化"""
        from modules.ai_text.rag_client import RAGWebUIClient
        client = RAGWebUIClient(
            base_url="http://custom:8080/",
            jwt_token="custom-token",
        )
        assert client.base_url == "http://custom:8080"
        assert client.jwt_token == "custom-token"

    def test_get_headers_with_jwt(self, client):
        """测试JWT认证头"""
        headers = client._get_headers()
        assert headers["Authorization"] == "Bearer test-token"

    def test_get_headers_empty(self, mock_settings):
        """测试无认证头"""
        from modules.ai_text.rag_client import RAGWebUIClient
        client = RAGWebUIClient(jwt_token="")
        headers = client._get_headers()
        assert "Authorization" not in headers

    @pytest.mark.asyncio
    async def test_health_check_success(self, client):
        """测试健康检查成功"""
        mock_response = MagicMock()
        mock_response.status_code = 200

        mock_http_client = AsyncMock()
        mock_http_client.get = AsyncMock(return_value=mock_response)
        client._client = mock_http_client

        result = await client.health_check()
        assert result is True

    @pytest.mark.asyncio
    async def test_health_check_failure(self, client):
        """测试健康检查失败"""
        mock_http_client = AsyncMock()
        mock_http_client.get = AsyncMock(side_effect=httpx.ConnectError("Connection refused"))
        client._client = mock_http_client

        result = await client.health_check()
        assert result is False

    @pytest.mark.asyncio
    async def test_login_success(self, client):
        """测试登录成功"""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "access_token": "new-jwt-token",
            "token_type": "bearer",
        }
        mock_response.raise_for_status = MagicMock()

        mock_http_client = AsyncMock()
        mock_http_client.post = AsyncMock(return_value=mock_response)
        client._client = mock_http_client

        result = await client.login("admin", "password")
        assert result["access_token"] == "new-jwt-token"
        assert client.jwt_token == "new-jwt-token"

    @pytest.mark.asyncio
    async def test_search_success(self, client):
        """测试检索成功"""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "results": [
                {"content": "测试内容", "score": 0.95}
            ]
        }
        mock_response.raise_for_status = MagicMock()

        mock_http_client = AsyncMock()
        mock_http_client.post = AsyncMock(return_value=mock_response)
        mock_http_client.request = AsyncMock(return_value=mock_response)
        client._client = mock_http_client
        client.jwt_token = "valid-token"
        client._token_expires_at = 9999999999

        results = await client.search("测试查询", kb_id="1", top_k=3)
        assert len(results) == 1
        assert results[0]["content"] == "测试内容"

    @pytest.mark.asyncio
    async def test_list_knowledge_bases(self, client):
        """测试获取知识库列表"""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "items": [
                {"id": 1, "name": "测试知识库"}
            ]
        }
        mock_response.raise_for_status = MagicMock()

        mock_http_client = AsyncMock()
        mock_http_client.request = AsyncMock(return_value=mock_response)
        client._client = mock_http_client
        client.jwt_token = "valid-token"
        client._token_expires_at = 9999999999

        kb_list = await client.list_knowledge_bases()
        assert len(kb_list) == 1
        assert kb_list[0]["name"] == "测试知识库"

    @pytest.mark.asyncio
    async def test_upload_document(self, client):
        """测试上传文档"""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"id": "doc-123"}
        mock_response.raise_for_status = MagicMock()

        mock_http_client = AsyncMock()
        mock_http_client.post = AsyncMock(return_value=mock_response)
        client._client = mock_http_client
        client.jwt_token = "valid-token"
        client._token_expires_at = 9999999999

        result = await client.upload_document(
            kb_id="1",
            filename="test.txt",
            content=b"test content",
        )
        assert result["id"] == "doc-123"

    @pytest.mark.asyncio
    async def test_context_manager(self, mock_settings):
        """测试上下文管理器"""
        from modules.ai_text.rag_client import RAGWebUIClient

        async with RAGWebUIClient(base_url="http://localhost:80") as client:
            assert client is not None
            assert client._client is not None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
