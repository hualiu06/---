"""Points shop domain and persistence boundaries."""

from .model import Product, ProductStatus, PurchaseRecord, ShopSummary
from .repository import JsonShopRepository, ShopRepository
from .service import ShopError, ShopService

__all__ = [
    "JsonShopRepository",
    "Product",
    "ProductStatus",
    "PurchaseRecord",
    "ShopError",
    "ShopRepository",
    "ShopService",
    "ShopSummary",
]
