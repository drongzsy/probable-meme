"""统一异常定义与全局异常处理器"""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from core.logger import get_logger

logger = get_logger("error")


class AppException(Exception):
    """应用级异常基类"""
    def __init__(self, message: str, status_code: int = 400, detail: dict = None):
        self.message = message
        self.status_code = status_code
        self.detail = detail or {}
        super().__init__(message)


class DeployValidationError(AppException):
    def __init__(self, message: str):
        super().__init__(message, status_code=422)


class DeviceOfflineError(AppException):
    def __init__(self, device_hostname: str):
        super().__init__(f"设备 {device_hostname} 当前离线，无法执行操作", status_code=409)


class DeviceLockError(AppException):
    def __init__(self, device_hostname: str):
        super().__init__(f"设备 {device_hostname} 正在执行其他任务，请稍后重试", status_code=409)


class AuthenticationError(AppException):
    def __init__(self, message: str = "认证失败"):
        super().__init__(message, status_code=401)


class PermissionError(AppException):
    def __init__(self, message: str = "权限不足"):
        super().__init__(message, status_code=403)


def register_exception_handlers(app: FastAPI):
    @app.exception_handler(AppException)
    async def app_exception_handler(request: Request, exc: AppException):
        return JSONResponse(status_code=exc.status_code, content={
            "error": type(exc).__name__, "message": exc.message, "detail": exc.detail
        })

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        errors = []
        for err in exc.errors():
            loc = " → ".join(str(l) for l in err.get("loc", []))
            errors.append({"field": loc, "message": err.get("msg", "参数错误")})
        return JSONResponse(status_code=422, content={
            "error": "ValidationError", "message": "请求参数验证失败", "detail": errors
        })

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.critical("unhandled_exception", path=str(request.url), method=request.method, error=str(exc), exc_info=True)
        return JSONResponse(status_code=500, content={"error": "InternalServerError", "message": "服务器内部错误"})
