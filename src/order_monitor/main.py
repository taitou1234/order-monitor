"""Order Monitor 入口

初始化所有模块并启动应用。
"""

from __future__ import annotations

import atexit
import signal
import sys
from pathlib import Path

# 确保项目根目录在 Python 路径中
ROOT_DIR = Path(__file__).parent.parent.parent
if str(ROOT_DIR / "src") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "src"))

from order_monitor.capture.capture import Capture
from order_monitor.config.config import Config
from order_monitor.core.event_bus import Event, EventBus
from order_monitor.core.events import EventType
from order_monitor.core.scheduler import Scheduler
from order_monitor.core.state_manager import StateManager, SystemState
from order_monitor.database.db import Database
from order_monitor.inspector.inspector import Inspector
from order_monitor.models.order import Order, OrderStatus
from order_monitor.ocr.ocr_engine import OCRManager
from order_monitor.parser.parser import Parser
from order_monitor.utils.logger import get_module_logger, setup_logger


class OrderMonitorApp:
    """Order Monitor 应用主类"""

    def __init__(self) -> None:
        # 1. 配置
        self.config = Config(ROOT_DIR / "config" / "default.yaml")

        # 2. 日志
        setup_logger(log_dir=ROOT_DIR / "logs")
        self.logger = get_module_logger("main")

        # 3. 核心
        self.event_bus = EventBus()
        self.state_manager = StateManager(self.event_bus)

        # 4. 数据层
        db_path = ROOT_DIR / self.config.database.path
        self.database = Database(db_path)

        # 5. 采集链路
        self.capture = Capture(self.event_bus, self.config.capture)
        self.ocr = OCRManager(self.event_bus, self.config.ocr)
        self.parser = Parser(self.event_bus, self.config.parser)

        # 6. 调度与健康
        self.scheduler = Scheduler(self.event_bus, self.config.scheduler)
        self.inspector = Inspector(self.event_bus, self.config.inspector)

        # 7. 注册事件处理
        self._register_handlers()

        # 8. 注册清理函数
        atexit.register(self.stop)

        self.logger.info("Order Monitor initialized")

    def _register_handlers(self) -> None:
        """注册事件处理器"""
        # 扫描完成后保存订单
        self.event_bus.subscribe(EventType.PARSE_DONE, self._on_parse_done)

        # 状态变更日志
        self.event_bus.subscribe(EventType.STATE_CHANGED, self._on_state_changed)

        # Inspector 重试请求
        self.event_bus.subscribe(EventType.RETRY_REQUEST, self._on_retry_request)

        # 监控错误处理
        self.event_bus.subscribe(EventType.MONITOR_ERROR, self._on_monitor_error)
        self.event_bus.subscribe(EventType.CAPTURE_ERROR, self._on_capture_error)
        self.event_bus.subscribe(EventType.OCR_ERROR, self._on_ocr_error)

    def _on_parse_done(self, event: Event) -> None:
        """解析完成 → 保存到数据库"""
        if isinstance(event.data, dict) and "orders" in event.data:
            orders = event.data["orders"]
            for order in orders:
                is_new = self.database.save_order(order)
                if is_new:
                    self.event_bus.publish(Event(
                        type=EventType.DB_SAVED,
                        data={"hash": order.hash, "title": order.title},
                        source="database",
                    ))
                    self.logger.info(f"New order saved: {order.title}")
                else:
                    self.event_bus.publish(Event(
                        type=EventType.DB_DUPLICATE,
                        data={"hash": order.hash},
                        source="database",
                    ))

    def _on_state_changed(self, event: Event) -> None:
        """状态变更日志"""
        if isinstance(event.data, dict):
            from_state = event.data.get("from", "?")
            to_state = event.data.get("to", "?")
            reason = event.data.get("reason", "")
            self.logger.info(f"State: {from_state} → {to_state} ({reason})")

    def _on_retry_request(self, event: Event) -> None:
        """Inspector 重试请求"""
        if isinstance(event.data, dict):
            module = event.data.get("module", "unknown")
            action = event.data.get("action", "retry")
            self.logger.warning(f"Retry requested: {action} for {module}")

    def _on_monitor_error(self, event: Event) -> None:
        """监控错误处理"""
        self.logger.error(f"Monitor error: {event.data}")

    def _on_capture_error(self, event: Event) -> None:
        """截图错误处理"""
        self.logger.error(f"Capture error: {event.data}")

    def _on_ocr_error(self, event: Event) -> None:
        """OCR 错误处理"""
        self.logger.error(f"OCR error: {event.data}")

    def run_scan_cycle(self) -> None:
        """执行一次完整扫描周期

        优化：页面没变化时跳过 OCR，节省时间和内存
        """
        import hashlib
        try:
            from order_monitor.core.state_manager import SystemState

            # 1. 定位微信
            self.state_manager.transition(SystemState.PREPARING, "scan start")
            window = self.monitor.find_wechat_window()

            # 2. 刷新页面
            self.state_manager.transition(SystemState.REFRESHING, "navigating")
            self.monitor.refresh_page()

            # 3. 智能滚动
            self.state_manager.transition(SystemState.SCROLLING, "scrolling")
            scroll_count = self.monitor.scroll_list(self.capture, self.ocr)

            # 4. 截图
            self.state_manager.transition(SystemState.CAPTURING, "capturing")
            image = self.capture.capture_window(window)

            # 5. 页面变化检测：对比上次截图 hash
            current_hash = hashlib.md5(image).hexdigest()
            if hasattr(self, '_last_scan_hash') and current_hash == self._last_scan_hash:
                self.logger.info("Page unchanged, skipping OCR/Parse")
                self.state_manager.transition(SystemState.COMPLETED, "page unchanged")
                self.state_manager.transition(SystemState.WAITING, "waiting next")
                self.state_manager.transition(SystemState.IDLE, "ready")
                return
            self._last_scan_hash = current_hash

            # 6. OCR
            self.state_manager.transition(SystemState.OCR, "ocr")
            text = self.ocr.recognize(image)
            del image  # OCR 完立即释放图片

            # 7. 解析
            self.state_manager.transition(SystemState.PARSING, "parsing")
            orders = self.parser.parse(text)
            del text  # 解析完释放文本

            # 8. 存储
            self.state_manager.transition(SystemState.SAVING, "saving")
            for order in orders:
                is_new = self.database.save_order(order)
                if is_new:
                    self.event_bus.publish(Event(
                        type=EventType.DB_SAVED,
                        data={"hash": order.hash, "title": order.title},
                        source="database",
                    ))

            # 9. 完成
            self.state_manager.transition(SystemState.COMPLETED, "scan done")
            self.state_manager.transition(SystemState.WAITING, "waiting next")
            self.state_manager.transition(SystemState.IDLE, "ready")

            self.logger.info(f"Scan cycle done: {len(orders)} orders, {scroll_count} scrolls")

        except Exception as e:
            self.logger.error(f"Scan cycle failed: {e}")
            try:
                from order_monitor.core.state_manager import SystemState
                if self.state_manager.can_transition(SystemState.ERROR):
                    self.state_manager.transition(SystemState.ERROR, str(e))
            except Exception:
                pass

    def start(self) -> None:
        """启动应用"""
        self.logger.info("Starting Order Monitor...")
        self.inspector.start()
        self.scheduler.start()
        self.logger.info("Order Monitor started")

    def stop(self) -> None:
        """停止应用（幂等）"""
        if self.state_manager.get_state() == SystemState.STOPPED:
            return
        self.logger.info("Stopping Order Monitor...")
        self.scheduler.stop()
        self.inspector.stop()
        try:
            self.state_manager.transition(SystemState.STOPPED, "user stop")
        except Exception:
            pass
        self.database.close()
        self.logger.info("Order Monitor stopped")


def main() -> None:
    """应用入口"""
    app = OrderMonitorApp()

    # 注册信号处理
    def signal_handler(sig, frame):
        app.logger.info(f"Signal {sig} received, shutting down...")
        app.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    try:
        # 检查是否可以启动 UI
        try:
            from PySide6.QtWidgets import QApplication
            has_qt = True
        except ImportError:
            has_qt = False

        if has_qt:
            run_qt_app(app)
        else:
            run_headless(app)
    except KeyboardInterrupt:
        app.stop()
    except Exception as e:
        app.logger.error(f"Fatal error: {e}")
        app.stop()
        raise


def run_qt_app(order_app: OrderMonitorApp) -> None:
    """运行 PySide6 GUI 模式"""
    from PySide6.QtWidgets import QApplication

    from order_monitor.ui.main_window import MainWindow

    qt_app = QApplication(sys.argv)
    window = MainWindow()
    window.set_database(order_app.database)

    # 桥接事件到 UI
    order_app.event_bus.subscribe_all(lambda e: _bridge_to_ui(window, e))

    # 连接控制按钮
    window.control_bar.start_clicked.connect(order_app.start)
    window.control_bar.pause_clicked.connect(order_app.scheduler.pause)
    window.control_bar.stop_clicked.connect(order_app.stop)

    # 初始统计
    stats = order_app.database.get_stats()
    window.update_stats(stats["total"], stats["today"], stats["new"])

    window.show()
    order_app.start()

    sys.exit(qt_app.exec())


def _bridge_to_ui(window: MainWindow, event: Event) -> None:
    """事件桥接到 UI"""
    if event.type == EventType.STATE_CHANGED and isinstance(event.data, dict):
        window.update_state(event.data.get("to", ""))
    elif event.type in (EventType.DB_SAVED, EventType.DB_DUPLICATE):
        # 刷新统计（简单实现）
        pass


def run_headless(order_app: OrderMonitorApp) -> None:
    """无 UI 运行模式"""
    import time

    order_app.logger.info("Running in headless mode")
    order_app.start()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        order_app.stop()


if __name__ == "__main__":
    main()
