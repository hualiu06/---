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
from .model import AiSettings, ChatMessage, ChatResponse
from .tools import ToolCall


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
        return self.complete_response(
            messages,
            settings,
            api_key=api_key,
            on_delta=on_delta,
            cancel_event=cancel_event,
        ).content

    def complete_response(
        self,
        messages: Sequence[ChatMessage],
        settings: AiSettings,
        *,
        api_key: str | None = None,
        tools: Sequence[dict[str, Any]] | None = None,
        on_delta: Callable[[str], None] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> ChatResponse:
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
        if tools:
            payload["tools"] = list(tools)
            payload["tool_choice"] = "auto"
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
            message = data["choices"][0]["message"]
            return ChatResponse(
                str(message.get("content") or ""),
                self._parse_tool_calls(message.get("tool_calls", [])),
            )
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
    ) -> ChatResponse:
        chunks: list[str] = []
        tool_chunks: dict[int, dict[str, str]] = {}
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
                                event_delta = event.get("choices", [{}])[0].get("delta", {})
                                if not isinstance(event_delta, dict):
                                    continue
                                delta = event_delta.get("content")
                                raw_tool_calls = event_delta.get("tool_calls", [])
                            except (ValueError, TypeError, KeyError, IndexError):
                                continue
                            if isinstance(delta, str) and delta:
                                chunks.append(delta)
                                if on_delta:
                                    on_delta(delta)
                            if isinstance(raw_tool_calls, list):
                                self._merge_streamed_tool_calls(tool_chunks, raw_tool_calls)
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
        return ChatResponse("".join(chunks), self._tool_calls_from_chunks(tool_chunks))

    @staticmethod
    def _parse_tool_calls(raw_calls: Any) -> tuple[ToolCall, ...]:
        if not isinstance(raw_calls, list):
            return ()
        parsed: list[ToolCall] = []
        for index, raw_call in enumerate(raw_calls):
            if not isinstance(raw_call, dict):
                continue
            function = raw_call.get("function", {})
            if not isinstance(function, dict):
                continue
            name = str(function.get("name", "")).strip()
            call_id = str(raw_call.get("id") or f"tool_call_{index}").strip()
            try:
                arguments = json.loads(str(function.get("arguments") or "{}"))
            except (TypeError, ValueError) as exc:
                raise RequestError(f"AI 返回的工具 {name or index} 参数不是有效 JSON") from exc
            if not name or not isinstance(arguments, dict):
                raise RequestError("AI 返回了无法识别的工具调用")
            parsed.append(ToolCall(call_id, name, arguments))
        return tuple(parsed)

    @staticmethod
    def _merge_streamed_tool_calls(
        chunks: dict[int, dict[str, str]], raw_calls: list[Any]
    ) -> None:
        for fallback_index, raw_call in enumerate(raw_calls):
            if not isinstance(raw_call, dict):
                continue
            raw_index = raw_call.get("index", fallback_index)
            index = raw_index if isinstance(raw_index, int) else fallback_index
            entry = chunks.setdefault(index, {"id": "", "name": "", "arguments": ""})
            if raw_call.get("id"):
                entry["id"] += str(raw_call["id"])
            function = raw_call.get("function", {})
            if isinstance(function, dict):
                if function.get("name"):
                    entry["name"] += str(function["name"])
                if function.get("arguments"):
                    entry["arguments"] += str(function["arguments"])

    @classmethod
    def _tool_calls_from_chunks(
        cls, chunks: dict[int, dict[str, str]]
    ) -> tuple[ToolCall, ...]:
        raw_calls = [
            {
                "id": value["id"] or f"tool_call_{index}",
                "function": {"name": value["name"], "arguments": value["arguments"] or "{}"},
            }
            for index, value in sorted(chunks.items())
        ]
        return cls._parse_tool_calls(raw_calls)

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
        if status == 400 and any(
            keyword in detail.lower() for keyword in ("tool", "function", "unsupported")
        ):
            raise ConfigurationError(
                "当前模型或服务不支持工具调用，请在 AI 设置中换用支持 function calling 的模型"
            )
        raise ChatClientError(f"AI 请求失败（{status}）{': ' + detail if detail else ''}")


OpenAICompatibleChatClient = OpenAICompatibleClient

__all__ = ["OpenAICompatibleChatClient", "OpenAICompatibleClient"]
