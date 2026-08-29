"""Transparent cloud-chat window for the desktop pet.

The dialog deliberately knows nothing about a particular model vendor.  It
uses :class:`pixel_pet.ai.service.ChatService`, which in turn receives an
OpenAI-compatible client.  Network work is executed in a ``QThread`` so a
slow endpoint never blocks the pet or the rest of the Qt event loop.
"""

from __future__ import annotations

import html
import re
import threading
from collections.abc import Callable, Sequence
from typing import Any, cast

from PySide6.QtCore import QEvent, QObject, Qt, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QPlainTextEdit,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from pixel_pet.ai.client import CancelledError
from pixel_pet.ai.model import AiSettings, ChatMessage, ChatResponse
from pixel_pet.ai.openai_compatible import OpenAICompatibleClient
from pixel_pet.ai.service import ChatService
from pixel_pet.ai.settings import AiSettingsService
from pixel_pet.ai.tools import (
    INTERNAL_TOOLS_SYSTEM_PROMPT,
    ToolCall,
    ToolResult,
    describe_tool_call,
    tool_definitions,
    tool_spec,
    validate_tool_call,
)
from pixel_pet.config import settings as app_settings
from pixel_pet.ui.pomodoro_dialog import (
    PomodoroDialog,
    PomodoroPromptDialog,
    _button,
    _label,
    position_dialog_near,
)
from pixel_pet.ui.pomodoro_style import POMODORO_STYLE

CHAT_STYLE = (
    POMODORO_STYLE
    + """
QFrame#chatCard {
    background-color: rgba(44, 35, 39, 238);
    border: 1px solid #46373c;
    border-radius: 12px;
}

QFrame#chatHintCard {
    background-color: rgba(52, 39, 44, 232);
    border: 1px solid #5a3d42;
    border-radius: 10px;
}

QTextBrowser#messagesView {
    color: #fff3e8;
    background-color: rgba(30, 24, 27, 228);
    border: 1px solid #46373c;
    border-radius: 10px;
    padding: 10px;
    selection-background-color: #74342f;
}

QPlainTextEdit#chatInput {
    color: #fff3e8;
    background-color: rgba(36, 29, 32, 238);
    border: 1px solid #58474c;
    border-radius: 8px;
    padding: 8px 10px;
    selection-background-color: #bd4635;
}

QPlainTextEdit#chatInput:focus {
    background-color: #282024;
    border: 2px solid #e85f4a;
    padding: 7px 9px;
}

QPushButton#chatSettingsButton {
    min-width: 32px;
    max-width: 32px;
    min-height: 32px;
    max-height: 32px;
    padding: 0;
    color: #cdbbb6;
    background-color: #30272b;
    border: 1px solid #5a484e;
    border-radius: 8px;
    font-size: 17px;
}

QPushButton#chatSettingsButton:hover {
    color: #fff3e8;
    background-color: #3a2e33;
    border-color: #85616a;
}

QPushButton#chatActionButton {
    min-width: 70px;
    color: #fffaf4;
    background-color: #e84f38;
    border: 1px solid #fa715d;
}

QPushButton#chatActionButton:hover {
    background-color: #f05c45;
}

QPushButton#chatActionButton:pressed {
    background-color: #c9402d;
}

QPushButton#chatActionButton[state="stop"] {
    color: #ffaaa0;
    background-color: #332427;
    border: 1px solid #88493f;
}

QPushButton#chatActionButton[state="stop"]:hover {
    color: #ffd7cf;
    background-color: #4a292a;
}

QLabel#chatStatus {
    color: #bfaeaa;
    font-size: 12px;
}

QLabel#chatStatus[state="success"] {
    color: #74d3b5;
}

QLabel#chatStatus[state="error"] {
    color: #ff9a89;
}
"""
)

_CODE_FENCE_RE = re.compile(r"```([^\n`]*)\n?(.*?)```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_HEADING_RE = re.compile(r"^[ \t]{0,3}(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
_ORDERED_LIST_RE = re.compile(r"^[ \t]{0,3}(\d+)[.)][ \t]+(.+)$")
_UNORDERED_LIST_RE = re.compile(r"^[ \t]{0,3}[-+*][ \t]+(.+)$")
_BOLD_RE = re.compile(r"(?<!\\)\*\*(?!\s)(.+?)(?<!\s)(?<!\\)\*\*")
_LATEX_COMMAND_RE = re.compile(r"\\([A-Za-z]+)")
_LATEX_SCRIPT_RE = re.compile(r"([_^])(?:\{([^{}]+)\}|([A-Za-z0-9]))")
_MATH_ENV_RE = re.compile(
    r"\\begin\{(equation\*?|align(?:at)?\*?|aligned|gather\*?|multline\*?|"
    r"displaymath|math|cases|split|[pbvV]?matrix|array)\}"
    r"(.*?)\\end\{\1\}",
    re.DOTALL,
)
_BARE_LATEX_RE = re.compile(
    r"\\(?:d?frac|tfrac|sqrt|sum|prod|int|lim|partial|nabla|"
    r"alpha|beta|gamma|delta|theta|lambda|pi|sigma|omega)\b"
)

_LATEX_SYMBOLS = {
    "alpha": "α",
    "beta": "β",
    "gamma": "γ",
    "delta": "δ",
    "epsilon": "ε",
    "theta": "θ",
    "lambda": "λ",
    "mu": "μ",
    "pi": "π",
    "rho": "ρ",
    "sigma": "σ",
    "phi": "φ",
    "omega": "ω",
    "Gamma": "Γ",
    "Delta": "Δ",
    "Theta": "Θ",
    "Lambda": "Λ",
    "Pi": "Π",
    "Sigma": "Σ",
    "Phi": "Φ",
    "Omega": "Ω",
    "times": "×",
    "cdot": "·",
    "pm": "±",
    "div": "÷",
    "le": "≤",
    "leq": "≤",
    "ge": "≥",
    "geq": "≥",
    "ne": "≠",
    "neq": "≠",
    "approx": "≈",
    "infty": "∞",
    "to": "→",
    "rightarrow": "→",
    "leftarrow": "←",
    "sum": "∑",
    "prod": "∏",
    "int": "∫",
    "sqrt": "√",
    "partial": "∂",
    "nabla": "∇",
    "in": "∈",
    "notin": "∉",
    "subset": "⊂",
    "subseteq": "⊆",
    "cup": "∪",
    "cap": "∩",
    "forall": "∀",
    "exists": "∃",
    "ldots": "…",
    "cdots": "⋯",
    "quad": "  ",
}


def _render_message_content(
    content: str,
    *,
    render_rich_math: bool = True,
    streaming: bool = False,
) -> str:
    """Render safe lightweight Markdown plus readable LaTeX notation.

    QTextBrowser does not execute JavaScript, so browser-oriented MathJax or
    KaTeX cannot render inside it.  This renderer keeps everything escaped,
    gives fenced/inline code a proper monospace background, and turns common
    ``$...$`` / ``$$...$$`` LaTeX into readable Unicode math.  Unsupported
    commands remain visible instead of disappearing or exposing HTML.
    """

    placeholders: dict[str, str] = {}

    def reserve(fragment: str) -> str:
        key = f"\x00CHAT{len(placeholders)}\x00"
        placeholders[key] = fragment
        return key

    def fenced_code(match: re.Match[str]) -> str:
        language = html.escape(match.group(1).strip())
        code = html.escape(match.group(2).rstrip("\n"))
        language_label = (
            f'<span style="color:#bfaeaa;font-size:11px;">{language}</span><br/>'
            if language
            else ""
        )
        return reserve(
            '<div style="background-color:#181316;border:1px solid #4d3e43;'
            'padding:8px 10px;margin:6px 0;white-space:pre-wrap;'
            'font-family:\'Cascadia Mono\',Consolas,monospace;">'
            f"{language_label}{code}</div>"
        )

    text = _CODE_FENCE_RE.sub(fenced_code, content)

    def math_fragment(expression: str, *, display: bool) -> str:
        if render_rich_math:
            rendered = _latex_to_html(expression.strip())
        else:
            rendered = html.escape(_latex_to_readable_math(expression.strip()))
        if display:
            return reserve(
                '<div style="background-color:#211a1d;border-left:3px solid #74d3b5;'
                'padding:8px 10px;margin:6px 0;text-align:center;white-space:pre-wrap;'
                'font-family:\'Cambria Math\',\'STIX Two Math\',serif;font-size:15px;">'
                f"{rendered}</div>"
            )
        return reserve(
            "<span style=\"color:#f5ded4;font-family:'Cambria Math',"
            f"'STIX Two Math',serif;\">{rendered}</span>"
        )

    def inline_code(match: re.Match[str]) -> str:
        code = html.escape(match.group(1))
        return reserve(
            '<span style="background-color:#211a1d;color:#ffd7cf;'
            'font-family:\'Cascadia Mono\',Consolas,monospace;">'
            f"&nbsp;{code}&nbsp;</span>"
        )

    text = _INLINE_CODE_RE.sub(inline_code, text)
    text = _replace_math_delimiters(
        text,
        math_fragment,
        hide_incomplete=streaming,
    )
    text = _MATH_ENV_RE.sub(
        lambda match: math_fragment(match.group(2), display=True),
        text,
    )
    if streaming:
        text = _hide_incomplete_math_environment(text)
    text = _replace_bare_latex_lines(text, math_fragment)
    # Markdown uses a backslash to escape a literal dollar. Remove that
    # escape only after formula scanning so currency is never misclassified.
    text = text.replace("\\$", "$")

    safe = _render_markdown_blocks(text)
    for key, fragment in placeholders.items():
        safe = safe.replace(html.escape(key), fragment)
    return safe


def _replace_math_delimiters(
    text: str,
    render: Callable[..., str],
    *,
    hide_incomplete: bool = False,
) -> str:
    r"""Replace complete math delimiter pairs while tolerating spaces/newlines.

    A scanner is used instead of one strict regex because model output varies
    between ``$x$``, ``$ x $``, multi-line ``\(...\)`` and display forms.
    Escaped dollar signs stay literal, and an unfinished streaming suffix is
    left untouched until its closing delimiter arrives.
    """

    output: list[str] = []
    index = 0
    delimiters = (
        ("$$", "$$", True),
        ("＄＄", "＄＄", True),
        ("\\\\[", "\\\\]", True),
        ("\\\\(", "\\\\)", False),
        ("\\[", "\\]", True),
        ("\\(", "\\)", False),
    )
    while index < len(text):
        matched = False
        for opening, closing, display in delimiters:
            if not text.startswith(opening, index):
                continue
            end = text.find(closing, index + len(opening))
            if end < 0:
                if hide_incomplete:
                    output.append("…")
                    return "".join(output)
                continue
            expression = text[index + len(opening) : end]
            if expression.strip():
                output.append(render(expression, display=display))
                index = end + len(closing)
                matched = True
                break
        if matched:
            continue

        if text[index] in ("$", "＄") and not _is_escaped(text, index):
            dollar = text[index]
            end = _find_unescaped(text, dollar, index + 1)
            # ``$$`` is a display opener. If it is currently incomplete, keep
            # it literal instead of treating the second dollar as inline math.
            display_dollar = dollar * 2
            if text.startswith(display_dollar, index) and not text.startswith(
                display_dollar, max(end, 0)
            ):
                if hide_incomplete:
                    output.append("…")
                    return "".join(output)
                output.append(display_dollar)
                index += 2
                continue
            if end >= 0:
                expression = text[index + 1 : end]
                if expression.strip():
                    output.append(render(expression, display=False))
                    index = end + 1
                    continue
            elif hide_incomplete:
                output.append("…")
                return "".join(output)

        output.append(text[index])
        index += 1
    return "".join(output)


def _replace_bare_latex_lines(text: str, render: Callable[..., str]) -> str:
    """Render standalone LaTeX commands even when a model omits delimiters."""

    lines: list[str] = []
    for line in text.split("\n"):
        segments = re.split(r"(\x00CHAT\d+\x00)", line)
        rendered_segments: list[str] = []
        for segment in segments:
            if not segment or re.fullmatch(r"\x00CHAT\d+\x00", segment):
                rendered_segments.append(segment)
                continue
            match = _BARE_LATEX_RE.search(segment)
            if match is None:
                rendered_segments.append(segment)
                continue
            prefix = segment[: match.start()]
            expression = segment[match.start() :]
            rendered_segments.append(
                prefix + render(expression, display=not prefix.strip())
            )
        lines.append("".join(rendered_segments))
    return "\n".join(lines)


def _is_escaped(text: str, index: int) -> bool:
    backslashes = 0
    cursor = index - 1
    while cursor >= 0 and text[cursor] == "\\":
        backslashes += 1
        cursor -= 1
    return bool(backslashes % 2)


def _find_unescaped(text: str, token: str, start: int) -> int:
    index = text.find(token, start)
    while index >= 0 and _is_escaped(text, index):
        index = text.find(token, index + len(token))
    return index


def _hide_incomplete_math_environment(text: str) -> str:
    starts = list(re.finditer(r"\\begin\{([A-Za-z*]+)\}", text))
    if not starts:
        return text
    last = starts[-1]
    environment = last.group(1)
    if f"\\end{{{environment}}}" not in text[last.end() :]:
        return text[: last.start()] + "…"
    return text


def _render_inline_markdown(text: str) -> str:
    """Escape one line and render the small inline subset used by chat."""

    fragments: list[str] = []
    position = 0
    for match in _BOLD_RE.finditer(text):
        fragments.append(html.escape(text[position : match.start()]))
        fragments.append(
            '<strong style="color:#fff3e8;font-weight:700;">'
            f"{html.escape(match.group(1))}</strong>"
        )
        position = match.end()
    fragments.append(html.escape(text[position:]))
    return "".join(fragments)


def _render_markdown_blocks(text: str) -> str:
    """Render safe headings and flat lists without disturbing placeholders."""

    rendered: list[str] = []
    list_kind: str | None = None
    list_items: list[str] = []
    list_start = 1
    expected_number = 1

    def flush_list() -> None:
        nonlocal list_kind, list_items
        if list_kind is None:
            return
        start = f' start="{list_start}"' if list_kind == "ol" and list_start != 1 else ""
        items = "".join(f"<li>{item}</li>" for item in list_items)
        rendered.append(
            f'<{list_kind}{start} style="margin-top:4px;margin-bottom:4px;'
            f'margin-left:22px;">{items}</{list_kind}>'
        )
        list_kind = None
        list_items = []

    for line in text.split("\n"):
        heading = _HEADING_RE.fullmatch(line)
        ordered = _ORDERED_LIST_RE.fullmatch(line)
        unordered = _UNORDERED_LIST_RE.fullmatch(line)

        if heading is not None:
            flush_list()
            level = len(heading.group(1))
            size = (21, 19, 17, 15, 14, 13)[level - 1]
            rendered.append(
                f'<h{level} style="color:#fff3e8;font-size:{size}px;'
                f'margin-top:8px;margin-bottom:4px;">'
                f"{_render_inline_markdown(heading.group(2))}</h{level}>"
            )
            continue

        if ordered is not None:
            number = int(ordered.group(1))
            if list_kind != "ol" or (list_items and number != expected_number):
                flush_list()
                list_kind = "ol"
                list_start = number
            list_items.append(_render_inline_markdown(ordered.group(2)))
            expected_number = number + 1
            continue

        if unordered is not None:
            if list_kind != "ul":
                flush_list()
                list_kind = "ul"
            list_items.append(_render_inline_markdown(unordered.group(1)))
            continue

        flush_list()
        rendered.append("<br/>" if not line else f"{_render_inline_markdown(line)}<br/>")

    flush_list()
    if rendered and rendered[-1].endswith("<br/>"):
        rendered[-1] = rendered[-1][:-5]
    return "".join(rendered)


def _latex_to_readable_math(expression: str) -> str:
    """Convert a useful, dependency-free subset of LaTeX to readable text."""

    result = _replace_latex_groups(expression)

    result = re.sub(r"\\(?:begin|end)\{[^{}]+\}", "", result)
    result = re.sub(r"\\(?:text|mathrm|mathbf|mathit|operatorname)\{([^{}]*)\}", r"\1", result)
    result = _LATEX_SCRIPT_RE.sub(
        lambda match: ("^" if match.group(1) == "^" else "_")
        + (match.group(2) or match.group(3)),
        result,
    )
    result = _LATEX_COMMAND_RE.sub(
        lambda match: _LATEX_SYMBOLS.get(match.group(1), f"\\{match.group(1)}"),
        result,
    )
    result = result.replace("\\,", " ").replace("\\;", " ").replace("\\!", "")
    result = result.replace("\\{", "{").replace("\\}", "}")
    result = result.replace("\\left", "").replace("\\right", "")
    result = result.replace("&", " ").replace("\\\\", "\n")
    result = re.sub(r"\s+", " ", result)
    return result.strip()


def _replace_latex_groups(expression: str) -> str:
    """Replace frac/sqrt commands using balanced braces, including nesting."""

    result = expression
    for _ in range(64):
        command_match = re.search(r"\\(?:d?frac|tfrac|sqrt)\b", result)
        if command_match is None:
            break
        command = command_match.group(0)
        cursor = command_match.end()
        while cursor < len(result) and result[cursor].isspace():
            cursor += 1
        first = _balanced_group(result, cursor)
        if first is None:
            # Preserve unsupported/incomplete input rather than silently
            # deleting it; it remains readable as a fallback.
            break
        first_value, after_first = first
        if command.endswith("sqrt"):
            replacement = f"√({_replace_latex_groups(first_value)})"
            end = after_first
        else:
            cursor = after_first
            while cursor < len(result) and result[cursor].isspace():
                cursor += 1
            second = _balanced_group(result, cursor)
            if second is None:
                break
            second_value, end = second
            replacement = (
                f"({_replace_latex_groups(first_value)})/"
                f"({_replace_latex_groups(second_value)})"
            )
        result = result[: command_match.start()] + replacement + result[end:]
    return result


def _balanced_group(text: str, start: int) -> tuple[str, int] | None:
    if start >= len(text) or text[start] != "{":
        return None
    depth = 0
    for index in range(start, len(text)):
        if text[index] == "{" and not _is_escaped(text, index):
            depth += 1
        elif text[index] == "}" and not _is_escaped(text, index):
            depth -= 1
            if depth == 0:
                return text[start + 1 : index], index + 1
    return None


def _latex_to_html(expression: str) -> str:
    """Format common LaTeX structures using QTextDocument's safe HTML subset."""

    rendered = _latex_to_readable_math(expression)
    escaped = html.escape(rendered)
    escaped = re.sub(r"\^([A-Za-z0-9+\-]+)", r"<sup>\1</sup>", escaped)
    escaped = re.sub(r"_([A-Za-z0-9+\-]+)", r"<sub>\1</sub>", escaped)
    return escaped


def _default_ai_service() -> AiSettingsService:
    return AiSettingsService(app_settings.data_dir / "ai_settings.json")


class ChatWorker(QObject):
    """Execute one streaming completion in a worker thread."""

    delta = Signal(str)
    finished = Signal(object)
    failed = Signal(object)
    cancelled = Signal()

    def __init__(
        self,
        service: ChatService | Any,
        messages: Sequence[ChatMessage],
        cancel_event: threading.Event,
        *,
        tools: Sequence[dict[str, Any]] | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._service = service
        self._messages = list(messages)
        self._cancel_event = cancel_event
        self._tools = list(tools or ())

    @Slot()
    def run(self) -> None:
        try:
            complete_response = getattr(self._service, "complete_response", None)
            if callable(complete_response) and self._tools:
                response = complete_response(
                    self._messages,
                    tools=self._tools,
                    on_delta=self.delta.emit,
                    cancel_event=self._cancel_event,
                )
            else:
                complete = self._service.complete
                try:
                    content = complete(
                        self._messages,
                        on_delta=self.delta.emit,
                        cancel_event=self._cancel_event,
                    )
                except TypeError:
                    content = complete(self._messages)
                response = ChatResponse(str(content or ""))
            if self._cancel_event.is_set():
                self.cancelled.emit()
            else:
                self.finished.emit(response)
        except CancelledError:
            self.cancelled.emit()
        except Exception as exc:  # noqa: BLE001 - forwarded to the UI safely
            if self._cancel_event.is_set():
                self.cancelled.emit()
            else:
                self.failed.emit(exc)


class ChatDialog(PomodoroDialog):
    """A compact, transparent chat surface with streaming output."""

    settings_requested = Signal()
    message_sent = Signal(str)
    response_received = Signal(str)
    generation_started = Signal()
    generation_finished = Signal()
    tool_executed = Signal(str, bool)

    def __init__(
        self,
        chat_service: ChatService | QWidget | None = None,
        parent: QWidget | None = None,
        *,
        service: ChatService | None = None,
        settings_service: AiSettingsService | None = None,
        client: Any | None = None,
        chat_client: Any | None = None,
        pet_name: str = "小红马",
        tool_executor: Callable[[ToolCall], ToolResult] | None = None,
    ) -> None:
        if isinstance(chat_service, QWidget) and parent is None:
            parent = chat_service
            chat_service = None
        if service is not None:
            chat_service = service
        if chat_client is not None:
            client = chat_client
        if chat_service is not None and hasattr(chat_service, "chat") and not hasattr(
            chat_service, "complete"
        ):
            actual_settings = settings_service or _default_ai_service()
            chat_service = ChatService(actual_settings, cast(Any, chat_service))
        if chat_service is None:
            actual_settings = settings_service or _default_ai_service()
            actual_client = client or OpenAICompatibleClient()
            chat_service = ChatService(actual_settings, actual_client)

        self.pet_name = pet_name.strip()[:20] or "小红马"
        super().__init__(parent, title=f"和{self.pet_name}聊天", minimum_width=500)
        self.setStyleSheet(CHAT_STYLE)
        self.chat_service: ChatService | Any = chat_service
        self.service = self.chat_service
        self._history: list[ChatMessage] = []
        self._assistant_buffer = ""
        self._thread: QThread | None = None
        self._worker: ChatWorker | None = None
        self._cancel_event: threading.Event | None = None
        self._is_generating = False
        self._closing = False
        self._tool_executor = tool_executor
        self._pending_messages: list[ChatMessage] = []
        self._pending_tool_calls: tuple[ToolCall, ...] = ()
        self._tool_flow_cancelled = False
        self._tool_rounds = 0
        self._max_tool_rounds = 4

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 22, 20)
        root.setSpacing(13)
        root.addWidget(
            self.hero(
                "chat",
                "CLOUD CHAT",
                f"和{self.pet_name}聊聊",
                "使用你在 AI 设置中选择的云端模型。对话内容只在发送时上传。",
            )
        )

        toolbar_card = QFrame()
        toolbar_card.setObjectName("chatCard")
        toolbar = QHBoxLayout(toolbar_card)
        toolbar.setContentsMargins(10, 8, 10, 8)
        toolbar.setSpacing(8)
        self.model_status_label = _label("正在读取连接状态…", "chatStatus")
        self.status_label = self.model_status_label
        toolbar.addWidget(self.model_status_label, 1)
        self.settings_button = QPushButton("⚙")
        self.settings_button.setObjectName("chatSettingsButton")
        self.settings_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_button.setToolTip("打开设置")
        self.settings_button.clicked.connect(self._request_settings)
        toolbar.addWidget(self.settings_button)
        root.addWidget(toolbar_card)

        message_card = QFrame()
        message_card.setObjectName("chatCard")
        message_layout = QVBoxLayout(message_card)
        message_layout.setContentsMargins(10, 10, 10, 10)
        self.messages_view = QTextBrowser()
        self.chat_view = self.messages_view
        self.messages_view.setObjectName("messagesView")
        self.messages_view.setOpenExternalLinks(False)
        self.messages_view.setReadOnly(True)
        self.messages_view.setMinimumHeight(230)
        self.messages_view.setMaximumHeight(390)
        message_layout.addWidget(self.messages_view)
        root.addWidget(message_card)

        input_card = QFrame()
        input_card.setObjectName("chatCard")
        input_layout = QVBoxLayout(input_card)
        input_layout.setContentsMargins(10, 10, 10, 10)
        input_layout.setSpacing(8)
        self.input = QPlainTextEdit()
        self.input_edit = self.input
        self.message_input = self.input
        self.input_box = self.input
        self.input.setObjectName("chatInput")
        self.input.setPlaceholderText("输入消息，按 Ctrl+Enter 发送…")
        self.input.setMaximumHeight(92)
        self.input.setTabChangesFocus(False)
        self.input.installEventFilter(self)
        input_layout.addWidget(self.input)

        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        self.helper_label = _label(
            "可打开番茄钟、便签和待办；写入或启动前会请求确认。", "helperText"
        )
        action_row.addWidget(self.helper_label, 1)
        self.send_button = _button("发送", "chatActionButton")
        self.send_button.setProperty("state", "send")
        self.send_button.clicked.connect(self._trigger_chat_action)
        action_row.addWidget(self.send_button)
        input_layout.addLayout(action_row)
        root.addWidget(input_card)

        self.send_button_widget = self.send_button
        self.send_button_control = self.send_button
        # Compatibility aliases: callers that used the former separate stop
        # control now receive the same stateful action button.
        self.stop_button = self.send_button
        self.stop_button_widget = self.send_button
        self.stop_button_control = self.send_button

        self._render_history()
        self.refresh_connection_status()

    @property
    def history(self) -> list[ChatMessage]:
        return list(self._history)

    @property
    def messages(self) -> list[ChatMessage]:
        """Compatibility alias for callers that use ``messages``."""

        return self.history

    def set_pet_name(self, name: str) -> None:
        normalized = name.strip()[:20]
        if not normalized or normalized == self.pet_name:
            return
        self.pet_name = normalized
        self.setWindowTitle(f"和{normalized}聊天")
        self._render_history()

    def refresh_connection_status(self) -> None:
        try:
            values, key = self._current_settings_and_key()
            if not values.enabled:
                self._set_status("AI 未启用，请先打开 AI 设置。", error=True)
            elif not key:
                self._set_status("AI 已启用，但还没有 API Key。", error=True)
            else:
                provider = values.provider or "OpenAI-compatible"
                self._set_status(f"{provider} · {values.model}", success=True)
        except Exception as exc:  # noqa: BLE001 - status must never break UI
            self._set_status(str(exc) or "无法读取 AI 设置", error=True)

    def send_message(self) -> None:
        if self._thread is not None and self._thread.isRunning():
            return
        text = self.input.toPlainText().strip()
        if not text:
            self.input.setFocus()
            return
        if len(text) > 4000:
            self._set_status("单条消息最多 4000 个字符。", error=True)
            return
        if not self._ready_for_chat():
            self._request_settings()
            return

        user_message = ChatMessage("user", text)
        self._history.append(user_message)
        self.message_sent.emit(text)
        self.input.clear()
        self._assistant_buffer = ""
        self._render_history()

        self._pending_messages = self._bounded_history()
        if self._tool_executor is not None:
            self._pending_messages.insert(0, ChatMessage("system", INTERNAL_TOOLS_SYSTEM_PROMPT))
        self._tool_rounds = 0
        self._tool_flow_cancelled = False
        self._start_worker(self._pending_messages)

    def _start_worker(self, messages: Sequence[ChatMessage]) -> None:
        cancel_event = threading.Event()
        enabled_tools = tool_definitions() if self._tool_executor is not None else ()
        worker = ChatWorker(
            self.chat_service,
            messages,
            cancel_event,
            tools=enabled_tools,
        )
        thread = QThread(self)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.delta.connect(self._on_delta)
        worker.finished.connect(self._on_finished)
        worker.failed.connect(self._on_failed)
        worker.cancelled.connect(self._on_cancelled)
        for signal in (worker.finished, worker.failed, worker.cancelled):
            signal.connect(thread.quit)
            signal.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._thread_finished)
        self._thread = thread
        self._worker = worker
        self._cancel_event = cancel_event
        self._set_generating(True)
        self.generation_started.emit()
        thread.start()

    # Common aliases used by host code and tests.
    send = send_message

    def _trigger_chat_action(self) -> None:
        if self._is_generating:
            self.stop_generation()
        else:
            self.send_message()

    def stop_generation(self) -> None:
        self._tool_flow_cancelled = True
        self._pending_tool_calls = ()
        if self._cancel_event is not None:
            self._cancel_event.set()
            cancel = getattr(self.chat_service, "cancel", None)
            if callable(cancel):
                cancel()
            self._set_status("正在停止生成…")
            self.send_button.setEnabled(False)

    stop = stop_generation

    def clear_chat(self) -> None:
        if self._thread is not None and self._thread.isRunning():
            return
        self._history.clear()
        self._assistant_buffer = ""
        self._render_history()
        self.refresh_connection_status()

    def _ready_for_chat(self) -> bool:
        try:
            values, key = self._current_settings_and_key()
        except Exception as exc:  # noqa: BLE001
            self._set_status(str(exc) or "无法读取 AI 设置", error=True)
            return False
        if not values.enabled:
            self._set_status("请先在 AI 设置中启用聊天。", error=True)
            return False
        if not key:
            self._set_status("请先在 AI 设置中填写 API Key。", error=True)
            return False
        return True

    def _current_settings_and_key(self) -> tuple[AiSettings, str | None]:
        values: AiSettings = self.chat_service.settings()
        settings_service = getattr(self.chat_service, "settings_service", None)
        key = settings_service.get_api_key() if settings_service is not None else None
        return values, key

    def _bounded_history(self) -> list[ChatMessage]:
        # Keep the request predictable and avoid silently growing costs.  The
        # current user turn is always retained; older turns are dropped first.
        selected: list[ChatMessage] = []
        total = 0
        for message in reversed(self._history):
            size = len(message.content)
            if selected and total + size > 12_000:
                break
            selected.append(message)
            total += size
        return list(reversed(selected))

    @Slot(str)
    def _on_delta(self, delta: str) -> None:
        self._assistant_buffer += delta
        self._render_history()

    @Slot(object)
    def _on_finished(self, response: object) -> None:
        parsed = response if isinstance(response, ChatResponse) else ChatResponse(str(response or ""))
        if parsed.content and not self._assistant_buffer:
            self._assistant_buffer = parsed.content
        if parsed.tool_calls:
            if self._assistant_buffer:
                self._history.append(ChatMessage("assistant", self._assistant_buffer))
                self.response_received.emit(self._assistant_buffer)
            self._assistant_buffer = ""
            self._render_history()
            self._pending_messages.append(
                ChatMessage("assistant", parsed.content, tool_calls=parsed.tool_calls)
            )
            self._set_status("AI 请求使用桌面宠物功能…")
            self._pending_tool_calls = parsed.tool_calls
            return
        if self._assistant_buffer:
            self._history.append(ChatMessage("assistant", self._assistant_buffer))
            self.response_received.emit(self._assistant_buffer)
        self._assistant_buffer = ""
        self._render_history()
        self._set_generating(False)
        self.refresh_connection_status()
        self.generation_finished.emit()

    def _handle_tool_calls(self, calls: Sequence[ToolCall]) -> None:
        if self._closing or self._tool_flow_cancelled:
            self._finish_cancelled_tool_flow()
            return
        if self._tool_rounds >= self._max_tool_rounds:
            self._fail_tool_flow("AI 连续调用内部功能次数过多，本次操作已停止。")
            return
        self._tool_rounds += 1
        for raw_call in calls:
            try:
                call = validate_tool_call(raw_call)
                spec = tool_spec(call.name)
                if spec is None:
                    raise ValueError(f"不支持的内部功能：{call.name}")
                if spec.requires_confirmation and not self._confirm_tool_call(call):
                    result = ToolResult(False, "用户取消了这项操作")
                else:
                    result = self._execute_tool_call(call)
            except Exception as exc:  # noqa: BLE001 - model input and app boundary
                result = ToolResult(False, str(exc) or "内部功能执行失败")
            self._pending_messages.append(
                ChatMessage("tool", result.to_content(), tool_call_id=raw_call.id)
            )
            self.tool_executed.emit(raw_call.name, result.ok)
        if self._closing or self._tool_flow_cancelled:
            self._finish_cancelled_tool_flow()
            return
        self._assistant_buffer = ""
        self._set_status("操作结果已返回给 AI，正在生成回复…")
        self._start_worker(self._pending_messages)

    def _execute_tool_call(self, call: ToolCall) -> ToolResult:
        if self._tool_executor is None:
            return ToolResult(False, "应用没有提供内部功能执行器")
        result = self._tool_executor(call)
        if not isinstance(result, ToolResult):
            raise TypeError("内部功能返回了无效结果")
        return result

    def _confirm_tool_call(self, call: ToolCall) -> bool:
        title, detail = describe_tool_call(call)
        dialog = PomodoroPromptDialog(
            self,
            window_title="确认 AI 操作",
            icon="warning",
            eyebrow="AI ACTION",
            title=f"允许 AI {title}吗？",
            message="确认后才会修改本地数据或启动计时。",
            detail=detail,
            primary_text="允许",
            secondary_text="取消",
        )
        position_dialog_near(dialog, self)
        return dialog.exec() == dialog.DialogCode.Accepted

    def _fail_tool_flow(self, message: str) -> None:
        self._set_generating(False)
        self._assistant_buffer = ""
        self._set_status(message, error=True)
        self.generation_finished.emit()

    def _finish_cancelled_tool_flow(self) -> None:
        self._set_generating(False)
        self._assistant_buffer = ""
        self._set_status("已停止生成。")
        self.generation_finished.emit()

    @Slot(object)
    def _on_failed(self, error: object) -> None:
        self._set_generating(False)
        self._assistant_buffer = ""
        self._render_history()
        self._set_status(self._safe_error(error), error=True)
        self.generation_finished.emit()

    @Slot()
    def _on_cancelled(self) -> None:
        self._set_generating(False)
        self._assistant_buffer = ""
        self._render_history()
        self._set_status("已停止生成。")
        self.generation_finished.emit()

    @Slot()
    def _thread_finished(self) -> None:
        self._thread = None
        self._worker = None
        self._cancel_event = None
        if self._pending_tool_calls:
            calls = self._pending_tool_calls
            self._pending_tool_calls = ()
            QTimer.singleShot(0, lambda: self._handle_tool_calls(calls))

    def _set_generating(self, active: bool) -> None:
        self._is_generating = active
        self.input.setEnabled(not active)
        self.send_button.setText("停止" if active else "发送")
        self.send_button.setProperty("state", "stop" if active else "send")
        self.send_button.setEnabled(True)
        self.send_button.style().unpolish(self.send_button)
        self.send_button.style().polish(self.send_button)
        self.send_button.update()
        if active:
            self._set_status("正在连接云端模型…")

    def _set_status(self, text: str, *, success: bool = False, error: bool = False) -> None:
        self.model_status_label.setText(text)
        state = "success" if success else "error" if error else ""
        self.model_status_label.setProperty("state", state)
        self.model_status_label.style().unpolish(self.model_status_label)
        self.model_status_label.style().polish(self.model_status_label)
        self.model_status_label.update()

    def _request_settings(self) -> None:
        self.settings_requested.emit()

    def _render_history(self) -> None:
        if not self._history and not self._assistant_buffer:
            self.messages_view.setHtml(
                '<p style="color:#bfaeaa;">你好！在下方输入消息，我会通过你配置的云端模型回复。</p>'
            )
            return
        blocks: list[str] = []
        for message in self._history:
            blocks.append(self._message_html(message.role, message.content))
        if self._assistant_buffer:
            blocks.append(
                self._message_html(
                    "assistant",
                    self._assistant_buffer,
                    streaming=True,
                )
            )
        self.messages_view.setHtml("<br/>".join(blocks))
        scrollbar = self.messages_view.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def _message_html(self, role: str, content: str, *, streaming: bool = False) -> str:
        label = "你" if role == "user" else self.pet_name
        color = "#ff8069" if role == "user" else "#74d3b5"
        safe = _render_message_content(
            content,
            render_rich_math=role != "user",
            streaming=streaming,
        )
        return f'<div><b style="color:{color};">{label}</b><br/>{safe}</div>'

    @staticmethod
    def _safe_error(error: object) -> str:
        text = str(error).strip()
        return text or "请求失败，请检查 AI 设置和网络连接。"

    def eventFilter(self, watched: QObject, event: Any) -> bool:
        if watched is self.input and event.type() == QEvent.Type.KeyPress:
            modifiers = event.modifiers()
            if (
                event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and modifiers & Qt.KeyboardModifier.ControlModifier
            ):
                self.send_message()
                return True
        return super().eventFilter(watched, event)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._closing = True
        self.stop_generation()
        thread = self._thread
        if thread is not None and thread.isRunning():
            thread.requestInterruption()
            thread.quit()
            thread.wait(250)
        super().closeEvent(event)


AIChatDialog = ChatDialog

__all__ = ["CHAT_STYLE", "AIChatDialog", "ChatDialog", "ChatWorker"]
