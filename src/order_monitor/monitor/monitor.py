"""Monitor 模块 — 微信窗口控制

职责:
    - 定位微信窗口
    - 进入小程序
    - 进入订单大厅
    - 刷新页面
    - 滚动列表
    - 返回顶部

不负责:
    - 截图、OCR、解析
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from typing import TYPE_CHECKING

from order_monitor.core.event_bus import Event
from order_monitor.core.events import EventType
from order_monitor.utils.exceptions import WeChatNotFoundError, WindowAccessError
from order_monitor.utils.logger import get_module_logger

if TYPE_CHECKING:
    from order_monitor.config.config import MonitorConfig
    from order_monitor.core.event_bus import EventBus

logger = get_module_logger("monitor")


@dataclass
class WindowInfo:
    """窗口信息"""
    x: int
    y: int
    width: int
    height: int


class Monitor:
    """微信窗口控制

    通过 macOS Accessibility API 控制微信 PC 版。

    Usage:
        monitor = Monitor(event_bus, config)
        window = monitor.find_wechat_window()
        monitor.scroll_list(times=5)
    """

    def __init__(self, event_bus: EventBus, config: MonitorConfig) -> None:
        self._event_bus = event_bus
        self._config = config
        self._target_app = config.target_app

    def find_wechat_window(self) -> WindowInfo:
        """定位微信窗口

        Returns:
            窗口信息

        Raises:
            WeChatNotFoundError: 微信未运行
        """
        script = f'''
        tell application "System Events"
            set appProcess to first process whose name is "{self._target_app}"
            set appWindow to first window of appProcess
            set {{x, y}} to position of appWindow
            set {{w, h}} to size of appWindow
            return {{x, y, w, h}}
        end tell
        '''
        try:
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True, text=True, timeout=5,
            )
            if result.returncode == 0:
                parts = result.stdout.strip().split(", ")
                window = WindowInfo(
                    x=int(parts[0]),
                    y=int(parts[1]),
                    width=int(parts[2]),
                    height=int(parts[3]),
                )
                self._event_bus.publish(Event(
                    type=EventType.MONITOR_WINDOW_FOUND,
                    data={"window": window},
                    source="monitor",
                ))
                logger.info(f"WeChat window found: {window}")
                return window
            else:
                raise WeChatNotFoundError(
                    f"Cannot find {self._target_app} window: {result.stderr}"
                )
        except FileNotFoundError:
            raise WeChatNotFoundError("osascript not found (not macOS?)")
        except Exception as e:
            if isinstance(e, WeChatNotFoundError):
                raise
            raise WindowAccessError(f"Failed to access window: {e}")

    def navigate_to_mini_app(self) -> bool:
        """进入小程序（需根据实际 UI 定制）"""
        logger.info("Navigating to mini app...")
        # TODO: 实现具体的小程序导航逻辑
        # 通常通过搜索小程序名称或点击最近使用
        self._event_bus.publish(Event(
            type=EventType.MONITOR_NAVIGATED,
            data={"target": "mini_app"},
            source="monitor",
        ))
        return True

    def navigate_to_order_hall(self) -> bool:
        """进入订单大厅"""
        logger.info("Navigating to order hall...")
        # TODO: 实现具体的订单大厅导航
        self._event_bus.publish(Event(
            type=EventType.MONITOR_NAVIGATED,
            data={"target": "order_hall"},
            source="monitor",
        ))
        return True

    def refresh_page(self) -> bool:
        """刷新页面"""
        logger.info("Refreshing page...")
        # 模拟下拉刷新或 Cmd+R
        script = '''
        tell application "System Events"
            keystroke "r" using {command down}
        end tell
        '''
        try:
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True, text=True, timeout=5,
            )
            success = result.returncode == 0
            if success:
                self._event_bus.publish(Event(
                    type=EventType.MONITOR_REFRESHED,
                    source="monitor",
                ))
            return success
        except Exception as e:
            logger.error(f"Refresh failed: {e}")
            return False

    def scroll_list(self, times: int = 1) -> bool:
        """滚动列表

        Args:
            times: 滚动次数
        """
        logger.info(f"Scrolling list {times} times...")
        import time

        for i in range(times):
            script = '''
            tell application "System Events"
                scroll area 1 of window 1 of process "微信" ¬
                    scroll line -10
            end tell
            '''
            try:
                subprocess.run(
                    ["osascript", "-e", script],
                    capture_output=True, text=True, timeout=5,
                )
                self._event_bus.publish(Event(
                    type=EventType.MONITOR_SCROLLED,
                    data={"step": i + 1, "total": times},
                    source="monitor",
                ))
                # 随机延迟
                import random
                delay = random.uniform(0.3, 1.0)
                time.sleep(delay)
            except Exception as e:
                logger.error(f"Scroll failed at step {i + 1}: {e}")
                return False

        self._event_bus.publish(Event(
            type=EventType.MONITOR_SCROLL_COMPLETE,
            data={"times": times},
            source="monitor",
        ))
        return True

    def scroll_to_top(self) -> bool:
        """返回顶部"""
        logger.info("Scrolling to top...")
        # Cmd+Home 或多次向上滚动
        script = '''
        tell application "System Events"
            key code 115 using {command down}
        end tell
        '''
        try:
            subprocess.run(
                ["osascript", "-e", script],
                capture_output=True, text=True, timeout=5,
            )
            self._event_bus.publish(Event(
                type=EventType.MONITOR_RETURNED_TOP,
                source="monitor",
            ))
            return True
        except Exception as e:
            logger.error(f"Scroll to top failed: {e}")
            return False
