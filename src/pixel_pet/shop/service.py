"""Application service for points balance, purchases and catalog management."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from uuid import uuid4

from pixel_pet.rewards.service import RewardService

from .model import Product, ProductStatus, PurchaseRecord, ShopSummary
from .repository import ShopRepository


class ShopError(ValueError):
    """Expected shop operation failure that can be shown in the UI."""


def local_now() -> datetime:
    return datetime.now().astimezone()


class ShopService:
    """Keep the points shop independent from Qt and concrete storage."""

    def __init__(
        self,
        repository: ShopRepository,
        rewards: RewardService,
        clock: Callable[[], datetime] = local_now,
        id_factory: Callable[[], str] | None = None,
    ) -> None:
        self._repository = repository
        self._rewards = rewards
        self._clock = clock
        self._id_factory = id_factory or (lambda: str(uuid4()))

    @property
    def repository(self) -> ShopRepository:
        return self._repository

    def products(self, *, active_only: bool = True) -> list[Product]:
        products = self._repository.list_products()
        if active_only:
            products = [item for item in products if item.status == ProductStatus.ACTIVE]
        return sorted(products, key=lambda item: (item.status != ProductStatus.ACTIVE, item.cost, item.id))

    def ensure_test_products(self) -> list[Product]:
        """Create the small starter catalog once for a fresh profile."""

        existing = {item.id for item in self._repository.list_products()}
        defaults = (
            ("test_focus_badge", "专注徽章", "完成一次番茄钟后可兑换的测试权益。", 20),
            ("test_break_coupon", "休息券", "模拟兑换一段轻松休息时间。", 30),
            ("test_library_bookmark", "阅读书签", "用于验证图书馆联动的测试商品。", 45),
        )
        created: list[Product] = []
        for product_id, title, description, cost in defaults:
            if product_id not in existing:
                created.append(
                    self.create_product(
                        title,
                        description,
                        cost,
                        product_id=product_id,
                    )
                )
        return [*self._repository.list_products()]

    def purchases(self, *, limit: int | None = None) -> list[PurchaseRecord]:
        purchases = sorted(
            self._repository.list_purchases(),
            key=lambda item: (item.purchased_at, item.id),
            reverse=True,
        )
        return purchases if limit is None else purchases[: max(0, limit)]

    def summary(self) -> ShopSummary:
        earned = self._rewards.summary().points
        spent = sum(item.cost for item in self._repository.list_purchases())
        return ShopSummary(
            earned_points=earned,
            spent_points=spent,
            balance=max(0, earned - spent),
            active_products=len(self.products()),
        )

    def create_product(
        self,
        title: str,
        description: str,
        cost: int,
        *,
        product_id: str | None = None,
        active: bool = True,
    ) -> Product:
        now = self._clock()
        normalized_title = self._text(title, "商品名称", 80)
        normalized_description = self._text(description, "商品说明", 240)
        if cost < 0:
            raise ShopError("商品价格不能为负数")
        product = Product(
            id=(product_id or f"product:{self._id_factory()}"),
            title=normalized_title,
            description=normalized_description,
            cost=int(cost),
            status=ProductStatus.ACTIVE if active else ProductStatus.INACTIVE,
            created_at=now,
            updated_at=now,
        )
        if any(item.id == product.id for item in self._repository.list_products()):
            raise ShopError("商品 ID 已存在")
        self._repository.save_product(product)
        return product

    def set_product_status(self, product_id: str, active: bool) -> Product:
        product = self._find_product(product_id)
        updated = Product(
            id=product.id,
            title=product.title,
            description=product.description,
            cost=product.cost,
            status=ProductStatus.ACTIVE if active else ProductStatus.INACTIVE,
            created_at=product.created_at,
            updated_at=self._clock(),
        )
        self._repository.save_product(updated)
        return updated

    def publish_product(self, product_id: str) -> Product:
        return self.set_product_status(product_id, True)

    def unpublish_product(self, product_id: str) -> Product:
        return self.set_product_status(product_id, False)

    def purchase(self, product_id: str) -> PurchaseRecord:
        product = self._find_product(product_id)
        if product.status != ProductStatus.ACTIVE:
            raise ShopError("该商品已下架")
        balance = self.summary().balance
        if product.cost > balance:
            raise ShopError(f"积分不足，还需要 {product.cost - balance} 分")
        purchase = PurchaseRecord(
            id=f"purchase:{self._id_factory()}",
            product_id=product.id,
            product_title=product.title,
            cost=product.cost,
            purchased_at=self._clock(),
        )
        self._repository.add_purchase(purchase)
        return purchase

    def _find_product(self, product_id: str) -> Product:
        for product in self._repository.list_products():
            if product.id == product_id:
                return product
        raise ShopError("商品不存在")

    @staticmethod
    def _text(value: str, field: str, maximum: int) -> str:
        normalized = " ".join(str(value).split()).strip()
        if not normalized:
            raise ShopError(f"{field}不能为空")
        if len(normalized) > maximum:
            raise ShopError(f"{field}最多 {maximum} 个字符")
        return normalized


__all__ = ["ShopError", "ShopService", "local_now"]
