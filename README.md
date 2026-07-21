# Order Monitor

> macOS 桌面应用 —— 自动监控微信小程序订单大厅，采集、识别、存储并管理订单信息。

---

## 概述

Order Monitor 是一款运行在 macOS 上的桌面工具，用于自动监控微信 PC 版中指定微信小程序的订单大厅。它通过自动化控制实现页面刷新、滚动、截图，并借助 OCR 识别和结构化解析，将订单信息存入本地数据库，提供搜索、筛选、排序等管理功能。

**本软件不是自动抢单工具，不会自动点击接单、提交订单或控制游戏。**

---

## 功能特性

### MVP（最小可用版本）

| 模块 | 功能 |
|------|------|
| Monitor | 自动控制微信 PC 版，定位窗口，刷新页面，滚动列表，返回顶部 |
| Capture | 窗口截图、滚动长截图、自动拼接、Retina 显示适配 |
| OCR | 识别截图中的文字，输出纯文本（Apple Vision 优先，PaddleOCR 备用） |
| Parser | 将 OCR 文本解析为结构化订单 JSON，支持错字修正、关键词识别、模糊匹配、Hash 去重 |
| Database | SQLite 存储订单数据，支持增删查改、去重、记录扫描次数和时间 |
| Inspector | 全链路健康检查，自动重试与恢复 |
| Scheduler | 扫描调度，支持暂停/恢复、随机间隔、动态频率 |
| UI | PySide6 现代 macOS 风格界面，深浅色模式，展示扫描状态、历史订单、日志等 |

---

## 技术栈

| 类别 | 技术 |
|------|------|
| 语言 | Python 3.12 |
| GUI | PySide6 |
| 数据库 | SQLite |
| OCR | Apple Vision（优先）/ PaddleOCR（备用） |
| 数据模型 | Pydantic |
| 日志 | Loguru |
| 配置 | YAML |
| 依赖管理 | uv |

---

## 架构风格

- **事件驱动架构（Event Driven Architecture）**
- **状态机（State Machine）**
- **SOLID 原则**
- **模块化、高内聚、低耦合**
- **所有模块通过 EventBus 通信，禁止直接调用**
- **所有状态由 StateManager 统一管理**

---

## 项目结构

```
order-monitor/
├── README.md
├── pyproject.toml
├── docs/                       # 项目文档
│   ├── PRD.md                  # 产品需求文档
│   ├── SRS.md                  # 软件需求规格说明
│   ├── HLD.md                  # 高层设计
│   ├── LLD.md                  # 低层设计
│   ├── DATABASE.md             # 数据库设计
│   ├── EVENTBUS.md             # 事件总线设计
│   ├── STATE_MACHINE.md        # 状态机设计
│   ├── CODING_RULES.md         # 编码规范
│   ├── DEVELOPMENT_PLAN.md     # 开发计划
│   └── MODULE_DESIGN.md        # 模块详细设计
├── src/
│   └── order_monitor/
│       ├── __init__.py
│       ├── main.py             # 入口
│       ├── core/               # 核心模块
│       │   ├── __init__.py
│       │   ├── event_bus.py    # 事件总线
│       │   ├── state_manager.py # 状态管理
│       │   └── scheduler.py    # 调度器
│       ├── monitor/            # 微信控制
│       │   ├── __init__.py
│       │   └── monitor.py
│       ├── capture/            # 截图模块
│       │   ├── __init__.py
│       │   └── capture.py
│       ├── ocr/                # OCR 识别
│       │   ├── __init__.py
│       │   └── ocr_engine.py
│       ├── parser/             # 订单解析
│       │   ├── __init__.py
│       │   └── parser.py
│       ├── database/           # 数据库
│       │   ├── __init__.py
│       │   ├── db.py
│       │   └── models.py
│       ├── inspector/          # 健康检查
│       │   ├── __init__.py
│       │   └── inspector.py
│       ├── ui/                 # 用户界面
│       │   ├── __init__.py
│       │   ├── main_window.py
│       │   ├── order_table.py
│       │   └── status_panel.py
│       ├── models/             # 数据模型
│       │   ├── __init__.py
│       │   └── order.py
│       ├── config/             # 配置管理
│       │   ├── __init__.py
│       │   └── config.py
│       └── utils/              # 工具函数
│           ├── __init__.py
│           └── helpers.py
├── tests/                      # 测试
│   ├── test_parser.py
│   ├── test_ocr.py
│   ├── test_database.py
│   └── test_event_bus.py
├── config/
│   └── default.yaml            # 默认配置
└── logs/                       # 日志目录
```

---

## 数据流

```
Scheduler → Monitor → Capture → OCR → Parser → Database → UI
```

全程由 Inspector 监听健康状态，Logger 记录日志。

---

## 快速开始

> ⚠️ 本项目尚在开发中，以下为预期使用方式。

### 环境要求

- macOS 12+
- Python 3.12+
- uv（包管理器）

### 安装

```bash
# 克隆项目
git clone https://github.com/yourname/order-monitor.git
cd order-monitor

# 安装依赖
uv sync

# 启动
uv run python -m order_monitor.main
```

### 配置

编辑 `config/default.yaml`：

```yaml
monitor:
  target_app: "微信"
  scan_interval: 30        # 扫描间隔（秒）
  scroll_times: 5          # 滚动次数
  random_delay: true       # 随机延迟

ocr:
  engine: "apple_vision"   # apple_vision 或 paddleocr

database:
  path: "data/orders.db"

ui:
  theme: "system"          # system / light / dark
```

---

## 开发原则

1. 不允许一次生成整个项目代码
2. 先完成架构设计，再逐模块开发
3. 每个模块独立开发、独立测试
4. 每完成一个模块后再开发下一个
5. 所有模块可维护、可替换
6. 所有代码包含类型注解、异常处理和日志

---

## 文档索引

| 文档 | 说明 |
|------|------|
| [PRD](docs/PRD.md) | 产品需求文档 |
| [SRS](docs/SRS.md) | 软件需求规格说明 |
| [HLD](docs/HLD.md) | 高层设计 |
| [LLD](docs/LLD.md) | 低层设计 |
| [DATABASE](docs/DATABASE.md) | 数据库设计 |
| [EVENTBUS](docs/EVENTBUS.md) | 事件总线设计 |
| [STATE_MACHINE](docs/STATE_MACHINE.md) | 状态机设计 |
| [CODING_RULES](docs/CODING_RULES.md) | 编码规范 |
| [DEVELOPMENT_PLAN](docs/DEVELOPMENT_PLAN.md) | 开发计划 |
| [MODULE_DESIGN](docs/MODULE_DESIGN.md) | 模块详细设计 |

---

## License

MIT
