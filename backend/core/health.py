"""健康检查探针"""
import time
from datetime import datetime
from core.config import get_settings
from core.logger import get_logger

logger = get_logger("health")
_app_start_time = time.monotonic()


async def get_health_status() -> dict:
    """获取系统健康状态"""
    settings = get_settings()
    overall_status = "healthy"
    components = {}

    # MySQL检查
    try:
        from core.database import get_session_factory
        from sqlalchemy import text
        session_factory = get_session_factory()
        if session_factory is None:
            raise RuntimeError("数据库未初始化")
        start = time.monotonic()
        async with session_factory() as db:
            await db.execute(text("SELECT 1"))
        latency = round((time.monotonic() - start) * 1000, 1)
        components["mysql"] = {"status": "healthy", "latency_ms": latency}
    except Exception as e:
        overall_status = "unhealthy"
        components["mysql"] = {"status": "unhealthy", "error": str(e)}

    # LLM检查
    try:
        from core.llm_provider import create_llm_provider
        provider = create_llm_provider()
        is_healthy = await provider.health_check()
        components["llm"] = {"status": "healthy" if is_healthy else "unavailable", "provider": settings.llm_provider, "model": settings.llm_model}
        if not is_healthy:
            overall_status = "degraded"
    except Exception:
        components["llm"] = {"status": "unavailable"}
        overall_status = "degraded"

    return {
        "status": overall_status,
        "version": settings.app_version,
        "uptime_seconds": round(time.monotonic() - _app_start_time, 1),
        "components": components,
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }
