"""Scheduler 模块 — 扫描调度

职责:
    - 按配置间隔触发扫描任务
    - 支持暂停/恢复
    - 随机延迟（防检测）
    - 动态频率调整
    - 防止定时器漂移

不负责:
    - 具体扫描逻辑
"""

from __future__ import annotations

import random
import threading
import time
from typing import TYPE_CHECKING

from order_monitor.core.event_bus import Event
from order_monitor.core.events import EventType
from order_monitor.utils.logger import get_module_logger

if TYPE_CHECKING:
    from order_monitor.config.config import SchedulerConfig
    from order_monitor.core.event_bus import EventBus

logger = get_module_logger("scheduler")


class Scheduler:
    """扫描调度器

    使用精确计时防止长时间运行的定时器漂移。

    Usage:
        scheduler = Scheduler(event_bus, config)
        scheduler.start()
        scheduler.pause()
        scheduler.resume()
        scheduler.stop()
    """

    def __init__(self, event_bus: EventBus, config: SchedulerConfig) -> None:
        self._event_bus = event_bus
        self._config = config
        self._running = False
        self._interval = config.min_interval
        self._timer: threading.Timer | None = None
        self._dynamic = config.dynamic_frequency
        self._lock = threading.Lock()
        self._next_tick_time: float = 0
        self._tick_count = 0

    def start(self) -> None:
        """启动调度"""
        with self._lock:
            if self._running:
                return
            self._running = True
            self._schedule_next()
        logger.info(f"Scheduler started (interval={self._interval}s)")

    def pause(self) -> None:
        """暂停调度"""
        with self._lock:
            self._running = False
            if self._timer:
                self._timer.cancel()
                self._timer = None
        logger.info("Scheduler paused")

    def resume(self) -> None:
        """恢复调度"""
        with self._lock:
            if self._running:
                return
            self._running = True
            self._schedule_next()
        logger.info("Scheduler resumed")

    def stop(self) -> None:
        """停止调度"""
        with self._lock:
            self._running = False
            if self._timer:
                self._timer.cancel()
                self._timer = None
        logger.info("Scheduler stopped")

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def tick_count(self) -> int:
        return self._tick_count

    def set_interval(self, seconds: int) -> None:
        """修改扫描间隔"""
        self._interval = max(
            self._config.min_interval,
            min(seconds, self._config.max_interval),
        )
        logger.info(f"Interval set to {self._interval}s")

    def adjust_frequency(self, factor: float) -> None:
        """根据 Inspector 反馈调整频率

        Args:
            factor: 调整因子（<1 加速，>1 减速）
        """
        if not self._dynamic:
            return
        new_interval = int(self._interval * factor)
        self.set_interval(new_interval)

    def _schedule_next(self) -> None:
        """调度下一次扫描（精确计时）"""
        if not self._running:
            return

        delay = self._interval
        jitter = random.uniform(0.5, 3.0)
        delay = max(self._config.min_interval, delay + jitter)

        self._next_tick_time = time.monotonic() + delay
        self._timer = threading.Timer(delay, self._on_tick)
        self._timer.daemon = True
        self._timer.start()

    def _on_tick(self) -> None:
        """定时器回调（防止漂移）"""
        if not self._running:
            return

        self._tick_count += 1
        logger.debug(f"Scan triggered (tick #{self._tick_count})")

        self._event_bus.publish(Event(
            type=EventType.SCAN_START,
            data={"tick": self._tick_count},
            source="scheduler",
        ))

        # 检查是否需要补偿漂移
        if self._running:
            self._schedule_next()
