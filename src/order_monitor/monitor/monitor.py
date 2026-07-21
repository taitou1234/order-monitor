"""Monitor 模块 — 微信窗口控制

职责:
    - 定位微信窗口
    - 进入小程序
    - 进入订单大厅
    - 刷新页面
    - 智能滚动（到底自动停止）
    - 返回顶部

不负责:
    - 截图、OCR、解析
"""

from __future__ import annotations

import hashlib
import subprocess
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

from order_monitor.core.event_bus import Event
from order_monitor.core.events import EventType
from order_monitor.utils.exceptions import WeChatNotFoundError, WindowAccessError
from order_monitor.utils.logger import get_module_logger

if TYPE_CHECKING:
    from order_monitor.capture.capture import Capture
    from order_monitor.config.config import MonitorConfig
    from order_monitor.core.event_bus import EventBus
    from order_monitor.ocr.ocr_engine import OCRManager

logger = get_module_logger("monitor")

# 到底提示关键词
BOTTOM_KEYWORDS = [
    "没有更多", "已经到底", "到底了", "没有更多了",
    "暂无更多", "加载完毕", "没有数据", "无更多",
]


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
    支持智能滚动：截图对比 + OCR 检测到底提示。

    Usage:
        monitor = Monitor(event_bus, config)
        window = monitor.find_wechat_window()
        monitor.scroll_list(capture, ocr)
    """

    def __init__(self, event_bus: EventBus, config: MonitorConfig) -> None:
        self._event_bus = event_bus
        self._config = config
        self._target_app = config.target_app
        self._max_scroll = config.scroll_times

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
                time.sleep(1)  # 等待刷新完成
                self._event_bus.publish(Event(
                    type=EventType.MONITOR_REFRESHED,
                    source="monitor",
                ))
            return success
        except Exception as e:
            logger.error(f"Refresh failed: {e}")
            return False

    def scroll_list(
        self,
        capture: Capture,
        ocr: OCRManager,
    ) -> int:
        """智能滚动列表（自动判断到底停止）

        优化策略：
        1. 先截图对比，页面没变直接跳过 OCR
        2. 只在页面变化时才跑 OCR 检测到底
        3. 只保留最近两张截图的 hash，不存图片
        4. 滚动后立即释放前一张截图
        """
        logger.info(f"Smart scroll (max={self._max_scroll})...")
        import random

        scroll_count = 0
        last_hash = ""

        for i in range(self._max_scroll):
            # 截图（滚动前）
            try:
                before_img = capture.capture_window(self.find_wechat_window())
                before_hash = hashlib.md5(before_img).hexdigest()
                del before_img  # 立即释放
            except Exception as e:
                logger.warning(f"Screenshot before scroll failed: {e}")
                before_hash = ""

            # 执行滚动
            if not self._single_scroll():
                logger.warning(f"Scroll failed at step {i + 1}")
                break

            scroll_count += 1
            time.sleep(random.uniform(0.3, 0.8))

            # 截图（滚动后）
            try:
                after_img = capture.capture_window(self.find_wechat_window())
                after_hash = hashlib.md5(after_img).hexdigest()
            except Exception as e:
                logger.warning(f"Screenshot after scroll failed: {e}")
                continue

            # 策略1：截图对比（不跑 OCR，省时间）
            if before_hash and after_hash == before_hash:
                logger.info(f"Scroll stopped: screenshot unchanged at step {i + 1}")
                del after_img
                break

            # 策略2：OCR 检测到底提示（只在页面变化时跑）
            try:
                text = ocr.recognize(after_img)
                del after_img  # OCR 完立即释放图片
                if self._detect_bottom(text):
                    logger.info(f"Scroll stopped: bottom keyword detected at step {i + 1}")
                    break
            except Exception as e:
                logger.warning(f"OCR bottom detection failed: {e}")
                del after_img

            self._event_bus.publish(Event(
                type=EventType.MONITOR_SCROLLED,
                data={"step": i + 1, "max": self._max_scroll},
                source="monitor",
            ))

        self._event_bus.publish(Event(
            type=EventType.MONITOR_SCROLL_COMPLETE,
            data={"times": scroll_count},
            source="monitor",
        ))
        logger.info(f"Scroll completed: {scroll_count} times")
        return scroll_count

    def _single_scroll(self) -> bool:
        """执行一次滚动"""
        script = '''
        tell application "System Events"
            scroll area 1 of window 1 of process "微信" ¬
                scroll line -10
        end tell
        '''
        try:
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True, text=True, timeout=5,
            )
            return result.returncode == 0
        except Exception as e:
            logger.error(f"Single scroll failed: {e}")
            return False

    def _detect_bottom(self, text: str) -> bool:
        """检测 OCR 文本中是否包含到底提示"""
        if not text:
            return False
        text_lower = text.lower()
        return any(kw in text_lower for kw in BOTTOM_KEYWORDS)

    def scroll_to_top(self) -> bool:
        """返回顶部"""
        logger.info("Scrolling to top...")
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
