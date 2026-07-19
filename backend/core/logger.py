"""structlog日志配置"""
import structlog
import logging
import os
import tempfile
from logging.handlers import RotatingFileHandler
from core.config import get_settings

_configured = False


def _create_rotating_handler(path: str) -> RotatingFileHandler:
    """创建可轮转文件日志处理器，必要时回退到临时目录。"""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return RotatingFileHandler(path, maxBytes=50 * 1024 * 1024, backupCount=10, encoding="utf-8")
    except OSError:
        fallback_dir = os.path.join(tempfile.gettempdir(), "ip-sim-workbench-logs")
        os.makedirs(fallback_dir, exist_ok=True)
        fallback_path = os.path.join(fallback_dir, os.path.basename(path))
        return RotatingFileHandler(fallback_path, maxBytes=50 * 1024 * 1024, backupCount=10, encoding="utf-8")


def setup_logging():
    """配置结构化日志"""
    global _configured
    if _configured:
        return
    _configured = True

    settings = get_settings()
    log_dir = settings.log_dir

    shared_processors = [
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    structlog.configure(
        processors=[*shared_processors, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, settings.log_level))

    # 错误日志
    error_handler = _create_rotating_handler(os.path.join(log_dir, "error.log"))
    error_handler.setLevel(logging.ERROR)
    root_logger.addHandler(error_handler)

    # 各模块日志
    for module in ["deploy", "ssh", "ai", "monitor", "topology", "scheduler", "webssh", "audit"]:
        handler = _create_rotating_handler(os.path.join(log_dir, f"{module}.log"))
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger = logging.getLogger(module)
        logger.addHandler(handler)

    if settings.debug:
        console = logging.StreamHandler()
        root_logger.addHandler(console)


def get_logger(name: str):
    """获取logger实例"""
    setup_logging()
    return structlog.get_logger(name)
