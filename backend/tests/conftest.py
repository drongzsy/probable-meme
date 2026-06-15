"""公共测试fixtures"""
import json

import pytest
from unittest.mock import AsyncMock, MagicMock
from sqlalchemy.ext.asyncio import AsyncSession


@pytest.fixture
def mock_env(monkeypatch):
    """设置测试环境变量"""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LLM_BASE_URL", "http://localhost:11434")
    monkeypatch.setenv("LLM_MODEL", "qwen2.5:7b")
    monkeypatch.setenv("LLM_API_KEY", "")
    monkeypatch.setenv("LLM_MAX_TOKENS", "2048")
    monkeypatch.setenv("LLM_TEMPERATURE", "0.3")
    monkeypatch.setenv("DATABASE_URL", "mysql+aiomysql://test:test@localhost:3307/test_db")
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-for-testing-only")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-jwt-secret-key-for-testing-only")


@pytest.fixture
def mock_provider():
    """模拟LLM Provider"""
    provider = AsyncMock()
    provider.__class__.__name__ = "MockProvider"
    provider.name = "MockProvider"
    return provider


@pytest.fixture
def mock_db():
    """模拟数据库session"""
    db = AsyncMock(spec=AsyncSession)
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    db.execute = AsyncMock()
    return db


@pytest.fixture
def sample_cli_response():
    """LLM返回的CLI命令示例"""
    return '{"commands": ["sysname CoreRouter01"], "explanation": "修改设备主机名", "warnings": []}'


@pytest.fixture
def sample_validate_response():
    """LLM返回的带多命令的CLI示例"""
    return json.dumps({
        "commands": [
            "interface GigabitEthernet0/0/1",
            "ip address 192.168.1.1 255.255.255.0",
        ],
        "explanation": "配置接口IP地址",
        "warnings": [],
    })
