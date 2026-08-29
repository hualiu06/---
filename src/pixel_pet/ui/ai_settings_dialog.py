"""Cloud-AI connection settings surface.

The settings dialog deliberately keeps the API key out of the normal JSON
settings file.  :class:`~pixel_pet.ai.settings.AiSettingsService` stores the
non-secret values in JSON and delegates the key to the platform credential
store.  The dialog only deals with presentation and validation; callers can
listen to :attr:`settings_saved` to rebuild an injected chat service.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

from PySide6.QtCore import QObject, Qt, QThread, Signal, Slot
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLayout,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from pixel_pet.ai.client import ChatClientError
from pixel_pet.ai.model import AiSettings, ChatMessage
from pixel_pet.ai.openai_compatible import OpenAICompatibleClient
from pixel_pet.ai.service import ChatService
from pixel_pet.ai.settings import AiSettingsService
from pixel_pet.config import settings as app_settings
from pixel_pet.ui.pomodoro_dialog import PomodoroDialog, _button, _label
from pixel_pet.ui.pomodoro_style import POMODORO_STYLE

logger = logging.getLogger(__name__)

AI_SETTINGS_STYLE = (
    POMODORO_STYLE
    + """
QFrame#settingsPanel {
    background-color: rgba(44, 35, 39, 236);
    border: 1px solid #46373c;
    border-radius: 12px;
}

QFrame#settingsDivider {
    min-height: 1px;
    max-height: 1px;
    background-color: #514046;
    border: none;
}

QLabel#statusText {
    color: #bfaeaa;
    font-size: 12px;
}

QLabel#statusText[state="success"] {
    color: #74d3b5;
}

QLabel#statusText[state="error"] {
    color: #ff9a89;
}

QLabel#secretHint {
    color: #bfaeaa;
    font-size: 11px;
}

QPushButton#clearKeyButton {
    min-height: 32px;
    padding: 0 11px;
    color: #ffaaa0;
    background-color: rgba(57, 32, 32, 185);
    border: 1px solid #824d49;
    border-radius: 7px;
    font-size: 12px;
}

QPushButton#clearKeyButton:hover {
    color: #ffe2dc;
    background-color: #643536;
    border-color: #e27769;
}

QCheckBox#enabledCheck {
    color: #f5ded4;
    spacing: 8px;
    font-weight: 700;
}

QCheckBox#enabledCheck::indicator {
    width: 18px;
    height: 18px;
    border-radius: 5px;
    background-color: #2c2326;
    border: 1px solid #66504a;
}

QCheckBox#enabledCheck::indicator:checked {
    background-color: #e9b44c;
    border-color: #ffd879;
}

QScrollArea#settingsScroll {
    background: transparent;
    border: none;
}

QComboBox {
    min-height: 24px;
    padding: 8px 10px;
    color: #fff3e8;
    background-color: rgba(36, 29, 32, 232);
    border: 1px solid #58474c;
    border-radius: 8px;
}

QComboBox:focus {
    background-color: #282024;
    border: 2px solid #e85f4a;
    padding: 7px 9px;
}

QComboBox QAbstractItemView {
    color: #fff3e8;
    background-color: #2c2327;
    border: 1px solid #58474c;
    selection-background-color: #74342f;
}
"""
)


def _default_settings_service() -> AiSettingsService:
    """Create the application-wide settings service lazily.

    Keeping this in a function makes importing the dialog safe in tests and
    lets callers inject an in-memory service without touching disk.
    """

    return AiSettingsService(Path(app_settings.data_dir) / "ai_settings.json")


class ConnectionTestWorker(QObject):
    """Run a tiny chat request away from Qt's GUI thread.

    The worker is moved to a :class:`QThread` before :meth:`run` is invoked.
    """

    result = Signal(str)
    succeeded = Signal(str)
    failed = Signal(object)

    def __init__(
        self,
        service: ChatService | Any,
        settings: AiSettings,
        api_key: str,
        cleanup_client: Any | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._service = service
        self._settings = settings
        self._api_key = api_key
        self._cleanup_client = cleanup_client
        self.cancel_event = threading.Event()

    @Slot()
    def run(self) -> None:
        try:
            messages = [ChatMessage("user", "请只回复 OK，用于测试连接。")]
            client = getattr(self._service, "client", None)
            if client is not None and hasattr(client, "chat"):
                try:
                    response = client.chat(
                        messages,
                        self._settings,
                        api_key=self._api_key,
                        cancel_event=self.cancel_event,
                    )
                except TypeError:
                    response = client.chat(messages, self._settings, api_key=self._api_key)
            else:
                # Small fakes used by embedders/tests often expose only
                # ``complete``.  Accept both the full and minimal signatures.
                complete: Callable[..., str] = self._service.complete
                try:
                    response = complete(
                        messages, on_delta=None, cancel_event=self.cancel_event
                    )
                except TypeError:
                    response = complete(messages)
            text = str(response or "")
            self.result.emit(text)
            self.succeeded.emit(text)
        except Exception as exc:  # noqa: BLE001 - surfaced as a safe UI error
            self.failed.emit(exc)
        finally:
            if self._cleanup_client is not None:
                close = getattr(self._cleanup_client, "close", None)
                if callable(close):
                    try:
                        close()
                    except Exception:
                        logger.debug("Unable to close temporary AI client", exc_info=True)


class SettingsScrollPanel(QFrame):
    """One continuous settings surface that scrolls from its empty spaces.

    Qt normally forwards wheel events from controls to ``QScrollArea``, but
    the spacing owned by its content widget is not part of the viewport.  On
    Windows that makes the wheel appear to stop between adjacent form rows.
    Forwarding wheel deltas from this panel keeps the complete dark surface
    scrollable while preserving the normal behaviour of its input controls.
    """

    def __init__(self, scroll_area: QScrollArea) -> None:
        super().__init__()
        self._scroll_area = scroll_area

    def wheelEvent(self, event: QWheelEvent) -> None:
        scroll_bar = self._scroll_area.verticalScrollBar()
        if scroll_bar.maximum() <= scroll_bar.minimum():
            super().wheelEvent(event)
            return

        distance = event.pixelDelta().y()
        if distance == 0:
            angle_delta = event.angleDelta().y()
            if angle_delta == 0:
                super().wheelEvent(event)
                return
            distance = round(
                angle_delta / 120 * max(1, scroll_bar.singleStep()) * 3
            )
        if event.inverted():
            distance = -distance
        scroll_bar.setValue(scroll_bar.value() - distance)
        event.accept()


class AiSettingsDialog(PomodoroDialog):
    """Edit pet preferences and cloud-model settings in one surface.

    ``settings_service`` can be supplied positionally or by keyword.  For
    integration tests a lightweight fake implementing ``load/save`` and key
    methods is sufficient; the real :class:`AiSettingsService` is used by
    default.
    """

    settings_saved = Signal(object)
    saved = Signal(object)
    test_succeeded = Signal(str)
    test_failed = Signal(str)
    key_cleared = Signal()
    pet_settings_saved = Signal(str, float)

    def __init__(
        self,
        settings_service: AiSettingsService | QWidget | None = None,
        parent: QWidget | None = None,
        *,
        service: AiSettingsService | None = None,
        chat_service: ChatService | Any | None = None,
        pet_name: str = "小红马",
        display_scale: float = 2.0,
        display_scale_presets: tuple[tuple[str, float], ...] | None = None,
    ) -> None:
        if isinstance(settings_service, QWidget) and parent is None:
            parent = settings_service
            settings_service = None
        if service is not None:
            settings_service = service
        selected_service = (
            settings_service
            if settings_service is not None and not isinstance(settings_service, QWidget)
            else None
        )
        super().__init__(parent, title="设置", minimum_width=500)
        self.setStyleSheet(AI_SETTINGS_STYLE)
        self.setProperty("surface", "ai-settings")
        self.setProperty("fitToScreen", True)
        self.settings_service: AiSettingsService = cast(
            AiSettingsService,
            selected_service if selected_service is not None else _default_settings_service(),
        )
        # ``service`` is a convenient alias used by host windows.
        self.service = self.settings_service
        # Host windows may inject the already-configured chat service so the
        # connection test uses the same client and credentials as the chat UI.
        self.chat_service: ChatService | Any | None = chat_service
        self._thread: QThread | None = None
        self._test_worker: ConnectionTestWorker | None = None
        self._closing = False
        self._display_scale_presets = display_scale_presets or (
            ("小 · 125%", 1.25),
            ("标准 · 200%", 2.0),
            ("大 · 250%", 2.5),
            ("超大 · 300%", 3.0),
        )
        self._custom_scale_index: int | None = None

        root = QVBoxLayout(self)
        # Do not turn the natural height of the scroll area's child into a
        # hard top-level minimum.  With large Windows text scaling that can
        # otherwise make the dialog request a geometry taller than the work
        # area before ``position_dialog_near`` gets a chance to cap it.
        root.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        root.setContentsMargins(22, 22, 22, 20)
        root.setSpacing(14)
        self.setMinimumHeight(0)
        root.addWidget(
            self.hero(
                "settings",
                "PREFERENCES",
                "宠物设置",
                "在一个地方调整宠物信息、显示大小和 AI 连接。",
            )
        )

        self.settings_scroll = QScrollArea()
        self.settings_scroll.setObjectName("settingsScroll")
        self.settings_scroll.setWidgetResizable(True)
        # The settings page is deliberately scrollable.  Explicitly clearing
        # the viewport's vertical minimum is important on Windows when the
        # system text scale is large: otherwise QScrollArea can propagate the
        # full content height to the top-level dialog and make its *minimum*
        # height taller than the available work area before the dialog is
        # shown.  That is the source of QWindowsWindow setGeometry warnings.
        self.settings_scroll.setMinimumSize(0, 0)
        self.settings_scroll.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )
        self.settings_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.settings_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.settings_panel = SettingsScrollPanel(self.settings_scroll)
        self.settings_panel.setObjectName("settingsPanel")
        self.settings_panel.setMinimumSize(0, 0)
        self.settings_content = self.settings_panel
        self.settings_content_layout = QVBoxLayout(self.settings_panel)
        self.settings_content_layout.setContentsMargins(16, 14, 16, 16)
        self.settings_content_layout.setSpacing(0)
        self.settings_scroll.setWidget(self.settings_panel)
        root.addWidget(self.settings_scroll, 1)
        content_root = self.settings_content_layout

        pet_layout = QVBoxLayout()
        pet_layout.setContentsMargins(0, 0, 0, 0)
        pet_layout.setSpacing(8)
        pet_layout.addWidget(_label("宠物", "fieldLabel"))

        name_row, self.pet_name_input = self._line_field(
            pet_layout, "宠物名称", "给你的桌面宠物起个名字"
        )
        del name_row
        self.pet_name_input.setObjectName("petNameInput")
        self.pet_name_input.setMaxLength(20)

        size_row = QHBoxLayout()
        size_row.setSpacing(8)
        size_row.addWidget(_label("宠物大小", "fieldLabel"), 0)
        self.pet_size_input = QComboBox()
        self.pet_size_input.setObjectName("petSizeInput")
        for label, scale in self._display_scale_presets:
            self.pet_size_input.addItem(label, scale)
        size_row.addWidget(self.pet_size_input, 1)
        pet_layout.addLayout(size_row)
        content_root.addLayout(pet_layout)
        self._add_divider(content_root)

        general_layout = QVBoxLayout()
        general_layout.setContentsMargins(0, 0, 0, 0)
        general_layout.setSpacing(8)
        general_layout.addWidget(_label("AI 连接", "fieldLabel"))

        self.enabled_check = QCheckBox("启用 AI 聊天")
        self.enabled_checkbox = self.enabled_check
        self.enabled = self.enabled_check
        self.enabled_check.setObjectName("enabledCheck")
        general_layout.addWidget(self.enabled_check)
        general_layout.addWidget(_label("开启后，右键菜单中的聊天入口会使用下面的云端连接。", "helperText"))

        provider_row, self.provider_input = self._line_field(
            general_layout, "服务商名称", "例如：OpenAI、DeepSeek 或自建 OpenAI-compatible 服务"
        )
        del provider_row
        self.provider_edit = self.provider_input
        base_row, self.base_url_input = self._line_field(
            general_layout, "API 地址 / Base URL", "例如：https://api.openai.com/v1"
        )
        del base_row
        self.base_url_edit = self.base_url_input
        self.base_url = self.base_url_input
        model_row, self.model_input = self._line_field(
            general_layout, "模型名称", "例如：gpt-4o-mini"
        )
        del model_row
        self.model_edit = self.model_input
        self.model = self.model_input
        content_root.addLayout(general_layout)
        self._add_divider(content_root)

        secret_layout = QVBoxLayout()
        secret_layout.setContentsMargins(0, 0, 0, 0)
        secret_layout.setSpacing(8)
        secret_layout.addWidget(_label("API Key", "fieldLabel"))
        key_row = QHBoxLayout()
        key_row.setSpacing(8)
        self.api_key_input = QLineEdit()
        self.api_key_edit = self.api_key_input
        self.api_key = self.api_key_input
        self.api_key_input.setObjectName("apiKeyInput")
        self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_input.setPlaceholderText("输入新 Key；留空表示保留已有 Key")
        self.api_key_input.setClearButtonEnabled(True)
        key_row.addWidget(self.api_key_input, 1)
        self.clear_key_button = QPushButton("清除 Key")
        self.clear_key_button.setObjectName("clearKeyButton")
        self.clear_key_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_key_button.clicked.connect(self.clear_key)
        key_row.addWidget(self.clear_key_button)
        secret_layout.addLayout(key_row)
        self.key_status_label = _label("", "secretHint")
        secret_layout.addWidget(self.key_status_label)
        content_root.addLayout(secret_layout)
        self._add_divider(content_root)

        advanced_layout = QVBoxLayout()
        advanced_layout.setContentsMargins(0, 0, 0, 0)
        advanced_layout.setSpacing(8)
        advanced_layout.addWidget(_label("请求参数", "fieldLabel"))
        row = QHBoxLayout()
        row.setSpacing(10)
        self.timeout_input = QDoubleSpinBox()
        self.timeout_input.setObjectName("timeoutInput")
        self.timeout_input.setRange(1.0, 300.0)
        self.timeout_input.setSingleStep(1.0)
        self.timeout_input.setDecimals(1)
        self.timeout_input.setSuffix(" 秒")
        timeout_column = QVBoxLayout()
        timeout_column.addWidget(_label("超时时间", "mutedText"))
        timeout_column.addWidget(self.timeout_input)
        row.addLayout(timeout_column, 1)

        self.max_tokens_input = QSpinBox()
        self.max_tokens_input.setObjectName("maxTokensInput")
        self.max_tokens_input.setRange(1, 128_000)
        self.max_tokens_input.setSingleStep(128)
        max_column = QVBoxLayout()
        max_column.addWidget(_label("最大输出 Token", "mutedText"))
        max_column.addWidget(self.max_tokens_input)
        row.addLayout(max_column, 1)

        self.temperature_input = QDoubleSpinBox()
        self.temperature_input.setObjectName("temperatureInput")
        self.temperature_input.setRange(0.0, 2.0)
        self.temperature_input.setSingleStep(0.1)
        self.temperature_input.setDecimals(1)
        temp_column = QVBoxLayout()
        temp_column.addWidget(_label("Temperature", "mutedText"))
        temp_column.addWidget(self.temperature_input)
        row.addLayout(temp_column, 1)
        advanced_layout.addLayout(row)
        content_root.addLayout(advanced_layout)
        self._add_divider(content_root)

        hint_layout = QVBoxLayout()
        hint_layout.setContentsMargins(0, 0, 0, 0)
        hint_layout.setSpacing(5)
        hint_layout.addWidget(
            _label("提示：API Key 不会写入 ai_settings.json、聊天记录或日志。", "helperText")
        )
        self.status_label = _label("", "statusText")
        self.status_label.setWordWrap(True)
        self.status_label.setVisible(False)
        hint_layout.addWidget(self.status_label)
        content_root.addLayout(hint_layout)
        # A commonly used alias for host code and tests.
        self.error_text = self.status_label

        button_row = QHBoxLayout()
        button_row.setSpacing(9)
        button_row.addStretch()
        self.test_button = _button("测试连接", "secondaryButton")
        self.test_button.clicked.connect(self.test_connection)
        self.save_button = _button("保存设置", "primaryButton")
        self.save_button.setDefault(True)
        self.save_button.clicked.connect(self._save_and_close)
        button_row.addWidget(self.test_button)
        button_row.addWidget(self.save_button)
        root.addLayout(button_row)

        self.set_pet_preferences(pet_name, display_scale)
        self._load_values()

    @staticmethod
    def _add_divider(layout: QVBoxLayout) -> None:
        layout.addSpacing(14)
        divider = QFrame()
        divider.setObjectName("settingsDivider")
        divider.setFrameShape(QFrame.Shape.HLine)
        layout.addWidget(divider)
        layout.addSpacing(14)

    def _line_field(
        self,
        parent_layout: QVBoxLayout,
        label: str,
        placeholder: str,
    ) -> tuple[QHBoxLayout, QLineEdit]:
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(_label(label, "fieldLabel"), 0)
        input_widget = QLineEdit()
        input_widget.setPlaceholderText(placeholder)
        input_widget.setClearButtonEnabled(True)
        row.addWidget(input_widget, 1)
        parent_layout.addLayout(row)
        return row, input_widget

    def _load_values(self) -> None:
        values = self.settings_service.load()
        self.enabled_check.setChecked(values.enabled)
        self.provider_input.setText(values.provider)
        self.base_url_input.setText(values.base_url)
        self.model_input.setText(values.model)
        self.timeout_input.setValue(values.timeout_seconds)
        self.max_tokens_input.setValue(values.max_tokens)
        self.temperature_input.setValue(values.temperature)
        self._refresh_key_status()

    def set_pet_preferences(self, pet_name: str, display_scale: float) -> None:
        """Refresh the pet fields from the host window before showing."""

        self.pet_name_input.setText(str(pet_name).strip())
        if self._custom_scale_index is not None:
            self.pet_size_input.removeItem(self._custom_scale_index)
            self._custom_scale_index = None

        index = self.pet_size_input.findData(float(display_scale))
        if index < 0:
            self.pet_size_input.addItem(
                f"自定义 · {round(float(display_scale) * 100)}%",
                float(display_scale),
            )
            index = self.pet_size_input.count() - 1
            self._custom_scale_index = index
        self.pet_size_input.setCurrentIndex(index)

    def _collect_pet_preferences(self) -> tuple[str, float]:
        pet_name = " ".join(self.pet_name_input.text().split()).strip()[:20]
        if not pet_name:
            raise ValueError("宠物名称不能为空")
        scale = self.pet_size_input.currentData()
        if scale is None:
            raise ValueError("请选择宠物大小")
        return pet_name, float(scale)

    def _refresh_key_status(self) -> None:
        try:
            present = bool(self.settings_service.get_api_key())
            session_only = bool(
                getattr(self.settings_service, "uses_session_only_credentials", False)
            )
        except Exception:  # noqa: BLE001 - credential backends vary by platform
            present = False
            session_only = False
        if present:
            suffix = "（仅本次运行）" if session_only else ""
            self.key_status_label.setText(f"已保存一个 API Key{suffix}（输入新值可替换）")
        else:
            self.key_status_label.setText("尚未配置 API Key")

    def _collect_settings(self) -> AiSettings:
        return AiSettings(
            enabled=self.enabled_check.isChecked(),
            provider=self.provider_input.text().strip() or "OpenAI-compatible",
            base_url=self.base_url_input.text().strip(),
            model=self.model_input.text().strip(),
            timeout_seconds=self.timeout_input.value(),
            max_tokens=self.max_tokens_input.value(),
            temperature=self.temperature_input.value(),
        )

    def save_settings(self) -> AiSettings | None:
        """Validate and persist fields, returning the saved model on success."""

        try:
            pet_name, display_scale = self._collect_pet_preferences()
            values = self._collect_settings()
            key = self.api_key_input.text().strip()
            self.settings_service.save(values, api_key=key or None)
        except (ValueError, OSError, ChatClientError, RuntimeError) as exc:
            self._set_status(str(exc) or "设置无效", error=True)
            return None
        self._refresh_key_status()
        self._set_status("设置已保存", success=True)
        self.pet_settings_saved.emit(pet_name, display_scale)
        self.settings_saved.emit(values)
        self.saved.emit(values)
        return values

    def _save_and_close(self) -> None:
        if self.save_settings() is not None:
            self.accept()

    def clear_key(self) -> None:
        try:
            self.settings_service.clear_api_key()
        except Exception as exc:  # noqa: BLE001 - surfaced to the user
            self._set_status(str(exc) or "清除 API Key 失败", error=True)
            return
        self.api_key_input.clear()
        self._refresh_key_status()
        self._set_status("API Key 已从系统凭据中清除", success=True)
        self.key_cleared.emit()

    def test_connection(self) -> None:
        """Test the current form values without writing them first."""

        if self._thread is not None and self._thread.isRunning():
            return
        try:
            values = self._collect_settings()
            key = self.api_key_input.text().strip() or (self.settings_service.get_api_key() or "")
            if not key:
                raise ValueError("请先输入 API Key")
        except (ValueError, OSError, RuntimeError) as exc:
            self._set_status(str(exc) or "设置无效", error=True)
            self.test_failed.emit(str(exc))
            return

        # Prefer an injected client if the settings service exposes one.  A
        # normal service has no client attribute, so create a temporary one.
        service: Any = getattr(self, "chat_service", None)
        temporary_client: OpenAICompatibleClient | None = None
        if service is None:
            temporary_client = OpenAICompatibleClient()
            service = ChatService(self.settings_service, temporary_client)
        self.test_button.setEnabled(False)
        self.save_button.setEnabled(False)
        self._set_status("正在测试连接……")
        worker = ConnectionTestWorker(service, values, key, cleanup_client=temporary_client)
        thread = QThread(self)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.succeeded.connect(self._on_test_success)
        worker.failed.connect(self._on_test_failure)
        worker.succeeded.connect(thread.quit)
        worker.failed.connect(thread.quit)
        worker.succeeded.connect(worker.deleteLater)
        worker.failed.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._test_finished)
        self._thread = thread
        self._test_worker = worker
        thread.start()

    @Slot(str)
    def _on_test_success(self, response: str) -> None:
        del response
        if not self._closing:
            self._set_status("连接成功，云端模型已响应。", success=True)
            self.test_succeeded.emit("连接成功")

    @Slot(object)
    def _on_test_failure(self, error: object) -> None:
        message = self._safe_error(error)
        if not self._closing:
            self._set_status(message, error=True)
            self.test_failed.emit(message)

    @Slot()
    def _test_finished(self) -> None:
        self._thread = None
        self._test_worker = None
        if not self._closing:
            self.test_button.setEnabled(True)
            self.save_button.setEnabled(True)

    def _set_status(self, text: str, *, success: bool = False, error: bool = False) -> None:
        self.status_label.setText(text)
        self.status_label.setVisible(bool(text.strip()))
        state = "success" if success else "error" if error else ""
        self.status_label.setProperty("state", state)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)
        self.status_label.update()

    @staticmethod
    def _safe_error(error: object) -> str:
        text = str(error).strip()
        return text or "连接失败，请检查地址、模型和 API Key。"

    def closeEvent(self, event) -> None:
        self._closing = True
        worker = self._test_worker
        if worker is not None:
            worker.cancel_event.set()
        cleanup_client = getattr(worker, "_cleanup_client", None) if worker else None
        if cleanup_client is not None:
            cancel = getattr(cleanup_client, "cancel", None)
            if callable(cancel):
                cancel()
        thread = self._thread
        if thread is not None and thread.isRunning():
            thread.requestInterruption()
            thread.quit()
            thread.wait(200)
        super().closeEvent(event)


# Friendly aliases used by host applications.
AISettingsDialog = AiSettingsDialog


__all__ = ["AI_SETTINGS_STYLE", "AISettingsDialog", "AiSettingsDialog", "ConnectionTestWorker"]
