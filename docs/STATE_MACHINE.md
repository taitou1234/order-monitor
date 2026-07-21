# STATE_MACHINE — 状态机设计

> Order Monitor v1.0

---

## 1. 状态定义

| 状态 | 枚举值 | 说明 |
|------|--------|------|
| Idle | `idle` | 空闲，等待扫描触发 |
| Preparing | `preparing` | 准备中，定位微信窗口 |
| Refreshing | `refreshing` | 刷新订单页面 |
| Scrolling | `scrolling` | 滚动订单列表 |
| Capturing | `capturing` | 截图中 |
| OCR | `ocr` | OCR 文字识别中 |
| Parsing | `parsing` | 订单解析中 |
| Saving | `saving` | 数据库存储中 |
| Completed | `completed` | 单次扫描完成 |
| Waiting | `waiting` | 等待下次扫描间隔 |
| Retrying | `retrying` | 重试失败操作 |
| Recovering | `recovering` | 系统恢复中 |
| Stopped | `stopped` | 已停止 |
| Error | `error` | 错误状态 |

---

## 2. 状态转换图

```mermaid
stateDiagram-v2
    [*] --> Idle

    Idle --> Preparing : scan.start
    Idle --> Stopped : user.stop

    Preparing --> Refreshing : monitor.window_found
    Preparing --> Error : monitor.error

    Refreshing --> Scrolling : monitor.refreshed
    Refreshing --> Error : monitor.error

    Scrolling --> Capturing : monitor.scroll_complete
    Scrolling --> Error : monitor.error

    Capturing --> OCR : capture.done
    Capturing --> Error : capture.error

    OCR --> Parsing : ocr.done
    OCR --> Error : ocr.error
    OCR --> Retrying : ocr.error (recoverable)

    Parsing --> Saving : parse.done
    Parsing --> Error : parse.error

    Saving --> Completed : db.saved / db.duplicate
    Saving --> Error : db.error

    Completed --> Waiting : auto
    Waiting --> Idle : timer_expired

    Error --> Retrying : auto_retry
    Error --> Recovering : auto_recover
    Error --> Stopped : fatal_error
    Error --> Idle : user_reset

    Retrying --> Capturing : retry_capture
    Retrying --> OCR : retry_ocr
    Retrying --> Parsing : retry_parse
    Retrying --> Saving : retry_save
    Retrying --> Error : max_retries

    Recovering --> Idle : recovery_success
    Recovering --> Error : recovery_failed
    Recovering --> Stopped : fatal

    Stopped --> Idle : user.start
```

---

## 3. 转换规则

### 3.1 合法转换表

```python
TRANSITIONS = {
    "idle": ["preparing", "stopped"],
    "preparing": ["refreshing", "error", "stopped"],
    "refreshing": ["scrolling", "error", "stopped"],
    "scrolling": ["capturing", "error", "stopped"],
    "capturing": ["ocr", "error", "stopped"],
    "ocr": ["parsing", "error", "retrying", "stopped"],
    "parsing": ["saving", "error", "stopped"],
    "saving": ["completed", "error", "stopped"],
    "completed": ["waiting", "idle", "stopped"],
    "waiting": ["idle", "stopped"],
    "error": ["retrying", "recovering", "stopped", "idle"],
    "retrying": ["capturing", "ocr", "parsing", "saving", "error"],
    "recovering": ["idle", "error", "stopped"],
    "stopped": ["idle"],
}
```

### 3.2 转换触发条件

| 转换 | 触发事件 | 条件 |
|------|----------|------|
| Idle → Preparing | `scan.start` | Scheduler 触发 |
| Preparing → Refreshing | `monitor.window_found` | 微信窗口定位成功 |
| Preparing → Error | `monitor.error` | 微信窗口不存在/不可访问 |
| Refreshing → Scrolling | `monitor.refreshed` | 页面刷新完成 |
| Scrolling → Capturing | `monitor.scroll_complete` | 滚动完成 |
| Capturing → OCR | `capture.done` | 截图成功 |
| OCR → Parsing | `ocr.done` | OCR 返回文本 |
| OCR → Retrying | `ocr.error` | OCR 失败且可重试 |
| Parsing → Saving | `parse.done` | 解析出有效订单 |
| Saving → Completed | `db.saved` / `db.duplicate` | 存储完成 |
| Completed → Waiting | 自动 | 扫描完成，进入等待 |
| Waiting → Idle | 定时器到期 | 等待间隔结束 |
| Error → Retrying | 自动 | 可重试错误 |
| Error → Recovering | 自动 | 需要恢复 |
| Error → Stopped | 致命错误 | 不可恢复 |
| Retrying → Error | `max_retries` | 超过最大重试次数 |
| Recovering → Idle | 恢复成功 | 系统恢复正常 |
| Stopped → Idle | `user.start` | 用户重新启动 |

---

## 4. 状态动作

### 4.1 进入动作（on_enter）

| 状态 | 进入动作 |
|------|----------|
| Idle | 重置扫描计数器 |
| Preparing | 调用 Monitor.find_wechat_window() |
| Refreshing | 调用 Monitor.refresh_page() |
| Scrolling | 调用 Monitor.scroll_list() |
| Capturing | 调用 Capture.capture_long_scroll() |
| OCR | 调用 OCREngine.recognize() |
| Parsing | 调用 Parser.parse() |
| Saving | 调用 Database.save_order() |
| Completed | 发布 `scan.complete` 事件 |
| Waiting | 启动定时器（扫描间隔） |
| Error | 记录错误日志，通知 Inspector |
| Retrying | 递增重试计数器 |
| Recovering | 执行恢复策略 |
| Stopped | 停止所有定时器 |

### 4.2 退出动作（on_exit）

| 状态 | 退出动作 |
|------|----------|
| Waiting | 停止定时器 |
| Retrying | 检查是否超过最大重试次数 |
| Error | 清除错误上下文 |

---

## 5. 错误处理策略

### 5.1 错误分类

```python
class ErrorSeverity(Enum):
    RECOVERABLE = "recoverable"    # 可自动重试
    DEGRADED = "degraded"          # 可降级处理
    FATAL = "fatal"                # 需要停止
```

### 5.2 错误映射

| 错误 | 来源状态 | 严重性 | 处理策略 |
|------|----------|--------|----------|
| WeChatNotFoundError | Preparing | FATAL | → Stopped，通知用户 |
| WindowAccessError | Preparing | RECOVERABLE | → Retrying |
| CaptureError | Capturing | RECOVERABLE | → Retrying |
| OCREngineError | OCR | DEGRADED | → Retrying（切换引擎） |
| ParseError | Parsing | DEGRADED | 标记待确认，继续 |
| DatabaseError | Saving | RECOVERABLE | → Retrying |

### 5.3 重试策略

```python
class RetryPolicy:
    def __init__(self, max_retries: int = 3, backoff_factor: float = 2.0):
        self.max_retries = max_retries
        self.backoff_factor = backoff_factor
        self.current_retry = 0

    def should_retry(self) -> bool:
        return self.current_retry < self.max_retries

    def get_delay(self) -> float:
        return self.backoff_factor ** self.current_retry  # 指数退避

    def increment(self) -> None:
        self.current_retry += 1

    def reset(self) -> None:
        self.current_retry = 0
```

---

## 6. StateManager 实现

```python
from enum import Enum
from typing import Optional, Callable
from datetime import datetime
from dataclasses import dataclass, field


class SystemState(str, Enum):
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


TRANSITIONS = {
    SystemState.IDLE: [SystemState.PREPARING, SystemState.STOPPED],
    SystemState.PREPARING: [SystemState.REFRESHING, SystemState.ERROR, SystemState.STOPPED],
    SystemState.REFRESHING: [SystemState.SCROLLING, SystemState.ERROR, SystemState.STOPPED],
    SystemState.SCROLLING: [SystemState.CAPTURING, SystemState.ERROR, SystemState.STOPPED],
    SystemState.CAPTURING: [SystemState.OCR, SystemState.ERROR, SystemState.STOPPED],
    SystemState.OCR: [SystemState.PARSING, SystemState.ERROR, SystemState.RETRYING, SystemState.STOPPED],
    SystemState.PARSING: [SystemState.SAVING, SystemState.ERROR, SystemState.STOPPED],
    SystemState.SAVING: [SystemState.COMPLETED, SystemState.ERROR, SystemState.STOPPED],
    SystemState.COMPLETED: [SystemState.WAITING, SystemState.IDLE, SystemState.STOPPED],
    SystemState.WAITING: [SystemState.IDLE, SystemState.STOPPED],
    SystemState.ERROR: [SystemState.RETRYING, SystemState.RECOVERING, SystemState.STOPPED, SystemState.IDLE],
    SystemState.RETRYING: [
        SystemState.CAPTURING, SystemState.OCR,
        SystemState.PARSING, SystemState.SAVING, SystemState.ERROR
    ],
    SystemState.RECOVERING: [SystemState.IDLE, SystemState.ERROR, SystemState.STOPPED],
    SystemState.STOPPED: [SystemState.IDLE],
}


@dataclass
class StateRecord:
    state: SystemState
    timestamp: datetime = field(default_factory=datetime.now)
    reason: str = ""


class StateManager:
    """统一状态管理器"""

    def __init__(self, event_bus):
        self._event_bus = event_bus
        self._current = SystemState.IDLE
        self._previous: Optional[SystemState] = None
        self._history: list[StateRecord] = []
        self._on_enter_callbacks: dict[SystemState, list[Callable]] = {}
        self._on_exit_callbacks: dict[SystemState, list[Callable]] = {}

    def transition(self, new_state: SystemState, reason: str = "") -> bool:
        """执行状态转换"""
        if new_state not in TRANSITIONS.get(self._current, []):
            raise StateTransitionError(
                f"Cannot transition from {self._current} to {new_state}"
            )

        # 退出动作
        self._run_callbacks(self._on_exit_callbacks, self._current)

        # 执行转换
        self._previous = self._current
        self._current = new_state
        self._history.append(StateRecord(state=new_state, reason=reason))

        # 进入动作
        self._run_callbacks(self._on_enter_callbacks, new_state)

        # 发布状态变更事件
        self._event_bus.publish(Event(
            type="state.changed",
            data={
                "from": self._previous.value,
                "to": new_state.value,
                "reason": reason,
            }
        ))
        return True

    def get_state(self) -> SystemState:
        return self._current

    def get_previous(self) -> Optional[SystemState]:
        return self._previous

    def can_transition(self, target: SystemState) -> bool:
        return target in TRANSITIONS.get(self._current, [])

    def on_enter(self, state: SystemState, callback: Callable) -> None:
        """注册进入状态回调"""
        self._on_enter_callbacks.setdefault(state, []).append(callback)

    def on_exit(self, state: SystemState, callback: Callable) -> None:
        """注册退出状态回调"""
        self._on_exit_callbacks.setdefault(state, []).append(callback)

    def get_history(self, limit: int = 50) -> list[StateRecord]:
        return self._history[-limit:]

    def _run_callbacks(self, callbacks: dict, state: SystemState) -> None:
        for cb in callbacks.get(state, []):
            try:
                cb()
            except Exception as e:
                self._event_bus.publish(Event(
                    type="state.callback_error",
                    data={"state": state.value, "error": str(e)}
                ))


class StateTransitionError(Exception):
    pass
```

---

## 7. 状态与 UI 映射

| 状态 | UI 显示 | 颜色 |
|------|---------|------|
| Idle | 空闲 | 灰色 |
| Preparing | 准备中... | 蓝色 |
| Refreshing | 刷新中... | 蓝色 |
| Scrolling | 滚动中... | 蓝色 |
| Capturing | 截图中... | 蓝色 |
| OCR | 识别中... | 蓝色 |
| Parsing | 解析中... | 蓝色 |
| Saving | 存储中... | 蓝色 |
| Completed | 完成 ✓ | 绿色 |
| Waiting | 等待中... | 黄色 |
| Retrying | 重试中... | 橙色 |
| Recovering | 恢复中... | 橙色 |
| Stopped | 已停止 | 红色 |
| Error | 错误 ✗ | 红色 |
