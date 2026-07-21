"""状态管理模块

职责:
    - 统一管理系统运行状态
    - 强制合法状态转换
    - 进入/退出状态回调
    - 状态变更事件发布

系统共有 14 个状态，所有状态转换必须通过 StateManager。

Usage:
    sm = StateManager(event_bus)
    sm.transition(SystemState.PREPARING, "scan started")
"""

from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING, Callable

from .event_bus import Event

if TYPE_CHECKING:
    from .event_bus import EventBus


class SystemState(str, Enum):
    """系统状态枚举"""
    IDLE = "idle"
    PREPARING = "preparing"
    REFRESHING = "refreshing"
    SCROLLING = "scrolling"
    CAPTURING = "capturing"
    OCR = "ocr"
    PARSING = "parsing"
    SAVING = "saving"
    COMPLETED = "completed"
    WAITING = "waiting"
    RETRYING = "retrying"
    RECOVERING = "recovering"
    STOPPED = "stopped"
    ERROR = "error"


# 合法的状态转换表
TRANSITIONS: dict[SystemState, list[SystemState]] = {
    SystemState.IDLE: [SystemState.PREPARING, SystemState.STOPPED],
    SystemState.PREPARING: [SystemState.REFRESHING, SystemState.ERROR, SystemState.STOPPED],
    SystemState.REFRESHING: [SystemState.SCROLLING, SystemState.ERROR, SystemState.STOPPED],
    SystemState.SCROLLING: [SystemState.CAPTURING, SystemState.ERROR, SystemState.STOPPED],
    SystemState.CAPTURING: [SystemState.OCR, SystemState.ERROR, SystemState.STOPPED],
    SystemState.OCR: [
        SystemState.PARSING, SystemState.ERROR,
        SystemState.RETRYING, SystemState.STOPPED,
    ],
    SystemState.PARSING: [SystemState.SAVING, SystemState.ERROR, SystemState.STOPPED],
    SystemState.SAVING: [SystemState.COMPLETED, SystemState.ERROR, SystemState.STOPPED],
    SystemState.COMPLETED: [SystemState.WAITING, SystemState.IDLE, SystemState.STOPPED],
    SystemState.WAITING: [SystemState.IDLE, SystemState.STOPPED],
    SystemState.ERROR: [
        SystemState.RETRYING, SystemState.RECOVERING,
        SystemState.STOPPED, SystemState.IDLE,
    ],
    SystemState.RETRYING: [
        SystemState.CAPTURING, SystemState.OCR,
        SystemState.PARSING, SystemState.SAVING, SystemState.ERROR,
    ],
    SystemState.RECOVERING: [SystemState.IDLE, SystemState.ERROR, SystemState.STOPPED],
    SystemState.STOPPED: [SystemState.IDLE],
}


class StateTransitionError(Exception):
    """非法状态转换异常"""
    pass


class StateManager:
    """统一状态管理器

    所有系统状态变更必须通过此类。非法的状态转换会抛出 StateTransitionError。

    Usage:
        sm = StateManager(event_bus)
        sm.on_enter(SystemState.PREPARING, my_callback)
        sm.transition(SystemState.PREPARING, "scan triggered")
    """

    def __init__(self, event_bus: EventBus) -> None:
        self._event_bus = event_bus
        self._current = SystemState.IDLE
        self._previous: SystemState | None = None
        self._history: list[tuple[SystemState, str]] = []
        self._on_enter: dict[SystemState, list[Callable[[], None]]] = {}
        self._on_exit: dict[SystemState, list[Callable[[], None]]] = {}

    def transition(self, new_state: SystemState, reason: str = "") -> bool:
        """执行状态转换

        Args:
            new_state: 目标状态
            reason: 转换原因

        Returns:
            转换成功返回 True

        Raises:
            StateTransitionError: 如果转换不合法
        """
        allowed = TRANSITIONS.get(self._current, [])
        if new_state not in allowed:
            raise StateTransitionError(
                f"Cannot transition from '{self._current.value}' "
                f"to '{new_state.value}'. "
                f"Allowed: {[s.value for s in allowed]}"
            )

        # 退出动作
        self._run_callbacks(self._on_exit, self._current)

        # 执行转换
        self._previous = self._current
        self._current = new_state
        self._history.append((new_state, reason))

        # 进入动作
        self._run_callbacks(self._on_enter, new_state)

        # 发布状态变更事件
        self._event_bus.publish(Event(
            type="state.changed",
            data={
                "from": self._previous.value,
                "to": new_state.value,
                "reason": reason,
            },
            source="state_manager",
        ))

        return True

    def get_state(self) -> SystemState:
        """获取当前状态"""
        return self._current

    def get_previous(self) -> SystemState | None:
        """获取上一个状态"""
        return self._previous

    def can_transition(self, target: SystemState) -> bool:
        """检查是否可以转换到目标状态

        Args:
            target: 目标状态

        Returns:
            是否合法
        """
        return target in TRANSITIONS.get(self._current, [])

    def on_enter(self, state: SystemState, callback: Callable[[], None]) -> None:
        """注册进入状态回调

        Args:
            state: 目标状态
            callback: 回调函数
        """
        self._on_enter.setdefault(state, []).append(callback)

    def on_exit(self, state: SystemState, callback: Callable[[], None]) -> None:
        """注册退出状态回调

        Args:
            state: 源状态
            callback: 回调函数
        """
        self._on_exit.setdefault(state, []).append(callback)

    def get_history(self, limit: int = 50) -> list[tuple[SystemState, str]]:
        """获取状态变更历史

        Args:
            limit: 返回数量上限

        Returns:
            (状态, 原因) 元组列表
        """
        return self._history[-limit:]

    def _run_callbacks(
        self, callbacks: dict[SystemState, list[Callable[[], None]]], state: SystemState
    ) -> None:
        """执行回调列表"""
        for cb in callbacks.get(state, []):
            try:
                cb()
            except Exception:
                # 回调异常不应阻断状态转换
                pass

    @classmethod
    def reset_singleton(cls) -> None:
        """重置（用于测试，需配合 EventBus.reset_singleton）"""
        pass
