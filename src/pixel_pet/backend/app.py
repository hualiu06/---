"""Standalone local administration application."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from pixel_pet.config import settings
from pixel_pet.rewards.repository import JsonRewardRepository
from pixel_pet.rewards.service import RewardService
from pixel_pet.shop.repository import JsonShopRepository
from pixel_pet.shop.service import ShopService
from pixel_pet.ui.admin_dialog import AdminDialog

from .repository import JsonBackendRepository
from .service import BackendService
from .tcp_server import TcpLibraryServer


def build_backend(data_dir: Path | None = None) -> tuple[RewardService, BackendService]:
    """Build the shared services used by either the UI or TCP simulator."""

    root = data_dir or settings.data_dir
    rewards = RewardService(JsonRewardRepository(root / "rewards.json"))
    shop = ShopService(JsonShopRepository(root / "shop.json"), rewards)
    backend = BackendService(JsonBackendRepository(root / "backend.json"), shop)
    shop.ensure_test_products()
    return rewards, backend


def run() -> int:
    """Start the standalone “后台” window and enter the Qt event loop."""

    app = QApplication.instance() or QApplication([])
    app.setApplicationName("Pixel Pet Backend")
    rewards, backend = build_backend()
    window = AdminDialog(backend)
    window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
    window.show()
    exit_code = app.exec()
    rewards.close()
    return exit_code


def run_server(host: str = "127.0.0.1", port: int = 8765) -> int:
    """Run the local TCP simulator until interrupted.

    Port ``0`` asks the OS for a free port; the selected address is printed so
    a test client can discover it.
    """

    rewards, backend = build_backend()
    server = TcpLibraryServer(backend, host=host, port=port)
    print(f"Pixel Pet backend TCP server listening on {server.address[0]}:{server.address[1]}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        return 0
    finally:
        server.shutdown()
        rewards.close()
    return 0


__all__ = ["build_backend", "run", "run_server"]
