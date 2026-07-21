# CODING_RULES — 编码规范

> Order Monitor v1.0

---

## 1. 基本规则

### 1.1 Python 版本

- Python 3.12+
- 使用最新语法特性（match/case、type hints、walrus operator）

### 1.2 代码风格

- 遵循 PEP 8
- 使用 Ruff 格式化（替代 Black + isort + flake8）
- 行宽 100 字符
- 缩进 4 空格

### 1.3 命名规范

| 类型 | 规范 | 示例 |
|------|------|------|
| 模块 | snake_case | `event_bus.py` |
| 类 | PascalCase | `StateManager` |
| 函数/方法 | snake_case | `parse_order()` |
| 变量 | snake_case | `order_count` |
| 常量 | UPPER_SNAKE_CASE | `MAX_RETRIES` |
| 私有成员 | _前缀 | `_subscribers` |
| 类型变量 | PascalCase | `OrderT` |
| 枚举 | PascalCase + UPPER | `SystemState.IDLE` |

---

## 2. 类型注解

### 2.1 强制要求

所有函数签名必须包含类型注解：

```python
# ✅ 正确
def parse_order(text: str) -> Optional[Order]:
    ...

# ❌ 错误
def parse_order(text):
    ...
```

### 2.2 复杂类型

```python
from typing import Optional, Union
from collections.abc import Callable, Sequence

# 回调类型
EventHandler = Callable[[Event], None]

# 集合类型
OrderList = list[Order]
QueryResult = Sequence[dict[str, Any]]
```

### 2.3 Pydantic 模型

```python
from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime


class Order(BaseModel):
    """订单数据模型"""
    hash: str = Field(..., description="订单唯一 Hash")
    title: str = Field(..., min_length=1, description="订单标题")
    content: str = Field(default="", description="订单内容")
    amount: Optional[float] = Field(None, ge=0, description="金额")
    status: str = Field(default="new", description="状态")
    raw_text: str = Field(default="", description="OCR 原文")
    first_seen_at: datetime = Field(default_factory=datetime.now)
    last_seen_at: datetime = Field(default_factory=datetime.now)
    scan_count: int = Field(default=1, ge=0)

    model_config = {"frozen": False}
```

---

## 3. 异常处理

### 3.1 异常层级

```python
# 基础异常
class OrderMonitorError(Exception):
    """所有业务异常的基类"""
    pass

# 模块异常
class WeChatNotFoundError(OrderMonitorError): pass
class CaptureError(OrderMonitorError): pass
class OCRError(OrderMonitorError): pass
class ParseError(OrderMonitorError): pass
class DatabaseError(OrderMonitorError): pass
class StateTransitionError(OrderMonitorError): pass
```

### 3.2 处理规则

```python
# ✅ 正确：捕获具体异常，记录日志，按策略处理
try:
    result = ocr_engine.recognize(image)
except OCRError as e:
    logger.error(f"OCR failed: {e}")
    event_bus.publish(Event(type="ocr.error", data={"error": str(e)}))
    raise  # 重新抛出，让上层决定重试策略

# ❌ 错误：吞掉异常
try:
    result = ocr_engine.recognize(image)
except Exception:
    pass

# ❌ 错误：裸 except
try:
    result = ocr_engine.recognize(image)
except:
    ...
```

### 3.3 自定义异常必须包含上下文

```python
class CaptureError(OrderMonitorError):
    def __init__(self, message: str, window_info: dict = None):
        super().__init__(message)
        self.window_info = window_info or {}
```

---

## 4. 日志规范

### 4.1 使用 Loguru

```python
from loguru import logger

# ✅ 结构化日志
logger.info("Order saved", order_hash=order.hash, title=order.title)
logger.error("OCR failed", engine="apple_vision", error=str(e))

# ❌ 字符串拼接
logger.info(f"Order saved: {order.hash}")
```

### 4.2 日志级别

| 级别 | 用途 |
|------|------|
| DEBUG | 调试信息，开发时使用 |
| INFO | 正常运行信息（扫描完成、订单保存等） |
| WARNING | 异常但可恢复（OCR 质量低、重试等） |
| ERROR | 错误，需要关注 |
| CRITICAL | 致命错误，系统停止 |

### 4.3 模块日志绑定

```python
# 每个模块创建自己的 logger 实例
from loguru import logger

class Parser:
    def __init__(self):
        self._logger = logger.bind(module="parser")

    def parse(self, text: str) -> Optional[Order]:
        self._logger.info("Parsing started", text_length=len(text))
        ...
```

---

## 5. 模块设计规则

### 5.1 SOLID 原则

- **S（单一职责）**: 每个类只做一件事
- **O（开闭原则）**: 通过扩展而非修改增加功能
- **L（里氏替换）**: 子类可替换父类
- **I（接口隔离）**: 使用小接口而非大接口
- **D（依赖倒置）**: 依赖抽象而非具体实现

### 5.2 模块边界

```python
# ✅ 正确：通过 EventBus 通信
class ModuleA:
    def __init__(self, event_bus: EventBus):
        self._event_bus = event_bus

    def do_something(self):
        self._event_bus.publish(Event(type="a.done", data=result))

# ❌ 错误：直接调用其他模块
class ModuleA:
    def __init__(self, module_b: ModuleB):
        self._module_b = module_b

    def do_something(self):
        self._module_b.process(result)
```

### 5.3 依赖注入

```python
# ✅ 正确：构造函数注入
class Parser:
    def __init__(self, event_bus: EventBus, config: dict):
        self._event_bus = event_bus
        self._config = config

# ❌ 错误：全局变量 / 单例滥用
class Parser:
    def __init__(self):
        self._event_bus = get_global_event_bus()  # 不要这样做
```

---

## 6. 测试规范

### 6.1 测试结构

```
tests/
├── unit/
│   ├── test_parser.py
│   ├── test_database.py
│   └── test_state_manager.py
├── integration/
│   ├── test_scan_flow.py
│   └── test_ocr_pipeline.py
└── fixtures/
    ├── sample_ocr_text.txt
    └── sample_orders.json
```

### 6.2 测试命名

```python
# test_<模块>_<场景>_<预期结果>.py

def test_parser_valid_text_returns_order():
    ...

def test_parser_empty_text_returns_none():
    ...

def test_database_duplicate_hash_skips_insert():
    ...
```

### 6.3 Mock 原则

```python
# Mock 外部依赖（微信、屏幕、文件系统）
# 不 Mock 内部模块间通信（通过 EventBus 集成测试）

@pytest.fixture
def mock_accessibility(monkeypatch):
    def mock_find_window(*args, **kwargs):
        return {"x": 0, "y": 0, "width": 800, "height": 600}
    monkeypatch.setattr("monitor.monitor.find_window", mock_find_window)
```

---

## 7. 文档规范

### 7.1 模块文档

```python
"""
Parser 模块

负责将 OCR 文本解析为结构化订单数据。

职责:
    - 文本解析
    - OCR 错字修正
    - 关键词识别
    - Hash 生成

不负责:
    - OCR 识别
    - 数据库存储
"""
```

### 7.2 函数文档

```python
def parse_order(text: str) -> Optional[Order]:
    """
    解析 OCR 文本为订单对象。

    Args:
        text: OCR 识别的原始文本

    Returns:
        Order 对象，如果无法解析则返回 None

    Raises:
        ParseError: 当文本格式严重异常时
    """
```

### 7.3 类文档

```python
class EventBus:
    """
    线程安全的单例事件总线。

    所有模块通过 EventBus 发布和订阅事件，
    禁止模块间直接调用。

    Usage:
        bus = EventBus()
        bus.publish(Event(type="scan.start"))
        bus.subscribe("scan.start", handler)
    """
```

---

## 8. 配置规范

### 8.1 配置访问

```python
# ✅ 正确：通过 Config 类访问
config = Config("config/default.yaml")
interval = config.get("monitor.scan_interval", 30)

# ❌ 错误：硬编码
interval = 30
```

### 8.2 配置验证

```python
from pydantic import BaseModel

class MonitorConfig(BaseModel):
    target_app: str = "微信"
    scan_interval: int = Field(default=30, ge=5, le=300)
    scroll_times: int = Field(default=5, ge=1, le=20)
    random_delay: bool = True
    random_delay_range: tuple[float, float] = (0.5, 3.0)
```

---

## 9. 工具链

| 工具 | 用途 | 命令 |
|------|------|------|
| Ruff | 格式化 + Lint | `ruff format . && ruff check .` |
| mypy | 类型检查 | `mypy src/` |
| pytest | 单元测试 | `pytest tests/` |
| pytest-cov | 覆盖率 | `pytest --cov=order_monitor` |
| uv | 依赖管理 | `uv sync` |

### 9.1 pre-commit 配置

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.4.0
    hooks:
      - id: ruff-format
      - id: ruff
  - repo: https://github.com/pre-commit/mirrors-mypy
    rev: v1.10.0
    hooks:
      - id: mypy
        additional_dependencies: [pydantic]
```

---

## 10. Git 规范

### 10.1 分支策略

- `main` — 稳定版本
- `develop` — 开发分支
- `feature/<name>` — 功能分支
- `fix/<name>` — 修复分支

### 10.2 提交信息

```
<type>(<scope>): <subject>

类型:
  feat: 新功能
  fix: 修复
  docs: 文档
  refactor: 重构
  test: 测试
  chore: 构建/工具

示例:
  feat(parser): add fuzzy matching
  fix(database): handle WAL checkpoint error
  docs(readme): update installation guide
```
