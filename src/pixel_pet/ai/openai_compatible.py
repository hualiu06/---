"""HTTP client for OpenAI-compatible ``/chat/completions`` endpoints."""

import json
import threading
import time
from collections.abc import Callable, Sequence
from typing import Any, Self

import httpx

from .client import (
    AuthenticationError,
    CancelledError,
    ChatClientError,
    ConfigurationError,
    RateLimitError,
    RequestError,
    ServerError,
)
from .model import AiSettings, ChatMessage


class OpenAICompatibleClient:
    def __init__(
        self,
        http_client: httpx.Client | None = None,
        *,
        max_retries: int = 2,
        retry_delay_seconds: float = 0.2,
    ) -> None:
        self._http = http_client if http_client is not None else httpx.Client()
        self._owns_client = http_client is None
        self._max_retries = max(0, int(max_retries))
        self._retry_delay_seconds = max(0.0, float(retry_delay_seconds))
        self._active_lock = threading.Lock()
        self._active_response: httpx.Response | None = None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        del exc_type, exc_value, traceback
        self.close()

    def close(self) -> None:
        self.cancel()
        if self._owns_client:
            self._http.close()

    async def aclose(self) -> None:
        """Async-compatible shutdown hook for hosts using an event loop."""
        self.close()

    def cancel(self) -> None:
        with self._active_lock:
            response = self._active_response
        if response is not None:
            response.close()

    def stream_chat(
        self,
        messages: Sequence[ChatMessage],
        settings: AiSettings,
        *,
        api_key: str | None = None,
        on_delta: Callable[[str], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> str:
        """Explicit streaming alias for callers that prefer that naming."""

        callback = on_delta or (lambda _delta: None)
        return self.chat(
            messages,
            settings,
            api_key=api_key,
            on_delta=callback,
            cancel_event=cancel_event,
        )

    def chat(
        self,
        messages: Sequence[ChatMessage],
        settings: AiSettings,
        *,
        api_key: str | None = None,
        on_delta: Callable[[str], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> str:
        if not api_key or not api_key.strip():
            raise ConfigurationError("请先在 AI 设置中配置 API Key")
        if cancel_event and cancel_event.is_set():
            raise CancelledError("请求已取消")
        url = self._completion_url(settings.base_url)
        payload: dict[str, Any] = {
            "model": settings.model,
            "messages": [message.to_dict() for message in messages],
            "max_tokens": settings.max_tokens,
            "temperature": settings.temperature,
            "stream": on_delta is not None,
        }
        headers = {"Authorization": f"Bearer {api_key.strip()}", "Content-Type": "application/json"}
        try:
            if payload["stream"]:
                return self._stream(url, headers, payload, settings, on_delta, cancel_event)
            response = self._post_with_retries(
                url,
                headers=headers,
                payload=payload,
                timeout=settings.timeout_seconds,
                cancel_event=cancel_event,
            )
        except httpx.TimeoutException as exc:
            raise RequestError("请求超时，请检查网络或超时设置") from exc
        except httpx.HTTPError as exc:
            raise RequestError("无法连接 AI 服务") from exc
        self._raise_for_status(response, api_key=api_key)
        try:
            data = response.json()
            return str(data["choices"][0]["message"]["content"])
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise RequestError("AI 服务返回了无法识别的响应") from exc

    complete = chat

    def _stream(
        self,
        url: str,
        headers: dict[str, str],
        payload: dict[str, Any],
        settings: AiSettings,
        on_delta: Callable[[str], None] | None,
        cancel_event: threading.Event | None,
    ) -> str:
        chunks: list[str] = []
        try:
            for attempt in range(self._max_retries + 1):
                if cancel_event and cancel_event.is_set():
                    raise CancelledError("请求已取消")
                with self._http.stream(
                    "POST", url, headers=headers, json=payload, timeout=settings.timeout_seconds
                ) as response:
                    with self._active_lock:
                        self._active_response = response
                    if cancel_event and cancel_event.is_set():
                        response.close()
                        raise CancelledError("请求已取消")
                    try:
                        if (
                            response.status_code in (408, 429) or response.status_code >= 500
                        ) and attempt < self._max_retries:
                            self._wait_before_retry(attempt, cancel_event)
                            continue
                        self._raise_for_status(response, api_key=headers.get("Authorization", ""))
                        for line in response.iter_lines():
                            if cancel_event and cancel_event.is_set():
                                raise CancelledError("请求已取消")
                            if not line or not line.startswith("data:"):
                                continue
                            data = line[5:].strip()
                            if data == "[DONE]":
                                break
                            try:
                                event = json.loads(data)
                                delta = event.get("choices", [{}])[0].get("delta", {}).get("content")
                            except (ValueError, TypeError, KeyError, IndexError):
                                continue
                            if isinstance(delta, str) and delta:
                                chunks.append(delta)
                                if on_delta:
                                    on_delta(delta)
                        break
                    finally:
                        with self._active_lock:
                            self._active_response = None
        except CancelledError:
            raise
        except httpx.TimeoutException as exc:
            if cancel_event and cancel_event.is_set():
                raise CancelledError("请求已取消") from exc
            raise RequestError("请求超时，请检查网络或超时设置") from exc
        except httpx.HTTPError as exc:
            if cancel_event and cancel_event.is_set():
                raise CancelledError("请求已取消") from exc
            raise RequestError("无法连接 AI 服务") from exc
        return "".join(chunks)

    def _post_with_retries(
        self,
        url: str,
        *,
        headers: dict[str, str],
        payload: dict[str, Any],
        timeout: float,
        cancel_event: threading.Event | None,
    ) -> httpx.Response:
        last_error: httpx.HTTPError | None = None
        for attempt in range(self._max_retries + 1):
            if cancel_event and cancel_event.is_set():
                raise CancelledError("请求已取消")
            try:
                response = self._http.post(
                    url, headers=headers, json=payload, timeout=timeout
                )
            except (httpx.TimeoutException, httpx.NetworkError) as exc:
                last_error = exc
                if attempt >= self._max_retries:
                    raise
                self._wait_before_retry(attempt, cancel_event)
                continue
            if (
                response.status_code in (408, 429) or response.status_code >= 500
            ) and attempt < self._max_retries:
                response.close()
                self._wait_before_retry(attempt, cancel_event)
                continue
            return response
        if last_error is not None:
            raise last_error
        raise RequestError("AI 请求失败")

    def _wait_before_retry(
        self, attempt: int, cancel_event: threading.Event | None
    ) -> None:
        delay = self._retry_delay_seconds * (2**attempt)
        if delay <= 0:
            return
        end = time.monotonic() + delay
        while time.monotonic() < end:
            if cancel_event and cancel_event.is_set():
                raise CancelledError("请求已取消")
            time.sleep(min(0.05, max(0.0, end - time.monotonic())))

    @staticmethod
    def _completion_url(base_url: str) -> str:
        normalized = base_url.strip().rstrip("/")
        if normalized.endswith("/chat/completions"):
            return normalized
        return normalized + "/chat/completions"

    @staticmethod
    def _raise_for_status(response: httpx.Response, *, api_key: str | None = None) -> None:
        if response.is_success:
            return
        status = response.status_code
        if status in (401, 403):
            raise AuthenticationError("API Key 无效或无权访问该服务")
        if status == 429:
            raise RateLimitError("请求过于频繁，请稍后重试")
        if status >= 500:
            raise ServerError("AI 服务暂时不可用，请稍后重试")
        detail = ""
        try:
            body = response.json()
            detail = str(body.get("error", {}).get("message", ""))[:200]
        except (ValueError, TypeError, AttributeError):
            pass
        # Providers occasionally echo request headers or token fragments in a
        # diagnostic message.  Never expose the credential in a UI exception.
        if api_key:
            detail = detail.replace(api_key, "[redacted]")
            if api_key.startswith("Bearer "):
                detail = detail.replace(api_key.removeprefix("Bearer "), "[redacted]")
        raise ChatClientError(f"AI 请求失败（{status}）{': ' + detail if detail else ''}")


OpenAICompatibleChatClient = OpenAICompatibleClient

__all__ = ["OpenAICompatibleChatClient", "OpenAICompatibleClient"]
