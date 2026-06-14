"""FastAPI应用入口"""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from core.config import get_settings
from core.database import init_db, close_db
from core.exceptions import register_exception_handlers
from core.logger import setup_logging


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    await init_db()
    yield
    await close_db()


settings = get_settings()

app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)


@app.get("/api/v1/health")
async def health_check():
    from core.health import get_health_status
    from fastapi.responses import JSONResponse
    result = await get_health_status()
    status_code = 503 if result["status"] == "unhealthy" else 200
    return JSONResponse(content=result, status_code=status_code)


# 注册路由
from modules.auth.router import router as auth_router
from modules.device.router import router as device_router
from modules.webssh.router import router as webssh_router
from modules.ai_text.router import router as ai_router
from modules.deploy.router import router as deploy_router
from modules.monitor.router import router as monitor_router
from modules.training.router import router as training_router

app.include_router(auth_router, prefix="/api/v1")
app.include_router(device_router, prefix="/api/v1")
app.include_router(webssh_router, prefix="/api/v1")
app.include_router(ai_router, prefix="/api/v1")
app.include_router(deploy_router, prefix="/api/v1")
app.include_router(monitor_router, prefix="/api/v1")
app.include_router(training_router, prefix="/api/v1")
