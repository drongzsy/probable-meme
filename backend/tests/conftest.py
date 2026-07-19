"""公共测试fixtures"""
import json
import asyncio
import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, MagicMock
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.pool import StaticPool
from httpx import AsyncClient, ASGITransport

from core.database import Base, get_async_session

# 导入所有模型以确保Base.metadata包含所有表
from modules.auth.models import User, AuditLog, UserRole
from modules.device.models import Device, Topology, TopologyLink, TopologyVersion, TopologyRuntimeCheck, DeviceStatus, DeviceType, DeviceVendor, TopologyType
from modules.deploy.models import DeployTask, ConfigTemplate, ConfigVersion, DeployStatus, ChangeLevel
from modules.monitor.models import MetricRecord, Alarm, AlarmStatus, MetricType, MonitorJob
from modules.training.models import TrainingLab, TrainingSession, FaultInjection, OperationLog, LabStatus
from modules.ai_text.models import AILog
from modules.system.models import SystemConfig, BackgroundTask


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="session")
async def test_engine():
    """创建SQLite测试数据库引擎 - StaticPool确保所有连接共享同一内存数据库"""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def test_session_factory(test_engine):
    """创建测试session工厂"""
    return async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)


@pytest_asyncio.fixture
async def client(test_engine, test_session_factory, monkeypatch):
    """创建测试客户端，覆盖数据库依赖"""
    import core.database as db_module
    db_module._engine = test_engine
    db_module._session_factory = test_session_factory

    monkeypatch.setenv("JWT_SECRET_KEY", "test-jwt-secret-key-for-testing-only-32chars!")
    monkeypatch.setenv("JWT_ALGORITHM", "HS256")
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", "480")
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LLM_BASE_URL", "http://localhost:11434")
    monkeypatch.setenv("LLM_MODEL", "qwen2.5:7b")

    from core.config import get_settings
    get_settings.cache_clear()

    async def fake_init_db():
        db_module._engine = test_engine
        db_module._session_factory = test_session_factory
        return test_engine, test_session_factory

    async def fake_close_db():
        # The session-scoped in-memory engine is disposed by test_engine.
        return None

    # 覆盖数据库依赖
    async def override_get_db():
        async with test_session_factory() as session:
            yield session

    from main import app
    monkeypatch.setattr("main.init_db", fake_init_db)
    monkeypatch.setattr("main.close_db", fake_close_db)
    monkeypatch.setattr("main.start_monitor_scheduler", lambda: None)
    monkeypatch.setattr("main.shutdown_monitor_scheduler", lambda: None)
    app.dependency_overrides[get_async_session] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()


@pytest.fixture
def mock_env(monkeypatch):
    """设置测试环境变量"""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LLM_BASE_URL", "http://localhost:11434")
    monkeypatch.setenv("LLM_MODEL", "qwen2.5:7b")
    monkeypatch.setenv("LLM_API_KEY", "")
    monkeypatch.setenv("LLM_MAX_TOKENS", "2048")
    monkeypatch.setenv("LLM_TEMPERATURE", "0.3")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-jwt-secret-key-for-testing-only-32chars!")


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
