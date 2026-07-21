"""事件总线模块

职责:
    - 线程安全的单例事件总线
    - 事件发布/订阅
    - 全局监听（Inspector、Logger）
    - 事件历史记录

所有模块通过 EventBus 通信，禁止直接调用。

Usage:
    bus = EventBus()
    bus.publish(Event(type="scan.start"))
    bus.subscribe("scan.start", handler)
"""

from __future__ import annotations

import threading
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable


@dataclass
class Event:
    """事件基类

    Attributes:
        type: 事件类型，如 "scan.start"
        data: 事件负载数据
        event_id: 唯一事件 ID
        timestamp: 事件时间戳
        source: 来源模块名
        correlation_id: 关联 ID（追踪一次扫描流程）
    """
    type: str
    data: Any = None
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = field(default_factory=datetime.now)
    source: str = ""
    correlation_id: str | None = None


class EventBus:
    """线程安全单例事件总线

    所有模块通过 EventBus 发布和订阅事件，禁止模块间直接调用。

    Usage:
        bus = EventBus()
        bus.subscribe("scan.start", my_handler)
        bus.publish(Event(type="scan.start", data={"interval": 30}))
    """

    _instance: EventBus | None = None
    _lock = threading.Lock()

    def __new__(cls) -> EventBus:
        with cls._lock:
            if cls._instance is None:
                inst = super().__new__(cls)
                inst._subscribers: dict[str, list[Callable[[Event], None]]] = defaultdict(list)
                inst._global_subscribers: list[Callable[[Event], None]] = []
                inst._event_lock = threading.Lock()
                inst._history: list[Event] = []
                inst._max_history = 5000
                inst._error_count = 0
                cls._instance = inst
            return cls._instance

    def publish(self, event: Event) -> None:
        """发布事件（同步）

        通知所有订阅了该事件类型的处理器，以及全局订阅者。
        单个处理器异常不会阻断事件传播。

        Args:
            event: 要发布的事件
        """
        with self._event_lock:
            # 记录历史
            self._history.append(event)
            if len(self._history) > self._max_history:
                self._history = self._history[-self._max_history // 2:]

            # 特定类型订阅者
            for handler in self._subscribers.get(event.type, []):
                try:
                    handler(event)
                except Exception:
                    # 订阅者异常不阻断传播
                    pass

            # 全局订阅者
            for handler in self._global_subscribers:
                try:
                    handler(event)
                except Exception:
                    pass

    def subscribe(self, event_type: str, handler: Callable[[Event], None]) -> None:
        """订阅特定事件类型

        Args:
            event_type: 事件类型字符串
            handler: 事件处理函数
        """
        with self._event_lock:
            if handler not in self._subscribers[event_type]:
                self._subscribers[event_type].append(handler)

    def subscribe_all(self, handler: Callable[[Event], None]) -> None:
        """订阅所有事件（用于 Inspector、Logger）

        Args:
            handler: 事件处理函数
        """
        with self._event_lock:
            if handler not in self._global_subscribers:
                self._global_subscribers.append(handler)

    def unsubscribe(self, event_type: str, handler: Callable[[Event], None]) -> None:
        """取消订阅

        Args:
            event_type: 事件类型
            handler: 要移除的处理函数
        """
        with self._event_lock:
            if handler in self._subscribers[event_type]:
                self._subscribers[event_type].remove(handler)

    def get_history(
        self, event_type: str | None = None, limit: int = 100
    ) -> list[Event]:
        """获取事件历史

        Args:
            event_type: 过滤事件类型，None 返回所有
            limit: 返回数量上限

        Returns:
            事件列表
        """
        if event_type:
            return [e for e in self._history if e.type == event_type][-limit:]
        return self._history[-limit:]

    def clear(self) -> None:
        """清空所有订阅和历史"""
        with self._event_lock:
            self._subscribers.clear()
            self._global_subscribers.clear()
            self._history.clear()

    @classmethod
    def reset_singleton(cls) -> None:
        """重置单例（用于测试）"""
        with cls._lock:
            cls._instance = None
