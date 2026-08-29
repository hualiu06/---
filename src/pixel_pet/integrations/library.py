from collections.abc import Mapping
from typing import Any, Protocol

import httpx

from pixel_pet.backend.service import BackendService
from pixel_pet.backend.tcp_client import TcpLibraryClient


class LibraryClient(Protocol):
    async def get_loans(self) -> list[Mapping[str, Any]]: ...


class HttpLibraryClient:
    """Generic adapter; map this response in a per-library implementation later."""

    def __init__(self, base_url: str, timeout: float = 10.0) -> None:
        self._client = httpx.AsyncClient(base_url=base_url, timeout=timeout)

    async def get_loans(self) -> list[Mapping[str, Any]]:
        response = await self._client.get("/loans")
        response.raise_for_status()
        payload = response.json()
        return payload if isinstance(payload, list) else payload.get("items", [])

    async def aclose(self) -> None:
        await self._client.aclose()


class LocalLibraryClient:
    """Adapter exposing the local “后台” simulation through LibraryClient."""

    def __init__(self, backend: BackendService) -> None:
        self._backend = backend

    async def get_loans(self) -> list[Mapping[str, Any]]:
        return [
            {
                "id": loan.id,
                "title": loan.title,
                "author": loan.author,
                "borrowed_at": loan.borrowed_at.isoformat(),
                "due_date": loan.due_date.isoformat(),
                "returned_at": loan.returned_at.isoformat() if loan.returned_at else None,
                "active": loan.active,
            }
            for loan in self._backend.loans()
        ]


__all__ = ["HttpLibraryClient", "LibraryClient", "LocalLibraryClient", "TcpLibraryClient"]
