"""structlog日志配置"""
import structlog
import logging
import os
from logging.handlers import RotatingFileHandler
from core.config import get_settings

_configured = False


def setup_logging():
    """配置结构化日志"""
    global _configured
    if _configured:
        return
    _configured = True

    settings = get_settings()
    log_dir = settings.log_dir
    os.makedirs(log_dir, exist_ok=True)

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
    error_handler = RotatingFileHandler(os.path.join(log_dir, "error.log"), maxBytes=50*1024*1024, backupCount=10, encoding="utf-8")
    error_handler.setLevel(logging.ERROR)
    root_logger.addHandler(error_handler)

    # 各模块日志
    for module in ["deploy", "ssh", "ai", "monitor", "topology", "scheduler", "webssh", "audit"]:
        handler = RotatingFileHandler(os.path.join(log_dir, f"{module}.log"), maxBytes=50*1024*1024, backupCount=10, encoding="utf-8")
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
