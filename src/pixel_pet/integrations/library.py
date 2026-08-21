from collections.abc import Mapping
from typing import Any, Protocol

import httpx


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
