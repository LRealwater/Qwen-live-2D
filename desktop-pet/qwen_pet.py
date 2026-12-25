#!/usr/bin/env python3
"""
Qwen-live-2D Desktop Pet (千问酱桌面宠物)
-----------------------------------------
Transparent, frameless, always-on-top Windows desktop pet powered by the
local WebGL2 Live2D engine (`dist/?pet=1`) + PyQt6 QtWebEngine (Chromium 140+,
full WASM SIMD & modern WebGL2 acceleration; with graceful PyQt5 fallback).

Features:
- Pure per-pixel alpha transparent window (zero borders, zero taskbar clutter)
- Dynamic Win32 WS_EX_TRANSPARENT click-through on transparent pixels
- Global desktop cursor eye/head tracking across all monitors
- Offline 30-60 FPS MediaPipe ARKit 52 webcam face tracking (WASM SIMD accelerated)
- Left-click 5-zone interactions (摸头 / 捏脸 / 折扇 / 手包 / 徽章)
- Left-drag to move anywhere, mouse wheel to smoothly resize
- System Tray + Right-click Chinese menu (8 expressions, characters, ghost lock, Studio)
- Built-in silent local static server (no `npm run dev` required)
"""

from __future__ import annotations

import argparse
import ctypes
import functools
import http.server
import json
import math
import mimetypes
import os
import socketserver
import sys
import threading
import webbrowser
from pathlib import Path
from typing import Any, Callable

# Ensure sibling module `pet_chat.py` is importable when run from any cwd
_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

# Preload Windows System32 ICU & VC++ runtime before Qt6 imports so Conda's older
# `icuuc.dll` / `MSVCP140.dll` never collide with Qt 6.12+ / Chromium 140+.
if sys.platform == "win32":
    os.environ["PATH"] = r"C:\Windows\System32;" + os.environ.get("PATH", "")
    for _sys_dll in ("icuuc.dll", "icuin.dll", "MSVCP140.dll", "MSVCP140_1.dll"):
        _sys_path = os.path.join(r"C:\Windows\System32", _sys_dll)
        if os.path.exists(_sys_path):
            try:
                ctypes.WinDLL(_sys_path)
            except OSError:
                pass

# Configure Chromium WebGL2 + anti-background-throttling flags before Qt imports
os.environ.setdefault(
    "QTWEBENGINE_CHROMIUM_FLAGS",
    "--enable-webgl --ignore-gpu-blocklist --enable-gpu-rasterization --enable-zero-copy "
    "--autoplay-policy=no-user-gesture-required "
    "--disable-background-timer-throttling --disable-renderer-backgrounding "
    "--disable-backgrounding-occluded-windows",
)

try:
    from PyQt6.QtCore import QCoreApplication, QEvent, QPoint, Qt, QTimer, QUrl
    from PyQt6.QtGui import (
        QAction,
        QActionGroup,
        QCursor,
        QIcon,
        QPainter,
        QPainterPath,
        QPixmap,
        QSurfaceFormat,
    )
    from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
    try:
        from PyQt6.QtWebEngineCore import QWebEnginePermission
    except ImportError:
        QWebEnginePermission = None  # type: ignore[assignment]
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    from PyQt6.QtWidgets import (
        QApplication,
        QMenu,
        QMessageBox,
        QSystemTrayIcon,
        QVBoxLayout,
        QWidget,
    )

    IS_QT6 = True
except ImportError:
    from PyQt5.QtCore import QCoreApplication, QEvent, QPoint, Qt, QTimer, QUrl  # type: ignore[no-redef]
    from PyQt5.QtGui import (  # type: ignore[no-redef]
        QCursor,
        QIcon,
        QPainter,
        QPainterPath,
        QPixmap,
        QSurfaceFormat,
    )
    from PyQt5.QtWebEngineWidgets import (  # type: ignore[no-redef]
        QWebEnginePage,
        QWebEngineSettings,
        QWebEngineView,
    )
    from PyQt5.QtWidgets import (  # type: ignore[no-redef]
        QAction,
        QActionGroup,
        QApplication,
        QMenu,
        QMessageBox,
        QSystemTrayIcon,
        QVBoxLayout,
        QWidget,
    )

    QWebEnginePermission = None  # type: ignore[assignment]
    IS_QT6 = False

from pet_chat import DEFAULT_CHAT_CONFIG, FloatingChatWindow, merge_chat_config

# Unified Qt5 / Qt6 enum constants
if IS_QT6:
    WA_TRANSLUCENT = Qt.WidgetAttribute.WA_TranslucentBackground
    WA_NO_SYS_BG = Qt.WidgetAttribute.WA_NoSystemBackground
    COLOR_TRANSPARENT = Qt.GlobalColor.transparent
    CTX_NO_MENU = Qt.ContextMenuPolicy.NoContextMenu
    WIN_FRAMELESS = Qt.WindowType.FramelessWindowHint
    WIN_TOOL = Qt.WindowType.Tool
    WIN_ON_TOP = Qt.WindowType.WindowStaysOnTopHint
    AA_SHARE_GL = Qt.ApplicationAttribute.AA_ShareOpenGLContexts
    BTN_LEFT = Qt.MouseButton.LeftButton
    BTN_RIGHT = Qt.MouseButton.RightButton
    ASPECT_EXPAND = Qt.AspectRatioMode.KeepAspectRatioByExpanding
    SMOOTH_XFORM = Qt.TransformationMode.SmoothTransformation
    ANTIALIAS = QPainter.RenderHint.Antialiasing
    EV_CHILD_ADDED = QEvent.Type.ChildAdded
    EV_MOUSE_PRESS = QEvent.Type.MouseButtonPress
    EV_MOUSE_MOVE = QEvent.Type.MouseMove
    EV_MOUSE_RELEASE = QEvent.Type.MouseButtonRelease
    EV_WHEEL = QEvent.Type.Wheel
    TRAY_INFO = QSystemTrayIcon.MessageIcon.Information
    TRAY_CONTEXT = QSystemTrayIcon.ActivationReason.Context
    TRAY_DBLCLICK = QSystemTrayIcon.ActivationReason.DoubleClick
    JS_ERR_LEVEL = QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel
    WEB_ATTR_WEBGL = QWebEngineSettings.WebAttribute.WebGLEnabled
    WEB_ATTR_ACCEL_2D = QWebEngineSettings.WebAttribute.Accelerated2dCanvasEnabled
    WEB_ATTR_LOCAL_REMOTE = QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls
    WEB_ATTR_SCROLLBARS = QWebEngineSettings.WebAttribute.ShowScrollBars
    FEAT_VIDEO = QWebEnginePage.Feature.MediaVideoCapture
    FEAT_AV = QWebEnginePage.Feature.MediaAudioVideoCapture
    FEAT_AUDIO = QWebEnginePage.Feature.MediaAudioCapture
    PERM_GRANT = QWebEnginePage.PermissionPolicy.PermissionGrantedByUser
    PERM_DENY = QWebEnginePage.PermissionPolicy.PermissionDeniedByUser
else:
    WA_TRANSLUCENT = Qt.WA_TranslucentBackground
    WA_NO_SYS_BG = Qt.WA_NoSystemBackground
    COLOR_TRANSPARENT = Qt.transparent
    CTX_NO_MENU = Qt.NoContextMenu
    WIN_FRAMELESS = Qt.FramelessWindowHint
    WIN_TOOL = Qt.Tool
    WIN_ON_TOP = Qt.WindowStaysOnTopHint
    AA_SHARE_GL = Qt.AA_ShareOpenGLContexts
    BTN_LEFT = Qt.LeftButton
    BTN_RIGHT = Qt.RightButton
    ASPECT_EXPAND = Qt.KeepAspectRatioByExpanding
    SMOOTH_XFORM = Qt.SmoothTransformation
    ANTIALIAS = QPainter.Antialiasing
    EV_CHILD_ADDED = QEvent.ChildAdded
    EV_MOUSE_PRESS = QEvent.MouseButtonPress
    EV_MOUSE_MOVE = QEvent.MouseMove
    EV_MOUSE_RELEASE = QEvent.MouseButtonRelease
    EV_WHEEL = QEvent.Wheel
    TRAY_INFO = QSystemTrayIcon.Information
    TRAY_CONTEXT = QSystemTrayIcon.Context
    TRAY_DBLCLICK = QSystemTrayIcon.DoubleClick
    JS_ERR_LEVEL = QWebEnginePage.ErrorMessageLevel
    WEB_ATTR_WEBGL = QWebEngineSettings.WebGLEnabled
    WEB_ATTR_ACCEL_2D = QWebEngineSettings.Accelerated2dCanvasEnabled
    WEB_ATTR_LOCAL_REMOTE = QWebEngineSettings.LocalContentCanAccessRemoteUrls
    WEB_ATTR_SCROLLBARS = QWebEngineSettings.ShowScrollBars
    FEAT_VIDEO = QWebEnginePage.MediaVideoCapture
    FEAT_AV = QWebEnginePage.MediaAudioVideoCapture
    FEAT_AUDIO = QWebEnginePage.MediaAudioCapture
    PERM_GRANT = QWebEnginePage.PermissionGrantedByUser
    PERM_DENY = QWebEnginePage.PermissionDeniedByUser


def _resolve_runtime_paths() -> tuple[Path, Path, Path]:
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        bundle_dir = Path(getattr(sys, "_MEIPASS", exe_dir))
        dist_dir = (
            bundle_dir / "dist"
            if (bundle_dir / "dist" / "index.html").exists()
            else exe_dir / "dist"
        )
        cfg_path = exe_dir / "pet_config.json"
        # Fallback to %APPDATA% if extracted into a read-only folder (e.g. Program Files)
        try:
            probe = exe_dir / ".qwen_pet_write_probe"
            probe.write_text("", encoding="utf-8")
            probe.unlink(missing_ok=True)
        except Exception:
            appdata = Path(os.environ.get("APPDATA", str(Path.home()))) / "QwenLive2DPet"
            appdata.mkdir(parents=True, exist_ok=True)
            cfg_path = appdata / "pet_config.json"
        return exe_dir, dist_dir, cfg_path

    repo_root = Path(__file__).resolve().parent.parent
    return repo_root, repo_root / "dist", Path(__file__).resolve().parent / "pet_config.json"


REPO_ROOT, DIST_DIR, CONFIG_PATH = _resolve_runtime_paths()

EXPRESSIONS = [
    ("default", "默认微笑"),
    ("happy", "开心愉悦"),
    ("focused", "专注凝视"),
    ("amused", "俏皮眨眼"),
    ("sleepy", "柔和困倦"),
    ("shy", "鼓腮害羞"),
    ("surprised", "星芒惊喜"),
    ("smug", "得意坏笑"),
]

INTERACTIONS = [
    ("headpat", "轻轻摸头 ✨"),
    ("cheek", "轻轻捏脸 😳"),
    ("fan", "轻摇折扇 🎐"),
    ("handbag", "碰碰手包 👜"),
    ("emblem", "点亮徽章 ✦"),
]

SIZE_PRESETS = [
    ("迷你 (280px)", 280),
    ("标准 (360px)", 360),
    ("大号 (440px)", 440),
    ("超大 (540px)", 540),
]

CHARACTERS = [
    ("ziyun", "千问酱 (Qwen-chan)"),
    ("langcore", "语核酱 (LangCore)"),
]

DEFAULT_CONFIG: dict[str, Any] = {
    "x": None,
    "y": None,
    "width": 360,
    "characterId": "ziyun",
    "expressionId": "default",
    "followMode": "cursor",
    "alwaysOnTop": True,
    "ghostLock": False,
    "chat": dict(DEFAULT_CHAT_CONFIG),
}

# Win32 constants for flicker-free dynamic click-through
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020


def load_config() -> dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                cfg.update(data)
        except Exception:
            pass
    cfg["width"] = max(240, min(620, int(cfg.get("width", 360))))
    cfg["chat"] = merge_chat_config(cfg.get("chat"))
    return cfg


def save_config(cfg: dict[str, Any]) -> None:
    try:
        CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def set_win32_click_through(hwnd: int, transparent: bool) -> None:
    if sys.platform != "win32" or not hwnd:
        return
    try:
        user32 = ctypes.windll.user32
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if transparent:
            new_style = style | WS_EX_LAYERED | WS_EX_TRANSPARENT
        else:
            new_style = (style | WS_EX_LAYERED) & (~WS_EX_TRANSPARENT)
        if new_style != style:
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_style)
    except Exception:
        pass


def event_global_pos(event: Any) -> QPoint:
    if hasattr(event, "globalPosition"):
        return event.globalPosition().toPoint()
    return event.globalPos()


def event_local_pos(event: Any) -> QPoint:
    if hasattr(event, "position"):
        return event.position().toPoint()
    return event.pos()


class SilentStaticHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return  # keep background server completely silent

    def end_headers(self) -> None:
        # Prevent browsers from caching stale index.html chunk hashes across rebuilds/restarts
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()

    def guess_type(self, path: str) -> str:
        if path.endswith(".mjs") or path.endswith(".js"):
            return "application/javascript"
        if path.endswith(".wasm"):
            return "application/wasm"
        return super().guess_type(path)


class ThreadedTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


PREFERRED_PORT = 17865


def start_local_server(directory: Path) -> tuple[ThreadedTCPServer, int]:
    mimetypes.add_type("application/javascript", ".mjs")
    mimetypes.add_type("application/wasm", ".wasm")
    handler = functools.partial(SilentStaticHandler, directory=str(directory))
    try:
        httpd = ThreadedTCPServer(("127.0.0.1", PREFERRED_PORT), handler)
    except OSError:
        httpd = ThreadedTCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, port


def make_round_tray_icon() -> QIcon:
    candidates = [
        DIST_DIR / "characters" / "ziyun" / "avatar.png",
        REPO_ROOT / "public" / "characters" / "ziyun" / "avatar.png",
    ]
    for path in candidates:
        if path.exists():
            src = QPixmap(str(path))
            if not src.isNull():
                size = 64
                scaled = src.scaled(size, size, ASPECT_EXPAND, SMOOTH_XFORM)
                out = QPixmap(size, size)
                out.fill(COLOR_TRANSPARENT)
                painter = QPainter(out)
                painter.setRenderHint(ANTIALIAS, True)
                clip = QPainterPath()
                clip.addEllipse(0, 0, size, size)
                painter.setClipPath(clip)
                ox = (scaled.width() - size) // 2
                oy = (scaled.height() - size) // 2
                painter.drawPixmap(-ox, -oy, scaled)
                painter.end()
                return QIcon(out)
    return QIcon()


class PetWebPage(QWebEnginePage):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.console_errors: list[str] = []
        if IS_QT6 and QWebEnginePermission is not None and hasattr(self, "permissionRequested"):
            self.permissionRequested.connect(self._on_qt6_permission)
        else:
            self.featurePermissionRequested.connect(self._on_feature_permission)

    def _on_qt6_permission(self, permission: Any) -> None:
        origin = permission.origin()
        ptype = permission.permissionType()
        allowed = (
            QWebEnginePermission.PermissionType.MediaVideoCapture,
            QWebEnginePermission.PermissionType.MediaAudioVideoCapture,
            QWebEnginePermission.PermissionType.MediaAudioCapture,
        )
        if origin.host() in ("127.0.0.1", "localhost") and ptype in allowed:
            permission.grant()
        else:
            permission.deny()

    def _on_feature_permission(self, origin: QUrl, feature: Any) -> None:
        host = origin.host()
        if host in ("127.0.0.1", "localhost") and feature in (
            FEAT_VIDEO,
            FEAT_AV,
            FEAT_AUDIO,
        ):
            self.setFeaturePermission(origin, feature, PERM_GRANT)
        else:
            self.setFeaturePermission(origin, feature, PERM_DENY)

    def javaScriptConsoleMessage(
        self, level: Any, message: str, lineNumber: int, sourceID: str
    ) -> None:
        if level == JS_ERR_LEVEL or (not IS_QT6 and level >= JS_ERR_LEVEL):
            self.console_errors.append(f"{sourceID}:{lineNumber} {message}")

    def eval_js(self, code: str, callback: Callable[[Any], None] | None = None) -> None:
        if callback is None:
            self.runJavaScript(code)
        elif IS_QT6:
            self.runJavaScript(code, 0, callback)
        else:
            self.runJavaScript(code, callback)


class QwenDesktopPet(QWidget):
    def __init__(
        self,
        base_url: str,
        cfg: dict[str, Any],
        self_test_out: str | None = None,
        test_webcam: bool = False,
    ) -> None:
        super().__init__()
        self.base_url = base_url.rstrip("/")
        self.cfg = cfg
        self.self_test_out = self_test_out
        self.test_webcam = test_webcam

        # Runtime state
        self.pet_ready = False
        self.click_through_active = False
        self.hit_query_inflight = False
        self.poll_tick_seq = 0
        self.last_gaze = (99.0, 99.0)
        self.drag_pressed = False
        self.dragging = False
        self.drag_start_global = QPoint()
        self.drag_start_local = QPoint()
        self.drag_win_origin = QPoint()
        self.filtered_child: QWidget | None = None
        self.chat_win: FloatingChatWindow | None = None

        self._apply_window_flags(initial=True)
        self.setAttribute(WA_TRANSLUCENT, True)
        self.setAttribute(WA_NO_SYS_BG, True)
        self.setWindowTitle("千问酱 桌面宠物")

        width = int(self.cfg["width"])
        height = int(round(width * 4 / 3))
        self.resize(width, height)
        self._restore_or_place_bottom_right()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.web = QWebEngineView(self)
        self.page = PetWebPage(self.web)
        self.web.setPage(self.page)
        self.web.setAttribute(WA_TRANSLUCENT, True)
        self.web.setStyleSheet("background: transparent;")
        self.page.setBackgroundColor(COLOR_TRANSPARENT)
        self.web.setContextMenuPolicy(CTX_NO_MENU)

        settings = self.web.settings()
        settings.setAttribute(WEB_ATTR_WEBGL, True)
        settings.setAttribute(WEB_ATTR_ACCEL_2D, True)
        settings.setAttribute(WEB_ATTR_LOCAL_REMOTE, True)
        settings.setAttribute(WEB_ATTR_SCROLLBARS, False)

        layout.addWidget(self.web)
        self.web.installEventFilter(self)
        self.web.loadFinished.connect(self._on_load_finished)

        char_id = str(self.cfg.get("characterId", "ziyun"))
        follow_mode = "webcam" if self.test_webcam else str(self.cfg.get("followMode", "cursor"))
        pet_url = f"{self.base_url}/?pet=1&char={char_id}&mode={follow_mode}&zoom=0.94&panY=-0.02"
        self.web.load(QUrl(pet_url))

        self.tray_icon = make_round_tray_icon()
        if not self.tray_icon.isNull():
            self.setWindowIcon(self.tray_icon)
        self._setup_tray()

        # 35ms (~28Hz) loop for smooth global desktop eye tracking + dynamic click-through
        self.poll_timer = QTimer(self)
        self.poll_timer.setInterval(35)
        self.poll_timer.timeout.connect(self._on_poll_tick)
        self.poll_timer.start()

        # Readiness checker
        self.ready_timer = QTimer(self)
        self.ready_timer.setInterval(250)
        self.ready_timer.timeout.connect(self._check_pet_ready)
        self.ready_timer.start()

    def _apply_window_flags(self, initial: bool = False) -> None:
        flags = WIN_FRAMELESS | WIN_TOOL
        if self.cfg.get("alwaysOnTop", True):
            flags |= WIN_ON_TOP
        was_visible = self.isVisible()
        self.setWindowFlags(flags)
        if not initial and was_visible:
            self.show()
            set_win32_click_through(int(self.winId()), self.click_through_active)

    def _restore_or_place_bottom_right(self) -> None:
        screen = QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen else None
        saved_x, saved_y = self.cfg.get("x"), self.cfg.get("y")
        if avail is not None and isinstance(saved_x, int) and isinstance(saved_y, int):
            cx = max(avail.left() - self.width() // 2, min(avail.right() - self.width() // 2, saved_x))
            cy = max(avail.top() - 40, min(avail.bottom() - 80, saved_y))
            self.move(cx, cy)
            return
        self.reset_position()

    def reset_position(self) -> None:
        screen = QApplication.primaryScreen()
        if not screen:
            return
        avail = screen.availableGeometry()
        x = avail.right() - self.width() - 16
        y = avail.bottom() - self.height() + 8
        self.move(x, y)
        self.cfg["x"], self.cfg["y"] = x, y
        save_config(self.cfg)

    def _attach_child_filter(self) -> None:
        proxy = self.web.focusProxy()
        if proxy is not None and proxy is not self.filtered_child:
            if self.filtered_child is not None:
                try:
                    self.filtered_child.removeEventFilter(self)
                except Exception:
                    pass
            proxy.installEventFilter(self)
            self.filtered_child = proxy

    def _on_load_finished(self, ok: bool) -> None:
        self._attach_child_filter()
        if not ok:
            return
        QTimer.singleShot(300, self._attach_child_filter)

    def _check_pet_ready(self) -> None:
        self._attach_child_filter()
        self.page.eval_js(
            "window.__live2dPet ? window.__live2dPet.getState() : null",
            self._handle_ready_state,
        )

    def _handle_ready_state(self, state: Any) -> None:
        if not isinstance(state, dict) or not state.get("ready"):
            return
        if not self.pet_ready:
            self.pet_ready = True
            self.ready_timer.stop()
            expr = str(self.cfg.get("expressionId", "default"))
            if expr and expr != "default":
                self.set_expression(expr)
            if self.test_webcam:
                QTimer.singleShot(6500, self._run_webcam_test)
            elif self.self_test_out:
                QTimer.singleShot(700, self._run_self_test)

    def _run_webcam_test(self) -> None:
        def on_res(state: Any) -> None:
            print("ENGINE:", "PyQt6" if IS_QT6 else "PyQt5", flush=True)
            print("WEBCAM_TEST_STATE:", json.dumps(state, ensure_ascii=False), flush=True)
            print("CONSOLE_ERRORS:", len(self.page.console_errors), self.page.console_errors, flush=True)
            self.page.eval_js("window.__live2dPet && window.__live2dPet.stopWebcam('cursor');")
            QTimer.singleShot(300, QApplication.quit)

        self.page.eval_js(
            "window.__live2dPet ? window.__live2dPet.getState() : null",
            on_res,
        )

    def _run_self_test(self) -> None:
        out_path = Path(self.self_test_out or "pet_selftest.png")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        cx, cy = self.width() // 2, self.height() // 2
        js = (
            f"(() => {{"
            f" const p = window.__live2dPet;"
            f" if (!p) return null;"
            f" const hitCenter = p.hitTestCharacter({cx}, {cy});"
            f" const hitCorner = p.hitTestCharacter(6, 6);"
            f" p.triggerInteraction('headpat');"
            f" return {{ hitCenter, hitCorner, ua: navigator.userAgent, state: p.getState() }};"
            f"}})()"
        )

        def on_res(res: Any) -> None:
            def capture_and_quit() -> None:
                pix = self.grab()
                pix.save(str(out_path))
                print("ENGINE:", "PyQt6" if IS_QT6 else "PyQt5", flush=True)
                print("SELF_TEST_RESULT:", json.dumps(res, ensure_ascii=False), flush=True)
                print("CONSOLE_ERRORS:", len(self.page.console_errors), self.page.console_errors, flush=True)
                print("SCREENSHOT:", str(out_path), flush=True)
                QApplication.quit()

            QTimer.singleShot(450, capture_and_quit)

        self.page.eval_js(js, on_res)

    def _set_click_through(self, enabled: bool) -> None:
        if enabled == self.click_through_active:
            return
        self.click_through_active = enabled
        set_win32_click_through(int(self.winId()), enabled)

    def _on_poll_tick(self) -> None:
        if not self.pet_ready or not self.isVisible():
            return

        gp = QCursor.pos()

        # 1. Global desktop gaze tracking across the entire screen
        if self.cfg.get("followMode") == "cursor":
            face_x = self.x() + self.width() * 0.5
            face_y = self.y() + self.height() * 0.24
            nx = math.tanh((gp.x() - face_x) / 520.0)
            ny = math.tanh((face_y - gp.y()) / 420.0)
            if abs(nx - self.last_gaze[0]) > 0.008 or abs(ny - self.last_gaze[1]) > 0.008:
                self.last_gaze = (nx, ny)
                self.page.eval_js(
                    f"window.__live2dPet && window.__live2dPet.setGlobalCursor({nx:.3f}, {ny:.3f});"
                )

        # 2. Dynamic per-pixel click-through
        if self.cfg.get("ghostLock", False):
            self._set_click_through(True)
            return
        if self.drag_pressed or self.dragging:
            self._set_click_through(False)
            return

        geom = self.geometry()
        if not geom.contains(gp):
            self._set_click_through(True)
            return

        if self.hit_query_inflight:
            return
        self.poll_tick_seq += 1
        # During live webcam face tracking, reduce JS hit-test IPC to ~14Hz
        if self.cfg.get("followMode") == "webcam" and (self.poll_tick_seq % 2 != 0):
            return
        lx = gp.x() - geom.left()
        ly = gp.y() - geom.top()
        self.hit_query_inflight = True
        self.page.eval_js(
            f"window.__live2dPet ? window.__live2dPet.hitTestCharacter({lx}, {ly}) : true",
            self._on_hit_test_result,
        )

    def _on_hit_test_result(self, is_on_char: Any) -> None:
        self.hit_query_inflight = False
        if self.cfg.get("ghostLock", False):
            self._set_click_through(True)
        elif self.drag_pressed or self.dragging:
            self._set_click_through(False)
        else:
            self._set_click_through(not bool(is_on_char))

    def eventFilter(self, obj: Any, event: QEvent) -> bool:
        etype = event.type()
        if etype == EV_CHILD_ADDED and obj is self.web:
            QTimer.singleShot(0, self._attach_child_filter)
            return False

        if self.cfg.get("ghostLock", False):
            return False

        if etype == EV_MOUSE_PRESS:
            btn = event.button()
            if btn == BTN_LEFT:
                self.drag_pressed = True
                self.dragging = False
                self.drag_start_global = event_global_pos(event)
                self.drag_start_local = event_local_pos(event)
                self.drag_win_origin = self.pos()
                return True
            if btn == BTN_RIGHT:
                self._show_context_menu(event_global_pos(event))
                return True

        elif etype == EV_MOUSE_MOVE and self.drag_pressed:
            delta = event_global_pos(event) - self.drag_start_global
            if not self.dragging and (abs(delta.x()) + abs(delta.y()) >= 5):
                self.dragging = True
            if self.dragging:
                self.move(self.drag_win_origin + delta)
            return True

        elif etype == EV_MOUSE_RELEASE and event.button() == BTN_LEFT and self.drag_pressed:
            was_drag = self.dragging
            self.drag_pressed = False
            self.dragging = False
            if was_drag:
                self.cfg["x"], self.cfg["y"] = self.x(), self.y()
                save_config(self.cfg)
            else:
                lx, ly = self.drag_start_local.x(), self.drag_start_local.y()
                self.page.eval_js(
                    f"window.__live2dPet && window.__live2dPet.triggerClickAt({lx}, {ly});"
                )
            return True

        elif etype == EV_WHEEL:
            delta_y = event.angleDelta().y()
            if delta_y != 0:
                step = 28 if delta_y > 0 else -28
                self.resize_pet(self.width() + step)
                return True

        return super().eventFilter(obj, event)

    def resize_pet(self, target_width: int) -> None:
        new_w = max(240, min(620, int(target_width)))
        new_h = int(round(new_w * 4 / 3))
        if new_w == self.width():
            return
        # Keep bottom-center anchored so she scales gracefully in place
        old_cx = self.x() + self.width() / 2.0
        old_bottom = self.y() + self.height()
        new_x = int(round(old_cx - new_w / 2.0))
        new_y = int(round(old_bottom - new_h))
        self.setGeometry(new_x, new_y, new_w, new_h)
        self.cfg["width"] = new_w
        self.cfg["x"] = new_x
        self.cfg["y"] = new_y
        save_config(self.cfg)

    def set_expression(self, expr_id: str) -> None:
        self.cfg["expressionId"] = expr_id
        save_config(self.cfg)
        self.page.eval_js(
            f"window.__live2dPet && window.__live2dPet.setExpression({json.dumps(expr_id)});"
        )

    def set_character(self, char_id: str) -> None:
        self.cfg["characterId"] = char_id
        save_config(self.cfg)
        self.page.eval_js(
            f"window.__live2dPet && window.__live2dPet.setCharacter({json.dumps(char_id)});"
        )

    def set_follow_mode(self, mode: str) -> None:
        self.cfg["followMode"] = mode
        save_config(self.cfg)
        self._update_tray_tooltip()
        if mode == "webcam":
            self.page.eval_js("window.__live2dPet && window.__live2dPet.startWebcam();")
        else:
            self.page.eval_js(
                f"window.__live2dPet && window.__live2dPet.setFollowMode({json.dumps(mode)});"
            )

    def calibrate_face(self) -> None:
        self.page.eval_js("window.__live2dPet && window.__live2dPet.calibrateFace();")

    def set_talking(self, talking: bool) -> None:
        val = "true" if talking else "false"
        self.page.eval_js(
            f"window.__live2dPet && window.__live2dPet.setTalking && window.__live2dPet.setTalking({val});"
        )

    def show_pet_bubble(self, text: str, duration_ms: int = 3200) -> None:
        self.page.eval_js(
            f"window.__live2dPet && window.__live2dPet.showBubble({json.dumps(text)}, {int(duration_ms)});"
        )

    def _ensure_chat_window(self) -> FloatingChatWindow:
        if self.chat_win is None:
            def _save_chat(new_chat_cfg: dict[str, Any]) -> None:
                self.cfg["chat"] = merge_chat_config(new_chat_cfg)
                save_config(self.cfg)

            self.chat_win = FloatingChatWindow(
                chat_cfg=self.cfg.get("chat", {}),
                on_save_config=_save_chat,
                on_expression=self.set_expression,
                on_bubble=self.show_pet_bubble,
                on_talking=self.set_talking,
            )
        return self.chat_win

    def toggle_chat_window(self) -> None:
        win = self._ensure_chat_window()
        if win.isVisible():
            win.hide_chat()
        else:
            screen = QApplication.primaryScreen()
            avail = screen.availableGeometry() if screen else None
            win.show_and_focus(self.geometry(), avail)

    def open_chat_settings(self) -> None:
        win = self._ensure_chat_window()
        win.open_settings()

    def clear_chat_history(self) -> None:
        if self.chat_win is not None:
            self.chat_win.clear_history()

    def closeEvent(self, event: Any) -> None:
        if self.chat_win is not None:
            try:
                self.chat_win.shutdown()
            except Exception:
                pass
        try:
            self.page.eval_js("window.__live2dPet && window.__live2dPet.stopWebcam('cursor');")
        except Exception:
            pass
        super().closeEvent(event)

    def quit_pet(self) -> None:
        if self.chat_win is not None:
            try:
                self.chat_win.shutdown()
            except Exception:
                pass
        try:
            self.page.eval_js("window.__live2dPet && window.__live2dPet.stopWebcam('cursor');")
        except Exception:
            pass
        QTimer.singleShot(120, QApplication.quit)

    def trigger_interaction(self, zone: str) -> None:
        self.page.eval_js(
            f"window.__live2dPet && window.__live2dPet.triggerInteraction({json.dumps(zone)});"
        )

    def toggle_always_on_top(self, checked: bool) -> None:
        self.cfg["alwaysOnTop"] = bool(checked)
        save_config(self.cfg)
        self._apply_window_flags()

    def toggle_ghost_lock(self, checked: bool) -> None:
        self.cfg["ghostLock"] = bool(checked)
        save_config(self.cfg)
        self._set_click_through(bool(checked))
        if self.tray and self.tray.isVisible():
            msg = (
                "已开启鼠标穿透锁定，点击将直接穿过角色（可在托盘图标右键关闭）"
                if checked
                else "已恢复正常点击与拖拽互动"
            )
            self.tray.showMessage("千问酱桌宠", msg, TRAY_INFO, 2600)

    def open_full_studio(self) -> None:
        char_id = str(self.cfg.get("characterId", "ziyun"))
        if self.cfg.get("followMode") == "webcam":
            self.set_follow_mode("cursor")
            self.page.eval_js(
                "window.__live2dPet && window.__live2dPet.showBubble('已打开完整 Studio 并释放摄像头', 2600);"
            )
        webbrowser.open(f"{self.base_url}/?char={char_id}")

    def _build_menu(self) -> QMenu:
        menu = QMenu()
        menu.setStyleSheet(
            """
            QMenu {
                background-color: #ffffff;
                color: #26223a;
                border: 1px solid #ded9f5;
                border-radius: 10px;
                padding: 6px;
                font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
                font-size: 13px;
            }
            QMenu::item {
                padding: 6px 22px 6px 14px;
                border-radius: 6px;
            }
            QMenu::item:selected {
                background-color: #eeeafc;
                color: #4a3bb8;
            }
            QMenu::separator {
                height: 1px;
                background: #ece9f8;
                margin: 4px 8px;
            }
            """
        )

        # 0. AI Floating Chat (defer via QTimer.singleShot(0) to avoid QMenu nested loop conflicts)
        chat_visible = bool(self.chat_win is not None and self.chat_win.isVisible())
        act_chat = QAction("💬 AI 透明对话条（隐藏）" if chat_visible else "💬 AI 透明对话条", menu)
        act_chat.triggered.connect(lambda _c=False: QTimer.singleShot(0, self.toggle_chat_window))
        menu.addAction(act_chat)

        act_chat_cfg = QAction("⚙️ API 聊天设置", menu)
        act_chat_cfg.triggered.connect(lambda _c=False: QTimer.singleShot(0, self.open_chat_settings))
        menu.addAction(act_chat_cfg)

        act_chat_clr = QAction("🧹 清空聊天记忆", menu)
        act_chat_clr.setEnabled(bool(self.chat_win is not None and self.chat_win.history))
        act_chat_clr.triggered.connect(lambda _c=False: QTimer.singleShot(0, self.clear_chat_history))
        menu.addAction(act_chat_clr)

        menu.addSeparator()

        # 1. Expressions submenu
        expr_menu = menu.addMenu("🎭 切换表情")
        expr_group = QActionGroup(expr_menu)
        expr_group.setExclusive(True)
        cur_expr = str(self.cfg.get("expressionId", "default"))
        for eid, label in EXPRESSIONS:
            act = QAction(label, expr_menu)
            act.setCheckable(True)
            act.setChecked(eid == cur_expr)
            act.triggered.connect(lambda _c=False, _id=eid: self.set_expression(_id))
            expr_group.addAction(act)
            expr_menu.addAction(act)

        # 2. Quick Interactions submenu
        act_menu = menu.addMenu("✨ 互动一下")
        for zid, label in INTERACTIONS:
            act = QAction(label, act_menu)
            act.triggered.connect(lambda _c=False, _z=zid: self.trigger_interaction(_z))
            act_menu.addAction(act)

        # 3. Behavior mode submenu
        mode_menu = menu.addMenu("👀 动作模式")
        mode_group = QActionGroup(mode_menu)
        mode_group.setExclusive(True)
        cur_mode = str(self.cfg.get("followMode", "cursor"))
        for mid, label in [
            ("cursor", "🖱️ 跟随全局鼠标"),
            ("webcam", "📷 摄像头面部跟踪"),
            ("demo", "✨ 自动灵动演示"),
            ("manual", "🌙 安静待机"),
        ]:
            act = QAction(label, mode_menu)
            act.setCheckable(True)
            act.setChecked(mid == cur_mode)
            act.triggered.connect(lambda _c=False, _m=mid: self.set_follow_mode(_m))
            mode_group.addAction(act)
            mode_menu.addAction(act)

        mode_menu.addSeparator()
        act_cal = QAction("🎯 校准面捕正脸中心", mode_menu)
        act_cal.setEnabled(cur_mode == "webcam")
        act_cal.triggered.connect(self.calibrate_face)
        mode_menu.addAction(act_cal)

        # 4. Size presets
        size_menu = menu.addMenu("🔍 桌宠大小")
        for label, w in SIZE_PRESETS:
            act = QAction(label, size_menu)
            act.setCheckable(True)
            act.setChecked(abs(self.width() - w) <= 22)
            act.triggered.connect(lambda _c=False, _w=w: self.resize_pet(_w))
            size_menu.addAction(act)

        # 5. Character switch
        char_menu = menu.addMenu("🎀 切换角色")
        cur_char = str(self.cfg.get("characterId", "ziyun"))
        for cid, label in CHARACTERS:
            act = QAction(label, char_menu)
            act.setCheckable(True)
            act.setChecked(cid == cur_char)
            act.triggered.connect(lambda _c=False, _cid=cid: self.set_character(_cid))
            char_menu.addAction(act)

        menu.addSeparator()

        act_top = QAction("📌 窗口置顶", menu)
        act_top.setCheckable(True)
        act_top.setChecked(bool(self.cfg.get("alwaysOnTop", True)))
        act_top.triggered.connect(self.toggle_always_on_top)
        menu.addAction(act_top)

        act_ghost = QAction("👻 鼠标穿透锁定", menu)
        act_ghost.setCheckable(True)
        act_ghost.setChecked(bool(self.cfg.get("ghostLock", False)))
        act_ghost.triggered.connect(self.toggle_ghost_lock)
        menu.addAction(act_ghost)

        act_reset = QAction("🔄 回到右下角", menu)
        act_reset.triggered.connect(self.reset_position)
        menu.addAction(act_reset)

        act_studio = QAction("🌐 在浏览器打开完整 Studio", menu)
        act_studio.triggered.connect(self.open_full_studio)
        menu.addAction(act_studio)

        menu.addSeparator()

        act_quit = QAction("❌ 退出千问酱", menu)
        act_quit.triggered.connect(self.quit_pet)
        menu.addAction(act_quit)

        return menu

    def _show_context_menu(self, global_pos: QPoint) -> None:
        menu = self._build_menu()
        if IS_QT6:
            menu.exec(global_pos)
        else:
            menu.exec_(global_pos)

    def _update_tray_tooltip(self) -> None:
        if not hasattr(self, "tray") or not self.tray:
            return
        mode = str(self.cfg.get("followMode", "cursor"))
        if mode == "webcam":
            self.tray.setToolTip("千问酱 桌面宠物（📷 摄像头面部跟踪中 · 右键切换模式）")
        else:
            self.tray.setToolTip("千问酱 桌面宠物（右键切换表情/面捕 · 双击互动）")

    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(self)
        if not self.tray_icon.isNull():
            self.tray.setIcon(self.tray_icon)
        self._update_tray_tooltip()
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_tray_activated(self, reason: Any) -> None:
        if reason == TRAY_CONTEXT:
            self._show_context_menu(QCursor.pos())
        elif reason == TRAY_DBLCLICK:
            if not self.isVisible():
                self.show()
            self.raise_()
            self.trigger_interaction("headpat")


def main() -> int:
    parser = argparse.ArgumentParser(description="Qwen-live-2D Transparent Desktop Pet")
    parser.add_argument("--url", type=str, default="", help="Optional custom Live2D Studio base URL")
    parser.add_argument("--self-test", type=str, default="", help="Run automated visual self-test and save screenshot")
    parser.add_argument("--test-webcam", action="store_true", help="Test live webcam face tracking inside QtWebEngine")
    args = parser.parse_args()

    # Enable 8-bit alpha buffer for QtWebEngine translucent frameless window on Windows
    fmt = QSurfaceFormat.defaultFormat()
    fmt.setAlphaBufferSize(8)
    QSurfaceFormat.setDefaultFormat(fmt)

    QCoreApplication.setAttribute(AA_SHARE_GL, True)
    if not IS_QT6:
        QCoreApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
        QCoreApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    httpd: ThreadedTCPServer | None = None
    if args.url:
        base_url = args.url
    else:
        if not (DIST_DIR / "index.html").exists():
            msg = f"未找到前端资源目录：{DIST_DIR}\\index.html\n如从源码运行，请先执行 npm run build。"
            print(f"[Error] {msg}")
            if getattr(sys, "frozen", False):
                QMessageBox.critical(None, "千问酱桌宠 - 启动失败", msg)
            return 1
        httpd, port = start_local_server(DIST_DIR)
        base_url = f"http://127.0.0.1:{port}"

    cfg = load_config()
    pet = QwenDesktopPet(
        base_url=base_url,
        cfg=cfg,
        self_test_out=args.self_test or None,
        test_webcam=args.test_webcam,
    )
    pet.show()

    exit_code = app.exec() if IS_QT6 else app.exec_()
    if httpd is not None:
        httpd.shutdown()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
