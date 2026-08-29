"""Transparent points shop surface."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from pixel_pet.shop.model import Product
from pixel_pet.shop.service import ShopError, ShopService
from pixel_pet.ui.pomodoro_dialog import PomodoroDialog, _button, _label
from pixel_pet.ui.pomodoro_style import POMODORO_STYLE

SHOP_STYLE = """
QFrame#shopProduct {
    background-color: rgba(44, 35, 39, 232);
    border: 1px solid #46373c;
    border-radius: 11px;
}
QLabel#shopCost { color: #ffd166; font-weight: 800; }
QLabel#shopDescription { color: #bfaeaa; }
QLabel#shopStatus { color: #e9b44c; font-size: 12px; }
"""


class ShopDialog(PomodoroDialog):
    def __init__(self, service: ShopService, parent: QWidget | None = None) -> None:
        super().__init__(parent, title="积分商店", minimum_width=480)
        self.service = service
        self.setStyleSheet(POMODORO_STYLE + SHOP_STYLE)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 22, 20)
        root.setSpacing(13)
        root.addWidget(
            self.hero("growth", "POINTS SHOP", "积分商店", "用坚持积累的积分兑换测试商品。")
        )

        balance_card = QFrame()
        balance_card.setObjectName("summaryCard")
        balance_layout = QHBoxLayout(balance_card)
        balance_layout.setContentsMargins(16, 13, 16, 13)
        self.balance_label = _label("", "dialogTitle")
        self.spent_label = _label("", "helperText")
        balance_layout.addWidget(self.balance_label)
        balance_layout.addStretch()
        balance_layout.addWidget(self.spent_label)
        root.addWidget(balance_card)

        self.message_label = _label("", "shopStatus")
        self.message_label.setWordWrap(True)
        root.addWidget(self.message_label)

        self.shop_scroll = QScrollArea()
        self.shop_scroll.setWidgetResizable(True)
        self.shop_scroll.setMinimumHeight(250)
        self.content = QWidget()
        self.rows = QVBoxLayout(self.content)
        self.rows.setContentsMargins(0, 0, 4, 0)
        self.rows.setSpacing(8)
        self.shop_scroll.setWidget(self.content)
        root.addWidget(self.shop_scroll)
        self.refresh()

    def refresh(self) -> None:
        summary = self.service.summary()
        self.balance_label.setText(f"{summary.balance} 积分")
        self.spent_label.setText(f"累计获得 {summary.earned_points} · 已消费 {summary.spent_points}")
        while self.rows.count():
            item = self.rows.takeAt(0)
            if item is not None:
                widget = item.widget()
                if widget is not None:
                    widget.deleteLater()
        products = self.service.products()
        if not products:
            self.rows.addWidget(_label("暂无在售商品，请在后台上架。", "helperText"))
        for product in products:
            self.rows.addWidget(self._product_row(product, summary.balance))
        self.rows.addStretch()

    def _product_row(self, product: Product, balance: int) -> QFrame:
        row = QFrame()
        row.setObjectName("shopProduct")
        layout = QHBoxLayout(row)
        layout.setContentsMargins(13, 11, 11, 11)
        copy = QVBoxLayout()
        copy.setSpacing(3)
        copy.addWidget(_label(product.title, "cardTitle"))
        description = _label(product.description, "shopDescription")
        description.setWordWrap(True)
        copy.addWidget(description)
        copy.addWidget(_label(f"{product.cost} 积分", "shopCost"))
        layout.addLayout(copy, 1)
        buy = _button("兑换", "primaryButton")
        buy.setEnabled(balance >= product.cost)
        buy.clicked.connect(lambda _checked=False, pid=product.id: self._purchase(pid))
        layout.addWidget(buy, 0, Qt.AlignmentFlag.AlignVCenter)
        return row

    def _purchase(self, product_id: str) -> None:
        try:
            purchase = self.service.purchase(product_id)
        except ShopError as exc:
            self.message_label.setText(str(exc))
            return
        self.message_label.setText(f"已兑换：{purchase.product_title}，消费 {purchase.cost} 积分。")
        self.refresh()


__all__ = ["SHOP_STYLE", "ShopDialog"]
