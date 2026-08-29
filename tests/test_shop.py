from datetime import UTC, datetime

import pytest

from pixel_pet.backend.repository import JsonBackendRepository
from pixel_pet.backend.service import BackendService
from pixel_pet.integrations.library import LocalLibraryClient
from pixel_pet.rewards.model import RewardEntry, RewardKind
from pixel_pet.rewards.repository import JsonRewardRepository
from pixel_pet.rewards.service import RewardService
from pixel_pet.shop.model import ProductStatus
from pixel_pet.shop.repository import JsonShopRepository
from pixel_pet.shop.service import ShopError, ShopService
from pixel_pet.ui.admin_dialog import AdminDialog


def _services(tmp_path):
    now = datetime(2026, 8, 28, 12, tzinfo=UTC)
    rewards = RewardService(JsonRewardRepository(tmp_path / "rewards.json"), clock=lambda: now)
    rewards.repository.add_many(
        [
            RewardEntry("seed:1", RewardKind.TODO, "seed", "测试积分", 50, 0, now),
        ]
    )
    shop = ShopService(JsonShopRepository(tmp_path / "shop.json"), rewards, clock=lambda: now)
    backend = BackendService(
        JsonBackendRepository(tmp_path / "backend.json"), shop, clock=lambda: now
    )
    return rewards, shop, backend


def test_shop_seed_purchase_and_balance(tmp_path) -> None:
    _rewards, shop, _backend = _services(tmp_path)
    products = shop.ensure_test_products()

    assert len(products) == 3
    assert shop.summary().balance == 50
    purchase = shop.purchase("test_focus_badge")

    assert purchase.cost == 20
    assert shop.summary().balance == 30
    assert len(shop.purchases()) == 1


def test_shop_rejects_unpublished_and_insufficient_products(tmp_path) -> None:
    _rewards, shop, backend = _services(tmp_path)
    product = shop.create_product("昂贵测试品", "测试余额不足", 100)
    backend.unpublish_product(product.id)

    assert shop.products() == []
    with pytest.raises(ShopError, match="已下架"):
        shop.purchase(product.id)

    backend.publish_product(product.id)
    with pytest.raises(ShopError, match="积分不足"):
        shop.purchase(product.id)


def test_backend_simulates_library_and_local_library_client(tmp_path) -> None:
    _rewards, _shop, backend = _services(tmp_path)
    loans = backend.seed_test_data()
    assert len(loans) == 2
    assert len(backend.loans(active_only=True)) == 2

    returned = backend.mark_returned(loans[0].id)
    assert not returned.active
    assert len(backend.loans(active_only=True)) == 1

    import asyncio

    payload = asyncio.run(LocalLibraryClient(backend).get_loans())
    assert payload[0]["title"]
    assert payload[0]["active"] is False or payload[1]["active"] is False


def test_product_repository_round_trip(tmp_path) -> None:
    _rewards, _shop, backend = _services(tmp_path)
    product = backend.create_product("可下架商品", "测试", 5)
    backend.unpublish_product(product.id)
    restored = ShopService(JsonShopRepository(tmp_path / "shop.json"), _rewards)

    assert restored.products(active_only=False)[0].status == ProductStatus.INACTIVE


def test_admin_dialog_has_wide_scrollable_viewports(qtbot, tmp_path) -> None:
    _rewards, _shop, backend = _services(tmp_path)
    dialog = AdminDialog(backend)
    qtbot.addWidget(dialog)

    assert dialog.minimumWidth() == 780
    assert dialog.width() >= 780
    assert dialog.product_scroll.horizontalScrollBarPolicy().name == "ScrollBarAlwaysOff"
    assert dialog.loan_scroll.horizontalScrollBarPolicy().name == "ScrollBarAlwaysOff"
