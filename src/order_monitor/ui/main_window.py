"""UI 模块 — 用户界面

职责:
    - 状态展示
    - 订单列表
    - 搜索筛选排序
    - 日志查看
    - 控制操作

不负责:
    - 业务逻辑、数据处理
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QSplitter,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

if TYPE_CHECKING:
    pass


class ControlBar(QWidget):
    """控制栏"""
    start_clicked = Signal()
    pause_clicked = Signal()
    stop_clicked = Signal()

    def __init__(self) -> None:
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.btn_start = QPushButton("▶ 启动")
        self.btn_pause = QPushButton("⏸ 暂停")
        self.btn_stop = QPushButton("⏹ 停止")

        self.btn_start.setStyleSheet("background-color: #4CAF50; color: white; padding: 8px 16px;")
        self.btn_pause.setStyleSheet("background-color: #FF9800; color: white; padding: 8px 16px;")
        self.btn_stop.setStyleSheet("background-color: #f44336; color: white; padding: 8px 16px;")

        self.btn_pause.setEnabled(False)
        self.btn_stop.setEnabled(False)

        self.btn_start.clicked.connect(self.start_clicked.emit)
        self.btn_pause.clicked.connect(self.pause_clicked.emit)
        self.btn_stop.clicked.connect(self.stop_clicked.emit)

        layout.addWidget(self.btn_start)
        layout.addWidget(self.btn_pause)
        layout.addWidget(self.btn_stop)
        layout.addStretch()


class StatusPanel(QWidget):
    """状态面板"""

    def __init__(self) -> None:
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.lbl_state = QLabel("状态: 空闲")
        self.lbl_state.setStyleSheet("font-weight: bold; font-size: 14px;")
        self.lbl_total = QLabel("订单: 0")
        self.lbl_today = QLabel("今日: 0")
        self.lbl_new = QLabel("新增: 0")

        layout.addWidget(self.lbl_state)
        layout.addStretch()
        layout.addWidget(self.lbl_total)
        layout.addWidget(self.lbl_today)
        layout.addWidget(self.lbl_new)

    def update_state(self, state: str) -> None:
        """更新状态显示"""
        state_map = {
            "idle": ("空闲", "#9E9E9E"),
            "preparing": ("准备中...", "#2196F3"),
            "refreshing": ("刷新中...", "#2196F3"),
            "scrolling": ("滚动中...", "#2196F3"),
            "capturing": ("截图中...", "#2196F3"),
            "ocr": ("识别中...", "#2196F3"),
            "parsing": ("解析中...", "#2196F3"),
            "saving": ("存储中...", "#2196F3"),
            "completed": ("完成 ✓", "#4CAF50"),
            "waiting": ("等待中...", "#FF9800"),
            "retrying": ("重试中...", "#FF5722"),
            "recovering": ("恢复中...", "#FF5722"),
            "stopped": ("已停止", "#f44336"),
            "error": ("错误 ✗", "#f44336"),
        }
        label, color = state_map.get(state, (state, "#9E9E9E"))
        self.lbl_state.setText(f"状态: {label}")
        self.lbl_state.setStyleSheet(
            f"font-weight: bold; font-size: 14px; color: {color};"
        )

    def update_stats(self, total: int, today: int, new: int) -> None:
        """更新统计"""
        self.lbl_total.setText(f"订单: {total}")
        self.lbl_today.setText(f"今日: {today}")
        self.lbl_new.setText(f"新增: {new}")


class SearchBar(QWidget):
    """搜索栏"""
    search_changed = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.input = QLineEdit()
        self.input.setPlaceholderText("🔍 搜索订单...")
        self.input.textChanged.connect(self.search_changed.emit)
        self.input.setStyleSheet("padding: 6px; font-size: 13px;")

        layout.addWidget(self.input)


class OrderTable(QTableWidget):
    """订单列表表格"""

    COLUMNS = ["ID", "标题", "金额", "状态", "首次发现", "扫描次数"]
    order_selected = Signal(dict)  # 双击订单时发射

    def __init__(self) -> None:
        super().__init__(0, len(self.COLUMNS))
        self.setHorizontalHeaderLabels(self.COLUMNS)
        self.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.setAlternatingRowColors(True)
        self.setSortingEnabled(True)
        self._orders: list[dict] = []

        # 双击打开详情
        self.doubleClicked.connect(self._on_double_click)

        # 列宽
        header = self.horizontalHeader()
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)

        self.setStyleSheet("""
            QTableWidget {
                font-size: 12px;
            }
            QTableWidget::item {
                padding: 4px;
            }
        """)

    def update_orders(self, orders: list[dict]) -> None:
        """更新订单列表"""
        self._orders = orders
        self.setRowCount(len(orders))
        for row, order in enumerate(orders):
            self.setItem(row, 0, QTableWidgetItem(str(order.get("id", ""))))
            self.setItem(row, 1, QTableWidgetItem(order.get("title", "")))

            amount = order.get("amount")
            amount_str = f"¥{amount:.2f}" if amount is not None else "-"
            self.setItem(row, 2, QTableWidgetItem(amount_str))

            self.setItem(row, 3, QTableWidgetItem(order.get("status", "")))

            created = order.get("created_at", "")
            if created:
                created = str(created)[:19]
            self.setItem(row, 4, QTableWidgetItem(created))

            self.setItem(row, 5, QTableWidgetItem(str(order.get("scan_count", 0))))

    def _on_double_click(self, index) -> None:
        """双击行 → 打开详情"""
        row = index.row()
        if 0 <= row < len(self._orders):
            self.order_selected.emit(self._orders[row])


class LogPanel(QTextEdit):
    """日志面板"""

    LEVEL_COLORS = {
        "DEBUG": "#9E9E9E",
        "INFO": "#2196F3",
        "WARNING": "#FF9800",
        "ERROR": "#f44336",
        "CRITICAL": "#B71C1C",
    }

    def __init__(self, max_lines: int = 1000) -> None:
        super().__init__()
        self.setReadOnly(True)
        self._max_lines = max_lines
        font = QFont("Menlo", 11)
        font.setStyleHint(QFont.StyleHint.Monospace)
        self.setFont(font)
        self.setStyleSheet("background-color: #1E1E1E; color: #D4D4D4;")

    def append_log(self, level: str, message: str) -> None:
        """追加日志"""
        color = self.LEVEL_COLORS.get(level, "#D4D4D4")
        html = f'<span style="color:{color}">[{level}] {message}</span>'
        self.append(html)

        # 限制行数
        doc = self.document()
        if doc.blockCount() > self._max_lines:
            cursor = self.textCursor()
            cursor.movePosition(cursor.MoveOperation.Start)
            cursor.select(cursor.SelectionType.BlockUnderCursor)
            cursor.removeSelectedText()


class MainWindow(QMainWindow):
    """主窗口"""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Order Monitor")
        self.setMinimumSize(900, 600)
        self._db = None  # 外部注入 database 引用

        # 中心部件
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)

        # 控制栏
        self.control_bar = ControlBar()
        main_layout.addWidget(self.control_bar)

        # 状态面板
        self.status_panel = StatusPanel()
        main_layout.addWidget(self.status_panel)

        # 搜索栏
        self.search_bar = SearchBar()
        main_layout.addWidget(self.search_bar)

        # 分割器：订单表格 + 日志
        splitter = QSplitter(Qt.Orientation.Vertical)

        self.order_table = OrderTable()
        self.order_table.order_selected.connect(self._show_order_detail)
        splitter.addWidget(self.order_table)

        self.log_panel = LogPanel()
        splitter.addWidget(self.log_panel)

        splitter.setSizes([400, 200])
        main_layout.addWidget(splitter)

        # 状态栏
        self.statusBar().showMessage("就绪")

    def set_database(self, db) -> None:
        """注入数据库引用（用于详情对话框更新状态）"""
        self._db = db

    def _show_order_detail(self, order: dict) -> None:
        """显示订单详情对话框"""
        from order_monitor.ui.order_detail import OrderDetailDialog
        dialog = OrderDetailDialog(order, self)
        if dialog.exec() == OrderDetailDialog.DialogCode.Accepted:
            # 用户修改了状态，更新数据库
            new_status = dialog.get_updated_status()
            if new_status and self._db:
                self._db.update_order(order["hash"], status=new_status)
                self._refresh_orders()

    def update_state(self, state: str) -> None:
        self.status_panel.update_state(state)

    def update_stats(self, total: int, today: int, new: int) -> None:
        self.status_panel.update_stats(total, today, new)

    def update_orders(self, orders: list[dict]) -> None:
        self.order_table.update_orders(orders)

    def append_log(self, level: str, message: str) -> None:
        self.log_panel.append_log(level, message)

    def _refresh_orders(self) -> None:
        """刷新订单列表（从数据库重新加载）"""
        if self._db:
            orders = self._db.query(limit=1000)
            self.update_orders(orders)
            stats = self._db.get_stats()
            self.update_stats(stats["total"], stats["today"], stats["new"])
