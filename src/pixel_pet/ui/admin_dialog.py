"""Local “后台” surface for shop administration and library simulation."""

from __future__ import annotations

from datetime import date
from typing import cast

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QDateEdit,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QScrollArea,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from pixel_pet.backend.service import BackendService
from pixel_pet.shop.model import ProductStatus
from pixel_pet.shop.service import ShopError
from pixel_pet.ui.pomodoro_dialog import PomodoroDialog, _button, _label
from pixel_pet.ui.pomodoro_style import POMODORO_STYLE

ADMIN_STYLE = """
QTabWidget::pane { border: 1px solid #46373c; background: rgba(44,35,39,220); border-radius: 10px; }
QTabBar::tab { color: #cdbbb6; background: #272023; border: 1px solid #4c3d42; padding: 8px 14px; }
QTabBar::tab:selected { color: #fff3e8; background: #6c302c; border-color: #e86550; }
QFrame#adminRow { background: rgba(36,29,32,220); border: 1px solid #4d3e43; border-radius: 9px; }
QLabel#adminMeta { color: #bfaeaa; font-size: 12px; }
QLabel#adminStatus { color: #74d3b5; font-weight: 700; }
QScrollArea#adminProductScroll, QScrollArea#adminLoanScroll {
    min-width: 0;
    background: transparent;
    border: none;
}
"""


class AdminDialog(PomodoroDialog):
    def __init__(self, backend: BackendService, parent: QWidget | None = None) -> None:
        # The admin surface contains a two-column product form and a library
        # form with four controls. A wider baseline keeps the scroll viewport
        # usable on Windows instead of collapsing around those controls.
        super().__init__(parent, title="后台", minimum_width=780)
        self.resize(820, 700)
        self.backend = backend
        self.setStyleSheet(POMODORO_STYLE + ADMIN_STYLE)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 22, 20)
        root.setSpacing(13)
        root.addWidget(self.hero("settings", "LOCAL ADMIN", "后台", "管理测试商品，并模拟图书馆借阅数据。"))
        self.message = _label("本地后台：数据仅保存在当前应用配置目录。", "adminStatus")
        self.message.setWordWrap(True)
        root.addWidget(self.message)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_products_tab(), "积分商品")
        self.tabs.addTab(self._build_library_tab(), "图书馆模拟")
        root.addWidget(self.tabs)
        self.refresh()

    def _build_products_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        form = QFrame()
        form.setObjectName("contentCard")
        form_layout = QHBoxLayout(form)
        self.product_title = QLineEdit()
        self.product_title.setPlaceholderText("测试商品名称")
        self.product_description = QLineEdit()
        self.product_description.setPlaceholderText("商品说明")
        self.product_cost = QLineEdit()
        self.product_cost.setPlaceholderText("积分")
        add = _button("新增商品", "primaryButton")
        add.clicked.connect(self._create_product)
        for widget in (self.product_title, self.product_description, self.product_cost):
            form_layout.addWidget(widget, 1)
        form_layout.addWidget(add)
        layout.addWidget(form)
        self.product_scroll = QScrollArea()
        self.product_scroll.setObjectName("adminProductScroll")
        self.product_scroll.setWidgetResizable(True)
        self.product_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.product_scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.product_content = QWidget()
        self.product_content.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.product_rows = QVBoxLayout(self.product_content)
        self.product_rows.setContentsMargins(0, 0, 4, 0)
        self.product_rows.setSpacing(7)
        self.product_scroll.setWidget(self.product_content)
        layout.addWidget(self.product_scroll)
        return page

    def _build_library_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        form = QFrame()
        form.setObjectName("contentCard")
        form_layout = QHBoxLayout(form)
        self.book_title = QLineEdit()
        self.book_title.setPlaceholderText("书名")
        self.book_author = QLineEdit()
        self.book_author.setPlaceholderText("作者")
        self.book_due = QDateEdit()
        self.book_due.setCalendarPopup(True)
        self.book_due.setDate(QDate.currentDate())
        add = _button("新增借阅", "primaryButton")
        add.clicked.connect(self._create_loan)
        form_layout.addWidget(self.book_title, 1)
        form_layout.addWidget(self.book_author, 1)
        form_layout.addWidget(self.book_due)
        form_layout.addWidget(add)
        layout.addWidget(form)
        seed = _button("填充测试借阅", "secondaryButton")
        seed.clicked.connect(self._seed_library)
        layout.addWidget(seed, 0, Qt.AlignmentFlag.AlignLeft)
        self.loan_scroll = QScrollArea()
        self.loan_scroll.setObjectName("adminLoanScroll")
        self.loan_scroll.setWidgetResizable(True)
        self.loan_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.loan_scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.loan_content = QWidget()
        self.loan_content.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.loan_rows = QVBoxLayout(self.loan_content)
        self.loan_rows.setContentsMargins(0, 0, 4, 0)
        self.loan_rows.setSpacing(7)
        self.loan_scroll.setWidget(self.loan_content)
        layout.addWidget(self.loan_scroll)
        return page

    def refresh(self) -> None:
        self._render_products()
        self._render_loans()

    def _render_products(self) -> None:
        while self.product_rows.count():
            item = self.product_rows.takeAt(0)
            if item is not None:
                widget = item.widget()
                if widget is not None:
                    widget.deleteLater()
        for product in self.backend.shop.products(active_only=False):
            row = QFrame()
            row.setObjectName("adminRow")
            layout = QHBoxLayout(row)
            layout.setContentsMargins(10, 8, 10, 8)
            copy = QVBoxLayout()
            copy.addWidget(_label(product.title, "cardTitle"))
            copy.addWidget(_label(f"{product.cost} 积分 · {product.description}", "adminMeta"))
            layout.addLayout(copy, 1)
            active = product.status == ProductStatus.ACTIVE
            status = _label("已上架" if active else "已下架", "adminStatus")
            layout.addWidget(status)
            button = _button("下架" if active else "上架", "secondaryButton")
            button.clicked.connect(lambda _checked=False, pid=product.id, value=not active: self._set_product_status(pid, value))
            layout.addWidget(button)
            self.product_rows.addWidget(row)
        self.product_rows.addStretch()

    def _render_loans(self) -> None:
        while self.loan_rows.count():
            item = self.loan_rows.takeAt(0)
            if item is not None:
                widget = item.widget()
                if widget is not None:
                    widget.deleteLater()
        loans = self.backend.loans()
        if not loans:
            self.loan_rows.addWidget(_label("暂无借阅记录。", "helperText"))
        for loan in loans:
            row = QFrame()
            row.setObjectName("adminRow")
            layout = QHBoxLayout(row)
            layout.setContentsMargins(10, 8, 10, 8)
            copy = QVBoxLayout()
            copy.addWidget(_label(loan.title, "cardTitle"))
            author = loan.author or "未知作者"
            state = "借阅中" if loan.active else "已归还"
            copy.addWidget(_label(f"{author} · 应还 {loan.due_date.isoformat()} · {state}", "adminMeta"))
            layout.addLayout(copy, 1)
            if loan.active:
                button = _button("标记归还", "secondaryButton")
                button.clicked.connect(lambda _checked=False, lid=loan.id: self._return_loan(lid))
                layout.addWidget(button)
            self.loan_rows.addWidget(row)
        self.loan_rows.addStretch()

    def _create_product(self) -> None:
        try:
            cost = int(self.product_cost.text().strip())
            product = self.backend.create_product(
                self.product_title.text(), self.product_description.text(), cost
            )
        except (ValueError, ShopError) as exc:
            self.message.setText(str(exc))
            return
        self.product_title.clear()
        self.product_description.clear()
        self.product_cost.clear()
        self.message.setText(f"商品已创建并上架：{product.title}")
        self.refresh()

    def _set_product_status(self, product_id: str, active: bool) -> None:
        try:
            product = self.backend.publish_product(product_id) if active else self.backend.unpublish_product(product_id)
        except (ValueError, ShopError) as exc:
            self.message.setText(str(exc))
            return
        self.message.setText(f"商品“{product.title}”已{'上架' if active else '下架'}。")
        self.refresh()

    def _create_loan(self) -> None:
        try:
            loan = self.backend.add_loan(
            self.book_title.text(),
            self.book_author.text(),
            cast(date, self.book_due.date().toPython()),
            )
        except ValueError as exc:
            self.message.setText(str(exc))
            return
        self.book_title.clear()
        self.book_author.clear()
        self.message.setText(f"已新增借阅：{loan.title}")
        self.refresh()

    def _seed_library(self) -> None:
        loans = self.backend.seed_test_data()
        self.message.setText(f"后台已准备 {len(loans)} 条模拟借阅记录。")
        self.refresh()

    def _return_loan(self, loan_id: str) -> None:
        try:
            loan = self.backend.mark_returned(loan_id)
        except ValueError as exc:
            self.message.setText(str(exc))
            return
        self.message.setText(f"已标记归还：{loan.title}")
        self.refresh()


__all__ = ["ADMIN_STYLE", "AdminDialog"]
