"""Models for the local points shop."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class ProductStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"


@dataclass(frozen=True, slots=True)
class Product:
    id: str
    title: str
    description: str
    cost: int
    status: ProductStatus = ProductStatus.ACTIVE
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("product id must not be empty")
        if not self.title.strip():
            raise ValueError("product title must not be empty")
        if not self.description.strip():
            raise ValueError("product description must not be empty")
        if self.cost < 0:
            raise ValueError("product cost must not be negative")
        for value in (self.created_at, self.updated_at):
            if value is not None and value.tzinfo is None:
                raise ValueError("product timestamps must be timezone-aware")


@dataclass(frozen=True, slots=True)
class PurchaseRecord:
    id: str
    product_id: str
    product_title: str
    cost: int
    purchased_at: datetime

    def __post_init__(self) -> None:
        if not self.id.strip() or not self.product_id.strip():
            raise ValueError("purchase identifiers must not be empty")
        if not self.product_title.strip():
            raise ValueError("purchase product_title must not be empty")
        if self.cost < 0:
            raise ValueError("purchase cost must not be negative")
        if self.purchased_at.tzinfo is None:
            raise ValueError("purchase timestamp must be timezone-aware")


@dataclass(frozen=True, slots=True)
class ShopSummary:
    earned_points: int
    spent_points: int
    balance: int
    active_products: int


__all__ = ["Product", "ProductStatus", "PurchaseRecord", "ShopSummary"]
