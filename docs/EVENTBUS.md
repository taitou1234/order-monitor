# EVENTBUS — 事件总线设计

> Order Monitor v1.0

---

## 1. 设计目标

- 所有模块间通信通过 EventBus，禁止直接调用
- 线程安全
- 支持同步/异步事件
- 支持事件过滤
- 支持全局监听（Inspector、Logger）

---

## 2. 架构

```mermaid
graph LR
    subgraph "Producers"
        SCH[Scheduler]
        MON[Monitor]
        CAP[Capture]
        OCR[OCR]
        PAR[Parser]
        DB[Database]
        UI[UI]
    end

    subgraph "EventBus"
        Q[Event Queue]
        R[Router]
    end

    subgraph "Consumers"
        SM[StateManager]
        INS[Inspector]
        LOG[Logger]
        UI2[UI]
        MOD[Modules]
    end

    SCH -->|publish| Q
    MON -->|publish| Q
    CAP -->|publish| Q
    OCR -->|publish| Q
    PAR -->|publish| Q
    DB -->|publish| Q
    UI -->|publish| Q

    Q --> R
    R -->|subscribe| SM
    R -->|subscribe| INS
    R -->|subscribe| LOG
    R -->|subscribe| UI2
    R -->|subscribe| MOD
```

---

## 3. 事件模型

### 3.1 Event 基类

```python
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional
import uuid


@dataclass
class Event:
    """事件基类"""
    type: str                              # 事件类型（如 "scan.start"）
    data: Any = None                       # 事件负载
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = field(default_factory=datetime.now)
    source: str = ""                       # 来源模块
    correlation_id: Optional[str] = None   # 关联 ID（用于追踪一次扫描流程）
```

### 3.2 事件类型注册表

```python
class EventType:
    """事件类型常量"""

    # ═══════════════════════════════════════
    # 扫描流程
    # ═══════════════════════════════════════
    SCAN_START = "scan.start"
    SCAN_COMPLETE = "scan.complete"
    SCAN_ERROR = "scan.error"

    # ═══════════════════════════════════════
    # Monitor
    # ═══════════════════════════════════════
    MONITOR_WINDOW_FOUND = "monitor.window_found"
    MONITOR_NAVIGATED = "monitor.navigated"
    MONITOR_REFRESHED = "monitor.refreshed"
    MONITOR_SCROLLED = "monitor.scrolled"
    MONITOR_SCROLL_COMPLETE = "monitor.scroll_complete"
    MONITOR_RETURNED_TOP = "monitor.returned_top"
    MONITOR_ERROR = "monitor.error"

    # ═══════════════════════════════════════
    # Capture
    # ═══════════════════════════════════════
    CAPTURE_REQUEST = "capture.request"
    CAPTURE_DONE = "capture.done"
    CAPTURE_LONG_REQUEST = "capture.long_request"
    CAPTURE_LONG_DONE = "capture.long_done"
    CAPTURE_ERROR = "capture.error"

    # ═══════════════════════════════════════
    # OCR
    # ═══════════════════════════════════════
    OCR_REQUEST = "ocr.request"
    OCR_DONE = "ocr.done"
    OCR_ERROR = "ocr.error"

    # ═══════════════════════════════════════
    # Parser
    # ═══════════════════════════════════════
    PARSE_REQUEST = "parse.request"
    PARSE_DONE = "parse.done"
    PARSE_ERROR = "parse.error"

    # ═══════════════════════════════════════
    # Database
    # ═══════════════════════════════════════
    DB_SAVE_REQUEST = "db.save_request"
    DB_SAVED = "db.saved"              # 新订单入库
    DB_DUPLICATE = "db.duplicate"      # 已存在的订单
    DB_UPDATED = "db.updated"          # 更新已有订单
    DB_QUERY = "db.query"
    DB_DELETE = "db.delete"
    DB_ERROR = "db.error"

    # ═══════════════════════════════════════
    # 状态管理
    # ═══════════════════════════════════════
    STATE_CHANGED = "state.changed"

    # ═══════════════════════════════════════
    # Inspector
    # ═══════════════════════════════════════
    HEALTH_OK = "health.ok"
    HEALTH_WARNING = "health.warning"
    HEALTH_CRITICAL = "health.critical"
    HEALTH_RECOVERED = "health.recovered"
    RETRY_REQUEST = "retry.request"
    FALLBACK_REQUEST = "fallback.request"
    STOP_REQUEST = "stop.request"

    # ═══════════════════════════════════════
    # UI
    # ═══════════════════════════════════════
    UI_COMMAND = "ui.command"           # 用户操作指令
    UI_ORDER_SELECTED = "ui.order_selected"
    UI_FILTER_CHANGED = "ui.filter_changed"

    # ═══════════════════════════════════════
    # Logger
    # ═══════════════════════════════════════
    LOG = "log"
```

---

## 4. EventBus 核心实现

### 4.1 单例模式

```python
import threading
from collections import defaultdict
from typing import Callable


class EventBus:
    """线程安全单例事件总线"""

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._subscribers = defaultdict(list)
                cls._instance._global_subscribers = []
                cls._instance._event_lock = threading.Lock()
                cls._instance._history = []  # 可选：事件历史
            return cls._instance

    def publish(self, event: Event) -> None:
        """发布事件（同步）"""
        with self._event_lock:
            # 记录历史
            self._history.append(event)
            if len(self._history) > 10000:
                self._history = self._history[-5000:]

            # 特定类型订阅者
            handlers = self._subscribers.get(event.type, [])
            for handler in handlers:
                try:
                    handler(event)
                except Exception as e:
                    # 订阅者异常不应阻断事件传播
                    self._publish_error(event, e)

            # 全局订阅者
            for handler in self._global_subscribers:
                try:
                    handler(event)
                except Exception:
                    pass

    def subscribe(self, event_type: str, handler: Callable[[Event], None]) -> None:
        """订阅特定事件类型"""
        with self._event_lock:
            if handler not in self._subscribers[event_type]:
                self._subscribers[event_type].append(handler)

    def subscribe_all(self, handler: Callable[[Event], None]) -> None:
        """订阅所有事件（用于 Inspector、Logger）"""
        with self._event_lock:
            if handler not in self._global_subscribers:
                self._global_subscribers.append(handler)

    def unsubscribe(self, event_type: str, handler: Callable) -> None:
        """取消订阅"""
        with self._event_lock:
            if handler in self._subscribers[event_type]:
                self._subscribers[event_type].remove(handler)

    def get_history(self, event_type: str = None, limit: int = 100) -> list:
        """获取事件历史"""
        if event_type:
            return [e for e in self._history if e.type == event_type][-limit:]
        return self._history[-limit:]

    def _publish_error(self, original_event: Event, error: Exception) -> None:
        """发布错误事件"""
        error_event = Event(
            type="eventbus.handler_error",
            data={"original_event": original_event.type, "error": str(error)},
            source="event_bus"
        )
        # 错误事件不触发订阅者，避免递归
        self._history.append(error_event)

    def clear(self) -> None:
        """清空所有订阅"""
        with self._event_lock:
            self._subscribers.clear()
            self._global_subscribers.clear()
```

---

## 5. 事件流转示例

### 5.1 完整扫描流程

```
[Scheduler]
  → publish("scan.start")
    → [StateManager] transition(PREPARING)
    → [Inspector] start_timer

[Monitor]
  ← subscribe("scan.start")
  → publish("monitor.window_found")
  → publish("monitor.navigated")
  → publish("monitor.refreshed")
  → publish("monitor.scroll_complete")

[Capture]
  ← subscribe("monitor.scroll_complete")
  → publish("capture.request")
  → publish("capture.done", data=image_bytes)

[OCR]
  ← subscribe("capture.done")
  → publish("ocr.request")
  → publish("ocr.done", data=text)

[Parser]
  ← subscribe("ocr.done")
  → publish("parse.request")
  → publish("parse.done", data=orders)

[Database]
  ← subscribe("parse.done")
  → publish("db.save_request")
  → publish("db.saved") 或 publish("db.duplicate")

[UI]
  ← subscribe("db.saved")
  → 更新订单列表

[Inspector]
  ← subscribe_all()
  → 记录每个步骤的成功/失败

[Logger]
  ← subscribe_all()
  → 写入日志文件
```

---

## 6. 订阅注册表

### 6.1 模块订阅声明

| 模块 | 订阅事件 | 发布事件 |
|------|----------|----------|
| Scheduler | `state.changed` | `scan.start` |
| Monitor | `scan.start`, `retry.request` | `monitor.*` |
| Capture | `monitor.scroll_complete`, `capture.request` | `capture.*` |
| OCR | `capture.done`, `ocr.request` | `ocr.*` |
| Parser | `ocr.done`, `parse.request` | `parse.*` |
| Database | `parse.done`, `db.save_request` | `db.*` |
| Inspector | `*`（全局） | `health.*`, `retry.*`, `stop.*` |
| Logger | `*`（全局） | — |
| UI | `state.changed`, `db.*`, `health.*` | `ui.*` |
| StateManager | `state.changed` | — |

---

## 7. 线程安全

### 7.1 问题

- UI 线程（PySide6 主线程）
- Worker 线程（扫描流程）
- Inspector 线程
- Logger 线程

### 7.2 解决方案

```python
from PySide6.QtCore import Signal, QObject


class QtEventBus(QObject):
    """Qt 兼容的事件总线桥接"""

    event_received = Signal(Event)

    def __init__(self, event_bus: EventBus):
        super().__init__()
        self._event_bus = event_bus
        self._event_bus.subscribe_all(self._bridge)

    def _bridge(self, event: Event) -> None:
        """将事件桥接到 Qt 信号"""
        self.event_received.emit(event)
```

UI 模块通过 `QtEventBus` 接收事件，自动在 Qt 主线程中处理，避免跨线程 UI 更新问题。

---

## 8. 事件过滤

```python
class EventFilter:
    """事件过滤器（用于 Inspector）"""

    def __init__(self):
        self._error_counts = defaultdict(int)
        self._window_ms = 60000  # 1 分钟窗口

    def should_alert(self, event_type: str) -> bool:
        """是否应该告警"""
        self._error_counts[event_type] += 1
        return self._error_counts[event_type] >= 3  # 连续 3 次

    def reset(self, event_type: str) -> None:
        self._error_counts[event_type] = 0
```

---

## 9. 调试支持

### 9.1 事件追踪

```python
# 启用事件追踪
event_bus = EventBus()
event_bus.enable_tracing = True

# 输出示例：
# [12:00:01.123] PUBLISH scan.start (source=scheduler)
# [12:00:01.124] HANDLE scan.start (handler=StateManager.transition)
# [12:00:01.125] HANDLE scan.start (handler=Monitor.start_scan)
```

### 9.2 事件回放

```python
# 保存事件流到文件，用于调试
events = event_bus.get_history(limit=1000)
# 可序列化为 JSON
```
