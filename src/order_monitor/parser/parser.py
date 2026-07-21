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
from order_monitor.ocr.cleaner import OCRCleaner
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

    # 订单字段提取规则（按优先级排列）
    TITLE_PATTERNS = [
        re.compile(r"订单标题[：:]\s*(.+)"),
        re.compile(r"订单名称[：:]\s*(.+)"),
        re.compile(r"订单[：:]\s*(.+)"),
        re.compile(r"任务名称[：:]\s*(.+)"),
        re.compile(r"需求[：:]\s*(.+)"),
        # 代练通格式：段位-段位(已有xxx分)
        re.compile(r"([\u4e00-\u9fa5]+\d*[-→到][\u4e00-\u9fa5]+\d*[^\n]*)"),
    ]

    AMOUNT_PATTERNS = [
        re.compile(r"[金额价格报酬][：:]\s*([\d,.]+)\s*元"),
        re.compile(r"¥\s*([\d,.]+)"),
        re.compile(r"￥\s*([\d,.]+)"),
        re.compile(r"([\d,.]+)\s*元"),
    ]

    STATUS_PATTERNS = [
        re.compile(r"[状态][：:]\s*(\S+)"),
        re.compile(r"(待接单|已接单|进行中|已完成|已取消)"),
    ]

    # 代练通特有字段
    DEPOSIT_PATTERNS = [
        re.compile(r"总保证金[：:]\s*([\d,.]+)"),
        re.compile(r"保证金[：:]\s*([\d,.]+)"),
    ]

    DEADLINE_PATTERNS = [
        re.compile(r"时限[：:]\s*(\d+)\s*小时"),
        re.compile(r"时限[：:]\s*(\d+)\s*天"),
    ]

    PLATFORM_PATTERNS = [
        re.compile(r"(和平精英/[\u4e00-\u9fa5]+QQ/[\u4e00-\u9fa5]+服)"),
        re.compile(r"(和平精英/[\u4e00-\u9fa5]+微信/[\u4e00-\u9fa5]+服)"),
        re.compile(r"(王者荣耀/[\u4e00-\u9fa5]+QQ/[\u4e00-\u9fa5]+服)"),
        re.compile(r"(王者荣耀/[\u4e00-\u9fa5]+微信/[\u4e00-\u9fa5]+服)"),
    ]

    PUBLISHER_PATTERNS = [
        re.compile(r"发单人[：:]\s*(.+)"),
        re.compile(r"([\u4e00-\u9fa5]{2,}发单)"),
    ]

    def __init__(self, event_bus: EventBus, config: ParserConfig) -> None:
        self._event_bus = event_bus
        self._config = config
        self._cleaner = OCRCleaner()

    def parse(self, text: str) -> list[Order]:
        """解析 OCR 文本为订单列表

        Args:
            text: OCR 识别的原始文本

        Returns:
            解析出的订单列表（可能为空）
        """
        logger.info(f"Parsing text ({len(text)} chars)...")

        # 1. OCR 清洗
        cleaned = self._cleaner.clean(text)

        # 2. 按空行或分隔符拆分为多个订单块
        blocks = self._split_blocks(cleaned)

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
        """修正 OCR 常见错误（兼容旧接口）"""
        return self._cleaner.clean(text)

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
        deposit_str = self._extract_field("deposit", text)
        deadline_str = self._extract_field("deadline", text)
        platform = self._extract_field("platform", text)
        publisher = self._extract_field("publisher", text)

        amount = self._parse_amount(amount_str) if amount_str else None
        status = self._parse_status(status_str) if status_str else OrderStatus.NEW
        deposit = self._parse_amount(deposit_str) if deposit_str else None
        deadline_hours = self._parse_deadline(deadline_str) if deadline_str else None

        order_hash = self.generate_hash(title, amount, platform)

        return Order(
            hash=order_hash,
            title=title.strip(),
            content=text.strip(),
            amount=amount,
            status=status,
            raw_text=raw_text,
            deposit=deposit,
            deadline_hours=deadline_hours,
            platform=platform,
            publisher=publisher,
        )

    def generate_hash(
        self, title: str, amount: float | None, platform: str | None
    ) -> str:
        """生成订单 Hash

        使用 标题+金额+平台 作为去重键。
        保证金和时限变化不影响去重（同一个订单可能调整保证金）。
        """
        key = f"{title}|{amount}|{platform}"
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
            if order.hash == exist.hash:
                return "duplicate"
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
            "deposit": self.DEPOSIT_PATTERNS,
            "deadline": self.DEADLINE_PATTERNS,
            "platform": self.PLATFORM_PATTERNS,
            "publisher": self.PUBLISHER_PATTERNS,
        }
        patterns = patterns_map.get(field, [])
        for pattern in patterns:
            match = pattern.search(text)
            if match:
                return match.group(1)
        return None

    def _split_blocks(self, text: str) -> list[str]:
        """将文本拆分为多个订单块"""
        blocks = re.split(r"\n\s*\n|[-=]{3,}|\n{2,}", text)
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

    def _parse_deadline(self, deadline_str: str) -> int | None:
        """解析时限为小时数"""
        try:
            return int(deadline_str)
        except (ValueError, TypeError):
            return None

    def _title_similarity(self, a: str, b: str) -> float:
        """计算标题相似度（Jaccard）"""
        if not a or not b:
            return 0.0
        set_a = set(a)
        set_b = set(b)
        intersection = len(set_a & set_b)
        union = len(set_a | set_b)
        return intersection / union if union > 0 else 0.0
