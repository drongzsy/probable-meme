"""FastAPI应用入口"""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from core.config import get_settings
from core.database import init_db, close_db, get_engine, get_session_factory
from core.exceptions import register_exception_handlers
from core.logger import setup_logging
from scheduler.monitor_scheduler import start_monitor_scheduler, shutdown_monitor_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not settings.jwt_secret_key:
        raise RuntimeError("jwt_secret_key 环境变量必须设置，不能使用空值")
    if len(settings.jwt_secret_key) < 32:
        import logging
        logging.getLogger("security").warning("JWT密钥长度不足32字符，建议使用更强的密钥")
    if not settings.fernet_key:
        import logging
        logging.getLogger("security").warning("fernet_key未配置，设备密码将以明文存储")
    setup_logging()
    engine, session_factory = await init_db()
    start_monitor_scheduler()
    yield
    shutdown_monitor_scheduler()
    await close_db()


settings = get_settings()

app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
    allow_headers=["Authorization", "Content-Type"],
)

register_exception_handlers(app)


@app.get("/api/v1/health")
async def health_check():
    from core.health import get_health_status
    from fastapi.responses import JSONResponse
    result = await get_health_status()
    status_code = 503 if result["status"] == "unhealthy" else 200
    return JSONResponse(content=result, status_code=status_code)


# 导入所有模型（确保SQLAlchemy能解析所有关系）
from modules.auth.models import User, AuditLog
from modules.device.models import Device, Topology, TopologyLink, TopologyVersion, TopologyRuntimeCheck
from modules.deploy.models import DeployTask, ConfigTemplate, ConfigVersion
from modules.monitor.models import MetricRecord, Alarm, MonitorJob
from modules.training.models import TrainingLab, TrainingSession, FaultInjection, OperationLog
from modules.ai_text.models import AILog

# 注册路由
from modules.auth.router import router as auth_router
from modules.device.router import router as device_router
from modules.webssh.router import router as webssh_router
from modules.ai_text.router import router as ai_router
from modules.deploy.router import router as deploy_router
from modules.monitor.router import router as monitor_router
from modules.training.router import router as training_router
from modules.system.router import router as system_router
from modules.dashboard.router import router as dashboard_router

app.include_router(auth_router, prefix="/api/v1")
app.include_router(device_router, prefix="/api/v1")
app.include_router(webssh_router, prefix="/api/v1")
app.include_router(ai_router, prefix="/api/v1")
app.include_router(deploy_router, prefix="/api/v1")
app.include_router(monitor_router, prefix="/api/v1")
app.include_router(training_router, prefix="/api/v1")
app.include_router(system_router, prefix="/api/v1")
app.include_router(dashboard_router, prefix="/api/v1")
