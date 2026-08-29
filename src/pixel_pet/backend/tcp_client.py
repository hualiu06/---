"""Async client adapter for the local TCP library simulator."""

from __future__ import annotations

import asyncio
import socket
from itertools import count
from typing import Any

from .tcp_protocol import TcpProtocolError, decode_frame, request_frame


class TcpLibraryClient:
    """Client implementing the existing ``LibraryClient`` contract."""

    def __init__(self, host: str = "127.0.0.1", port: int = 8765, timeout: float = 5.0) -> None:
        self.host = host
        self.port = int(port)
        self.timeout = float(timeout)
        self._ids = count(1)

    def _request_sync(self, action: str, payload: dict[str, Any] | None = None) -> Any:
        request_id = str(next(self._ids))
        with socket.create_connection((self.host, self.port), timeout=self.timeout) as connection:
            connection.sendall(request_frame(request_id, action, payload))
            connection.settimeout(self.timeout)
            with connection.makefile("rb") as stream:
                raw = stream.readline()
        if not raw:
            raise TcpProtocolError("server closed the connection without a response")
        response = decode_frame(raw)
        if response.get("id") != request_id:
            raise TcpProtocolError("response id does not match request")
        if response.get("ok") is not True:
            raise TcpProtocolError(str(response.get("error", "unknown server error")))
        return response.get("data")

    async def request(self, action: str, payload: dict[str, Any] | None = None) -> Any:
        return await asyncio.to_thread(self._request_sync, action, payload)

    async def ping(self) -> dict[str, Any]:
        data = await self.request("ping")
        return data if isinstance(data, dict) else {}

    async def get_loans(self, *, active_only: bool = False) -> list[dict[str, Any]]:
        data = await self.request("get_loans", {"active_only": active_only})
        return data if isinstance(data, list) else []

    async def add_loan(self, title: str, author: str, due_date: str) -> dict[str, Any]:
        data = await self.request("add_loan", {"title": title, "author": author, "due_date": due_date})
        if not isinstance(data, dict):
            raise TcpProtocolError("server returned an invalid loan")
        return data

    async def mark_returned(self, loan_id: str) -> dict[str, Any]:
        data = await self.request("mark_returned", {"loan_id": loan_id})
        if not isinstance(data, dict):
            raise TcpProtocolError("server returned an invalid loan")
        return data


__all__ = ["TcpLibraryClient"]
