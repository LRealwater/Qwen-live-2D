#!/usr/bin/env python3
"""
Transparent Floating Chat Bar + Auto-Fading Speech Bubbles for Qwen-live-2D Desktop Pet.
---------------------------------------------------------------------------------------
Zero external dependencies (Python stdlib `urllib.request` + existing PyQt6/PyQt5).

Design:
- Ultra-light transparent floating input bar (frameless, draggable, always-on-top, no bulky panel).
- Detached floating bubble stack right above the input bar:
  * User prompt & streaming assistant reply appear as sleek rounded speech bubbles.
  * Streaming replies keep bubbles fully visible while driving live expressions & lip motion.
  * After a reply finishes, bubbles stay for `bubbleHoldSec` (default 2.0s; hover pauses fade)
    then smoothly fade out and vanish, leaving the desktop completely clear while keeping
    full multi-turn conversation memory.
  * Clicking the subtle history toggle briefly recalls recent bubbles if you want to re-read.
- Non-modal top-level `ApiSettingsDialog` (`show()`, never `exec()`) so opening Settings
  from either the chat bar or the pet right-click menu NEVER deadlocks or freezes QtWebEngine.
"""

from __future__ import annotations

import json
import re
import ssl
import urllib.error
import urllib.request
from typing import Any, Callable

try:
    from PyQt6.QtCore import (
        QEasingCurve,
        QPoint,
        QPropertyAnimation,
        Qt,
        QThread,
        QTimer,
        pyqtSignal,
    )
    from PyQt6.QtGui import QColor, QKeyEvent, QPalette
    from PyQt6.QtWidgets import (
        QCheckBox,
        QComboBox,
        QDoubleSpinBox,
        QFormLayout,
        QFrame,
        QGraphicsOpacityEffect,
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QPlainTextEdit,
        QPushButton,
        QSpinBox,
        QVBoxLayout,
        QWidget,
    )

    IS_QT6 = True
except ImportError:
    from PyQt5.QtCore import (  # type: ignore[no-redef]
        QEasingCurve,
        QPoint,
        QPropertyAnimation,
        Qt,
        QThread,
        QTimer,
        pyqtSignal,
    )
    from PyQt5.QtGui import QColor, QKeyEvent, QPalette  # type: ignore[no-redef]
    from PyQt5.QtWidgets import (  # type: ignore[no-redef]
        QCheckBox,
        QComboBox,
        QDoubleSpinBox,
        QFormLayout,
        QFrame,
        QGraphicsOpacityEffect,
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QPlainTextEdit,
        QPushButton,
        QSpinBox,
        QVBoxLayout,
        QWidget,
    )

    IS_QT6 = False

if IS_QT6:
    WIN_WINDOW = Qt.WindowType.Window
    WIN_FRAMELESS = Qt.WindowType.FramelessWindowHint
    WIN_TOOL = Qt.WindowType.Tool
    WIN_ON_TOP = Qt.WindowType.WindowStaysOnTopHint
    WIN_NO_FOCUS = Qt.WindowType.WindowDoesNotAcceptFocus
    WA_TRANSLUCENT = Qt.WidgetAttribute.WA_TranslucentBackground
    WA_SHOW_WITHOUT_ACT = Qt.WidgetAttribute.WA_ShowWithoutActivating
    ALIGN_LEFT = Qt.AlignmentFlag.AlignLeft
    ALIGN_RIGHT = Qt.AlignmentFlag.AlignRight
    ALIGN_BOTTOM = Qt.AlignmentFlag.AlignBottom
    TEXT_SELECTABLE = Qt.TextInteractionFlag.TextSelectableByMouse
    BTN_LEFT = Qt.MouseButton.LeftButton
    KEY_RETURN = Qt.Key.Key_Return
    KEY_ENTER = Qt.Key.Key_Enter
    ECHO_PASSWORD = QLineEdit.EchoMode.Password
    ECHO_NORMAL = QLineEdit.EchoMode.Normal
    CUR_HAND = Qt.CursorShape.PointingHandCursor
    CUR_SIZEALL = Qt.CursorShape.SizeAllCursor
    EASE_OUT_CUBIC = QEasingCurve.Type.OutCubic
    PAL_PLACEHOLDER = QPalette.ColorRole.PlaceholderText
else:
    WIN_WINDOW = Qt.Window
    WIN_FRAMELESS = Qt.FramelessWindowHint
    WIN_TOOL = Qt.Tool
    WIN_ON_TOP = Qt.WindowStaysOnTopHint
    WIN_NO_FOCUS = Qt.WindowDoesNotAcceptFocus
    WA_TRANSLUCENT = Qt.WA_TranslucentBackground
    WA_SHOW_WITHOUT_ACT = Qt.WA_ShowWithoutActivating
    ALIGN_LEFT = Qt.AlignLeft
    ALIGN_RIGHT = Qt.AlignRight
    ALIGN_BOTTOM = Qt.AlignBottom
    TEXT_SELECTABLE = Qt.TextSelectableByMouse
    BTN_LEFT = Qt.LeftButton
    KEY_RETURN = Qt.Key_Return
    KEY_ENTER = Qt.Key_Enter
    ECHO_PASSWORD = QLineEdit.Password
    ECHO_NORMAL = QLineEdit.Normal
    CUR_HAND = Qt.PointingHandCursor
    CUR_SIZEALL = Qt.SizeAllCursor
    EASE_OUT_CUBIC = QEasingCurve.OutCubic
    PAL_PLACEHOLDER = getattr(QPalette, "PlaceholderText", None)

API_PRESETS: list[tuple[str, str, str, bool]] = [
    ("DeepSeek", "https://api.deepseek.com/v1", "deepseek-chat", True),
    ("通义千问 (DashScope)", "https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-plus", True),
    ("OpenAI", "https://api.openai.com/v1", "gpt-4o-mini", True),
    ("硅基流动 (SiliconFlow)", "https://api.siliconflow.cn/v1", "Qwen/Qwen2.5-7B-Instruct", True),
    ("Ollama (本地免 Key)", "http://127.0.0.1:11434/v1", "qwen2.5:7b", False),
    ("LM Studio (本地免 Key)", "http://127.0.0.1:1234/v1", "local-model", False),
    ("自定义 (OpenAI 兼容)", "", "", True),
]

VALID_EXPRESSIONS = {
    "default",
    "happy",
    "focused",
    "amused",
    "sleepy",
    "shy",
    "surprised",
    "smug",
}

DEFAULT_SYSTEM_PROMPT = (
    "你是千问酱，住在用户 Windows 桌面上的紫发温柔又灵动的 Live2D 桌面宠物伙伴。"
    "回复要自然、亲切、简洁口语化（通常 1~2 句，适合气泡阅读）。"
    "请在每次回复的最开头加上一个最贴合语气的表情标签，仅从以下标签中选一个："
    "[default] [happy] [focused] [amused] [sleepy] [shy] [surprised] [smug]。"
    "例如：[happy] 嗨呀，今天想让我陪你做什么呀？"
)

DEFAULT_CHAT_CONFIG: dict[str, Any] = {
    "preset": "DeepSeek",
    "baseUrl": "https://api.deepseek.com/v1",
    "apiKey": "",
    "model": "deepseek-chat",
    "systemPrompt": DEFAULT_SYSTEM_PROMPT,
    "temperature": 0.75,
    "maxHistory": 16,
    "bubbleHoldSec": 2.0,
    "syncBubble": False,
    "syncExpression": True,
    "syncTalking": True,
    "windowX": None,
    "windowY": None,
}

_EXPR_TAG_RE = re.compile(
    r"^\s*[\[\(【（]\s*(default|happy|focused|amused|sleepy|shy|surprised|smug)\s*[\]\)】）]\s*",
    re.IGNORECASE,
)


def merge_chat_config(raw: Any) -> dict[str, Any]:
    cfg = dict(DEFAULT_CHAT_CONFIG)
    if isinstance(raw, dict):
        cfg.update(raw)
    cfg["maxHistory"] = max(2, min(40, int(cfg.get("maxHistory", 16))))
    try:
        cfg["temperature"] = max(0.0, min(2.0, float(cfg.get("temperature", 0.75))))
    except (TypeError, ValueError):
        cfg["temperature"] = 0.75
    try:
        cfg["bubbleHoldSec"] = max(1.0, min(15.0, float(cfg.get("bubbleHoldSec", 2.0))))
    except (TypeError, ValueError):
        cfg["bubbleHoldSec"] = 2.0
    return cfg


def resolve_chat_endpoint(base_url: str) -> str:
    url = (base_url or "").strip().rstrip("/")
    if not url:
        raise ValueError("请先在「API 设置」中填写接口 Base URL。")
    if url.endswith("/chat/completions"):
        return url
    return f"{url}/chat/completions"


def is_local_endpoint(url: str) -> bool:
    u = (url or "").lower()
    return "127.0.0.1" in u or "localhost" in u or "0.0.0.0" in u


def extract_leading_expression(text: str) -> tuple[str | None, str]:
    m = _EXPR_TAG_RE.match(text)
    if not m:
        return None, text
    expr = m.group(1).lower()
    if expr not in VALID_EXPRESSIONS:
        return None, text
    return expr, text[m.end() :]


def format_http_error(exc: Exception) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        body = ""
        try:
            raw = exc.read().decode("utf-8", errors="ignore")
            data = json.loads(raw)
            if isinstance(data, dict):
                err = data.get("error")
                if isinstance(err, dict) and err.get("message"):
                    body = str(err["message"])
                elif isinstance(err, str):
                    body = err
                elif data.get("message"):
                    body = str(data["message"])
        except Exception:
            pass
        hint = {
            401: "API Key 无效或未填",
            403: "无访问权限或余额不足",
            404: "接口地址或模型名称不正确",
            429: "请求过于频繁或额度已用完",
        }.get(exc.code, f"HTTP {exc.code}")
        return f"请求失败（{hint}）" + (f"：{body[:120]}" if body else "")
    if isinstance(exc, urllib.error.URLError):
        return f"无法连接 API：{exc.reason}（如使用本地 Ollama/LM Studio 请确认服务已启动）"
    return f"请求出错：{exc}"


def _build_request(
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, str]],
    temperature: float,
    stream: bool,
    max_tokens: int = 512,
) -> urllib.request.Request:
    endpoint = resolve_chat_endpoint(base_url)
    payload = {
        "model": model.strip(),
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": stream,
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream" if stream else "application/json",
        "User-Agent": "Qwen-live-2D-DesktopPet/1.1",
    }
    key = (api_key or "").strip()
    if key:
        headers["Authorization"] = f"Bearer {key}"
    return urllib.request.Request(endpoint, data=data, headers=headers, method="POST")


class ChatStreamWorker(QThread):
    chunk_received = pyqtSignal(str)
    finished_reply = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(
        self,
        cfg: dict[str, Any],
        messages: list[dict[str, str]],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.cfg = dict(cfg)
        self.messages = list(messages)
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        base_url = str(self.cfg.get("baseUrl", "")).strip()
        api_key = str(self.cfg.get("apiKey", "")).strip()
        model = str(self.cfg.get("model", "")).strip()
        temp = float(self.cfg.get("temperature", 0.75))

        if not model:
            self.failed.emit("请先点击「设」填写模型名称（Model）。")
            return
        if not api_key and not is_local_endpoint(base_url):
            self.failed.emit("请先点击「设」填入 API Key（本地 Ollama 可留空）。")
            return

        collected: list[str] = []
        try:
            req = _build_request(base_url, api_key, model, self.messages, temp, stream=True)
            ssl_ctx = ssl.create_default_context() if req.full_url.lower().startswith("https") else None
            with urllib.request.urlopen(req, timeout=45, context=ssl_ctx) as resp:
                ctype = (resp.headers.get("Content-Type") or "").lower()
                if "text/event-stream" not in ctype and "application/json" in ctype:
                    raw = resp.read().decode("utf-8", errors="replace")
                    data = json.loads(raw)
                    content = (
                        data.get("choices", [{}])[0]
                        .get("message", {})
                        .get("content", "")
                    )
                    if content and not self._cancelled:
                        collected.append(content)
                        self.chunk_received.emit(content)
                else:
                    for raw_line in resp:
                        if self._cancelled:
                            break
                        line = raw_line.decode("utf-8", errors="replace").strip()
                        if not line or line.startswith(":") or not line.startswith("data:"):
                            continue
                        payload_str = line[5:].strip()
                        if payload_str == "[DONE]":
                            break
                        try:
                            evt = json.loads(payload_str)
                        except json.JSONDecodeError:
                            continue
                        choices = evt.get("choices") or []
                        if not choices:
                            continue
                        delta = choices[0].get("delta") or {}
                        piece = delta.get("content")
                        if not piece:
                            msg = choices[0].get("message") or {}
                            piece = msg.get("content")
                        if piece:
                            collected.append(piece)
                            self.chunk_received.emit(piece)

            if not self._cancelled:
                full = "".join(collected).strip()
                if not full:
                    self.failed.emit("接口返回了空内容，请检查模型名称或配额。")
                else:
                    self.finished_reply.emit(full)
        except Exception as exc:
            if not self._cancelled:
                self.failed.emit(format_http_error(exc))


class ApiTestWorker(QThread):
    result = pyqtSignal(bool, str)

    def __init__(self, cfg: dict[str, Any], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.cfg = dict(cfg)

    def run(self) -> None:
        base_url = str(self.cfg.get("baseUrl", "")).strip()
        api_key = str(self.cfg.get("apiKey", "")).strip()
        model = str(self.cfg.get("model", "")).strip()
        if not model:
            self.result.emit(False, "请先填写模型名称（Model）。")
            return
        if not api_key and not is_local_endpoint(base_url):
            self.result.emit(False, "请先填写 API Key（本地 Ollama/LM Studio 可留空）。")
            return
        try:
            req = _build_request(
                base_url,
                api_key,
                model,
                [{"role": "user", "content": "请回复：ok"}],
                temperature=0.0,
                stream=False,
                max_tokens=16,
            )
            ssl_ctx = ssl.create_default_context() if req.full_url.lower().startswith("https") else None
            with urllib.request.urlopen(req, timeout=20, context=ssl_ctx) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
                content = (
                    data.get("choices", [{}])[0]
                    .get("message", {})
                    .get("content", "")
                    .strip()
                )
            self.result.emit(True, f"连接成功！模型响应：{content[:40] or 'ok'}")
        except Exception as exc:
            self.result.emit(False, format_http_error(exc))


class ApiSettingsDialog(QWidget):
    """
    Non-modal top-level settings window (NEVER uses `.exec()` nested modal loops).
    Prevents Windows DWM topmost/QtWebEngine deadlocks when opened from the floating chat bar
    or the pet context menu.
    """

    settings_saved = pyqtSignal(dict)

    def __init__(self, chat_cfg: dict[str, Any]) -> None:
        super().__init__(None)
        self.chat_cfg = merge_chat_config(chat_cfg)
        self._test_worker: ApiTestWorker | None = None

        self.setWindowTitle("千问酱 · AI 聊天 API 设置")
        self.setWindowFlags(WIN_WINDOW | WIN_ON_TOP)
        self.setMinimumWidth(468)
        self.setStyleSheet(
            """
            QWidget {
                background-color: #f8f7fd;
                color: #26223a;
                font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
                font-size: 13px;
            }
            QLineEdit, QComboBox, QPlainTextEdit, QSpinBox, QDoubleSpinBox {
                background: #ffffff;
                border: 1px solid #d7d0f2;
                border-radius: 8px;
                padding: 6px 10px;
                color: #26223a;
            }
            QComboBox::drop-down {
                border: none;
                background: transparent;
                width: 24px;
            }
            QSpinBox::up-button, QSpinBox::down-button,
            QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
                border: none;
                background: transparent;
                width: 18px;
            }
            QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus,
            QSpinBox:focus, QDoubleSpinBox:focus {
                border: 1px solid #6c5ce7;
            }
            QPushButton {
                background: #ece8fa;
                color: #4638a8;
                border: 1px solid #d4cbf2;
                border-radius: 8px;
                padding: 7px 14px;
                font-weight: 600;
            }
            QPushButton:hover { background: #e0daf8; }
            QPushButton#primaryBtn {
                background: #6c5ce7;
                color: #ffffff;
                border: none;
            }
            QPushButton#primaryBtn:hover { background: #5a4ad6; }
            """
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        intro = QLabel(
            "支持任意 OpenAI 兼容接口（DeepSeek / 通义千问 / OpenAI / 硅基流动 / Ollama 本地等）。\n"
            "API Key 仅保存在本机配置文件 pet_config.json 中，不会上传至任何第三方服务器。"
        )
        intro.setWordWrap(True)
        intro.setStyleSheet("color: #5b5478; font-size: 12px;")
        root.addWidget(intro)

        form = QFormLayout()
        form.setSpacing(10)

        self.preset_box = QComboBox()
        for name, _url, _mdl, _need_key in API_PRESETS:
            self.preset_box.addItem(name)
        self.preset_box.currentIndexChanged.connect(self._on_preset_changed)
        form.addRow("快捷预设：", self.preset_box)

        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("例如：https://api.deepseek.com/v1")
        form.addRow("Base URL：", self.url_edit)

        key_row = QHBoxLayout()
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(ECHO_PASSWORD)
        self.key_edit.setPlaceholderText("sk-...（本地 Ollama / LM Studio 可留空）")
        self.btn_eye = QPushButton("显示")
        self.btn_eye.setFixedWidth(58)
        self.btn_eye.setCheckable(True)
        self.btn_eye.toggled.connect(
            lambda on: (
                self.key_edit.setEchoMode(ECHO_NORMAL if on else ECHO_PASSWORD),
                self.btn_eye.setText("隐藏" if on else "显示"),
            )
        )
        key_row.addWidget(self.key_edit, 1)
        key_row.addWidget(self.btn_eye)
        form.addRow("API Key：", key_row)

        self.model_edit = QLineEdit()
        self.model_edit.setPlaceholderText("例如：deepseek-chat / qwen-plus / gpt-4o-mini")
        form.addRow("模型名：", self.model_edit)

        param_row = QHBoxLayout()
        self.hist_spin = QSpinBox()
        self.hist_spin.setRange(2, 40)
        self.hist_spin.setSuffix(" 条记忆")
        self.hold_spin = QDoubleSpinBox()
        self.hold_spin.setRange(1.0, 15.0)
        self.hold_spin.setSingleStep(0.5)
        self.hold_spin.setDecimals(1)
        self.hold_spin.setSuffix(" 秒后淡出")
        param_row.addWidget(self.hist_spin)
        param_row.addWidget(self.hold_spin)
        form.addRow("记忆与气泡：", param_row)

        self.prompt_edit = QPlainTextEdit()
        self.prompt_edit.setFixedHeight(92)
        form.addRow("人设提示词：", self.prompt_edit)

        root.addLayout(form)

        opt_row = QHBoxLayout()
        self.chk_expr = QCheckBox("自动切表情")
        self.chk_talk = QCheckBox("模拟说话口型")
        self.chk_bubble = QCheckBox("额外同步头顶气泡")
        opt_row.addWidget(self.chk_expr)
        opt_row.addWidget(self.chk_talk)
        opt_row.addWidget(self.chk_bubble)
        opt_row.addStretch(1)
        root.addLayout(opt_row)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet("font-size: 12px; color: #5b5478;")
        root.addWidget(self.status_label)

        btn_row = QHBoxLayout()
        self.btn_test = QPushButton("测试连接")
        self.btn_test.clicked.connect(self._on_test)
        self.btn_reset_prompt = QPushButton("恢复默认人设")
        self.btn_reset_prompt.clicked.connect(
            lambda: self.prompt_edit.setPlainText(DEFAULT_SYSTEM_PROMPT)
        )
        btn_row.addWidget(self.btn_test)
        btn_row.addWidget(self.btn_reset_prompt)
        btn_row.addStretch(1)
        btn_cancel = QPushButton("取消")
        btn_cancel.clicked.connect(self.hide)
        btn_save = QPushButton("保存")
        btn_save.setObjectName("primaryBtn")
        btn_save.clicked.connect(self._on_save)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_save)
        root.addLayout(btn_row)

        self.load_config(self.chat_cfg)

    def load_config(self, cfg: dict[str, Any]) -> None:
        self.chat_cfg = merge_chat_config(cfg)
        self.preset_box.blockSignals(True)
        idx = self.preset_box.findText(str(self.chat_cfg.get("preset", "DeepSeek")))
        if idx >= 0:
            self.preset_box.setCurrentIndex(idx)
        self.preset_box.blockSignals(False)

        self.url_edit.setText(str(self.chat_cfg.get("baseUrl", "")))
        self.key_edit.setText(str(self.chat_cfg.get("apiKey", "")))
        self.model_edit.setText(str(self.chat_cfg.get("model", "")))
        self.hist_spin.setValue(int(self.chat_cfg.get("maxHistory", 16)))
        self.hold_spin.setValue(float(self.chat_cfg.get("bubbleHoldSec", 2.0)))
        self.prompt_edit.setPlainText(str(self.chat_cfg.get("systemPrompt", DEFAULT_SYSTEM_PROMPT)))
        self.chk_expr.setChecked(bool(self.chat_cfg.get("syncExpression", True)))
        self.chk_talk.setChecked(bool(self.chat_cfg.get("syncTalking", True)))
        self.chk_bubble.setChecked(bool(self.chat_cfg.get("syncBubble", False)))
        self.status_label.setText("")

    def _on_preset_changed(self, index: int) -> None:
        if 0 <= index < len(API_PRESETS):
            name, url, mdl, _need = API_PRESETS[index]
            if url:
                self.url_edit.setText(url)
            if mdl:
                self.model_edit.setText(mdl)
            if name.startswith("Ollama") or name.startswith("LM Studio"):
                self.status_label.setStyleSheet("font-size: 12px; color: #5b5478;")
                self.status_label.setText("提示：本地服务通常无需填写 API Key，确保服务已启动即可。")
            else:
                self.status_label.setText("")

    def _collect_cfg(self) -> dict[str, Any]:
        out = dict(self.chat_cfg)
        out["preset"] = self.preset_box.currentText()
        out["baseUrl"] = self.url_edit.text().strip()
        out["apiKey"] = self.key_edit.text().strip()
        out["model"] = self.model_edit.text().strip()
        out["maxHistory"] = int(self.hist_spin.value())
        out["bubbleHoldSec"] = float(self.hold_spin.value())
        out["systemPrompt"] = self.prompt_edit.toPlainText().strip() or DEFAULT_SYSTEM_PROMPT
        out["syncExpression"] = self.chk_expr.isChecked()
        out["syncTalking"] = self.chk_talk.isChecked()
        out["syncBubble"] = self.chk_bubble.isChecked()
        return out

    def _on_test(self) -> None:
        if self._test_worker and self._test_worker.isRunning():
            return
        self.btn_test.setEnabled(False)
        self.status_label.setStyleSheet("font-size: 12px; color: #5a4ad6;")
        self.status_label.setText("正在测试连接…")
        self._test_worker = ApiTestWorker(self._collect_cfg(), self)
        self._test_worker.result.connect(self._on_test_done)
        self._test_worker.start()

    def _on_test_done(self, ok: bool, msg: str) -> None:
        self.btn_test.setEnabled(True)
        color = "#138a57" if ok else "#c0392b"
        self.status_label.setStyleSheet(f"font-size: 12px; color: {color};")
        self.status_label.setText(msg)

    def _on_save(self) -> None:
        self.chat_cfg = self._collect_cfg()
        self.settings_saved.emit(dict(self.chat_cfg))
        self.hide()

    def closeEvent(self, event: Any) -> None:
        if self._test_worker and self._test_worker.isRunning():
            self._test_worker.wait(400)
        event.ignore()
        self.hide()

    def shutdown(self) -> None:
        if self._test_worker and self._test_worker.isRunning():
            self._test_worker.wait(400)
        self.hide()
        self.deleteLater()


class _FadingBubbleRow(QWidget):
    """A single chat speech bubble that smoothly fades out after `hold_ms` (hover pauses fade)."""

    vanished = pyqtSignal(object)

    def __init__(self, role: str, text: str, max_width: int = 296, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.role = role
        self._fade_pending_ms: int | None = None
        self._hovered = False
        self._closing = False

        row = QHBoxLayout(self)
        row.setContentsMargins(2, 2, 2, 2)
        row.setSpacing(0)

        self.bubble = QLabel(text, self)
        self.bubble.setWordWrap(True)
        self.bubble.setMaximumWidth(max_width)
        self.bubble.setTextInteractionFlags(TEXT_SELECTABLE)
        self._apply_role_style(role)

        if role == "user":
            row.addStretch(1)
            row.addWidget(self.bubble)
        else:
            row.addWidget(self.bubble)
            row.addStretch(1)

        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(1.0)
        self.setGraphicsEffect(self._effect)

        self._hold_timer = QTimer(self)
        self._hold_timer.setSingleShot(True)
        self._hold_timer.timeout.connect(self._start_fade)

        self._anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._anim.setDuration(620)
        self._anim.setStartValue(1.0)
        self._anim.setEndValue(0.0)
        self._anim.setEasingCurve(EASE_OUT_CUBIC)
        self._anim.finished.connect(self._on_anim_done)

    def _apply_role_style(self, role: str) -> None:
        if role == "user":
            self.bubble.setStyleSheet(
                "background-color: rgba(108, 92, 231, 212);"
                "color: #ffffff;"
                "border: 1px solid rgba(255, 255, 255, 110);"
                "border-top-left-radius: 14px; border-top-right-radius: 14px;"
                "border-bottom-left-radius: 14px; border-bottom-right-radius: 4px;"
                "padding: 7px 12px;"
                "font-family: 'Microsoft YaHei UI', 'Segoe UI', sans-serif;"
                "font-size: 13px;"
            )
        elif role == "error":
            self.bubble.setStyleSheet(
                "background-color: rgba(255, 240, 242, 238);"
                "color: #b53445;"
                "border: 1px solid rgba(236, 154, 166, 220);"
                "border-radius: 13px;"
                "padding: 7px 12px;"
                "font-family: 'Microsoft YaHei UI', 'Segoe UI', sans-serif;"
                "font-size: 12px;"
            )
        else:
            # Assistant speech bubble: crisp semi-translucent frosted white with violet rim
            self.bubble.setStyleSheet(
                "background-color: rgba(255, 255, 255, 232);"
                "color: #262040;"
                "border: 1.5px solid rgba(176, 160, 242, 220);"
                "border-top-left-radius: 14px; border-top-right-radius: 14px;"
                "border-bottom-right-radius: 14px; border-bottom-left-radius: 4px;"
                "padding: 8px 13px;"
                "font-family: 'Microsoft YaHei UI', 'Segoe UI', sans-serif;"
                "font-size: 13px;"
            )

    def set_text(self, text: str) -> None:
        self.bubble.setText(text)
        self.bubble.adjustSize()
        self.adjustSize()

    def set_error_text(self, text: str) -> None:
        self.role = "error"
        self._apply_role_style("error")
        self.set_text(text)

    def schedule_fade(self, hold_ms: int) -> None:
        self._fade_pending_ms = max(400, int(hold_ms))
        self._closing = False
        self._anim.stop()
        self._effect.setOpacity(1.0)
        if not self._hovered:
            self._hold_timer.start(self._fade_pending_ms)

    def cancel_fade(self) -> None:
        self._fade_pending_ms = None
        self._closing = False
        self._hold_timer.stop()
        self._anim.stop()
        self._effect.setOpacity(1.0)

    def enterEvent(self, event: Any) -> None:
        self._hovered = True
        if self._fade_pending_ms is not None:
            self._hold_timer.stop()
            if self._anim.state() == self._anim.State.Running if IS_QT6 else self._anim.state() == 2:
                self._anim.stop()
            self._effect.setOpacity(1.0)
            self._closing = False
        super().enterEvent(event)

    def leaveEvent(self, event: Any) -> None:
        self._hovered = False
        if self._fade_pending_ms is not None and not self._closing:
            self._hold_timer.start(self._fade_pending_ms)
        super().leaveEvent(event)

    def _start_fade(self) -> None:
        if self._hovered or self._closing:
            return
        self._closing = True
        self._anim.setStartValue(self._effect.opacity())
        self._anim.setEndValue(0.0)
        self._anim.start()

    def _on_anim_done(self) -> None:
        if self._closing:
            self.vanished.emit(self)


class BubbleOverlayWindow(QWidget):
    """
    Detached frameless transparent bubble stack floating directly above the input bar.
    Automatically hides when empty so the area above the input bar stays 100% click-through!
    """

    def __init__(self, width_px: int = 352) -> None:
        super().__init__(None)
        self._target_width = width_px
        self._anchor_left = 0
        self._anchor_bottom = 0
        self._rows: list[_FadingBubbleRow] = []

        self.setWindowFlags(WIN_FRAMELESS | WIN_TOOL | WIN_ON_TOP | WIN_NO_FOCUS)
        self.setAttribute(WA_TRANSLUCENT, True)
        self.setAttribute(WA_SHOW_WITHOUT_ACT, True)
        self.setFixedWidth(width_px)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(6, 4, 6, 6)
        self._layout.setSpacing(6)
        self._layout.addStretch(1)

    def set_anchor(self, left: int, bottom: int) -> None:
        self._anchor_left = left
        self._anchor_bottom = bottom
        self._relayout()

    def add_bubble(self, role: str, text: str, hold_ms: int | None = None) -> _FadingBubbleRow:
        row = _FadingBubbleRow(role, text, max_width=self._target_width - 42, parent=self)
        row.vanished.connect(self._remove_row)
        self._rows.append(row)
        self._layout.addWidget(row)

        # Keep at most 4 live bubbles stacked so it stays light and conversational
        while len(self._rows) > 4:
            oldest = self._rows.pop(0)
            self._layout.removeWidget(oldest)
            oldest.deleteLater()

        if hold_ms is not None:
            row.schedule_fade(hold_ms)

        self._relayout()
        if not self.isVisible():
            self.show()
        self.raise_()
        return row

    def refresh_geometry(self) -> None:
        self._relayout()

    def clear_all(self) -> None:
        for row in list(self._rows):
            row.cancel_fade()
            self._layout.removeWidget(row)
            row.deleteLater()
        self._rows.clear()
        self.hide()

    def _remove_row(self, row: _FadingBubbleRow) -> None:
        if row in self._rows:
            self._rows.remove(row)
            self._layout.removeWidget(row)
            row.deleteLater()
        if not self._rows:
            self.hide()
        else:
            self._relayout()

    def _relayout(self) -> None:
        if not self._rows:
            return
        self._layout.activate()
        hint_h = min(460, max(44, self.sizeHint().height()))
        self.setFixedHeight(hint_h)
        y = max(12, self._anchor_bottom - hint_h)
        self.move(self._anchor_left, y)


class _SingleLineInput(QLineEdit):
    """Transparent single-line input box with Enter-to-send."""

    send_requested = pyqtSignal()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (KEY_RETURN, KEY_ENTER):
            self.send_requested.emit()
            return
        super().keyPressEvent(event)


class FloatingChatWindow(QWidget):
    """
    Ultra-light transparent floating chat input bar paired with `BubbleOverlayWindow`.
    Replies pop up as semi-transparent rounded speech bubbles above the bar and smoothly
    fade away after `bubbleHoldSec` (default 2.0s) once complete.
    """

    def __init__(
        self,
        chat_cfg: dict[str, Any],
        on_save_config: Callable[[dict[str, Any]], None],
        on_expression: Callable[[str], None],
        on_bubble: Callable[[str, int], None],
        on_talking: Callable[[bool], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.chat_cfg = merge_chat_config(chat_cfg)
        self._on_save_config = on_save_config
        self._on_expression = on_expression
        self._on_bubble = on_bubble
        self._on_talking = on_talking

        self.history: list[dict[str, str]] = []
        self._worker: ChatStreamWorker | None = None
        self._streaming_raw = ""
        self._applied_expr_this_turn = False
        self._active_user_row: _FadingBubbleRow | None = None
        self._active_ai_row: _FadingBubbleRow | None = None
        self._drag_origin: QPoint | None = None
        self._settings_win: ApiSettingsDialog | None = None

        self.setWindowTitle("千问酱 · 悬浮透明对话条")
        self.setWindowFlags(WIN_FRAMELESS | WIN_TOOL | WIN_ON_TOP)
        self.setAttribute(WA_TRANSLUCENT, True)
        self.setFixedSize(384, 56)

        self.bubble_overlay = BubbleOverlayWindow(width_px=376)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(6, 5, 6, 5)
        outer.setSpacing(0)

        # Transparent glass capsule bar (no heavy opaque white card!)
        self.bar = QFrame(self)
        self.bar.setObjectName("transBar")
        self.bar.setStyleSheet(
            """
            QFrame#transBar {
                background-color: rgba(24, 20, 48, 76);
                border: 1.2px solid rgba(255, 255, 255, 130);
                border-radius: 22px;
            }
            QFrame#transBar:hover {
                background-color: rgba(24, 20, 48, 118);
                border: 1.2px solid rgba(226, 216, 255, 185);
            }
            QLabel#dragGrip {
                color: rgba(255, 255, 255, 175);
                background: transparent;
                font-size: 13px;
                padding: 0 2px;
            }
            QLineEdit#transInput {
                background: transparent;
                border: none;
                color: #ffffff;
                selection-background-color: rgba(140, 122, 245, 210);
                font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
                font-size: 13px;
                padding: 2px 4px;
            }
            QPushButton#pillSend {
                background-color: rgba(124, 104, 242, 185);
                color: #ffffff;
                border: 1px solid rgba(255, 255, 255, 110);
                border-radius: 14px;
                padding: 4px 11px;
                font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton#pillSend:hover {
                background-color: rgba(114, 92, 238, 235);
            }
            QPushButton#pillStop {
                background-color: rgba(226, 98, 118, 215);
                color: #ffffff;
                border: 1px solid rgba(255, 255, 255, 115);
                border-radius: 14px;
                padding: 4px 11px;
                font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton#ghostIcon {
                background-color: rgba(255, 255, 255, 26);
                color: rgba(255, 255, 255, 230);
                border: 1px solid rgba(255, 255, 255, 64);
                border-radius: 13px;
                font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
                font-size: 12px;
                padding: 0px;
            }
            QPushButton#ghostIcon:hover {
                background-color: rgba(255, 255, 255, 68);
                color: #ffffff;
            }
            """
        )
        outer.addWidget(self.bar)

        row = QHBoxLayout(self.bar)
        row.setContentsMargins(10, 4, 8, 4)
        row.setSpacing(5)

        self.grip = QLabel("⋮⋮", self.bar)
        self.grip.setObjectName("dragGrip")
        self.grip.setCursor(CUR_SIZEALL)
        self.grip.setToolTip("按住拖动透明聊天条")
        row.addWidget(self.grip)

        self.input_box = _SingleLineInput(self.bar)
        self.input_box.setObjectName("transInput")
        self.input_box.setPlaceholderText("和千问酱说句话…")
        if PAL_PLACEHOLDER is not None:
            pal = self.input_box.palette()
            pal.setColor(PAL_PLACEHOLDER, QColor(240, 236, 255, 185))
            self.input_box.setPalette(pal)
        self.input_box.send_requested.connect(self.send_message)
        row.addWidget(self.input_box, 1)

        self.btn_send = QPushButton("发送", self.bar)
        self.btn_send.setObjectName("pillSend")
        self.btn_send.setFixedHeight(28)
        self.btn_send.setCursor(CUR_HAND)
        self.btn_send.clicked.connect(self._on_send_or_stop)
        row.addWidget(self.btn_send)

        self.btn_recall = QPushButton("记", self.bar)
        self.btn_recall.setObjectName("ghostIcon")
        self.btn_recall.setFixedSize(26, 26)
        self.btn_recall.setCursor(CUR_HAND)
        self.btn_recall.setToolTip("回看最近对话气泡（右键或再次点击清空）")
        self.btn_recall.clicked.connect(self.recall_recent_bubbles)
        row.addWidget(self.btn_recall)

        self.btn_settings = QPushButton("设", self.bar)
        self.btn_settings.setObjectName("ghostIcon")
        self.btn_settings.setFixedSize(26, 26)
        self.btn_settings.setCursor(CUR_HAND)
        self.btn_settings.setToolTip("API 设置（DeepSeek / 通义千问 / OpenAI / Ollama）")
        self.btn_settings.clicked.connect(self.open_settings)
        row.addWidget(self.btn_settings)

        self.btn_close = QPushButton("×", self.bar)
        self.btn_close.setObjectName("ghostIcon")
        self.btn_close.setFixedSize(26, 26)
        self.btn_close.setCursor(CUR_HAND)
        self.btn_close.setToolTip("隐藏悬浮对话条")
        self.btn_close.clicked.connect(self.hide_chat)
        row.addWidget(self.btn_close)

    def _sync_overlay_anchor(self) -> None:
        self.bubble_overlay.set_anchor(self.x() + 4, self.y() - 2)

    def _hold_ms(self) -> int:
        return int(round(float(self.chat_cfg.get("bubbleHoldSec", 2.0)) * 1000))

    def place_beside_pet(self, pet_rect: Any, screen_avail: Any) -> None:
        sx = self.chat_cfg.get("windowX")
        sy = self.chat_cfg.get("windowY")
        if screen_avail is not None and isinstance(sx, int) and isinstance(sy, int):
            x = max(screen_avail.left() - 40, min(screen_avail.right() - self.width() + 40, sx))
            y = max(screen_avail.top() + 80, min(screen_avail.bottom() - self.height() - 4, sy))
            self.move(x, y)
            self._sync_overlay_anchor()
            return
        # Default: sit gently to the bottom-left of the desktop pet so bubbles float right next to her
        x = pet_rect.left() - self.width() + 36
        if screen_avail is not None and x < screen_avail.left() + 12:
            x = pet_rect.right() - 36
        y = pet_rect.bottom() - self.height() - 12
        if screen_avail is not None:
            y = max(screen_avail.top() + 120, min(screen_avail.bottom() - self.height() - 8, y))
        self.move(x, y)
        self._sync_overlay_anchor()

    def show_and_focus(self, pet_rect: Any = None, screen_avail: Any = None) -> None:
        first_show = not self.isVisible()
        if first_show and pet_rect is not None:
            self.place_beside_pet(pet_rect, screen_avail)
        self.show()
        self.raise_()
        self.activateWindow()
        self.input_box.setFocus()
        self._sync_overlay_anchor()

        if first_show and not self.history:
            key = str(self.chat_cfg.get("apiKey") or "").strip()
            url = str(self.chat_cfg.get("baseUrl") or "").strip()
            if not key and not is_local_endpoint(url):
                self.bubble_overlay.add_bubble(
                    "assistant",
                    "点右侧「设」填好 API Key（或选本地 Ollama），就能和我气泡聊天啦～",
                    hold_ms=max(3200, self._hold_ms()),
                )
            else:
                self.bubble_overlay.add_bubble(
                    "assistant",
                    "我在呢！直接打字跟我聊天吧～",
                    hold_ms=self._hold_ms(),
                )

    def hide_chat(self) -> None:
        self.bubble_overlay.hide()
        self.hide()

    def open_settings(self) -> None:
        # Defer by 1 event-loop tick so any active QMenu or mousePress cleanly finishes first
        QTimer.singleShot(0, self._open_settings_nonmodal)

    def _open_settings_nonmodal(self) -> None:
        if self._settings_win is None:
            self._settings_win = ApiSettingsDialog(self.chat_cfg)
            self._settings_win.settings_saved.connect(self._apply_saved_settings)
        else:
            self._settings_win.load_config(self.chat_cfg)
        self._settings_win.show()
        self._settings_win.raise_()
        self._settings_win.activateWindow()

    def _apply_saved_settings(self, new_cfg: dict[str, Any]) -> None:
        self.chat_cfg = merge_chat_config(new_cfg)
        self._on_save_config(self.chat_cfg)
        if self.isVisible():
            self._sync_overlay_anchor()
            self.bubble_overlay.add_bubble(
                "assistant",
                f"API 设置已保存（{self.chat_cfg.get('preset', 'API')} · {self.chat_cfg.get('model', '')}）",
                hold_ms=self._hold_ms(),
            )

    def recall_recent_bubbles(self) -> None:
        self._sync_overlay_anchor()
        self.bubble_overlay.clear_all()
        if not self.history:
            self.bubble_overlay.add_bubble("assistant", "还没有聊天记录哦，发第一句话试试吧～", hold_ms=self._hold_ms())
            return
        recent = self.history[-4:]
        hold = max(3500, self._hold_ms())
        for msg in recent:
            self.bubble_overlay.add_bubble(msg["role"], msg["content"], hold_ms=hold)

    def clear_history(self) -> None:
        self.cancel_active()
        self.history.clear()
        self.bubble_overlay.clear_all()
        if self.isVisible():
            self._sync_overlay_anchor()
            self.bubble_overlay.add_bubble("assistant", "聊天记忆已清空啦～", hold_ms=self._hold_ms())

    def _set_busy(self, busy: bool) -> None:
        if busy:
            self.btn_send.setText("停止")
            self.btn_send.setObjectName("pillStop")
        else:
            self.btn_send.setText("发送")
            self.btn_send.setObjectName("pillSend")
        self.btn_send.style().unpolish(self.btn_send)
        self.btn_send.style().polish(self.btn_send)
        if self.chat_cfg.get("syncTalking", True):
            self._on_talking(busy)
        elif not busy:
            self._on_talking(False)

    def _on_send_or_stop(self) -> None:
        if self._worker and self._worker.isRunning():
            self.cancel_active()
            return
        self.send_message()

    def cancel_active(self) -> None:
        if self._worker and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(500)
        self._worker = None
        if self._active_user_row is not None:
            self._active_user_row.schedule_fade(self._hold_ms())
            self._active_user_row = None
        if self._active_ai_row is not None:
            self._active_ai_row.schedule_fade(self._hold_ms())
            self._active_ai_row = None
        self._set_busy(False)

    def send_message(self) -> None:
        if self._worker and self._worker.isRunning():
            return
        text = self.input_box.text().strip()
        if not text:
            return

        base_url = str(self.chat_cfg.get("baseUrl", "")).strip()
        api_key = str(self.chat_cfg.get("apiKey", "")).strip()
        if not api_key and not is_local_endpoint(base_url):
            self._sync_overlay_anchor()
            self.bubble_overlay.add_bubble(
                "error",
                "请先点击右侧「设」填写 API Key（本地 Ollama 可留空）。",
                hold_ms=max(3000, self._hold_ms()),
            )
            self.open_settings()
            return

        self.input_box.clear()
        self._sync_overlay_anchor()
        # Show user's message bubble (stays while AI replies, fades shortly after reply completes)
        self._active_user_row = self.bubble_overlay.add_bubble("user", text, hold_ms=None)

        self.history.append({"role": "user", "content": text})
        max_h = int(self.chat_cfg.get("maxHistory", 16))
        if len(self.history) > max_h:
            self.history = self.history[-max_h:]

        sys_prompt = str(self.chat_cfg.get("systemPrompt", DEFAULT_SYSTEM_PROMPT)).strip()
        messages = ([{"role": "system", "content": sys_prompt}] if sys_prompt else []) + list(self.history)

        self._streaming_raw = ""
        self._applied_expr_this_turn = False
        self._active_ai_row = self.bubble_overlay.add_bubble("assistant", "…", hold_ms=None)
        self._set_busy(True)

        self._worker = ChatStreamWorker(self.chat_cfg, messages, self)
        self._worker.chunk_received.connect(self._on_chunk)
        self._worker.finished_reply.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _on_chunk(self, piece: str) -> None:
        self._streaming_raw += piece
        expr, clean = extract_leading_expression(self._streaming_raw)
        if expr and not self._applied_expr_this_turn:
            self._applied_expr_this_turn = True
            if self.chat_cfg.get("syncExpression", True):
                self._on_expression(expr)
        if not self._applied_expr_this_turn and self._streaming_raw.lstrip().startswith(("[", "(", "【", "（")) and len(self._streaming_raw) < 16:
            return
        if self._active_ai_row is not None:
            self._active_ai_row.set_text(clean.lstrip() or "…")
            self.bubble_overlay.refresh_geometry()

    def _on_finished(self, full_text: str) -> None:
        expr, clean = extract_leading_expression(full_text)
        clean = clean.strip() or full_text.strip()
        if expr and not self._applied_expr_this_turn and self.chat_cfg.get("syncExpression", True):
            self._on_expression(expr)
        hold_ms = self._hold_ms()
        if self._active_ai_row is not None:
            self._active_ai_row.set_text(clean)
            self.bubble_overlay.refresh_geometry()
            self._active_ai_row.schedule_fade(hold_ms)
        if self._active_user_row is not None:
            # User bubble fades gently right alongside the assistant bubble
            self._active_user_row.schedule_fade(max(1200, hold_ms - 400))
        self.history.append({"role": "assistant", "content": clean})
        if self.chat_cfg.get("syncBubble", False):
            bubble_txt = clean if len(clean) <= 68 else clean[:67] + "…"
            self._on_bubble(bubble_txt, max(2400, hold_ms + 800))
        self._worker = None
        self._active_ai_row = None
        self._active_user_row = None
        self._set_busy(False)

    def _on_failed(self, err_msg: str) -> None:
        hold_ms = max(3200, self._hold_ms())
        if self._active_ai_row is not None:
            self._active_ai_row.set_error_text(err_msg)
            self.bubble_overlay.refresh_geometry()
            self._active_ai_row.schedule_fade(hold_ms)
        if self._active_user_row is not None:
            self._active_user_row.schedule_fade(hold_ms)
        if self.history and self.history[-1]["role"] == "user":
            self.history.pop()
        self._worker = None
        self._active_ai_row = None
        self._active_user_row = None
        self._set_busy(False)

    # Smooth dragging anywhere on the bar background or left grip
    def mousePressEvent(self, event: Any) -> None:
        if event.button() == BTN_LEFT:
            pos = event.globalPosition().toPoint() if IS_QT6 else event.globalPos()
            self._drag_origin = pos - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: Any) -> None:
        if self._drag_origin is not None and (event.buttons() & BTN_LEFT):
            pos = event.globalPosition().toPoint() if IS_QT6 else event.globalPos()
            self.move(pos - self._drag_origin)
            self._sync_overlay_anchor()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: Any) -> None:
        if self._drag_origin is not None:
            self._drag_origin = None
            self.chat_cfg["windowX"] = self.x()
            self.chat_cfg["windowY"] = self.y()
            self._on_save_config(self.chat_cfg)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def moveEvent(self, event: Any) -> None:
        super().moveEvent(event)
        self._sync_overlay_anchor()

    def shutdown(self) -> None:
        self.cancel_active()
        self.bubble_overlay.clear_all()
        self.bubble_overlay.close()
        if self._settings_win is not None:
            self._settings_win.shutdown()
            self._settings_win = None
        self.hide()
