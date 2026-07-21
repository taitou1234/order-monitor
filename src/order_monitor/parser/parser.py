"""Parser 模块 — 订单解析

职责:
    - OCR 文本 → 结构化 Order
    - OCR 错字修正
    - 关键词识别
    - 模糊匹配
    - Hash 生成

不负责:
    - OCR 识别、数据库存储
"""

from __future__ import annotations

import hashlib
import re
from typing import TYPE_CHECKING

from order_monitor.core.event_bus import Event
from order_monitor.core.events import EventType
from order_monitor.models.order import Order, OrderStatus
from order_monitor.utils.logger import get_module_logger

if TYPE_CHECKING:
    from order_monitor.config.config import ParserConfig
    from order_monitor.core.event_bus import EventBus

logger = get_module_logger("parser")


class Parser:
    """订单解析器

    Usage:
        parser = Parser(event_bus, config)
        orders = parser.parse(ocr_text)
    """

    # OCR 常见中文错字映射
    OCR_ERROR_MAP: dict[str, str] = {
        "曰": "日",
        "己": "已",
        "末": "未",
        "太": "大",
        "千": "干",
        "天": "天",
        "人": "人",
        "元": "元",
        "角": "角",
        "分": "分",
    }

    # 订单字段提取规则（按优先级排列）
    TITLE_PATTERNS = [
        re.compile(r"订单标题[：:]\s*(.+)"),
        re.compile(r"订单名称[：:]\s*(.+)"),
        re.compile(r"订单[：:]\s*(.+)"),
        re.compile(r"任务名称[：:]\s*(.+)"),
        re.compile(r"需求[：:]\s*(.+)"),
    ]

    AMOUNT_PATTERNS = [
        re.compile(r"[金额价格报酬][：:]\s*([\d,.]+)\s*元"),
        re.compile(r"([\d,.]+)\s*元"),
        re.compile(r"¥\s*([\d,.]+)"),
        re.compile(r"￥\s*([\d,.]+)"),
    ]

    STATUS_PATTERNS = [
        re.compile(r"[状态][：:]\s*(\S+)"),
        re.compile(r"(待接单|已接单|进行中|已完成|已取消)"),
    ]

    TIME_PATTERNS = [
        re.compile(
            r"[时间日期][：:]\s*(\d{4}[-/]\d{1,2}[-/]\d{1,2}\s*\d{1,2}:\d{2})"
        ),
        re.compile(r"(\d{4}[-/]\d{1,2}[-/]\d{1,2}\s*\d{1,2}:\d{2}:\d{2})"),
    ]

    def __init__(self, event_bus: EventBus, config: ParserConfig) -> None:
        self._event_bus = event_bus
        self._config = config

    def parse(self, text: str) -> list[Order]:
        """解析 OCR 文本为订单列表

        Args:
            text: OCR 识别的原始文本

        Returns:
            解析出的订单列表（可能为空）
        """
        logger.info(f"Parsing text ({len(text)} chars)...")

        # 修正 OCR 错误
        corrected = self.fix_ocr_errors(text)

        # 按空行或分隔符拆分为多个订单块
        blocks = self._split_blocks(corrected)

        orders: list[Order] = []
        for block in blocks:
            order = self.extract_order(block, raw_text=text)
            if order:
                orders.append(order)

        self._event_bus.publish(Event(
            type=EventType.PARSE_DONE,
            data={"count": len(orders)},
            source="parser",
        ))
        logger.info(f"Parsed {len(orders)} orders")
        return orders

    def fix_ocr_errors(self, text: str) -> str:
        """修正 OCR 常见错误

        Args:
            text: 原始文本

        Returns:
            修正后文本
        """
        for wrong, correct in self.OCR_ERROR_MAP.items():
            text = text.replace(wrong, correct)
        return text

    def extract_order(self, text: str, raw_text: str = "") -> Order | None:
        """从文本块提取单个订单

        Args:
            text: 文本块
            raw_text: OCR 原始全文

        Returns:
            Order 或 None（无法解析）
        """
        title = self._extract_field("title", text)
        if not title:
            return None

        amount_str = self._extract_field("amount", text)
        status_str = self._extract_field("status", text)

        amount = self._parse_amount(amount_str) if amount_str else None
        status = self._parse_status(status_str) if status_str else OrderStatus.NEW

        order_hash = self.generate_hash(title, amount, status_str)

        return Order(
            hash=order_hash,
            title=title.strip(),
            content=text.strip(),
            amount=amount,
            status=status,
            raw_text=raw_text,
        )

    def generate_hash(
        self, title: str, amount: float | None, status: str | None
    ) -> str:
        """生成订单 Hash

        Args:
            title: 订单标题
            amount: 金额
            status: 状态

        Returns:
            SHA256 Hash 字符串
        """
        key = f"{title}|{amount}|{status}"
        return hashlib.sha256(key.encode("utf-8")).hexdigest()

    def fuzzy_match(self, order: Order, existing: list[Order]) -> str:
        """模糊匹配

        Args:
            order: 新订单
            existing: 已有订单列表

        Returns:
            "new" | "duplicate" | "similar"
        """
        for exist in existing:
            # 精确匹配
            if order.hash == exist.hash:
                return "duplicate"

            # 模糊匹配：标题相似度
            similarity = self._title_similarity(order.title, exist.title)
            if similarity >= self._config.fuzzy_threshold:
                return "similar"

        return "new"

    def _extract_field(self, field: str, text: str) -> str | None:
        """提取字段"""
        patterns_map = {
            "title": self.TITLE_PATTERNS,
            "amount": self.AMOUNT_PATTERNS,
            "status": self.STATUS_PATTERNS,
        }
        patterns = patterns_map.get(field, [])
        for pattern in patterns:
            match = pattern.search(text)
            if match:
                return match.group(1)
        return None

    def _split_blocks(self, text: str) -> list[str]:
        """将文本拆分为多个订单块"""
        # 按空行、分隔线、或明显分割符拆分
        blocks = re.split(r"\n\s*\n|[-=]{3,}|\n{2,}", text)
        # 过滤空块和太短的块（<5字符通常不是有效订单）
        return [b.strip() for b in blocks if len(b.strip()) >= 5]

    def _parse_amount(self, amount_str: str) -> float | None:
        """解析金额"""
        try:
            cleaned = amount_str.replace(",", "").replace("，", "")
            return float(cleaned)
        except (ValueError, AttributeError):
            return None

    def _parse_status(self, status_str: str) -> OrderStatus:
        """解析状态"""
        status_map = {
            "待接单": OrderStatus.NEW,
            "已接单": OrderStatus.VIEWED,
            "进行中": OrderStatus.VIEWED,
            "已完成": OrderStatus.ARCHIVED,
            "已取消": OrderStatus.ARCHIVED,
        }
        return status_map.get(status_str, OrderStatus.NEW)

    def _title_similarity(self, a: str, b: str) -> float:
        """计算标题相似度（简单 Jaccard）"""
        if not a or not b:
            return 0.0
        set_a = set(a)
        set_b = set(b)
        intersection = len(set_a & set_b)
        union = len(set_a | set_b)
        return intersection / union if union > 0 else 0.0
