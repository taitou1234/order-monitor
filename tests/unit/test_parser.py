"""Parser 单元测试"""

import pytest

from order_monitor.core.event_bus import EventBus
from order_monitor.config.config import ParserConfig
from order_monitor.parser.parser import Parser
from order_monitor.models.order import OrderStatus


@pytest.fixture(autouse=True)
def reset():
    EventBus.reset_singleton()
    yield
    EventBus.reset_singleton()


@pytest.fixture
def parser():
    bus = EventBus()
    config = ParserConfig()
    return Parser(bus, config)


class TestParser:
    def test_parse_valid_text(self, parser):
        text = "订单标题：测试订单\n金额：50.00元\n状态：待接单"
        orders = parser.parse(text)
        assert len(orders) >= 1
        assert orders[0].title == "测试订单"
        assert orders[0].amount == 50.0

    def test_parse_empty_text(self, parser):
        orders = parser.parse("")
        assert len(orders) == 0

    def test_parse_no_title(self, parser):
        text = "这是一段没有订单标题的文本"
        orders = parser.parse(text)
        assert len(orders) == 0

    def test_fix_ocr_errors(self, parser):
        text = "订单巳确认"
        fixed = parser.fix_ocr_errors(text)
        assert "曰" not in fixed

    def test_generate_hash_deterministic(self, parser):
        h1 = parser.generate_hash("订单A", 50.0, "待接单")
        h2 = parser.generate_hash("订单A", 50.0, "待接单")
        assert h1 == h2

    def test_generate_hash_different(self, parser):
        h1 = parser.generate_hash("订单A", 50.0, "待接单")
        h2 = parser.generate_hash("订单B", 50.0, "待接单")
        assert h1 != h2

    def test_fuzzy_match_new(self, parser):
        from order_monitor.models.order import Order
        order = Order(hash="a", title="全新订单")
        result = parser.fuzzy_match(order, [])
        assert result == "new"

    def test_fuzzy_match_duplicate(self, parser):
        from order_monitor.models.order import Order
        order = Order(hash="a", title="订单A")
        existing = [Order(hash="a", title="订单A")]
        result = parser.fuzzy_match(order, existing)
        assert result == "duplicate"

    def test_extract_amount_yuan(self, parser):
        order = parser.extract_order("订单：测试\n金额：100.50元")
        assert order is not None
        assert order.amount == 100.5

    def test_extract_amount_symbol(self, parser):
        order = parser.extract_order("订单：测试\n¥200")
        assert order is not None
        assert order.amount == 200.0

    def test_parse_multiple_orders(self, parser):
        text = "订单：第一个订单\n金额：10元\n\n---\n\n订单：第二个订单\n金额：20元"
        orders = parser.parse(text)
        assert len(orders) == 2
