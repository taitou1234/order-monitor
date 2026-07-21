# HLD — 高层设计

> Order Monitor v1.0

---

## 1. 设计目标

- 模块间零耦合，通过 EventBus 解耦
- 每个模块可独立开发、测试、替换
- 所有状态由 StateManager 统一管理
- 事件驱动架构，响应式设计
- 配置与代码完全分离

---

## 2. 架构概览

### 2.1 分层架构

```
┌─────────────────────────────────────────────┐
│                   UI Layer                   │
│         PySide6 Main Window                 │
├─────────────────────────────────────────────┤
│                Application Layer             │
│   Scheduler │ StateManager │ Inspector       │
├─────────────────────────────────────────────┤
│               Service Layer                  │
│  Monitor │ Capture │ OCR │ Parser │ Database │
├─────────────────────────────────────────────┤
│              Infrastructure Layer            │
│       EventBus │ Logger │ Config            │
└─────────────────────────────────────────────┘
```

### 2.2 模块依赖关系

```
                ┌──────────┐
                │ Scheduler │
                └────┬─────┘
                     │ events
                     ▼
                ┌──────────┐
                │  Monitor  │
                └────┬─────┘
                     │ events
                     ▼
                ┌──────────┐
                │  Capture  │
                └────┬─────┘
                     │ events
                     ▼
                ┌──────────┐
                │    OCR    │
                └────┬─────┘
                     │ events
                     ▼
                ┌──────────┐
                │  Parser   │
                └────┬─────┘
                     │ events
                     ▼
                ┌──────────┐
                │ Database  │
                └────┬─────┘
                     │ events
                     ▼
                ┌──────────┐
                │    UI     │
                └──────────┘

Inspector ← 监听所有模块事件
Logger   ← 订阅所有事件日志
```

---

## 3. 核心设计

### 3.1 事件驱动架构

**原则**: 所有模块通过 EventBus 发布和订阅事件，禁止直接调用。

**事件流转**:

```
[Producer] --publish--> [EventBus] --subscribe--> [Consumer]
```

**事件类型分类**:

| 前缀 | 说明 | 示例 |
|------|------|------|
| `scan.*` | 扫描流程事件 | `scan.start`, `scan.complete` |
| `capture.*` | 截图事件 | `capture.done`, `capture.error` |
| `ocr.*` | OCR 事件 | `ocr.done`, `ocr.error` |
| `parse.*` | 解析事件 | `parse.done`, `parse.error` |
| `db.*` | 数据库事件 | `db.saved`, `db.duplicate` |
| `monitor.*` | 监控事件 | `monitor.refreshed`, `monitor.scrolled` |
| `state.*` | 状态变更事件 | `state.changed` |
| `health.*` | 健康事件 | `health.warning`, `health.critical` |
| `ui.*` | UI 事件 | `ui.order.selected` |

### 3.2 状态机

系统共有 13 个状态，由 StateManager 统一管理：

```
Idle → Preparing → Refreshing → Scrolling → Capturing
  → OCR → Parsing → Saving → Completed → Waiting → Idle

异常路径:
任何状态 → Error → Retrying → 恢复到失败前状态
任何状态 → Stopped
```

详细定义见 [STATE_MACHINE.md](STATE_MACHINE.md)。

### 3.3 模块通信

```
┌─────────┐    Event     ┌───────────┐    Event     ┌─────────┐
│ Module A │ ──────────→ │ EventBus  │ ──────────→ │ Module B │
└─────────┘              └───────────┘              └─────────┘
                              │
                              │ subscribe
                              ▼
                         ┌───────────┐
                         │ Inspector │
                         └───────────┘
```

---

## 4. 模块职责

### 4.1 Scheduler（调度器）

**职责**: 控制扫描任务的触发时机

- 管理定时器
- 支持暂停/恢复
- 随机延迟
- 动态频率调整

**不负责**: 具体扫描逻辑

### 4.2 Monitor（监控器）

**职责**: 控制微信 PC 版完成页面操作

- 窗口定位
- 页面导航（进入小程序、订单大厅）
- 页面刷新
- 列表滚动
- 返回顶部

**不负责**: 截图、OCR、解析

### 4.3 Capture（截图器）

**职责**: 对微信窗口进行截图

- 单页截图
- 滚动长截图拼接
- Retina 适配
- 窗口缩放适配

**不负责**: OCR 识别、页面控制

### 4.4 OCR（文字识别）

**职责**: 将图片文字转换为纯文本

- Apple Vision 优先
- PaddleOCR 备用
- 引擎可配置

**不负责**: 文本解析、订单提取

### 4.5 Parser（解析器）

**职责**: 将 OCR 文本解析为结构化订单

- 正则/关键词匹配
- OCR 错字修正
- 模糊匹配
- Hash 生成

**不负责**: 数据库存储

### 4.6 Database（数据库）

**职责**: 订单数据持久化

- SQLite 存储
- 去重（Hash）
- 增删查改
- 时间戳管理

**不负责**: 数据解析、UI 展示

### 4.7 Inspector（检查器）

**职责**: 全链路健康监控

- 成功率统计
- 连续失败检测
- 自动重试
- 自动恢复

**不负责**: 具体业务逻辑

### 4.8 UI（界面）

**职责**: 用户交互

- 状态展示
- 订单列表
- 搜索筛选排序
- 日志查看
- 控制操作（启动/暂停/停止）

**不负责**: 业务逻辑、数据处理

---

## 5. 数据架构

### 5.1 数据流

```
OCR Text
  ↓
Parser
  ↓
Order (Pydantic Model)
  ↓
Database (SQLite)
  ↓
UI (Table/List)
```

### 5.2 核心数据模型

```
Order:
  - id: int (自增主键)
  - hash: str (SHA256 去重键)
  - title: str
  - content: str
  - amount: Optional[float]
  - status: str
  - raw_text: str (OCR 原文)
  - first_seen_at: datetime
  - last_seen_at: datetime
  - scan_count: int
  - created_at: datetime
  - updated_at: datetime
```

---

## 6. 错误处理架构

### 6.1 错误分类

| 级别 | 说明 | 处理策略 |
|------|------|----------|
| Recoverable | 可恢复错误 | 自动重试（指数退避） |
| Degraded | 降级错误 | 切换备用方案（如 OCR 引擎降级） |
| Fatal | 致命错误 | 停止扫描，通知用户 |

### 6.2 错误传播

```
模块抛出异常
  → EventBus 发布 error.* 事件
    → Inspector 捕获并判断级别
      → Recoverable: 发布 retry 指令
      → Degraded: 发布 fallback 指令
      → Fatal: 发布 stop 指令，UI 弹窗
```

---

## 7. 线程模型

```
Main Thread: UI (PySide6 事件循环)

Worker Thread: Scheduler
  → Monitor
    → Capture
      → OCR
        → Parser
          → Database

Inspector Thread: 健康检查（独立定时器）
Logger Thread: 异步日志写入
```

**线程通信**: 通过 EventBus 的线程安全队列。

---

## 8. 配置架构

```yaml
# config/default.yaml
monitor:
  target_app: "微信"
  scan_interval: 30
  scroll_times: 5
  random_delay: true
  random_delay_range: [0.5, 3.0]

capture:
  long_screenshot: true
  scroll_overlap: 100  # 像素

ocr:
  engine: "apple_vision"  # apple_vision | paddleocr

parser:
  fuzzy_threshold: 0.85

database:
  path: "data/orders.db"
  wal_mode: true

inspector:
  max_retries: 3
  retry_backoff: 2.0
  health_check_interval: 60

scheduler:
  dynamic_frequency: true
  min_interval: 10
  max_interval: 120

ui:
  theme: "system"  # system | light | dark
  log_lines: 1000
```

---

## 9. 架构图

### 9.1 组件图

```mermaid
graph TB
    subgraph "UI Layer"
        UI[PySide6 Window]
    end

    subgraph "Application Layer"
        SCH[Scheduler]
        SM[StateManager]
        INS[Inspector]
    end

    subgraph "Service Layer"
        MON[Monitor]
        CAP[Capture]
        OCR_MOD[OCR]
        PAR[Parser]
        DB[Database]
    end

    subgraph "Infrastructure"
        EB[EventBus]
        LOG[Logger]
        CFG[Config]
    end

    SCH -->|scan.start| EB
    MON -->|monitor.*| EB
    CAP -->|capture.*| EB
    OCR_MOD -->|ocr.*| EB
    PAR -->|parse.*| EB
    DB -->|db.*| EB
    EB -->|state.*| SM
    EB -->|health.*| INS
    EB -->|ui.*| UI
    INS -->|retry/recover| EB
```

### 9.2 时序图（单次扫描）

```mermaid
sequenceDiagram
    participant S as Scheduler
    participant M as Monitor
    participant C as Capture
    participant O as OCR
    participant P as Parser
    participant D as Database
    participant I as Inspector
    participant U as UI

    S->>M: scan.start
    M->>M: 定位微信窗口
    M->>M: 进入小程序
    M->>M: 进入订单大厅
    M->>M: 刷新页面
    M->>C: capture.request
    C->>C: 截图
    C->>C: 滚动截图拼接
    C->>O: ocr.request
    O->>O: 文字识别
    O->>P: parse.request
    P->>P: 文本解析
    P->>P: Hash 生成
    P->>D: db.save
    D->>D: 去重检查
    D->>D: 存储/更新
    D->>U: ui.update
    I-->>I: 全程健康监控
```
