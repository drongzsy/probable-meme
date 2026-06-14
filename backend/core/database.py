"""SQLAlchemy异步引擎与会话管理"""
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from core.config import get_settings
from urllib.parse import quote_plus


class Base(DeclarativeBase):
    pass


engine = None
async_session_factory = None


async def init_db():
    """初始化数据库连接池"""
    global engine, async_session_factory
    settings = get_settings()
    # URL编码密码（处理特殊字符如@）
    encoded_password = quote_plus(settings.db_password)
    url = f"mysql+aiomysql://{settings.db_user}:{encoded_password}@{settings.db_host}:{settings.db_port}/{settings.db_name}"
    engine = create_async_engine(url, pool_size=settings.db_pool_size, max_overflow=settings.db_max_overflow, echo=settings.debug)
    async_session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def close_db():
    """关闭数据库连接池"""
    global engine
    if engine:
        await engine.dispose()


async def get_async_session():
    """FastAPI依赖注入：获取数据库会话"""
    async with async_session_factory() as session:
        try:
            yield session
        finally:
            await session.close()
