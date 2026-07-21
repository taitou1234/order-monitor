"""Database 单元测试"""

import pytest
from pathlib import Path

from order_monitor.database.db import Database
from order_monitor.models.order import Order, OrderStatus


@pytest.fixture
def db(tmp_path):
    """创建临时数据库"""
    return Database(tmp_path / "test.db")


@pytest.fixture
def sample_order():
    return Order(
        hash="abc123",
        title="测试订单",
        content="订单内容",
        amount=50.0,
        status=OrderStatus.NEW,
        raw_text="原始OCR文本",
    )


class TestDatabase:
    def test_save_new_order(self, db, sample_order):
        result = db.save_order(sample_order)
        assert result is True

    def test_save_duplicate_order(self, db, sample_order):
        db.save_order(sample_order)
        result = db.save_order(sample_order)
        assert result is False

    def test_duplicate_updates_scan_count(self, db, sample_order):
        db.save_order(sample_order)
        db.save_order(sample_order)
        db.save_order(sample_order)
        orders = db.query()
        assert orders[0]["scan_count"] == 3

    def test_query_by_keyword(self, db):
        db.save_order(Order(hash="a", title="苹果订单", content=""))
        db.save_order(Order(hash="b", title="香蕉订单", content=""))
        results = db.query(keyword="苹果")
        assert len(results) == 1
        assert results[0]["title"] == "苹果订单"

    def test_query_by_status(self, db):
        db.save_order(Order(hash="a", title="A", status=OrderStatus.NEW))
        db.save_order(Order(hash="b", title="B", status=OrderStatus.ARCHIVED))
        results = db.query(status=OrderStatus.NEW)
        assert len(results) == 1

    def test_delete_order(self, db, sample_order):
        db.save_order(sample_order)
        orders = db.query()
        order_id = orders[0]["id"]
        assert db.delete(order_id) is True
        assert len(db.query()) == 0

    def test_get_stats(self, db):
        db.save_order(Order(hash="a", title="A"))
        db.save_order(Order(hash="b", title="B"))
        stats = db.get_stats()
        assert stats["total"] == 2

    def test_update_order(self, db, sample_order):
        db.save_order(sample_order)
        db.update_order(sample_order.hash, status="viewed")
        order = db.get_by_hash(sample_order.hash)
        assert order["status"] == "viewed"

    def test_get_by_hash(self, db, sample_order):
        db.save_order(sample_order)
        result = db.get_by_hash(sample_order.hash)
        assert result is not None
        assert result["title"] == "测试订单"

    def test_get_by_hash_not_found(self, db):
        result = db.get_by_hash("nonexistent")
        assert result is None
