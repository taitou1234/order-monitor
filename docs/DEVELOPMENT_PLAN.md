# DEVELOPMENT_PLAN — 开发计划

> Order Monitor v1.0

---

## 1. 开发原则

1. **逐模块开发** — 每次只开发一个模块
2. **独立测试** — 每个模块完成后再进入下一个
3. **架构先行** — 先完成设计文档，再写代码
4. **可替换** — 每个模块通过 EventBus 解耦，可独立替换
5. **增量集成** — 每完成一个模块就集成到主流程

---

## 2. 开发阶段

### Phase 1: 基础框架（第 1-2 周）

| 序号 | 模块 | 任务 | 产出 | 测试 |
|------|------|------|------|------|
| 1.1 | 项目初始化 | pyproject.toml、目录结构、依赖配置 | 可运行的空项目 | `uv run python -m order_monitor.main` 启动 |
| 1.2 | Config | YAML 配置加载、Pydantic 验证 | `config/config.py` | 单元测试：加载/验证/默认值 |
| 1.3 | Logger | Loguru 配置、按模块/按日期日志 | `utils/logger.py` | 手动验证：日志文件生成 |
| 1.4 | EventBus | 单例、发布/订阅、线程安全 | `core/event_bus.py` | 单元测试：发布/订阅/历史 |
| 1.5 | StateManager | 状态枚举、转换表、回调 | `core/state_manager.py` | 单元测试：合法/非法转换 |

**里程碑 M1**: 基础框架可运行，EventBus + StateManager + Config + Logger 协同工作。

---

### Phase 2: 数据层（第 3 周）

| 序号 | 模块 | 任务 | 产出 | 测试 |
|------|------|------|------|------|
| 2.1 | Models | Order Pydantic 模型 | `models/order.py` | 单元测试：模型验证 |
| 2.2 | Database | SQLite 建表、CRUD、去重 | `database/db.py` | 单元测试：增删查改、去重 |
| 2.3 | Database 集成 | EventBus 事件订阅 | 数据库响应事件 | 集成测试：事件驱动存储 |

**里程碑 M2**: 数据库可用，能通过 EventBus 事件存取订单。

---

### Phase 3: 采集链路（第 4-6 周）

| 序号 | 模块 | 任务 | 产出 | 测试 |
|------|------|------|------|------|
| 3.1 | Monitor | 窗口定位（Accessibility） | `monitor/monitor.py` | 手动测试：定位微信窗口 |
| 3.2 | Monitor | 页面导航、刷新、滚动 | Monitor 完整功能 | 手动测试：完整导航流程 |
| 3.3 | Capture | 窗口截图 | `capture/capture.py` | 手动测试：截图输出 |
| 3.4 | Capture | 长截图拼接、Retina 适配 | 长截图功能 | 手动测试：拼接效果 |
| 3.5 | OCR | Apple Vision 引擎 | `ocr/ocr_engine.py` | 单元测试：已知图片识别 |
| 3.6 | OCR | PaddleOCR 备用引擎 | 双引擎支持 | 手动测试：引擎切换 |
| 3.7 | Parser | 文本解析、Hash 生成 | `parser/parser.py` | 单元测试：样本解析 |
| 3.8 | Parser | 错字修正、模糊匹配 | Parser 完整功能 | 单元测试：边界情况 |

**里程碑 M3**: 完整采集链路可用 — Monitor → Capture → OCR → Parser → Database。

---

### Phase 4: 调度与健康（第 7 周）

| 序号 | 模块 | 任务 | 产出 | 测试 |
|------|------|------|------|------|
| 4.1 | Scheduler | 定时触发、暂停/恢复 | `core/scheduler.py` | 单元测试：定时触发 |
| 4.2 | Scheduler | 随机延迟、动态频率 | Scheduler 完整功能 | 手动测试：频率调整 |
| 4.3 | Inspector | 健康检查、成功率统计 | `inspector/inspector.py` | 单元测试：指标统计 |
| 4.4 | Inspector | 自动重试、自动恢复 | Inspector 完整功能 | 集成测试：故障恢复 |

**里程碑 M4**: 系统可自动运行，具备自愈能力。

---

### Phase 5: 用户界面（第 8-10 周）

| 序号 | 模块 | 任务 | 产出 | 测试 |
|------|------|------|------|------|
| 5.1 | UI | 主窗口框架 | `ui/main_window.py` | 手动测试：窗口显示 |
| 5.2 | UI | 状态面板 | `ui/status_panel.py` | 手动测试：状态更新 |
| 5.3 | UI | 订单列表表格 | `ui/order_table.py` | 手动测试：列表展示 |
| 5.4 | UI | 搜索、筛选、排序 | 搜索筛选功能 | 手动测试：查询效果 |
| 5.5 | UI | 日志面板 | `ui/log_panel.py` | 手动测试：实时日志 |
| 5.6 | UI | 深浅色模式 | 主题切换 | 手动测试：主题效果 |
| 5.7 | UI | 控制按钮（启动/暂停/停止） | 控制功能 | 手动测试：状态切换 |

**里程碑 M5**: 完整 UI 可用，用户可操作。

---

### Phase 6: 集成与打磨（第 11-12 周）

| 序号 | 任务 | 产出 |
|------|------|------|
| 6.1 | 端到端集成测试 | 完整扫描流程验证 |
| 6.2 | 性能优化 | 单次扫描 ≤ 15 秒 |
| 6.3 | 异常场景测试 | 微信未打开、页面卡死、OCR 失败 |
| 6.4 | 长时间稳定性测试 | 24 小时无人值守 |
| 6.5 | 边界情况处理 | 空列表、重复订单、网络异常 |

**里程碑 M6**: 系统稳定可用。

---

### Phase 7: 打包与发布（第 13 周）

| 序号 | 任务 | 产出 |
|------|------|------|
| 7.1 | macOS 打包（PyInstaller/briefcase） | .app 可执行文件 |
| 7.2 | 权限检测与引导 | 首次运行引导用户授权 Accessibility |
| 7.3 | 用户文档 | 使用手册 |
| 7.4 | Release | v1.0.0 发布 |

**里程碑 M7**: 正式发布。

---

## 3. 甘特图

```mermaid
gantt
    title Order Monitor 开发计划
    dateFormat  YYYY-MM-DD

    section Phase 1 基础框架
    项目初始化           :p1_1, 2025-01-01, 2d
    Config 模块          :p1_2, after p1_1, 3d
    Logger 模块          :p1_3, after p1_2, 2d
    EventBus 模块        :p1_4, after p1_3, 4d
    StateManager 模块    :p1_5, after p1_4, 3d
    M1 基础框架完成       :milestone, after p1_5, 0d

    section Phase 2 数据层
    Order 模型           :p2_1, after p1_5, 2d
    Database 模块        :p2_2, after p2_1, 4d
    Database 集成        :p2_3, after p2_2, 2d
    M2 数据层完成         :milestone, after p2_3, 0d

    section Phase 3 采集链路
    Monitor 窗口定位      :p3_1, after p2_3, 3d
    Monitor 导航控制      :p3_2, after p3_1, 4d
    Capture 截图          :p3_3, after p3_2, 3d
    Capture 长截图        :p3_4, after p3_3, 3d
    OCR Apple Vision     :p3_5, after p3_4, 3d
    OCR PaddleOCR        :p3_6, after p3_5, 3d
    Parser 解析           :p3_7, after p3_6, 4d
    Parser 模糊匹配       :p3_8, after p3_7, 3d
    M3 采集链路完成       :milestone, after p3_8, 0d

    section Phase 4 调度与健康
    Scheduler 基础        :p4_1, after p3_8, 3d
    Scheduler 高级        :p4_2, after p4_1, 2d
    Inspector 健康检查    :p4_3, after p4_2, 3d
    Inspector 自动恢复    :p4_4, after p4_3, 3d
    M4 调度完成           :milestone, after p4_4, 0d

    section Phase 5 用户界面
    UI 主窗口             :p5_1, after p4_4, 3d
    UI 状态面板           :p5_2, after p5_1, 2d
    UI 订单列表           :p5_3, after p5_2, 4d
    UI 搜索筛选           :p5_4, after p5_3, 3d
    UI 日志面板           :p5_5, after p5_4, 2d
    UI 深浅色             :p5_6, after p5_5, 2d
    UI 控制按钮           :p5_7, after p5_6, 2d
    M5 UI 完成            :milestone, after p5_7, 0d

    section Phase 6 集成
    端到端测试            :p6_1, after p5_7, 5d
    性能优化              :p6_2, after p6_1, 3d
    异常测试              :p6_3, after p6_2, 3d
    稳定性测试            :p6_4, after p6_3, 3d
    M6 稳定可用           :milestone, after p6_4, 0d

    section Phase 7 发布
    macOS 打包            :p7_1, after p6_4, 3d
    权限引导              :p7_2, after p7_1, 2d
    用户文档              :p7_3, after p7_2, 2d
    Release v1.0          :milestone, after p7_3, 0d
```

---

## 4. 模块依赖顺序

```
1. Config (无依赖)
2. Logger (依赖 Config)
3. EventBus (无依赖)
4. StateManager (依赖 EventBus)
5. Models (无依赖)
6. Database (依赖 Models, EventBus)
7. Monitor (依赖 EventBus, Config)
8. Capture (依赖 EventBus, Config)
9. OCR (依赖 EventBus, Config)
10. Parser (依赖 Models, EventBus)
11. Scheduler (依赖 EventBus, Config)
12. Inspector (依赖 EventBus)
13. UI (依赖所有模块)
```

---

## 5. 里程碑验收标准

| 里程碑 | 验收标准 |
|--------|----------|
| M1 | EventBus 发布/订阅正常，StateManager 状态转换正确，Config 加载 YAML |
| M2 | 订单可通过 EventBus 事件存入 SQLite，去重生效 |
| M3 | 端到端：Monitor 滚动 → Capture 截图 → OCR 识别 → Parser 解析 → Database 存储 |
| M4 | Scheduler 定时触发扫描，Inspector 检测故障并自动重试 |
| M5 | UI 显示扫描状态、订单列表，支持搜索/筛选/排序 |
| M6 | 连续运行 24 小时无崩溃，单次扫描 ≤ 15 秒 |
| M7 | .app 可双击运行，首次启动引导 Accessibility 权限 |
