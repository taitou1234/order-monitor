"""StateManager 单元测试"""

import pytest

from order_monitor.core.event_bus import EventBus
from order_monitor.core.state_manager import (
    StateManager,
    StateTransitionError,
    SystemState,
)


@pytest.fixture(autouse=True)
def reset():
    EventBus.reset_singleton()
    yield
    EventBus.reset_singleton()


@pytest.fixture
def sm():
    bus = EventBus()
    return StateManager(bus)


class TestStateManager:
    def test_initial_state(self, sm):
        assert sm.get_state() == SystemState.IDLE
        assert sm.get_previous() is None

    def test_valid_transition(self, sm):
        result = sm.transition(SystemState.PREPARING, "test")
        assert result is True
        assert sm.get_state() == SystemState.PREPARING
        assert sm.get_previous() == SystemState.IDLE

    def test_invalid_transition(self, sm):
        with pytest.raises(StateTransitionError):
            sm.transition(SystemState.SAVING, "invalid")

    def test_can_transition(self, sm):
        assert sm.can_transition(SystemState.PREPARING) is True
        assert sm.can_transition(SystemState.SAVING) is False

    def test_full_scan_flow(self, sm):
        """测试完整扫描流程状态转换"""
        sm.transition(SystemState.PREPARING)
        sm.transition(SystemState.REFRESHING)
        sm.transition(SystemState.SCROLLING)
        sm.transition(SystemState.CAPTURING)
        sm.transition(SystemState.OCR)
        sm.transition(SystemState.PARSING)
        sm.transition(SystemState.SAVING)
        sm.transition(SystemState.COMPLETED)
        sm.transition(SystemState.WAITING)
        sm.transition(SystemState.IDLE)
        assert sm.get_state() == SystemState.IDLE

    def test_error_recovery_flow(self, sm):
        """测试错误恢复流程"""
        sm.transition(SystemState.PREPARING)
        sm.transition(SystemState.ERROR)
        sm.transition(SystemState.RETRYING)
        # Retrying 可以回到 CAPTURING
        sm.transition(SystemState.CAPTURING)
        assert sm.get_state() == SystemState.CAPTURING

    def test_stop_from_any_state(self, sm):
        """测试从任意状态停止"""
        sm.transition(SystemState.PREPARING)
        sm.transition(SystemState.STOPPED)
        assert sm.get_state() == SystemState.STOPPED

    def test_restart_from_stopped(self, sm):
        """测试从停止状态重启"""
        sm.transition(SystemState.STOPPED)
        sm.transition(SystemState.IDLE)
        assert sm.get_state() == SystemState.IDLE

    def test_on_enter_callback(self, sm):
        """测试进入状态回调"""
        called = []
        sm.on_enter(SystemState.PREPARING, lambda: called.append("entered"))
        sm.transition(SystemState.PREPARING)
        assert called == ["entered"]

    def test_on_exit_callback(self, sm):
        """测试退出状态回调"""
        called = []
        sm.on_exit(SystemState.IDLE, lambda: called.append("exited"))
        sm.transition(SystemState.PREPARING)
        assert called == ["exited"]

    def test_callback_exception_does_not_break(self, sm):
        """测试回调异常不阻断转换"""
        sm.on_enter(SystemState.PREPARING, lambda: 1 / 0)
        result = sm.transition(SystemState.PREPARING)
        assert result is True

    def test_history(self, sm):
        sm.transition(SystemState.PREPARING, "reason1")
        sm.transition(SystemState.REFRESHING, "reason2")
        history = sm.get_history()
        assert len(history) == 2
        assert history[0] == (SystemState.PREPARING, "reason1")

    def test_state_changed_event(self, sm):
        """测试状态变更事件发布"""
        events = []
        EventBus().subscribe_all(lambda e: events.append(e))
        sm.transition(SystemState.PREPARING, "test")
        assert len(events) == 1
        assert events[0].type == "state.changed"
        assert events[0].data["from"] == "idle"
        assert events[0].data["to"] == "preparing"
