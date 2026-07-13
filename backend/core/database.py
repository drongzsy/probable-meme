"""SQLAlchemy异步引擎与会话管理"""
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from core.config import get_settings
from urllib.parse import quote_plus


class Base(DeclarativeBase):
    pass


# 使用模块级别的变量，而不是全局变量
_engine = None
_session_factory = None


def get_engine():
    """获取数据库引擎"""
    global _engine
    return _engine


def get_session_factory():
    """获取会话工厂"""
    global _session_factory
    return _session_factory


async def init_db():
    """初始化数据库连接池"""
    global _engine, _session_factory
    settings = get_settings()
    encoded_password = quote_plus(settings.db_password)
    url = f"mysql+aiomysql://{settings.db_user}:{encoded_password}@{settings.db_host}:{settings.db_port}/{settings.db_name}"
    _engine = create_async_engine(
        url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_pre_ping=True,
        pool_recycle=settings.db_pool_recycle,
        echo=settings.debug,
    )
    _session_factory = async_sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)
    return _engine, _session_factory


async def close_db():
    """关闭数据库连接池"""
    global _engine
    if _engine:
        await _engine.dispose()
        _engine = None


async def get_async_session():
    """FastAPI依赖注入：获取数据库会话"""
    factory = get_session_factory()
    if factory is None:
        raise RuntimeError("数据库未初始化，请先调用 init_db()")
    async with factory() as session:
        try:
            yield session
        finally:
            await session.close()
