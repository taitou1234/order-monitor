"""事件类型常量

所有事件类型的统一定义，避免硬编码字符串。
"""


class EventType:
    """事件类型常量"""

    # ═══════════════════════════════════════
    # 扫描流程
    # ═══════════════════════════════════════
    SCAN_START = "scan.start"
    SCAN_COMPLETE = "scan.complete"
    SCAN_ERROR = "scan.error"

    # ═══════════════════════════════════════
    # Monitor
    # ═══════════════════════════════════════
    MONITOR_WINDOW_FOUND = "monitor.window_found"
    MONITOR_NAVIGATED = "monitor.navigated"
    MONITOR_REFRESHED = "monitor.refreshed"
    MONITOR_SCROLLED = "monitor.scrolled"
    MONITOR_SCROLL_COMPLETE = "monitor.scroll_complete"
    MONITOR_RETURNED_TOP = "monitor.returned_top"
    MONITOR_ERROR = "monitor.error"

    # ═══════════════════════════════════════
    # Capture
    # ═══════════════════════════════════════
    CAPTURE_REQUEST = "capture.request"
    CAPTURE_DONE = "capture.done"
    CAPTURE_LONG_REQUEST = "capture.long_request"
    CAPTURE_LONG_DONE = "capture.long_done"
    CAPTURE_ERROR = "capture.error"

    # ═══════════════════════════════════════
    # OCR
    # ═══════════════════════════════════════
    OCR_REQUEST = "ocr.request"
    OCR_DONE = "ocr.done"
    OCR_ERROR = "ocr.error"

    # ═══════════════════════════════════════
    # Parser
    # ═══════════════════════════════════════
    PARSE_REQUEST = "parse.request"
    PARSE_DONE = "parse.done"
    PARSE_ERROR = "parse.error"

    # ═══════════════════════════════════════
    # Database
    # ═══════════════════════════════════════
    DB_SAVE_REQUEST = "db.save_request"
    DB_SAVED = "db.saved"
    DB_DUPLICATE = "db.duplicate"
    DB_UPDATED = "db.updated"
    DB_QUERY = "db.query"
    DB_DELETE = "db.delete"
    DB_ERROR = "db.error"

    # ═══════════════════════════════════════
    # 状态管理
    # ═══════════════════════════════════════
    STATE_CHANGED = "state.changed"

    # ═══════════════════════════════════════
    # Inspector
    # ═══════════════════════════════════════
    HEALTH_OK = "health.ok"
    HEALTH_WARNING = "health.warning"
    HEALTH_CRITICAL = "health.critical"
    HEALTH_RECOVERED = "health.recovered"
    RETRY_REQUEST = "retry.request"
    FALLBACK_REQUEST = "fallback.request"
    STOP_REQUEST = "stop.request"

    # ═══════════════════════════════════════
    # UI
    # ═══════════════════════════════════════
    UI_COMMAND = "ui.command"
    UI_ORDER_SELECTED = "ui.order_selected"
    UI_FILTER_CHANGED = "ui.filter_changed"

    # ═══════════════════════════════════════
    # Logger
    # ═══════════════════════════════════════
    LOG = "log"
