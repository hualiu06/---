import asyncio
import threading
from datetime import UTC, date, datetime, timedelta

from pixel_pet.backend.repository import JsonBackendRepository
from pixel_pet.backend.service import BackendService
from pixel_pet.backend.tcp_client import TcpLibraryClient
from pixel_pet.backend.tcp_server import TcpLibraryServer
from pixel_pet.rewards.repository import JsonRewardRepository
from pixel_pet.rewards.service import RewardService
from pixel_pet.shop.repository import JsonShopRepository
from pixel_pet.shop.service import ShopService


def _backend(tmp_path):
    now = datetime(2026, 8, 28, 12, tzinfo=UTC)
    rewards = RewardService(JsonRewardRepository(tmp_path / "rewards.json"), clock=lambda: now)
    shop = ShopService(JsonShopRepository(tmp_path / "shop.json"), rewards, clock=lambda: now)
    backend = BackendService(
        JsonBackendRepository(tmp_path / "backend.json"), shop, clock=lambda: now
    )
    return rewards, backend


def test_tcp_server_client_round_trip(tmp_path) -> None:
    rewards, backend = _backend(tmp_path)
    server = TcpLibraryServer(backend, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    client = TcpLibraryClient(*server.address)
    try:
        assert asyncio.run(client.ping())["protocol"] == 1
        created = asyncio.run(
            client.add_loan("TCP 测试", "模拟服务器", (date(2026, 8, 28) + timedelta(days=2)).isoformat())
        )
        loans = asyncio.run(client.get_loans())
        assert any(item["id"] == created["id"] for item in loans)
        returned = asyncio.run(client.mark_returned(created["id"]))
        assert returned["active"] is False
    finally:
        server.shutdown()
        thread.join(timeout=2)
        rewards.close()


def test_tcp_server_rejects_unknown_action(tmp_path) -> None:
    rewards, backend = _backend(tmp_path)
    server = TcpLibraryServer(backend, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    client = TcpLibraryClient(*server.address)
    try:
        try:
            asyncio.run(client.request("does_not_exist"))
        except Exception as exc:  # noqa: BLE001 - asserting protocol-level failure
            assert "unknown action" in str(exc)
        else:
            raise AssertionError("unknown action should fail")
    finally:
        server.shutdown()
        thread.join(timeout=2)
        rewards.close()
