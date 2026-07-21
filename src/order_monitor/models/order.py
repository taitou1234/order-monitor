"""数据模型

Pydantic 数据模型定义。
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class OrderStatus(str, Enum):
    """订单状态"""
    NEW = "new"
    VIEWED = "viewed"
    ARCHIVED = "archived"


class Order(BaseModel):
    """订单数据模型

    Attributes:
        hash: 订单唯一 Hash（SHA256）
        title: 订单标题
        content: 订单结构化内容
        amount: 金额
        status: 订单状态
        raw_text: OCR 原始文本
        first_seen_at: 首次发现时间
        last_seen_at: 最后发现时间
        scan_count: 扫描次数
        deposit: 保证金
        deadline_hours: 时限（小时）
        platform: 平台（如：和平精英/苹果QQ/默认服）
        publisher: 发单人
    """
    hash: str = Field(..., description="唯一 Hash")
    title: str = Field(..., min_length=1, description="订单标题")
    content: str = Field(default="", description="订单内容")
    amount: Optional[float] = Field(None, ge=0, description="金额")
    status: OrderStatus = Field(default=OrderStatus.NEW, description="状态")
    raw_text: str = Field(default="", description="OCR 原文")
    first_seen_at: datetime = Field(default_factory=datetime.now)
    last_seen_at: datetime = Field(default_factory=datetime.now)
    scan_count: int = Field(default=1, ge=0)
    deposit: Optional[float] = Field(None, ge=0, description="保证金")
    deadline_hours: Optional[int] = Field(None, ge=0, description="时限（小时）")
    platform: Optional[str] = Field(None, description="平台")
    publisher: Optional[str] = Field(None, description="发单人")


class QueryFilter(BaseModel):
    """查询过滤器"""
    keyword: Optional[str] = None
    status: Optional[OrderStatus] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    min_amount: Optional[float] = None
    max_amount: Optional[float] = None
    sort_by: str = Field(default="created_at")
    sort_order: str = Field(default="desc")
    limit: int = Field(default=100, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)


class SaveResult(BaseModel):
    """保存结果"""
    is_new: bool
    order: Order


class DatabaseStats(BaseModel):
    """数据库统计"""
    total: int = 0
    today: int = 0
    by_status: dict[str, int] = {}


class HealthReport(BaseModel):
    """健康报告"""
    overall_healthy: bool
    modules: dict[str, dict]
    timestamp: datetime = Field(default_factory=datetime.now)
