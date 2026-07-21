# DATABASE — 数据库设计

> Order Monitor v1.0

---

## 1. 概述

| 项目 | 值 |
|------|-----|
| 数据库引擎 | SQLite 3 |
| 存储模式 | WAL（Write-Ahead Logging） |
| 字符编码 | UTF-8 |
| 文件路径 | `data/orders.db`（可配置） |

---

## 2. 表设计

### 2.1 orders 表（订单表）

```sql
CREATE TABLE IF NOT EXISTS orders (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    hash            TEXT    UNIQUE NOT NULL,          -- SHA256 去重键
    title           TEXT    NOT NULL,                 -- 订单标题
    content         TEXT,                             -- 订单内容（结构化文本）
    amount          REAL,                             -- 金额
    status          TEXT    DEFAULT 'new',            -- 状态
    raw_text        TEXT,                             -- OCR 原始文本
    first_seen_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,  -- 首次发现时间
    last_seen_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,  -- 最后发现时间
    scan_count      INTEGER DEFAULT 1,               -- 扫描次数
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,  -- 记录创建时间
    updated_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP   -- 记录更新时间
);
```

### 2.2 字段说明

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| id | INTEGER | PK, AUTOINCREMENT | 自增主键 |
| hash | TEXT | UNIQUE, NOT NULL | 订单唯一标识（SHA256），用于去重 |
| title | TEXT | NOT NULL | 订单标题 |
| content | TEXT | — | 订单结构化内容 |
| amount | REAL | — | 订单金额，允许为空 |
| status | TEXT | DEFAULT 'new' | 订单状态：new / viewed / archived |
| raw_text | TEXT | — | OCR 识别的原始文本，用于调试 |
| first_seen_at | TIMESTAMP | DEFAULT NOW | 该订单首次被发现的时间 |
| last_seen_at | TIMESTAMP | DEFAULT NOW | 该订单最后一次被扫描到的时间 |
| scan_count | INTEGER | DEFAULT 1 | 该订单被扫描到的总次数 |
| created_at | TIMESTAMP | DEFAULT NOW | 记录插入时间 |
| updated_at | TIMESTAMP | DEFAULT NOW | 记录最后更新时间 |

---

## 3. 索引设计

```sql
-- Hash 去重查询（主查询路径）
CREATE UNIQUE INDEX IF NOT EXISTS idx_orders_hash ON orders(hash);

-- 按时间排序（UI 列表默认排序）
CREATE INDEX IF NOT EXISTS idx_orders_created ON orders(created_at DESC);

-- 按状态筛选
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);

-- 按金额筛选
CREATE INDEX IF NOT EXISTS idx_orders_amount ON orders(amount);

-- 复合索引：时间范围 + 状态
CREATE INDEX IF NOT EXISTS idx_orders_time_status ON orders(created_at DESC, status);
```

---

## 4. 查询模式

### 4.1 写入（去重）

```sql
-- 检查是否已存在
SELECT id FROM orders WHERE hash = :hash;

-- 已存在 → 更新扫描信息
UPDATE orders
SET last_seen_at = CURRENT_TIMESTAMP,
    scan_count = scan_count + 1,
    updated_at = CURRENT_TIMESTAMP
WHERE hash = :hash;

-- 不存在 → 插入新记录
INSERT INTO orders (hash, title, content, amount, status, raw_text)
VALUES (:hash, :title, :content, :amount, :status, :raw_text);
```

### 4.2 查询（带筛选）

```sql
-- 基础查询
SELECT * FROM orders
WHERE 1=1
  AND (title LIKE :keyword OR content LIKE :keyword)  -- 可选
  AND created_at >= :date_from                         -- 可选
  AND created_at <= :date_to                           -- 可选
  AND status = :status                                 -- 可选
ORDER BY created_at DESC
LIMIT :limit OFFSET :offset;
```

### 4.3 统计

```sql
-- 总数
SELECT COUNT(*) FROM orders;

-- 今日新增
SELECT COUNT(*) FROM orders WHERE DATE(created_at) = DATE('now');

-- 按状态分组统计
SELECT status, COUNT(*) FROM orders GROUP BY status;

-- 最近 7 天趋势
SELECT DATE(created_at) as date, COUNT(*) as count
FROM orders
WHERE created_at >= datetime('now', '-7 days')
GROUP BY DATE(created_at)
ORDER BY date;
```

### 4.4 删除

```sql
-- 按 ID 删除
DELETE FROM orders WHERE id = :id;

-- 按时间范围清理
DELETE FROM orders WHERE created_at < :date;

-- 清空表
DELETE FROM orders;
```

---

## 5. 事务策略

### 5.1 WAL 模式

```sql
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA cache_size = -64000;  -- 64MB
PRAGMA temp_store = MEMORY;
```

**优势**:
- 读写可并发
- 写入不阻塞读取
- 更好的崩溃恢复

### 5.2 事务边界

| 操作 | 事务 | 说明 |
|------|------|------|
| 单条订单写入 | 自动 | 单条 INSERT/UPDATE |
| 批量写入 | 显式 | 多条订单在同一个事务中 |
| 查询 | 自动 | 只读事务 |
| 删除 | 显式 | 需要用户确认 |

---

## 6. 数据迁移

### 6.1 版本管理

```sql
-- 在 orders 表之外，维护一个 schema_version 表
CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY,
    applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    description TEXT
);
```

### 6.2 迁移脚本命名

```
migrations/
├── 001_initial_schema.sql
├── 002_add_priority_field.sql
└── 003_add_tags_table.sql
```

---

## 7. 备份策略

### 7.1 自动备份

```python
# 每次启动时自动备份
import shutil
from datetime import datetime

def backup_database(db_path: str) -> None:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = f"{db_path}.backup_{timestamp}"
    shutil.copy2(db_path, backup_path)

    # 保留最近 5 个备份
    # 清理旧备份...
```

### 7.2 手动导出

支持导出为 CSV / JSON 格式。

---

## 8. 容量规划

| 指标 | 估算 |
|------|------|
| 单条订单大小 | ~1 KB |
| 每天新订单 | ~100-500 条 |
| 每月存储增长 | ~3-15 MB |
| 1 年存储总量 | ~36-180 MB |

SQLite 单文件数据库上限 281 TB，远超实际需求。

---

## 9. ER 图

```mermaid
erDiagram
    orders {
        INTEGER id PK
        TEXT hash UK
        TEXT title
        TEXT content
        REAL amount
        TEXT status
        TEXT raw_text
        TIMESTAMP first_seen_at
        TIMESTAMP last_seen_at
        INTEGER scan_count
        TIMESTAMP created_at
        TIMESTAMP updated_at
    }

    schema_version {
        INTEGER version PK
        TIMESTAMP applied_at
        TEXT description
    }
```

---

## 10. 性能优化

| 策略 | 说明 |
|------|------|
| WAL 模式 | 读写并发 |
| 合适索引 | 覆盖主要查询路径 |
| 参数化查询 | 避免 SQL 注入和重复编译 |
| 批量操作 | 使用事务包裹多条语句 |
| 定期 VACUUM | 回收已删除空间 |
| 连接池 | 单例连接，避免频繁开关 |
