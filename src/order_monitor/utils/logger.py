"""日志模块

职责:
    - 统一日志配置
    - 按模块绑定
    - 按日期分文件
    - 支持控制台 + 文件输出

不负责:
    - 业务逻辑
"""

from __future__ import annotations

import sys
from pathlib import Path

from loguru import logger


def setup_logger(
    log_dir: str | Path = "logs",
    level: str = "DEBUG",
    rotation: str = "10 MB",
    retention: str = "30 days",
) -> None:
    """初始化 Loguru 日志配置

    Args:
        log_dir: 日志目录
        level: 日志级别
        rotation: 日志轮转大小
        retention: 日志保留时间
    """
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    # 移除默认 handler
    logger.remove()

    # 控制台输出（INFO 级别，简洁格式）
    logger.add(
        sys.stderr,
        level="INFO",
        format="<green>{time:HH:mm:ss}</green> | "
               "<level>{level: <7}</level> | "
               "<cyan>{extra[module]}</cyan> | "
               "<level>{message}</level>",
        filter=lambda record: "module" in record["extra"],
    )

    # 文件输出（DEBUG 级别，详细格式）
    logger.add(
        log_path / "order_monitor_{time:YYYY-MM-DD}.log",
        level=level,
        format="{time:YYYY-MM-DD HH:mm:ss.SSS} | "
               "{level: <7} | "
               "{extra[module]} | "
               "{name}:{function}:{line} | "
               "{message}",
        rotation=rotation,
        retention=retention,
        encoding="utf-8",
        filter=lambda record: "module" in record["extra"],
    )

    # 错误日志单独文件
    logger.add(
        log_path / "error_{time:YYYY-MM-DD}.log",
        level="ERROR",
        format="{time:YYYY-MM-DD HH:mm:ss.SSS} | "
               "{level: <7} | "
               "{extra[module]} | "
               "{name}:{function}:{line} | "
               "{message}",
        rotation=rotation,
        retention=retention,
        encoding="utf-8",
        filter=lambda record: "module" in record["extra"],
    )


def get_module_logger(module_name: str):
    """获取模块绑定的 logger

    Args:
        module_name: 模块名称，如 "parser"、"database"

    Returns:
        绑定了模块名的 logger 实例

    Usage:
        logger = get_module_logger("parser")
        logger.info("Parsing started")
    """
    return logger.bind(module=module_name)
