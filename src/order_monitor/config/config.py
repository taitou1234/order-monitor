"""配置管理模块

职责:
    - 加载 YAML 配置文件
    - Pydantic 模型验证
    - 提供默认值
    - 支持配置覆盖

不负责:
    - 业务逻辑
    - 运行时状态管理
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field


class MonitorConfig(BaseModel):
    """监控配置"""
    target_app: str = "微信"
    scan_interval: int = Field(default=30, ge=5, le=300, description="扫描间隔（秒）")
    scroll_times: int = Field(default=5, ge=1, le=20, description="滚动次数")
    random_delay: bool = Field(default=True, description="随机延迟")
    random_delay_range: tuple[float, float] = Field(
        default=(0.5, 3.0), description="随机延迟范围（秒）"
    )


class CaptureConfig(BaseModel):
    """截图配置"""
    long_screenshot: bool = Field(default=True, description="长截图模式")
    scroll_overlap: int = Field(default=100, ge=50, le=200, description="滚动重叠像素")


class OCRConfig(BaseModel):
    """OCR 配置"""
    engine: Literal["apple_vision", "paddleocr"] = Field(
        default="apple_vision", description="OCR 引擎"
    )


class ParserConfig(BaseModel):
    """解析器配置"""
    fuzzy_threshold: float = Field(
        default=0.85, ge=0.5, le=1.0, description="模糊匹配阈值"
    )


class DatabaseConfig(BaseModel):
    """数据库配置"""
    path: str = Field(default="data/orders.db", description="数据库文件路径")
    wal_mode: bool = Field(default=True, description="WAL 模式")


class InspectorConfig(BaseModel):
    """Inspector 配置"""
    max_retries: int = Field(default=3, ge=0, le=10, description="最大重试次数")
    retry_backoff: float = Field(default=2.0, ge=1.0, le=5.0, description="重试退避因子")
    health_check_interval: int = Field(
        default=60, ge=10, le=600, description="健康检查间隔（秒）"
    )


class SchedulerConfig(BaseModel):
    """调度器配置"""
    dynamic_frequency: bool = Field(default=True, description="动态频率")
    min_interval: int = Field(default=10, ge=5, description="最小扫描间隔（秒）")
    max_interval: int = Field(default=120, ge=30, description="最大扫描间隔（秒）")


class UIConfig(BaseModel):
    """UI 配置"""
    theme: Literal["system", "light", "dark"] = Field(
        default="system", description="主题"
    )
    log_lines: int = Field(default=1000, ge=100, description="日志显示行数")


class AppConfig(BaseModel):
    """应用总配置"""
    monitor: MonitorConfig = Field(default_factory=MonitorConfig)
    capture: CaptureConfig = Field(default_factory=CaptureConfig)
    ocr: OCRConfig = Field(default_factory=OCRConfig)
    parser: ParserConfig = Field(default_factory=ParserConfig)
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    inspector: InspectorConfig = Field(default_factory=InspectorConfig)
    scheduler: SchedulerConfig = Field(default_factory=SchedulerConfig)
    ui: UIConfig = Field(default_factory=UIConfig)


class Config:
    """配置管理器

    支持点号路径访问，如 config.get("monitor.scan_interval")

    Usage:
        config = Config("config/default.yaml")
        interval = config.get("monitor.scan_interval", 30)
    """

    def __init__(self, config_path: str | Path = "config/default.yaml"):
        self._path = Path(config_path)
        self._raw: dict[str, Any] = {}
        self._app_config: AppConfig = AppConfig()
        self.load()

    def load(self) -> None:
        """加载并验证配置"""
        if self._path.exists():
            with open(self._path, encoding="utf-8") as f:
                self._raw = yaml.safe_load(f) or {}
        else:
            self._raw = {}

        self._app_config = AppConfig(**self._raw)

    def reload(self) -> None:
        """重新加载配置"""
        self.load()

    def get(self, key: str, default: Any = None) -> Any:
        """获取配置值，支持点号路径

        Args:
            key: 配置键，如 "monitor.scan_interval"
            default: 默认值

        Returns:
            配置值，如果不存在返回 default
        """
        parts = key.split(".")
        obj = self._raw
        for part in parts:
            if isinstance(obj, dict) and part in obj:
                obj = obj[part]
            else:
                return default
        return obj

    def get_section(self, section: str) -> dict[str, Any]:
        """获取整个配置段

        Args:
            section: 配置段名，如 "monitor"

        Returns:
            配置段字典
        """
        return self._raw.get(section, {})

    @property
    def app(self) -> AppConfig:
        """获取验证后的应用配置"""
        return self._app_config

    @property
    def monitor(self) -> MonitorConfig:
        return self._app_config.monitor

    @property
    def capture(self) -> CaptureConfig:
        return self._app_config.capture

    @property
    def ocr(self) -> OCRConfig:
        return self._app_config.ocr

    @property
    def parser(self) -> ParserConfig:
        return self._app_config.parser

    @property
    def database(self) -> DatabaseConfig:
        return self._app_config.database

    @property
    def inspector(self) -> InspectorConfig:
        return self._app_config.inspector

    @property
    def scheduler(self) -> SchedulerConfig:
        return self._app_config.scheduler

    @property
    def ui(self) -> UIConfig:
        return self._app_config.ui
