"""Threaded TCP server exposing the local backend as a library simulator."""

from __future__ import annotations

import socketserver
import threading
from collections.abc import Mapping
from datetime import date
from typing import Any

from .service import BackendService
from .tcp_protocol import PROTOCOL_VERSION, TcpProtocolError, decode_frame, response_frame


def _loan_payload(loan: Any) -> dict[str, Any]:
    return {
        "id": loan.id,
        "title": loan.title,
        "author": loan.author,
        "borrowed_at": loan.borrowed_at.isoformat(),
        "due_date": loan.due_date.isoformat(),
        "returned_at": loan.returned_at.isoformat() if loan.returned_at else None,
        "active": loan.active,
    }


class _RequestHandler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        server = self.server
        owner = getattr(server, "owner", None)
        if not isinstance(owner, TcpLibraryServer):
            return
        while True:
            raw = self.rfile.readline()
            if not raw:
                return
            request_id: str | None = None
            try:
                request = decode_frame(raw)
                request_id = str(request.get("id", "")) or None
                if request.get("version") != PROTOCOL_VERSION:
                    raise TcpProtocolError("unsupported protocol version")
                action = request.get("action")
                if not isinstance(action, str) or not action:
                    raise TcpProtocolError("action is required")
                payload = request.get("payload", {})
                if not isinstance(payload, Mapping):
                    raise TcpProtocolError("payload must be an object")
                data = owner.dispatch(action, dict(payload))
                self.wfile.write(response_frame(request_id, data=data))
                self.wfile.flush()
            except (TcpProtocolError, ValueError, KeyError, TypeError) as exc:
                # Keep the connection alive after malformed or rejected requests.
                self.wfile.write(response_frame(request_id, error=str(exc)))
                self.wfile.flush()


class _ThreadingTcpServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


class TcpLibraryServer:
    """Expose :class:`BackendService` over localhost TCP.

    The server is intentionally transport-only: persistence, validation and
    reward/shop rules remain in ``BackendService``.  Bind to ``127.0.0.1`` by
    default so the simulator is not reachable from the network accidentally.
    """

    def __init__(self, backend: BackendService, host: str = "127.0.0.1", port: int = 8765) -> None:
        self.backend = backend
        self._lock = threading.RLock()
        self._server = _ThreadingTcpServer((host, port), _RequestHandler)
        self._server.owner = self  # type: ignore[attr-defined]

    @property
    def address(self) -> tuple[str, int]:
        address = self._server.server_address
        return str(address[0]), int(address[1])

    def serve_forever(self) -> None:
        self._server.serve_forever()

    def shutdown(self) -> None:
        self._server.shutdown()
        self._server.server_close()

    def dispatch(self, action: str, payload: dict[str, Any]) -> Any:
        with self._lock:
            if action == "ping":
                return {"service": "pixel-pet-backend", "protocol": PROTOCOL_VERSION}
            if action == "get_loans":
                active_only = bool(payload.get("active_only", False))
                return [_loan_payload(loan) for loan in self.backend.loans(active_only=active_only)]
            if action == "add_loan":
                due_date = date.fromisoformat(str(payload.get("due_date", "")))
                loan = self.backend.add_loan(
                    str(payload.get("title", "")),
                    str(payload.get("author", "")),
                    due_date,
                )
                return _loan_payload(loan)
            if action == "mark_returned":
                loan = self.backend.mark_returned(str(payload.get("loan_id", "")))
                return _loan_payload(loan)
            if action == "seed_test_data":
                return [_loan_payload(loan) for loan in self.backend.seed_test_data()]
            raise TcpProtocolError(f"unknown action: {action}")


__all__ = ["TcpLibraryServer"]
