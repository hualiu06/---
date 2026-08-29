"""Atomic JSON persistence for products and purchase records."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

from .model import Product, ProductStatus, PurchaseRecord


class ShopRepository(Protocol):
    def list_products(self) -> list[Product]: ...

    def save_product(self, product: Product) -> None: ...

    def list_purchases(self) -> list[PurchaseRecord]: ...

    def add_purchase(self, purchase: PurchaseRecord) -> None: ...


class JsonShopRepository:
    """Store shop catalog and purchase history in one versioned envelope."""

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    def list_products(self) -> list[Product]:
        payload = self._read()
        raw_products = payload.get("products", [])
        if not isinstance(raw_products, list):
            return []
        products: list[Product] = []
        for item in raw_products:
            try:
                products.append(self._deserialize_product(item))
            except (KeyError, TypeError, ValueError):
                continue
        return products

    def save_product(self, product: Product) -> None:
        payload = self._read()
        products = [item for item in self.list_products() if item.id != product.id]
        products.append(product)
        payload["products"] = [self._serialize_product(item) for item in products]
        self._write(payload)

    def list_purchases(self) -> list[PurchaseRecord]:
        payload = self._read()
        raw_purchases = payload.get("purchases", [])
        if not isinstance(raw_purchases, list):
            return []
        purchases: list[PurchaseRecord] = []
        for item in raw_purchases:
            try:
                purchases.append(self._deserialize_purchase(item))
            except (KeyError, TypeError, ValueError):
                continue
        return purchases

    def add_purchase(self, purchase: PurchaseRecord) -> None:
        payload = self._read()
        purchases = [*self.list_purchases(), purchase]
        payload["purchases"] = [self._serialize_purchase(item) for item in purchases]
        self._write(payload)

    def _read(self) -> dict[str, Any]:
        if not self._path.exists():
            return {"version": 1, "products": [], "purchases": []}
        try:
            payload = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return {"version": 1, "products": [], "purchases": []}
        if not isinstance(payload, dict):
            return {"version": 1, "products": [], "purchases": []}
        return payload

    def _write(self, payload: dict[str, Any]) -> None:
        payload["version"] = 1
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(f"{self._path.suffix}.tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self._path)

    @staticmethod
    def _serialize_product(product: Product) -> dict[str, object]:
        return {
            "id": product.id,
            "title": product.title,
            "description": product.description,
            "cost": product.cost,
            "status": product.status.value,
            "created_at": product.created_at.isoformat() if product.created_at else None,
            "updated_at": product.updated_at.isoformat() if product.updated_at else None,
        }

    @staticmethod
    def _deserialize_product(payload: Any) -> Product:
        if not isinstance(payload, dict):
            raise TypeError("product must be an object")
        created = payload.get("created_at")
        updated = payload.get("updated_at")
        return Product(
            id=str(payload["id"]),
            title=str(payload["title"]),
            description=str(payload["description"]),
            cost=int(payload["cost"]),
            status=ProductStatus(str(payload.get("status", ProductStatus.ACTIVE))),
            created_at=datetime.fromisoformat(str(created)) if created else None,
            updated_at=datetime.fromisoformat(str(updated)) if updated else None,
        )

    @staticmethod
    def _serialize_purchase(purchase: PurchaseRecord) -> dict[str, object]:
        return {
            "id": purchase.id,
            "product_id": purchase.product_id,
            "product_title": purchase.product_title,
            "cost": purchase.cost,
            "purchased_at": purchase.purchased_at.isoformat(),
        }

    @staticmethod
    def _deserialize_purchase(payload: Any) -> PurchaseRecord:
        if not isinstance(payload, dict):
            raise TypeError("purchase must be an object")
        return PurchaseRecord(
            id=str(payload["id"]),
            product_id=str(payload["product_id"]),
            product_title=str(payload["product_title"]),
            cost=int(payload["cost"]),
            purchased_at=datetime.fromisoformat(str(payload["purchased_at"])),
        )


__all__ = ["JsonShopRepository", "ShopRepository"]
