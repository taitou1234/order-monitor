"""数据库模块

职责:
    - SQLite 订单存储
    - 基于 Hash 去重
    - 增删查改
    - 时间戳管理

不负责:
    - 数据解析
    - UI 展示
"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from order_monitor.models.order import Order, OrderStatus


def _now_str() -> str:
    """获取当前时间字符串"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Database:
    """SQLite 数据库

    Usage:
        db = Database("data/orders.db")
        is_new = db.save_order(order)
        orders = db.query(keyword="xxx")
    """

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = str(db_path)
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn: sqlite3.Connection | None = None
        self._conn_lock = threading.Lock()
        self._init_db()

    def _init_db(self) -> None:
        """初始化数据库表和索引"""
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS orders (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    hash            TEXT    UNIQUE NOT NULL,
                    title           TEXT    NOT NULL,
                    content         TEXT,
                    amount          REAL,
                    status          TEXT    DEFAULT 'new',
                    raw_text        TEXT,
                    first_seen_at   TEXT DEFAULT (datetime('now','localtime')),
                    last_seen_at    TEXT DEFAULT (datetime('now','localtime')),
                    scan_count      INTEGER DEFAULT 1,
                    created_at      TEXT DEFAULT (datetime('now','localtime')),
                    updated_at      TEXT DEFAULT (datetime('now','localtime')),
                    deposit         REAL,
                    deadline_hours  INTEGER,
                    platform        TEXT,
                    publisher       TEXT
                )
            """)
            conn.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS idx_orders_hash
                ON orders(hash)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_orders_created
                ON orders(created_at DESC)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_orders_status
                ON orders(status)
            """)

    def _get_conn(self) -> sqlite3.Connection:
        """获取持久连接（懒加载）"""
        if self._conn is None:
            self._conn = sqlite3.connect(self._db_path)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA journal_mode = WAL")
            self._conn.execute("PRAGMA synchronous = NORMAL")
            self._conn.execute("PRAGMA cache_size = -64000")
            self._conn.execute("PRAGMA temp_store = MEMORY")
        return self._conn

    @contextmanager
    def _connect(self):
        """上下文管理器：自动提交/回滚 + 断线重连"""
        with self._conn_lock:
            conn = self._get_conn()
            try:
                yield conn
                conn.commit()
            except sqlite3.OperationalError as e:
                if "database is locked" in str(e) or "disk I/O" in str(e):
                    self._reconnect()
                    conn = self._get_conn()
                    yield conn
                    conn.commit()
                else:
                    conn.rollback()
                    raise
            except Exception:
                conn.rollback()
                raise

    def save_order(self, order: Order) -> bool:
        """保存订单（自动去重）"""
        now = _now_str()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM orders WHERE hash = ?", (order.hash,)
            ).fetchone()

            if existing:
                conn.execute(
                    "UPDATE orders SET last_seen_at=?, scan_count=scan_count+1, updated_at=?, deposit=?, deadline_hours=?, platform=?, publisher=? WHERE hash=?",
                    (now, now, order.deposit, order.deadline_hours, order.platform, order.publisher, order.hash),
                )
                return False
            else:
                conn.execute(
                    """INSERT INTO orders
                    (hash, title, content, amount, status, raw_text,
                     first_seen_at, last_seen_at, scan_count,
                     deposit, deadline_hours, platform, publisher)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        order.hash, order.title, order.content,
                        order.amount, order.status.value, order.raw_text,
                        now, now, order.scan_count,
                        order.deposit, order.deadline_hours, order.platform, order.publisher,
                    ),
                )
                return True

    def update_order(self, hash: str, **kwargs: Any) -> bool:
        """更新订单字段"""
        if not kwargs:
            return False
        kwargs["updated_at"] = _now_str()
        set_clause = ", ".join(f"{k} = ?" for k in kwargs)
        values = list(kwargs.values()) + [hash]
        with self._connect() as conn:
            cursor = conn.execute(
                f"UPDATE orders SET {set_clause} WHERE hash = ?", values
            )
            return cursor.rowcount > 0

    def query(
        self,
        keyword: str | None = None,
        status: OrderStatus | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        min_amount: float | None = None,
        max_amount: float | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """查询订单"""
        conditions: list[str] = []
        params: list[Any] = []

        if keyword:
            conditions.append("(title LIKE ? OR content LIKE ?)")
            params.extend([f"%{keyword}%", f"%{keyword}%"])
        if status:
            conditions.append("status = ?")
            params.append(status.value)
        if date_from:
            conditions.append("created_at >= ?")
            params.append(date_from)
        if date_to:
            conditions.append("created_at <= ?")
            params.append(date_to)
        if min_amount is not None:
            conditions.append("amount >= ?")
            params.append(min_amount)
        if max_amount is not None:
            conditions.append("amount <= ?")
            params.append(max_amount)

        where = " AND ".join(conditions) if conditions else "1=1"

        allowed_sort = {"created_at", "updated_at", "amount", "scan_count", "title"}
        if sort_by not in allowed_sort:
            sort_by = "created_at"
        order = "DESC" if sort_order.lower() == "desc" else "ASC"

        sql = f"""
            SELECT * FROM orders
            WHERE {where}
            ORDER BY {sort_by} {order}
            LIMIT ? OFFSET ?
        """
        params.extend([limit, offset])

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(row) for row in rows]

    def get_by_hash(self, hash: str) -> dict[str, Any] | None:
        """根据 Hash 获取订单"""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM orders WHERE hash = ?", (hash,)
            ).fetchone()
            return dict(row) if row else None

    def delete(self, order_id: int) -> bool:
        """删除订单"""
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM orders WHERE id = ?", (order_id,))
            return cursor.rowcount > 0

    def get_stats(self) -> dict[str, Any]:
        """获取数据库统计"""
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
            today = conn.execute(
                "SELECT COUNT(*) FROM orders WHERE DATE(created_at) = DATE('now','localtime')"
            ).fetchone()[0]
            new_count = conn.execute(
                "SELECT COUNT(*) FROM orders WHERE status = 'new'"
            ).fetchone()[0]
            return {"total": total, "today": today, "new": new_count}

    def save_orders_batch(self, orders: list[Order]) -> tuple[int, int]:
        """批量保存订单"""
        now = _now_str()
        new_count = 0
        skip_count = 0
        with self._connect() as conn:
            for order in orders:
                existing = conn.execute(
                    "SELECT id FROM orders WHERE hash = ?", (order.hash,)
                ).fetchone()
                if existing:
                    conn.execute(
                        "UPDATE orders SET last_seen_at=?, scan_count=scan_count+1, updated_at=?, deposit=?, deadline_hours=?, platform=?, publisher=? WHERE hash=?",
                        (now, now, order.deposit, order.deadline_hours, order.platform, order.publisher, order.hash),
                    )
                    skip_count += 1
                else:
                    conn.execute(
                        """INSERT INTO orders
                        (hash, title, content, amount, status, raw_text,
                         first_seen_at, last_seen_at, scan_count,
                         deposit, deadline_hours, platform, publisher)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            order.hash, order.title, order.content,
                            order.amount, order.status.value, order.raw_text,
                            now, now, order.scan_count,
                            order.deposit, order.deadline_hours, order.platform, order.publisher,
                        ),
                    )
                    new_count += 1
        return new_count, skip_count

    def _reconnect(self) -> None:
        """断线重连"""
        if self._conn:
            try:
                self._conn.close()
            except Exception:
                pass
        self._conn = None

    def close(self) -> None:
        """关闭连接"""
        if self._conn:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None
