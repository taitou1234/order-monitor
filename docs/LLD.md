# LLD — 低层设计

> Order Monitor v1.0

---

## 1. 类设计

### 1.1 核心类图

```mermaid
classDiagram
    class EventBus {
        -_subscribers: dict
        +publish(event: Event)
        +subscribe(event_type: str, handler: Callable)
        +unsubscribe(event_type: str, handler: Callable)
    }

    class StateManager {
        -_current_state: SystemState
        -_history: list
        +transition(new_state: SystemState)
        +get_state() SystemState
        +get_history() list
        +can_transition(target: SystemState) bool
    }

    class Scheduler {
        -_interval: int
        -_timer: QTimer
        -_running: bool
        +start()
        +pause()
        +resume()
        +stop()
        +set_interval(seconds: int)
        -_on_tick()
    }

    class Monitor {
        -_config: MonitorConfig
        -_accessibility: AccessibilityService
        +find_wechat_window() Window
        +navigate_to_mini_app()
        +navigate_to_order_hall()
        +refresh_page()
        +scroll_list(times: int)
        +scroll_to_top()
    }

    class Capture {
        -_config: CaptureConfig
        +capture_window(window: Window) bytes
        +capture_long_scroll(window: Window, scrolls: int) bytes
        -_stitch_images(images: list~bytes__) bytes
        -_handle_retina(image: bytes) bytes
    }

    class OCREngine {
        <<interface>>
        +recognize(image: bytes) str
    }

    class AppleVisionOCR {
        +recognize(image: bytes) str
    }

    class PaddleOCR {
        +recognize(image: bytes) str
    }

    class Parser {
        -_config: ParserConfig
        +parse(text: str) Order
        +fix_ocr_errors(text: str) str
        +generate_hash(order: Order) str
        +fuzzy_match(order: Order, existing: list) MatchResult
    }

    class Database {
        -_db_path: str
        -_connection: Connection
        +save_order(order: Order) bool
        +update_order(hash: str) bool
        +query(filters: QueryFilter) list~Order__
        +delete(order_id: int) bool
        +get_stats() DatabaseStats
        +close()
    }

    class Inspector {
        -_metrics: dict
        -_check_interval: int
        +check_health() HealthReport
        +record_success(module: str)
        +record_failure(module: str, error: Exception)
        +should_retry(module: str) bool
        +get_recovery_action(module: str) RecoveryAction
        -_run_health_check()
    }

    class MainWindow {
        -_state_panel: StatePanel
        -_order_table: OrderTable
        -_log_panel: LogPanel
        -_search_bar: SearchBar
        +update_state(state: SystemState)
        +update_orders(orders: list~Order__)
        +append_log(message: str)
    }

    OCREngine <|.. AppleVisionOCR
    OCREngine <|.. PaddleOCR
    Scheduler --> EventBus
    Monitor --> EventBus
    Capture --> EventBus
    Parser --> EventBus
    Database --> EventBus
    Inspector --> EventBus
    MainWindow --> EventBus
```

---

## 2. 模块详细设计

### 2.1 EventBus

```python
# core/event_bus.py

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable
from collections import defaultdict
import threading


@dataclass
class Event:
    """事件基类"""
    type: str
    data: Any = None
    timestamp: datetime = field(default_factory=datetime.now)
    source: str = ""


class EventBus:
    """线程安全的事件总线"""

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._subscribers = defaultdict(list)
                cls._instance._global_subscribers = []
                cls._instance._event_lock = threading.Lock()
            return cls._instance

    def publish(self, event: Event) -> None:
        """发布事件"""
        with self._event_lock:
            # 通知特定事件订阅者
            for handler in self._subscribers.get(event.type, []):
                handler(event)
            # 通知全局订阅者
            for handler in self._global_subscribers:
                handler(event)

    def subscribe(self, event_type: str, handler: Callable[[Event], None]) -> None:
        """订阅特定事件"""
        with self._event_lock:
            self._subscribers[event_type].append(handler)

    def subscribe_all(self, handler: Callable[[Event], None]) -> None:
        """订阅所有事件（用于 Logger、Inspector）"""
        with self._event_lock:
            self._global_subscribers.append(handler)

    def unsubscribe(self, event_type: str, handler: Callable) -> None:
        """取消订阅"""
        with self._event_lock:
            if handler in self._subscribers[event_type]:
                self._subscribers[event_type].remove(handler)
```

### 2.2 StateManager

```python
# core/state_manager.py

from enum import Enum
from typing import Optional
from datetime import datetime
from dataclasses import dataclass, field


class SystemState(Enum):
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
TRANSITIONS = {
    SystemState.IDLE: [SystemState.PREPARING, SystemState.STOPPED],
    SystemState.PREPARING: [SystemState.REFRESHING, SystemState.ERROR, SystemState.STOPPED],
    SystemState.REFRESHING: [SystemState.SCROLLING, SystemState.ERROR, SystemState.STOPPED],
    SystemState.SCROLLING: [SystemState.CAPTURING, SystemState.ERROR, SystemState.STOPPED],
    SystemState.CAPTURING: [SystemState.OCR, SystemState.ERROR, SystemState.STOPPED],
    SystemState.OCR: [SystemState.PARSING, SystemState.ERROR, SystemState.STOPPED, SystemState.RETRYING],
    SystemState.PARSING: [SystemState.SAVING, SystemState.ERROR, SystemState.STOPPED],
    SystemState.SAVING: [SystemState.COMPLETED, SystemState.ERROR, SystemState.STOPPED],
    SystemState.COMPLETED: [SystemState.WAITING, SystemState.IDLE, SystemState.STOPPED],
    SystemState.WAITING: [SystemState.IDLE, SystemState.STOPPED],
    SystemState.ERROR: [SystemState.RETRYING, SystemState.RECOVERING, SystemState.STOPPED, SystemState.IDLE],
    SystemState.RETRYING: [SystemState.CAPTURING, SystemState.OCR, SystemState.PARSING,
                          SystemState.SAVING, SystemState.ERROR],
    SystemState.RECOVERING: [SystemState.IDLE, SystemState.ERROR, SystemState.STOPPED],
    SystemState.STOPPED: [SystemState.IDLE],
}


@dataclass
class StateRecord:
    state: SystemState
    timestamp: datetime = field(default_factory=datetime.now)
    reason: str = ""


class StateManager:
    """统一状态管理"""

    def __init__(self, event_bus):
        self._current = SystemState.IDLE
        self._history: list[StateRecord] = []
        self._event_bus = event_bus
        self._previous_state: Optional[SystemState] = None

    def transition(self, new_state: SystemState, reason: str = "") -> bool:
        """状态转换，返回是否成功"""
        if new_state not in TRANSITIONS.get(self._current, []):
            return False

        self._previous_state = self._current
        self._current = new_state
        record = StateRecord(state=new_state, reason=reason)
        self._history.append(record)

        self._event_bus.publish(Event(
            type="state.changed",
            data={
                "from": self._previous_state,
                "to": new_state,
                "reason": reason,
            }
        ))
        return True

    def get_state(self) -> SystemState:
        return self._current

    def get_previous_state(self) -> Optional[SystemState]:
        return self._previous_state

    def can_transition(self, target: SystemState) -> bool:
        return target in TRANSITIONS.get(self._current, [])
```

### 2.3 Scheduler

```python
# core/scheduler.py

import random
from PySide6.QtCore import QTimer


class Scheduler:
    """扫描调度器"""

    def __init__(self, event_bus, config):
        self._event_bus = event_bus
        self._config = config
        self._timer = QTimer()
        self._timer.timeout.connect(self._on_tick)
        self._running = False
        self._interval = config.get("scan_interval", 30) * 1000  # ms
        self._random_delay = config.get("random_delay", True)
        self._random_range = config.get("random_delay_range", [0.5, 3.0])

    def start(self) -> None:
        self._running = True
        self._schedule_next()

    def pause(self) -> None:
        self._running = False
        self._timer.stop()

    def resume(self) -> None:
        self._running = True
        self._schedule_next()

    def stop(self) -> None:
        self._running = False
        self._timer.stop()

    def set_interval(self, seconds: int) -> None:
        self._interval = seconds * 1000

    def _schedule_next(self) -> None:
        if not self._running:
            return
        delay = self._interval
        if self._random_delay:
            jitter = random.uniform(*self._random_range) * 1000
            delay += int(jitter)
        self._timer.start(delay)

    def _on_tick(self) -> None:
        if self._running:
            self._event_bus.publish(Event(type="scan.start"))
            self._schedule_next()
```

### 2.4 Monitor

```python
# monitor/monitor.py

import subprocess
from typing import Optional


class Monitor:
    """微信窗口控制"""

    def __init__(self, event_bus, config):
        self._event_bus = event_bus
        self._config = config
        self._target_app = config.get("target_app", "微信")

    def find_wechat_window(self) -> Optional[dict]:
        """定位微信窗口（macOS Accessibility）"""
        script = '''
        tell application "System Events"
            set wechatProcess to first process whose name is "微信"
            set wechatWindow to first window of wechatProcess
            set {x, y} to position of wechatWindow
            set {w, h} to size of wechatWindow
            return {x, y, w, h}
        end tell
        '''
        try:
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0:
                parts = result.stdout.strip().split(", ")
                return {
                    "x": int(parts[0]),
                    "y": int(parts[1]),
                    "width": int(parts[2]),
                    "height": int(parts[3]),
                }
        except Exception as e:
            self._event_bus.publish(Event(
                type="monitor.error",
                data={"error": str(e), "operation": "find_window"}
            ))
        return None

    def refresh_page(self) -> bool:
        """刷新页面（模拟 Cmd+R 或下拉刷新）"""
        # 实现依赖具体小程序 UI
        ...

    def scroll_list(self, times: int = 1) -> bool:
        """滚动列表"""
        ...

    def scroll_to_top(self) -> bool:
        """返回顶部"""
        ...
```

### 2.5 Parser

```python
# parser/parser.py

import re
import hashlib
from typing import Optional
from pydantic import BaseModel


class Order(BaseModel):
    """订单数据模型"""
    hash: str
    title: str
    content: str
    amount: Optional[float] = None
    status: str = "new"
    raw_text: str


class Parser:
    """订单解析器"""

    # OCR 常见错字映射
    OCR_ERROR_MAP = {
        "曰": "日",
        "己": "已",
        "末": "未",
        "元": "元",  # 保留
        # 根据实际场景补充
    }

    # 订单字段提取规则
    FIELD_PATTERNS = {
        "title": re.compile(r"订单[：:]\s*(.+)"),
        "amount": re.compile(r"[金额价格][：:]\s*([\d.]+)\s*元"),
        "status": re.compile(r"[状态][：:]\s*(\S+)"),
    }

    def parse(self, text: str) -> Optional[Order]:
        """解析 OCR 文本为订单"""
        corrected = self.fix_ocr_errors(text)
        title = self._extract_field("title", corrected)
        amount_str = self._extract_field("amount", corrected)
        status = self._extract_field("status", corrected)

        if not title:
            return None

        amount = float(amount_str) if amount_str else None
        order_hash = self.generate_hash(title, amount, status)

        return Order(
            hash=order_hash,
            title=title,
            content=corrected,
            amount=amount,
            status=status or "unknown",
            raw_text=text,
        )

    def fix_ocr_errors(self, text: str) -> str:
        """修正 OCR 常见错误"""
        for wrong, correct in self.OCR_ERROR_MAP.items():
            text = text.replace(wrong, correct)
        return text

    def generate_hash(self, title: str, amount: Optional[float], status: Optional[str]) -> str:
        """生成订单 Hash"""
        key = f"{title}|{amount}|{status}"
        return hashlib.sha256(key.encode()).hexdigest()

    def _extract_field(self, field: str, text: str) -> Optional[str]:
        pattern = self.FIELD_PATTERNS.get(field)
        if pattern:
            match = pattern.search(text)
            return match.group(1) if match else None
        return None
```

### 2.6 Database

```python
# database/db.py

import sqlite3
from datetime import datetime
from typing import Optional
from contextlib import contextmanager


class Database:
    """SQLite 数据库"""

    def __init__(self, db_path: str):
        self._db_path = db_path
        self._init_db()

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    hash TEXT UNIQUE NOT NULL,
                    title TEXT NOT NULL,
                    content TEXT,
                    amount REAL,
                    status TEXT DEFAULT 'new',
                    raw_text TEXT,
                    first_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    scan_count INTEGER DEFAULT 1,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_orders_hash ON orders(hash)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_orders_created ON orders(created_at)
            """)

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def save_order(self, order) -> bool:
        """保存订单，返回是否新增"""
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM orders WHERE hash = ?", (order.hash,)
            ).fetchone()

            if existing:
                conn.execute("""
                    UPDATE orders
                    SET last_seen_at = ?, scan_count = scan_count + 1, updated_at = ?
                    WHERE hash = ?
                """, (datetime.now(), datetime.now(), order.hash))
                return False
            else:
                conn.execute("""
                    INSERT INTO orders (hash, title, content, amount, status, raw_text)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (order.hash, order.title, order.content,
                      order.amount, order.status, order.raw_text))
                return True

    def query(self, keyword: str = None, date_from: datetime = None,
              date_to: datetime = None, status: str = None,
              limit: int = 100, offset: int = 0) -> list:
        """查询订单"""
        conditions = []
        params = []

        if keyword:
            conditions.append("(title LIKE ? OR content LIKE ?)")
            params.extend([f"%{keyword}%", f"%{keyword}%"])
        if date_from:
            conditions.append("created_at >= ?")
            params.append(date_from)
        if date_to:
            conditions.append("created_at <= ?")
            params.append(date_to)
        if status:
            conditions.append("status = ?")
            params.append(status)

        where = " AND ".join(conditions) if conditions else "1=1"
        query = f"""
            SELECT * FROM orders
            WHERE {where}
            ORDER BY created_at DESC
            LIMIT ? OFFSET ?
        """
        params.extend([limit, offset])

        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(row) for row in rows]

    def get_stats(self) -> dict:
        """获取统计信息"""
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
            today = conn.execute(
                "SELECT COUNT(*) FROM orders WHERE DATE(created_at) = DATE('now')"
            ).fetchone()[0]
            return {"total": total, "today": today}
```

---

## 3. 事件定义

### 3.1 事件类型枚举

```python
# models/events.py

from enum import Enum


class EventType(str, Enum):
    # 扫描流程
    SCAN_START = "scan.start"
    SCAN_COMPLETE = "scan.complete"
    SCAN_ERROR = "scan.error"

    # Monitor
    MONITOR_WINDOW_FOUND = "monitor.window_found"
    MONITOR_NAVIGATED = "monitor.navigated"
    MONITOR_REFRESHED = "monitor.refreshed"
    MONITOR_SCROLLED = "monitor.scrolled"
    MONITOR_ERROR = "monitor.error"

    # Capture
    CAPTURE_DONE = "capture.done"
    CAPTURE_LONG_DONE = "capture.long_done"
    CAPTURE_ERROR = "capture.error"

    # OCR
    OCR_DONE = "ocr.done"
    OCR_ERROR = "ocr.error"

    # Parser
    PARSE_DONE = "parse.done"
    PARSE_ERROR = "parse.error"

    # Database
    DB_SAVED = "db.saved"
    DB_DUPLICATE = "db.duplicate"
    DB_UPDATED = "db.updated"
    DB_ERROR = "db.error"

    # 状态
    STATE_CHANGED = "state.changed"

    # 健康
    HEALTH_WARNING = "health.warning"
    HEALTH_CRITICAL = "health.critical"
    HEALTH_RECOVERED = "health.recovered"

    # Inspector
    RETRY_REQUEST = "retry.request"
    FALLBACK_REQUEST = "fallback.request"
    STOP_REQUEST = "stop.request"

    # UI
    UI_ORDER_SELECTED = "ui.order.selected"
    UI_COMMAND = "ui.command"
```

---

## 4. 异常设计

```python
# utils/exceptions.py


class OrderMonitorError(Exception):
    """基础异常"""
    pass


class WeChatNotFoundError(OrderMonitorError):
    """微信未找到"""
    pass


class WindowAccessError(OrderMonitorError):
    """窗口访问失败"""
    pass


class CaptureError(OrderMonitorError):
    """截图失败"""
    pass


class OCRError(OrderMonitorError):
    """OCR 失败"""
    pass


class ParseError(OrderMonitorError):
    """解析失败"""
    pass


class DatabaseError(OrderMonitorError):
    """数据库错误"""
    pass


class StateTransitionError(OrderMonitorError):
    """非法状态转换"""
    pass
```
