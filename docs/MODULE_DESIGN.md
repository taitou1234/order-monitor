# MODULE_DESIGN — 模块详细设计

> Order Monitor v1.0

---

## 1. 模块总览

| 模块 | 包路径 | 职责 | 依赖 |
|------|--------|------|------|
| Config | `order_monitor.config` | 配置加载与验证 | — |
| Logger | `order_monitor.utils.logger` | 统一日志 | Config |
| EventBus | `order_monitor.core.event_bus` | 事件总线 | — |
| StateManager | `order_monitor.core.state_manager` | 状态管理 | EventBus |
| Scheduler | `order_monitor.core.scheduler` | 扫描调度 | EventBus, Config |
| Monitor | `order_monitor.monitor` | 微信窗口控制 | EventBus, Config |
| Capture | `order_monitor.capture` | 截图 | EventBus, Config |
| OCR | `order_monitor.ocr` | 文字识别 | EventBus, Config |
| Parser | `order_monitor.parser` | 订单解析 | EventBus, Models |
| Database | `order_monitor.database` | 数据存储 | EventBus, Models |
| Inspector | `order_monitor.inspector` | 健康检查 | EventBus |
| UI | `order_monitor.ui` | 用户界面 | 全部 |
| Models | `order_monitor.models` | 数据模型 | — |

---

## 2. Config 模块

### 2.1 职责

- 加载 YAML 配置文件
- Pydantic 模型验证
- 提供默认值
- 支持配置覆盖（用户配置 > 默认配置）

### 2.2 接口

```python
class Config:
    def __init__(self, config_path: str = "config/default.yaml"):
        """加载并验证配置"""

    def get(self, key: str, default: Any = None) -> Any:
        """获取配置值，支持点号路径"""

    def get_section(self, section: str) -> dict:
        """获取整个配置段"""

    def reload(self) -> None:
        """重新加载配置"""
```

### 2.3 配置模型

```python
class MonitorConfig(BaseModel):
    target_app: str = "微信"
    scan_interval: int = Field(default=30, ge=5, le=300)
    scroll_times: int = Field(default=5, ge=1, le=20)
    random_delay: bool = True
    random_delay_range: tuple[float, float] = (0.5, 3.0)

class CaptureConfig(BaseModel):
    long_screenshot: bool = True
    scroll_overlap: int = Field(default=100, ge=50, le=200)

class OCRConfig(BaseModel):
    engine: Literal["apple_vision", "paddleocr"] = "apple_vision"

class ParserConfig(BaseModel):
    fuzzy_threshold: float = Field(default=0.85, ge=0.5, le=1.0)

class DatabaseConfig(BaseModel):
    path: str = "data/orders.db"
    wal_mode: bool = True

class InspectorConfig(BaseModel):
    max_retries: int = Field(default=3, ge=0, le=10)
    retry_backoff: float = Field(default=2.0, ge=1.0, le=5.0)
    health_check_interval: int = Field(default=60, ge=10, le=600)

class SchedulerConfig(BaseModel):
    dynamic_frequency: bool = True
    min_interval: int = Field(default=10, ge=5)
    max_interval: int = Field(default=120, ge=30)

class UIConfig(BaseModel):
    theme: Literal["system", "light", "dark"] = "system"
    log_lines: int = Field(default=1000, ge=100)

class AppConfig(BaseModel):
    monitor: MonitorConfig = MonitorConfig()
    capture: CaptureConfig = CaptureConfig()
    ocr: OCRConfig = OCRConfig()
    parser: ParserConfig = ParserConfig()
    database: DatabaseConfig = DatabaseConfig()
    inspector: InspectorConfig = InspectorConfig()
    scheduler: SchedulerConfig = SchedulerConfig()
    ui: UIConfig = UIConfig()
```

---

## 3. EventBus 模块

详见 [EVENTBUS.md](EVENTBUS.md)

### 3.1 接口

```python
class EventBus:
    def publish(self, event: Event) -> None
    def subscribe(self, event_type: str, handler: Callable[[Event], None]) -> None
    def subscribe_all(self, handler: Callable[[Event], None]) -> None
    def unsubscribe(self, event_type: str, handler: Callable) -> None
    def get_history(self, event_type: str = None, limit: int = 100) -> list
```

---

## 4. StateManager 模块

详见 [STATE_MACHINE.md](STATE_MACHINE.md)

### 4.1 接口

```python
class StateManager:
    def transition(self, new_state: SystemState, reason: str = "") -> bool
    def get_state(self) -> SystemState
    def get_previous(self) -> Optional[SystemState]
    def can_transition(self, target: SystemState) -> bool
    def on_enter(self, state: SystemState, callback: Callable) -> None
    def on_exit(self, state: SystemState, callback: Callable) -> None
```

---

## 5. Scheduler 模块

### 5.1 职责

- 按配置间隔触发扫描任务
- 支持暂停/恢复
- 支持随机延迟
- 支持动态频率调整

### 5.2 接口

```python
class Scheduler:
    def __init__(self, event_bus: EventBus, config: SchedulerConfig):
        """初始化调度器"""

    def start(self) -> None:
        """启动调度"""

    def pause(self) -> None:
        """暂停调度"""

    def resume(self) -> None:
        """恢复调度"""

    def stop(self) -> None:
        """停止调度"""

    def set_interval(self, seconds: int) -> None:
        """修改扫描间隔"""

    def adjust_frequency(self, factor: float) -> None:
        """根据 Inspector 反馈调整频率"""
```

### 5.3 内部逻辑

```
start()
  → 启动 QTimer(interval + random_delay)
  → 每次 tick 发布 Event(type="scan.start")

pause()
  → 停止 QTimer

resume()
  → 重新启动 QTimer

adjust_frequency(factor)
  → 当前间隔 × factor
  → 限制在 [min_interval, max_interval] 范围内
```

---

## 6. Monitor 模块

### 6.1 职责

- 定位微信窗口
- 进入指定小程序
- 进入订单大厅
- 刷新页面
- 滚动列表
- 返回顶部

### 6.2 接口

```python
class Monitor:
    def __init__(self, event_bus: EventBus, config: MonitorConfig):
        """初始化监控器"""

    def find_wechat_window(self) -> Optional[WindowInfo]:
        """定位微信窗口"""

    def navigate_to_mini_app(self) -> bool:
        """进入小程序"""

    def navigate_to_order_hall(self) -> bool:
        """进入订单大厅"""

    def refresh_page(self) -> bool:
        """刷新页面"""

    def scroll_list(self, times: int = 1) -> bool:
        """滚动列表"""

    def scroll_to_top(self) -> bool:
        """返回顶部"""

    def full_navigation(self) -> bool:
        """完整导航流程：进入小程序 → 订单大厅 → 刷新 → 滚动"""
```

### 6.3 事件订阅/发布

```
订阅:
  - scan.start → full_navigation()
  - retry.request → 重试失败操作

发布:
  - monitor.window_found
  - monitor.navigated
  - monitor.refreshed
  - monitor.scroll_complete
  - monitor.error
```

### 6.4 macOS Accessibility 实现

```python
import subprocess

class AccessibilityService:
    """macOS Accessibility 服务"""

    @staticmethod
    def find_window(app_name: str) -> Optional[dict]:
        """通过 AppleScript 查找窗口"""
        script = f'''
        tell application "System Events"
            set appProcess to first process whose name is "{app_name}"
            set appWindow to first window of appProcess
            set {{x, y}} to position of appWindow
            set {{w, h}} to size of appWindow
            return {{x, y, w, h}}
        end tell
        '''
        result = subprocess.run(["osascript", "-e", script],
                                capture_output=True, text=True, timeout=5)
        if result.returncode == 0:
            parts = result.stdout.strip().split(", ")
            return {"x": int(parts[0]), "y": int(parts[1]),
                    "width": int(parts[2]), "height": int(parts[3])}
        return None

    @staticmethod
    def click(x: int, y: int) -> bool:
        """模拟点击"""
        script = f'''
        tell application "System Events"
            click at {{{x}, {y}}}
        end tell
        '''
        result = subprocess.run(["osascript", "-e", script],
                                capture_output=True, text=True, timeout=5)
        return result.returncode == 0

    @staticmethod
    def scroll(direction: str = "down", amount: int = 5) -> bool:
        """模拟滚动"""
        ...
```

---

## 7. Capture 模块

### 7.1 职责

- 窗口截图
- 滚动长截图拼接
- Retina 显示适配
- 窗口缩放适配

### 7.2 接口

```python
class Capture:
    def __init__(self, event_bus: EventBus, config: CaptureConfig):
        """初始化截图器"""

    def capture_window(self, window: WindowInfo) -> bytes:
        """截取窗口"""

    def capture_long_scroll(self, window: WindowInfo, scroll_times: int,
                            scroll_callback: Callable) -> bytes:
        """滚动长截图"""

    def stitch_images(self, images: list[bytes], overlap: int = 100) -> bytes:
        """拼接图片"""

    def handle_retina(self, image: bytes, scale_factor: float = 2.0) -> bytes:
        """处理 Retina 显示"""
```

### 7.3 截图实现

```python
import Quartz
import CoreGraphics

class ScreenCapture:
    """macOS 屏幕截图"""

    @staticmethod
    def capture_window_by_id(window_id: int) -> Optional[bytes]:
        """通过窗口 ID 截图"""
        image = Quartz.CGWindowListCreateImage(
            Quartz.CGRectNull,
            Quartz.kCGWindowListOptionOnScreenOnly,
            window_id,
            Quartz.kCGWindowImageDefault
        )
        if image is None:
            return None

        # 转换为 PNG
        from io import BytesIO
        buffer = BytesIO()
        # ... 保存为 PNG bytes
        return buffer.getvalue()
```

### 7.4 长截图拼接

```python
from PIL import Image
from io import BytesIO

def stitch_images(self, images: list[bytes], overlap: int = 100) -> bytes:
    """拼接多张滚动截图"""
    pil_images = [Image.open(BytesIO(img)) for img in images]

    # 计算总高度（减去重叠）
    total_height = sum(img.height for img in pil_images) - overlap * (len(pil_images) - 1)

    # 创建拼接画布
    result = Image.new("RGB", (pil_images[0].width, total_height))

    # 逐张拼接
    y_offset = 0
    for i, img in enumerate(pil_images):
        if i > 0:
            # 裁剪掉重叠部分
            img = img.crop((0, overlap, img.width, img.height))
        result.paste(img, (0, y_offset))
        y_offset += img.height if i == 0 else img.height - overlap

    # 输出 PNG
    buffer = BytesIO()
    result.save(buffer, format="PNG")
    return buffer.getvalue()
```

---

## 8. OCR 模块

### 8.1 职责

- 识别图片中的文字
- 输出纯文本
- 不负责分析

### 8.2 接口

```python
from abc import ABC, abstractmethod

class OCREngine(ABC):
    """OCR 引擎抽象基类"""

    @abstractmethod
    def recognize(self, image: bytes) -> str:
        """识别图片文字，返回纯文本"""
        ...

    @abstractmethod
    def is_available(self) -> bool:
        """检查引擎是否可用"""
        ...


class AppleVisionOCR(OCREngine):
    """Apple Vision OCR"""

    def recognize(self, image: bytes) -> str:
        """使用 VisionKit 识别"""
        ...

    def is_available(self) -> bool:
        """检查 macOS 版本"""
        ...


class PaddleOCR(OCREngine):
    """PaddleOCR 备用引擎"""

    def recognize(self, image: bytes) -> str:
        """使用 PaddleOCR 识别"""
        ...

    def is_available(self) -> bool:
        """检查 PaddleOCR 是否安装"""
        ...


class OCRManager:
    """OCR 管理器（自动选择引擎）"""

    def __init__(self, event_bus: EventBus, config: OCRConfig):
        self._engines = {
            "apple_vision": AppleVisionOCR(),
            "paddleocr": PaddleOCR(),
        }
        self._primary = config.engine

    def recognize(self, image: bytes) -> str:
        """识别，失败时自动降级"""
        # 尝试主引擎
        engine = self._engines[self._primary]
        if engine.is_available():
            try:
                return engine.recognize(image)
            except Exception:
                pass

        # 降级到备用引擎
        for name, engine in self._engines.items():
            if name != self._primary and engine.is_available():
                try:
                    return engine.recognize(image)
                except Exception:
                    continue

        raise OCRError("All OCR engines failed")
```

---

## 9. Parser 模块

### 9.1 职责

- OCR 文本 → 结构化 Order
- 错字修正
- 关键词识别
- 模糊匹配
- Hash 生成

### 9.2 接口

```python
class Parser:
    def __init__(self, event_bus: EventBus, config: ParserConfig):
        """初始化解析器"""

    def parse(self, text: str) -> list[Order]:
        """解析文本为订单列表"""

    def fix_ocr_errors(self, text: str) -> str:
        """修正 OCR 错误"""

    def extract_order(self, text: str) -> Optional[Order]:
        """提取单个订单"""

    def generate_hash(self, *fields) -> str:
        """生成订单 Hash"""

    def fuzzy_match(self, order: Order, existing: list[Order]) -> MatchResult:
        """模糊匹配"""
```

### 9.3 解析策略

```python
class OrderExtractor:
    """订单字段提取器"""

    PATTERNS = {
        "title": [
            re.compile(r"订单[标题名称][：:]\s*(.+)"),
            re.compile(r"(.{2,20}订单)"),
        ],
        "amount": [
            re.compile(r"[金额价格报酬][：:]\s*([\d.]+)\s*元"),
            re.compile(r"([\d.]+)\s*元"),
        ],
        "status": [
            re.compile(r"[状态][：:]\s*(\S+)"),
        ],
        "time": [
            re.compile(r"[时间日期][：:]\s*(\d{4}[-/]\d{1,2}[-/]\d{1,2}\s*\d{1,2}:\d{2})"),
        ],
    }

    def extract(self, text: str) -> dict:
        """提取所有字段"""
        result = {}
        for field, patterns in self.PATTERNS.items():
            for pattern in patterns:
                match = pattern.search(text)
                if match:
                    result[field] = match.group(1)
                    break
        return result
```

---

## 10. Database 模块

详见 [DATABASE.md](DATABASE.md)

### 10.1 接口

```python
class Database:
    def __init__(self, db_path: str):
        """初始化数据库"""

    def save_order(self, order: Order) -> SaveResult:
        """保存订单（去重）"""

    def update_order(self, hash: str) -> bool:
        """更新已有订单"""

    def query(self, filters: QueryFilter) -> list[dict]:
        """查询订单"""

    def delete(self, order_id: int) -> bool:
        """删除订单"""

    def get_stats(self) -> DatabaseStats:
        """获取统计"""

    def close(self) -> None:
        """关闭连接"""
```

---

## 11. Inspector 模块

### 11.1 职责

- 健康检查
- 成功率统计
- 连续失败检测
- 自动重试
- 自动恢复

### 11.2 接口

```python
class Inspector:
    def __init__(self, event_bus: EventBus, config: InspectorConfig):
        """初始化检查器"""

    def check_health(self) -> HealthReport:
        """检查系统健康状态"""

    def record_success(self, module: str) -> None:
        """记录模块操作成功"""

    def record_failure(self, module: str, error: Exception) -> None:
        """记录模块操作失败"""

    def should_retry(self, module: str) -> bool:
        """是否应该重试"""

    def get_recovery_action(self, module: str) -> RecoveryAction:
        """获取恢复动作"""
```

### 11.3 健康指标

```python
@dataclass
class ModuleHealth:
    module: str
    success_count: int = 0
    failure_count: int = 0
    consecutive_failures: int = 0
    last_error: Optional[str] = None
    last_success: Optional[datetime] = None
    last_failure: Optional[datetime] = None
    avg_response_ms: float = 0.0

    @property
    def success_rate(self) -> float:
        total = self.success_count + self.failure_count
        return self.success_count / total if total > 0 else 0.0

    @property
    def is_healthy(self) -> bool:
        return self.consecutive_failures < 3 and self.success_rate > 0.7


@dataclass
class HealthReport:
    overall_healthy: bool
    modules: dict[str, ModuleHealth]
    timestamp: datetime = field(default_factory=datetime.now)
```

---

## 12. UI 模块

### 12.1 职责

- 状态展示
- 订单列表
- 搜索筛选排序
- 日志查看
- 控制操作

### 12.2 窗口布局

```
┌──────────────────────────────────────────────────────────┐
│  Order Monitor                              ─  □  ✕     │
├──────────────────────────────────────────────────────────┤
│  [▶ 启动]  [⏸ 暂停]  [⏹ 停止]   状态: 空闲   订单: 128 │
├──────────────────────────────────────────────────────────┤
│  🔍 [搜索订单...]  [状态 ▾] [日期 ▾] [排序 ▾]           │
├──────────────────────────────────────────────────────────┤
│  # │ 标题        │ 金额   │ 状态 │ 首次发现    │ 扫描次数 │
│  1 │ xxx订单     │ 50.00  │ new  │ 2025-01-01  │    5     │
│  2 │ yyy订单     │ 30.00  │ new  │ 2025-01-02  │    3     │
│  3 │ zzz订单     │ 80.00  │ view │ 2025-01-01  │   12     │
├──────────────────────────────────────────────────────────┤
│  日志                                                     │
│  [12:00:01] INFO  扫描开始                                │
│  [12:00:03] INFO  截图完成                                │
│  [12:00:05] INFO  发现 2 个新订单                         │
│  [12:00:06] INFO  扫描完成                                │
└──────────────────────────────────────────────────────────┘
```

### 12.3 组件

```python
class MainWindow(QMainWindow):
    """主窗口"""
    def __init__(self, event_bus: EventBus): ...

class StatePanel(QWidget):
    """状态面板"""
    def update_state(self, state: SystemState): ...
    def update_stats(self, stats: dict): ...

class OrderTable(QTableWidget):
    """订单列表"""
    def update_orders(self, orders: list[dict]): ...
    def set_sort_column(self, column: str): ...

class SearchBar(QWidget):
    """搜索栏"""
    def get_filters(self) -> QueryFilter: ...

class LogPanel(QTextEdit):
    """日志面板"""
    def append_log(self, level: str, message: str): ...

class ControlBar(QWidget):
    """控制栏"""
    # 信号
    start_clicked = Signal()
    pause_clicked = Signal()
    stop_clicked = Signal()
```

### 12.4 Qt EventBus 桥接

```python
class QtEventBridge(QObject):
    """将 EventBus 事件桥接到 Qt 信号"""
    state_changed = Signal(str)
    order_added = Signal(dict)
    health_warning = Signal(str)
    log_message = Signal(str, str)  # level, message

    def __init__(self, event_bus: EventBus):
        super().__init__()
        self._event_bus = event_bus
        self._event_bus.subscribe_all(self._handle_event)

    def _handle_event(self, event: Event):
        if event.type == "state.changed":
            self.state_changed.emit(event.data["to"])
        elif event.type == "db.saved":
            self.order_added.emit(event.data)
        elif event.type in ("health.warning", "health.critical"):
            self.health_warning.emit(str(event.data))
        elif event.type == "log":
            self.log_message.emit(event.data.get("level", "INFO"),
                                  event.data.get("message", ""))
```

---

## 13. Models 模块

### 13.1 数据模型

```python
from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime
from enum import Enum


class OrderStatus(str, Enum):
    NEW = "new"
    VIEWED = "viewed"
    ARCHIVED = "archived"


class Order(BaseModel):
    """订单模型"""
    hash: str = Field(..., description="唯一 Hash")
    title: str = Field(..., min_length=1)
    content: str = Field(default="")
    amount: Optional[float] = Field(None, ge=0)
    status: OrderStatus = OrderStatus.NEW
    raw_text: str = Field(default="")
    first_seen_at: datetime = Field(default_factory=datetime.now)
    last_seen_at: datetime = Field(default_factory=datetime.now)
    scan_count: int = Field(default=1, ge=0)


class QueryFilter(BaseModel):
    """查询过滤器"""
    keyword: Optional[str] = None
    status: Optional[OrderStatus] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    min_amount: Optional[float] = None
    max_amount: Optional[float] = None
    sort_by: str = "created_at"
    sort_order: str = "desc"
    limit: int = Field(default=100, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)


class SaveResult(BaseModel):
    """保存结果"""
    is_new: bool
    order: Order


class DatabaseStats(BaseModel):
    """数据库统计"""
    total: int = 0
    today: int = 0
    by_status: dict[str, int] = {}


class HealthReport(BaseModel):
    """健康报告"""
    overall_healthy: bool
    modules: dict[str, dict]
    timestamp: datetime = Field(default_factory=datetime.now)
```
