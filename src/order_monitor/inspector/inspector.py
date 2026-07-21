"""Inspector 模块 — 健康检查

职责:
    - 全链路健康监控
    - 成功率统计
    - 连续失败检测
    - 自动重试
    - 自动恢复

不负责:
    - 具体业务逻辑
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING, Any

from order_monitor.core.event_bus import Event
from order_monitor.core.events import EventType
from order_monitor.utils.logger import get_module_logger

if TYPE_CHECKING:
    from order_monitor.config.config import InspectorConfig
    from order_monitor.core.event_bus import EventBus

logger = get_module_logger("inspector")


@dataclass
class ModuleHealth:
    """模块健康指标"""
    module: str
    success_count: int = 0
    failure_count: int = 0
    consecutive_failures: int = 0
    last_error: str | None = None
    last_success: datetime | None = None
    last_failure: datetime | None = None
    avg_response_ms: float = 0.0
    _response_times: list[float] = field(default_factory=list, repr=False)

    @property
    def success_rate(self) -> float:
        total = self.success_count + self.failure_count
        return self.success_count / total if total > 0 else 0.0

    @property
    def is_healthy(self) -> bool:
        return self.consecutive_failures < 3 and self.success_rate > 0.7


class Inspector:
    """健康检查器

    全程监听 EventBus 事件，统计各模块健康指标，
    检测异常时自动重试或恢复。

    Usage:
        inspector = Inspector(event_bus, config)
        report = inspector.check_health()
    """

    def __init__(self, event_bus: EventBus, config: InspectorConfig) -> None:
        self._event_bus = event_bus
        self._config = config
        self._metrics: dict[str, ModuleHealth] = {}
        self._lock = threading.Lock()
        self._check_timer: threading.Timer | None = None
        self._running = False

        # 监听所有事件
        self._event_bus.subscribe_all(self._on_event)

    def start(self) -> None:
        """启动健康检查定时器"""
        self._running = True
        self._schedule_check()
        logger.info("Inspector started")

    def stop(self) -> None:
        """停止健康检查"""
        self._running = False
        if self._check_timer:
            self._check_timer.cancel()
            self._check_timer = None
        logger.info("Inspector stopped")

    def check_health(self) -> dict[str, Any]:
        """检查系统健康状态

        Returns:
            健康报告字典
        """
        with self._lock:
            overall = all(m.is_healthy for m in self._metrics.values())
            report = {
                "overall_healthy": overall,
                "timestamp": datetime.now().isoformat(),
                "modules": {},
            }
            for name, health in self._metrics.items():
                report["modules"][name] = {
                    "healthy": health.is_healthy,
                    "success_rate": round(health.success_rate, 3),
                    "consecutive_failures": health.consecutive_failures,
                    "last_error": health.last_error,
                }

            if not overall:
                logger.warning(f"Health check: UNHEALTHY - {report}")

            return report

    def record_success(self, module: str, response_ms: float = 0) -> None:
        """记录模块操作成功"""
        with self._lock:
            health = self._get_or_create(module)
            health.success_count += 1
            health.consecutive_failures = 0
            health.last_success = datetime.now()
            if response_ms > 0:
                health._response_times.append(response_ms)
                if len(health._response_times) > 100:
                    health._response_times = health._response_times[-50:]
                health.avg_response_ms = sum(health._response_times) / len(
                    health._response_times
                )

    def record_failure(self, module: str, error: str = "") -> None:
        """记录模块操作失败"""
        with self._lock:
            health = self._get_or_create(module)
            health.failure_count += 1
            health.consecutive_failures += 1
            health.last_error = error
            health.last_failure = datetime.now()

            # 连续失败告警
            if health.consecutive_failures >= self._config.max_retries:
                self._event_bus.publish(Event(
                    type=EventType.HEALTH_CRITICAL,
                    data={
                        "module": module,
                        "consecutive_failures": health.consecutive_failures,
                        "error": error,
                    },
                    source="inspector",
                ))
                logger.error(
                    f"CRITICAL: {module} failed {health.consecutive_failures} "
                    f"times in a row: {error}"
                )
            elif health.consecutive_failures >= 2:
                self._event_bus.publish(Event(
                    type=EventType.HEALTH_WARNING,
                    data={"module": module, "failures": health.consecutive_failures},
                    source="inspector",
                ))

    def should_retry(self, module: str) -> bool:
        """是否应该重试"""
        with self._lock:
            health = self._metrics.get(module)
            if not health:
                return True
            return health.consecutive_failures < self._config.max_retries

    def get_recovery_action(self, module: str) -> str | None:
        """获取恢复动作"""
        with self._lock:
            health = self._metrics.get(module)
            if not health:
                return None
            if health.consecutive_failures >= self._config.max_retries:
                return "restart_module"
            if health.consecutive_failures >= 2:
                return "retry_with_backoff"
            return None

    def _on_event(self, event: Event) -> None:
        """事件处理器：自动记录成功/失败，忽略内部事件"""
        # 忽略高频内部事件，避免性能影响
        skip_types = {"state.changed", "log", "ui.command"}
        if event.type in skip_types:
            return

        if event.type.endswith(".error"):
            module = event.source or event.type.split(".")[0]
            error_msg = ""
            if isinstance(event.data, dict):
                error_msg = event.data.get("error", str(event.data))
            elif isinstance(event.data, str):
                error_msg = event.data
            self.record_failure(module, error_msg)
        elif event.type.endswith(".done") or event.type.endswith(".complete"):
            module = event.source or event.type.split(".")[0]
            self.record_success(module)

    def _get_or_create(self, module: str) -> ModuleHealth:
        """获取或创建模块健康指标"""
        if module not in self._metrics:
            self._metrics[module] = ModuleHealth(module=module)
        return self._metrics[module]

    def _schedule_check(self) -> None:
        """调度下一次健康检查"""
        if not self._running:
            return
        self._check_timer = threading.Timer(
            self._config.health_check_interval, self._periodic_check
        )
        self._check_timer.daemon = True
        self._check_timer.start()

    def _periodic_check(self) -> None:
        """定期健康检查"""
        report = self.check_health()
        if not report["overall_healthy"]:
            # 尝试恢复不健康的模块
            for module, info in report["modules"].items():
                if not info["healthy"]:
                    action = self.get_recovery_action(module)
                    if action:
                        self._event_bus.publish(Event(
                            type=EventType.RETRY_REQUEST,
                            data={"module": module, "action": action},
                            source="inspector",
                        ))
                        logger.info(f"Recovery action: {action} for {module}")

        self._schedule_check()
