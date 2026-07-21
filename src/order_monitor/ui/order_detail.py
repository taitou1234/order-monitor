"""订单详情对话框

点击订单列表中的某条订单，弹出详情窗口。
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


class OrderDetailDialog(QDialog):
    """订单详情对话框

    Usage:
        dialog = OrderDetailDialog(order_dict, parent)
        dialog.exec()
    """

    def __init__(self, order: dict, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"订单详情 - {order.get('title', '')}")
        self.setMinimumSize(500, 400)
        self._order = order
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)

        # 基本信息表单
        form = QFormLayout()
        form.addRow("ID:", QLabel(str(self._order.get("id", ""))))
        form.addRow("标题:", self._bold_label(self._order.get("title", "")))

        amount = self._order.get("amount")
        amount_str = f"¥{amount:.2f}" if amount is not None else "—"
        form.addRow("金额:", self._bold_label(amount_str))

        status = self._order.get("status", "new")
        status_label = QLabel(status)
        status_label.setStyleSheet(self._status_style(status))
        form.addRow("状态:", status_label)

        form.addRow("Hash:", QLabel(self._order.get("hash", "")[:16] + "..."))
        form.addRow("扫描次数:", QLabel(str(self._order.get("scan_count", 0))))
        form.addRow("首次发现:", QLabel(str(self._order.get("first_seen_at", ""))))
        form.addRow("最后发现:", QLabel(str(self._order.get("last_seen_at", ""))))
        form.addRow("创建时间:", QLabel(str(self._order.get("created_at", ""))))

        layout.addLayout(form)

        # 分隔线
        layout.addWidget(self._separator())

        # 订单内容
        layout.addWidget(QLabel("订单内容:"))
        content_text = QTextEdit()
        content_text.setPlainText(self._order.get("content", ""))
        content_text.setReadOnly(True)
        content_text.setMaximumHeight(120)
        layout.addWidget(content_text)

        # OCR 原文
        raw_text = self._order.get("raw_text", "")
        if raw_text and raw_text != self._order.get("content", ""):
            layout.addWidget(QLabel("OCR 原文:"))
            raw_text_edit = QTextEdit()
            raw_text_edit.setPlainText(raw_text)
            raw_text_edit.setReadOnly(True)
            raw_text_edit.setMaximumHeight(100)
            raw_text_edit.setStyleSheet("background-color: #FFF8E1;")
            layout.addWidget(raw_text_edit)

        # 操作按钮
        btn_layout = QHBoxLayout()

        btn_viewed = QPushButton("标记已查看")
        btn_viewed.clicked.connect(lambda: self._set_status("viewed"))
        btn_layout.addWidget(btn_viewed)

        btn_archive = QPushButton("归档")
        btn_archive.clicked.connect(lambda: self._set_status("archived"))
        btn_layout.addWidget(btn_archive)

        btn_close = QPushButton("关闭")
        btn_close.clicked.connect(self.close)
        btn_layout.addWidget(btn_close)

        layout.addLayout(btn_layout)

    def _bold_label(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setStyleSheet("font-weight: bold; font-size: 14px;")
        return label

    def _status_style(self, status: str) -> str:
        styles = {
            "new": "color: #4CAF50; font-weight: bold;",
            "viewed": "color: #2196F3; font-weight: bold;",
            "archived": "color: #9E9E9E; font-weight: bold;",
        }
        return styles.get(status, "")

    def _separator(self) -> QWidget:
        from PySide6.QtWidgets import QFrame
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        return line

    def _set_status(self, status: str) -> None:
        """设置订单状态（通过信号通知外部）"""
        self._order["status"] = status
        self.accept()  # 关闭对话框并返回 Accepted

    def get_updated_status(self) -> str | None:
        """获取用户修改的状态"""
        return self._order.get("status")
