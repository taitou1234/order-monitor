"""异常定义

所有业务异常的基类和模块级异常。
"""


class OrderMonitorError(Exception):
    """基础异常"""
    pass


class WeChatNotFoundError(OrderMonitorError):
    """微信未找到"""
    pass


class WindowAccessError(OrderMonitorError):
    """窗口访问失败"""
    pass


class CaptureError(OrderMonitorError):
    """截图失败"""
    pass


class OCRError(OrderMonitorError):
    """OCR 失败"""
    pass


class ParseError(OrderMonitorError):
    """解析失败"""
    pass


class DatabaseError(OrderMonitorError):
    """数据库错误"""
    pass


class StateTransitionError(OrderMonitorError):
    """非法状态转换"""
    pass
