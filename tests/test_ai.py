from __future__ import annotations

import json
import threading
from pathlib import Path

import httpx
import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication, QFrame

from pixel_pet.ai.client import AuthenticationError, CancelledError, RateLimitError
from pixel_pet.ai.model import AiSettings, ChatMessage
from pixel_pet.ai.openai_compatible import OpenAICompatibleClient
from pixel_pet.ai.secrets import MemorySecretStore
from pixel_pet.ai.settings import AiSettingsService
from pixel_pet.ui.ai_settings_dialog import AiSettingsDialog
from pixel_pet.ui.chat_dialog import ChatDialog, _render_message_content


def test_ai_settings_keep_key_out_of_json(tmp_path: Path) -> None:
    service = AiSettingsService(tmp_path / "ai_settings.json", MemorySecretStore())
    service.save(AiSettings(enabled=True, model="free-model"), "sk-test-secret")

    payload = json.loads((tmp_path / "ai_settings.json").read_text(encoding="utf-8"))
    assert "api_key" not in payload
    assert service.get_api_key() == "sk-test-secret"
    service.clear_api_key()
    assert service.get_api_key() is None


def test_openai_compatible_client_posts_expected_payload() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["authorization"] = request.headers["authorization"]
        captured["payload"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "hello"}}]},
            request=request,
        )

    http = httpx.Client(transport=httpx.MockTransport(handler))
    client = OpenAICompatibleClient(http)
    response = client.chat(
        [ChatMessage("user", "hi")],
        AiSettings(enabled=True, base_url="https://example.test/v1", model="free-model"),
        api_key="secret-key",
    )

    assert response == "hello"
    assert captured["url"] == "https://example.test/v1/chat/completions"
    assert captured["authorization"] == "Bearer secret-key"
    assert captured["payload"]["stream"] is False  # type: ignore[index]
    http.close()


def test_openai_compatible_client_parses_sse() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = (
            'data: {"choices":[{"delta":{"content":"hel"}}]}\n\n'
            'data: {"choices":[{"delta":{"content":"lo"}}]}\n\n'
            "data: [DONE]\n\n"
        )
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content=body.encode(),
            request=request,
        )

    http = httpx.Client(transport=httpx.MockTransport(handler))
    client = OpenAICompatibleClient(http)
    chunks: list[str] = []
    response = client.chat(
        [ChatMessage("user", "hi")],
        AiSettings(enabled=True),
        api_key="secret-key",
        on_delta=chunks.append,
    )
    assert response == "hello"
    assert chunks == ["hel", "lo"]
    http.close()


def test_openai_compatible_client_classifies_auth_and_rate_limit() -> None:
    for status, expected in ((401, AuthenticationError), (429, RateLimitError)):
        def handler(request: httpx.Request, status: int = status) -> httpx.Response:
            return httpx.Response(status, json={"error": {"message": "bad"}}, request=request)

        http = httpx.Client(transport=httpx.MockTransport(handler))
        client = OpenAICompatibleClient(http)
        with pytest.raises(expected):
            client.chat([ChatMessage("user", "hi")], AiSettings(enabled=True), api_key="secret")
        http.close()


def test_openai_compatible_client_retries_transient_server_error() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(503, request=request)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "ok"}}]},
            request=request,
        )

    http = httpx.Client(transport=httpx.MockTransport(handler))
    client = OpenAICompatibleClient(http, max_retries=1, retry_delay_seconds=0)
    assert client.chat([ChatMessage("user", "hi")], AiSettings(enabled=True), api_key="secret") == "ok"
    assert calls == 2
    http.close()


def test_openai_compatible_client_honors_pre_cancelled_request() -> None:
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, request=request)

    http = httpx.Client(transport=httpx.MockTransport(handler))
    client = OpenAICompatibleClient(http)
    event = threading.Event()
    event.set()
    with pytest.raises(CancelledError, match="请求已取消"):
        client.chat([ChatMessage("user", "hi")], AiSettings(enabled=True), api_key="secret", cancel_event=event)
    assert not called
    http.close()


class FakeChatService:
    def __init__(self, settings_service: AiSettingsService) -> None:
        self.settings_service = settings_service

    def settings(self) -> AiSettings:
        return self.settings_service.load()

    def complete(self, messages, *, on_delta=None, cancel_event=None) -> str:
        del messages, cancel_event
        if on_delta is not None:
            on_delta("云端回复")
        return "云端回复"


class FakeChatClient:
    def chat(self, messages, settings, *, api_key=None, on_delta=None, cancel_event=None):
        del messages, settings, api_key, cancel_event
        if on_delta is not None:
            on_delta("客户端回复")
        return "客户端回复"

    def close(self) -> None:
        return

    def cancel(self) -> None:
        return


def test_chat_dialog_streams_without_blocking(qtbot, tmp_path: Path) -> None:
    settings_service = AiSettingsService(tmp_path / "ai.json", MemorySecretStore())
    settings_service.save(AiSettings(enabled=True), "secret")
    dialog = ChatDialog(chat_service=FakeChatService(settings_service))
    qtbot.addWidget(dialog)

    dialog.input.setPlainText("你好")
    dialog.send_message()
    qtbot.waitUntil(lambda: dialog._thread is None, timeout=3000)

    assert [(message.role, message.content) for message in dialog.history] == [
        ("user", "你好"),
        ("assistant", "云端回复"),
    ]
    assert "云端回复" in dialog.messages_view.toPlainText()


def test_chat_dialog_guides_to_settings_when_key_is_missing(qtbot, tmp_path: Path) -> None:
    settings_service = AiSettingsService(tmp_path / "ai.json", MemorySecretStore())
    settings_service.save(AiSettings(enabled=True))
    dialog = ChatDialog(chat_service=FakeChatService(settings_service))
    qtbot.addWidget(dialog)
    requested: list[bool] = []
    dialog.settings_requested.connect(lambda: requested.append(True))

    dialog.input.setPlainText("你好")
    dialog.send_message()

    assert requested == [True]
    assert dialog.history == []


def test_chat_dialog_accepts_injected_chat_client(qtbot, tmp_path: Path) -> None:
    settings_service = AiSettingsService(tmp_path / "ai.json", MemorySecretStore())
    settings_service.save(AiSettings(enabled=True), "secret")
    dialog = ChatDialog(chat_client=FakeChatClient(), settings_service=settings_service)
    qtbot.addWidget(dialog)
    dialog.input.setPlainText("你好")
    dialog.send_message()
    qtbot.waitUntil(lambda: dialog._thread is None, timeout=3000)
    assert dialog.history[-1].content == "客户端回复"


def test_chat_send_button_becomes_stop_while_generating(qtbot, tmp_path: Path) -> None:
    settings_service = AiSettingsService(tmp_path / "ai.json", MemorySecretStore())
    settings_service.save(AiSettings(enabled=True), "secret")
    dialog = ChatDialog(chat_service=FakeChatService(settings_service))
    qtbot.addWidget(dialog)

    assert dialog.send_button.text() == "发送"
    assert dialog.send_button.objectName() == "chatActionButton"
    assert dialog.stop_button is dialog.send_button

    dialog._set_generating(True)
    assert dialog.send_button.text() == "停止"
    assert dialog.send_button.property("state") == "stop"
    assert dialog.send_button.isEnabled()

    dialog._set_generating(False)
    assert dialog.send_button.text() == "发送"
    assert dialog.send_button.property("state") == "send"


def test_chat_renders_math_and_code_without_exposing_html() -> None:
    rendered = _render_message_content(
        "行内 $E = mc^2$，公式 $$\\frac{a}{b} \\leq \\sqrt{x}$$\n"
        "```python\nprint('<safe>')\n```"
    )

    assert "E = mc" in rendered
    assert "mc<sup>2</sup>" in rendered
    assert "(a)/(b) ≤ √(x)" in rendered
    assert "Cascadia Mono" in rendered
    assert "print(&#x27;&lt;safe&gt;&#x27;)" in rendered
    assert "$$" not in rendered


def test_ai_settings_dialog_masks_key_and_saves(qtbot, tmp_path: Path) -> None:
    settings_service = AiSettingsService(tmp_path / "ai.json", MemorySecretStore())
    dialog = AiSettingsDialog(settings_service)
    qtbot.addWidget(dialog)

    assert dialog.api_key_input.echoMode() != dialog.api_key_input.EchoMode.Normal
    assert not dialog.status_label.isVisible()
    panel = dialog.findChild(QFrame, "settingsPanel")
    assert panel is not None
    assert dialog.status_label.parent() is panel
    assert not dialog.findChildren(QFrame, "settingsCard")
    dialog.api_key_input.setText("secret")
    dialog.save_settings()
    assert settings_service.get_api_key() == "secret"
    assert "secret" not in (tmp_path / "ai.json").read_text(encoding="utf-8")


def test_ai_settings_panel_scrolls_from_spacing(qtbot, tmp_path: Path) -> None:
    settings_service = AiSettingsService(tmp_path / "ai.json", MemorySecretStore())
    dialog = AiSettingsDialog(settings_service)
    qtbot.addWidget(dialog)
    dialog.resize(500, 420)
    dialog.show()
    qtbot.waitExposed(dialog)
    scroll_bar = dialog.settings_scroll.verticalScrollBar()
    assert scroll_bar.maximum() > 0

    scroll_bar.setValue(0)
    wheel = QWheelEvent(
        QPointF(8, 8),
        QPointF(dialog.settings_panel.mapToGlobal(QPoint(8, 8))),
        QPoint(),
        QPoint(0, -120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.ScrollUpdate,
        False,
    )
    QApplication.sendEvent(dialog.settings_panel, wheel)

    assert wheel.isAccepted()
    assert scroll_bar.value() > 0


def test_ai_settings_dialog_tests_connection_in_worker(qtbot, tmp_path: Path) -> None:
    settings_service = AiSettingsService(tmp_path / "ai.json", MemorySecretStore())
    settings_service.save(AiSettings(enabled=True), "secret")
    dialog = AiSettingsDialog(settings_service)
    dialog.chat_service = FakeChatService(settings_service)
    qtbot.addWidget(dialog)
    successes: list[str] = []
    dialog.test_succeeded.connect(successes.append)

    dialog.test_connection()
    qtbot.waitUntil(lambda: bool(successes), timeout=3000)
    assert "连接成功" in successes[0]
