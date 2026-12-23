#!/usr/bin/env python3
"""Transparent always-on-top HUD for NeuroDrive over City Car Driving 2.0.

The game is never modified. The overlay is a separate window that renders the
local Flask page (``http://127.0.0.1:5000/hud``) and forwards global hotkeys to
the NeuroDrive REST API.

Windows usage:
    python tools/hud_overlay.py
    python tools/hud_overlay.py --mode researcher
    python tools/hud_overlay.py --selftest-seconds 5

Requirements:
    python -m pip install -r requirements-overlay.txt

Hotkeys (configurable in config/hud.json):
    Ctrl+Alt+1  participant HUD
    Ctrl+Alt+2  researcher HUD
    Ctrl+Alt+3  hidden (recording continues)
    Ctrl+Alt+C  start / end CALM segment
    Ctrl+Alt+X  start / end STRESS segment
    Ctrl+Alt+B  start / end BASELINE segment
    Ctrl+Alt+S  start / end segment (segment_condition, default CALM)
    Ctrl+Alt+M  custom marker

The game must run in borderless-windowed mode; exclusive fullscreen hides every
overlay window.
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes
import json
import logging
import math
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

LOGGER = logging.getLogger("neurodrive.hud")

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = REPO_ROOT / "config" / "hud.json"
HUD_SERVER_EXIT_GRACE_S = 5.0

if __package__:
    from .hud_client import http_json
else:  # executed as `python tools/hud_overlay.py`
    from hud_client import http_json

DEFAULT_CONFIG: Dict[str, Any] = {
    "url": "http://127.0.0.1:5000/hud",
    "api_url": "http://127.0.0.1:5000",
    "stage_overlay": {
        "enabled": True,
        "url": "http://127.0.0.1:5000/stage-overlay",
        "width": 1280,
        "height": 170,
        "margin": 12,
    },
    "protocol_controls": {
        "enabled": True,
        "margin": 16,
    },
    "mode": "participant",
    "opacity": 0.94,
    "screen_index": 0,
    "modes": {
        "participant": {
            "width": 380,
            "height": 210,
            "anchor": "bottom-left",
            "margin": 24,
        },
        "researcher": {
            "width": 440,
            "height": 700,
            "anchor": "top-right",
            "margin": 24,
        },
    },
    "segment_condition": "CALM",
    "marker_name": "HUD_EVENT",
    "marker_label": "overlay hotkey",
    "hotkeys": {
        "participant": "ctrl+alt+1",
        "researcher": "ctrl+alt+2",
        "hidden": "ctrl+alt+3",
        "segment_calm": "ctrl+alt+c",
        "segment_stress": "ctrl+alt+x",
        "segment_baseline": "ctrl+alt+b",
        "segment": "ctrl+alt+s",
        "marker": "ctrl+alt+m",
    },
}

# Win32 constants
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
HWND_TOPMOST = -1
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010
WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000


# ----------------------------------------------------------------------
# Config and HTTP helpers
# ----------------------------------------------------------------------
def _deep_merge(base: Dict[str, Any], overlay: Dict[str, Any]) -> Dict[str, Any]:
    result = dict(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config(path: Path, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    config = DEFAULT_CONFIG
    if path.exists():
        try:
            with path.open("r", encoding="utf-8") as handle:
                config = _deep_merge(config, json.load(handle))
        except Exception as exc:
            LOGGER.warning("Could not read %s: %s (using defaults)", path, exc)
    else:
        LOGGER.warning("Config not found at %s; using defaults", path)
    if extra:
        config = _deep_merge(config, extra)
    return config


# ----------------------------------------------------------------------
# Win32 window helpers
# ----------------------------------------------------------------------
def _user32() -> Any:
    return ctypes.windll.user32


def make_click_through(hwnd: int) -> None:
    """Make the window ignore mouse input and stay out of Alt-Tab."""
    if sys.platform != "win32":
        return
    try:
        user32 = _user32()
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        style |= WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
    except Exception as exc:
        LOGGER.warning("Could not apply click-through style: %s", exc)


def make_topmost(hwnd: int) -> None:
    if sys.platform != "win32":
        return
    try:
        _user32().SetWindowPos(
            hwnd,
            HWND_TOPMOST,
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
        )
    except Exception as exc:
        LOGGER.warning("Could not raise the overlay above the game: %s", exc)


def parse_hotkey(text: str) -> Optional[Tuple[int, int]]:
    """Parse 'ctrl+alt+1' into (modifiers, virtual-key)."""
    if not text:
        return None
    mods = 0
    vk: Optional[int] = None
    for raw in str(text).split("+"):
        part = raw.strip().lower()
        if not part:
            continue
        if part in ("ctrl", "control"):
            mods |= MOD_CONTROL
        elif part in ("alt",):
            mods |= MOD_ALT
        elif part in ("shift",):
            mods |= MOD_SHIFT
        elif part in ("win", "meta", "super"):
            mods |= MOD_WIN
        elif len(part) >= 2 and part[0] == "f" and part[1:].isdigit():
            number = int(part[1:])
            if 1 <= number <= 24:
                vk = 0x70 + number - 1
        elif len(part) == 1 and part.isalnum():
            vk = ord(part.upper())
        elif part == "space":
            vk = 0x20
        elif part.startswith("num") and part[3:].isdigit():
            vk = 0x60 + int(part[3:])
        else:
            LOGGER.warning("Unsupported hotkey component: %r", part)
            return None
    if vk is None:
        return None
    return mods | MOD_NOREPEAT, vk


# ----------------------------------------------------------------------
# PySide6 overlay
# ----------------------------------------------------------------------
def run_overlay(args: argparse.Namespace) -> int:
    try:
        from PySide6.QtCore import QAbstractNativeEventFilter, QTimer, QUrl, Qt, Signal
        from PySide6.QtGui import QColor, QGuiApplication
        from PySide6.QtWebEngineWidgets import QWebEngineView
        from PySide6.QtWidgets import QApplication, QWidget
    except Exception as exc:  # pragma: no cover - depends on local install
        print("ERROR: PySide6 is not installed.")
        print(f"  {exc}")
        print("Install it with:")
        print("  python -m pip install -r requirements-overlay.txt")
        return 1

    config_path = Path(args.config).resolve() if args.config else DEFAULT_CONFIG_PATH
    overrides: Dict[str, Any] = {}
    if args.url:
        overrides["url"] = args.url
    if args.api_url:
        overrides["api_url"] = args.api_url
    if args.mode:
        overrides["mode"] = args.mode
    if args.opacity is not None:
        overrides["opacity"] = args.opacity
    if args.no_hotkeys:
        overrides["hotkeys"] = {}
    config = load_config(config_path, overrides)

    mode_config = config.get("modes", {})
    hotkeys = config.get("hotkeys", {}) or {}

    class HotkeyFilter(QAbstractNativeEventFilter):
        def __init__(self, callback: Callable[[int], None]) -> None:
            super().__init__()
            self._callback = callback

        def nativeEventFilter(self, event_type, message):  # noqa: N802 - Qt API
            if sys.platform == "win32":
                try:
                    if bytes(event_type) in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                        msg = ctypes.wintypes.MSG.from_address(int(message))
                        if msg.message == WM_HOTKEY:
                            self._callback(int(msg.wParam))
                            return True, 0
                except Exception:
                    pass
            return False, 0

    class HudWindow(QWebEngineView):
        toast_requested = Signal(str, str)
        server_lost = Signal()

        def __init__(self) -> None:
            super().__init__()
            self.setWindowTitle("NeuroDrive HUD")
            self.setWindowFlags(
                Qt.FramelessWindowHint
                | Qt.WindowStaysOnTopHint
                | Qt.Tool
                | Qt.WindowDoesNotAcceptFocus
            )
            self.setAttribute(Qt.WA_TranslucentBackground, True)
            self.setAttribute(Qt.WA_NoSystemBackground, True)
            self.setAttribute(Qt.WA_ShowWithoutActivating, True)
            self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            self.setContextMenuPolicy(Qt.NoContextMenu)
            self.setStyleSheet("background: transparent;")
            self.setWindowOpacity(float(config.get("opacity", 0.94)))

            page = self.page()
            page.setBackgroundColor(QColor(0, 0, 0, 0))
            page.setAudioMuted(True)

            self._registered_hotkeys: Dict[int, str] = {}
            self._action_for_id: Dict[int, str] = {}
            self._current_mode = str(config.get("mode", "participant"))
            self._last_visible_mode = (
                self._current_mode if self._current_mode in ("participant", "researcher") else "participant"
            )
            self._segment_active = False
            self._loaded = False
            self._hotkey_filter: Optional[HotkeyFilter] = None
            self._hotkey_ids: Dict[str, int] = {}

            self.toast_requested.connect(self._show_toast)
            self.server_lost.connect(self._on_server_lost)
            self._watch_stop = threading.Event()
            self.loadFinished.connect(self._on_load_finished)
            self.load(QUrl(str(config.get("url"))))
            threading.Thread(
                target=self._watch_server,
                name="hud-server-watch",
                daemon=True,
            ).start()

        # ----------------------------------------------------------
        # Window geometry / click-through
        # ----------------------------------------------------------
        def _screen_geometry(self):
            screens = QGuiApplication.screens()
            index = int(config.get("screen_index", 0) or 0)
            if not screens:
                return None
            if index < 0 or index >= len(screens):
                index = 0
            return screens[index].availableGeometry()

        def _place(self, mode: str) -> None:
            settings = mode_config.get(mode) or mode_config.get("participant") or {}
            geometry = self._screen_geometry()
            if geometry is None:
                return
            width = int(args.width or settings.get("width", 380))
            height = int(args.height or settings.get("height", 210))
            margin = int(settings.get("margin", 24))
            anchor = str(args.position or settings.get("anchor", "bottom-left")).lower()
            self.resize(width, height)
            if "left" in anchor:
                x = geometry.left() + margin
            elif "center" in anchor:
                x = geometry.center().x() - width // 2
            else:
                x = geometry.right() - width - margin + 1
            if "top" in anchor:
                y = geometry.top() + margin
            elif "middle" in anchor:
                y = geometry.center().y() - height // 2
            else:
                y = geometry.bottom() - height - margin + 1
            self.move(x, y)
            LOGGER.info("Mode %s -> %dx%d at (%d, %d) anchor=%s", mode, width, height, x, y, anchor)

        def _apply_native_styles(self) -> None:
            hwnd = int(self.winId())
            make_click_through(hwnd)
            make_topmost(hwnd)

        def showEvent(self, event):  # noqa: N802 - Qt API
            super().showEvent(event)
            QTimer.singleShot(0, self._apply_native_styles)

        # ----------------------------------------------------------
        # Modes
        # ----------------------------------------------------------
        def set_mode(self, mode: str) -> None:
            mode = mode if mode in ("participant", "researcher", "hidden") else "participant"
            if mode != "hidden":
                self._last_visible_mode = mode
            self._current_mode = mode
            if mode == "hidden":
                self.hide()
                stage = getattr(self, "stage_window", None)
                if stage is not None:
                    stage.hide_overlay()
                bar = getattr(self, "control_bar", None)
                if bar is not None:
                    bar.set_hud_visible(False)
                LOGGER.info("HUD hidden (recording continues)")
                return
            self._place(mode)
            self.show()
            self._apply_native_styles()
            self._run_js(f"window.setHudMode && window.setHudMode('{mode}')")
            stage = getattr(self, "stage_window", None)
            if stage is not None:
                stage.show_overlay()
            bar = getattr(self, "control_bar", None)
            if bar is not None:
                bar.set_hud_visible(True)
            LOGGER.info("HUD mode: %s", mode)

        def hide_hud(self) -> None:
            if self._current_mode == "hidden":
                return
            self.set_mode("hidden")

        def toggle_hidden(self) -> None:
            if self._current_mode == "hidden":
                self.set_mode(getattr(self, "_last_visible_mode", "participant") or "participant")
            else:
                self.hide_hud()

        def _run_js(self, script: str) -> None:
            if self._loaded:
                try:
                    self.page().runJavaScript(script)
                except Exception as exc:
                    LOGGER.debug("runJavaScript failed: %s", exc)

        def _show_toast(self, text: str, kind: str) -> None:
            if self._current_mode == "hidden":
                return
            escaped = json.dumps(str(text))
            kind_json = json.dumps(str(kind or ""))
            self._run_js(f"window.showToast && window.showToast({escaped}, {kind_json})")

        # ----------------------------------------------------------
        # Page lifecycle
        # ----------------------------------------------------------
        def _on_load_finished(self, ok: bool) -> None:
            if not ok:
                LOGGER.warning("HUD page failed to load; retrying in 2s")
                QTimer.singleShot(2000, lambda: self.load(QUrl(str(config.get("url")))))
                return
            self._loaded = True
            LOGGER.info("HUD page loaded: %s", config.get("url"))
            self._run_js(f"window.setHudMode && window.setHudMode('{self._current_mode}')")
            if args.selftest_seconds and args.selftest_seconds > 0:
                print(f"SELFTEST OK: loaded {config.get('url')}")
                QTimer.singleShot(int(args.selftest_seconds * 1000), QGuiApplication.quit)

        def _watch_server(self) -> None:
            """Close the overlay if the NeuroDrive server disappears for good."""
            api = str(config.get("api_url", "http://127.0.0.1:5000")).rstrip("/")
            ever_online = False
            offline_since: Optional[float] = None
            while not self._watch_stop.wait(2.0):
                status, _ = http_json(f"{api}/api/state", timeout=2.0)
                if status == 200:
                    ever_online = True
                    offline_since = None
                    continue
                if not ever_online:
                    continue
                if offline_since is None:
                    offline_since = time.monotonic()
                elif time.monotonic() - offline_since >= HUD_SERVER_EXIT_GRACE_S:
                    LOGGER.warning(
                        "NeuroDrive server offline for %.0fs; closing the HUD.",
                        HUD_SERVER_EXIT_GRACE_S,
                    )
                    self.server_lost.emit()
                    return

        def _on_server_lost(self) -> None:
            self._watch_stop.set()
            app = QApplication.instance()
            if app is not None:
                app.quit()

        # ----------------------------------------------------------
        # Hotkeys
        # ----------------------------------------------------------
        def register_hotkeys(self) -> None:
            if not hotkeys or sys.platform != "win32":
                LOGGER.info("Global hotkeys disabled")
                return
            self._hotkey_filter = HotkeyFilter(self._on_hotkey)
            QApplication.instance().installNativeEventFilter(self._hotkey_filter)
            hwnd = int(self.winId())
            for index, (action, text) in enumerate(hotkeys.items(), start=1):
                parsed = parse_hotkey(str(text))
                if not parsed:
                    LOGGER.warning("Invalid hotkey for %s: %r", action, text)
                    continue
                mods, vk = parsed
                if _user32().RegisterHotKey(hwnd, index, mods, vk):
                    self._action_for_id[index] = action
                    self._hotkey_ids[action] = index
                    LOGGER.info("Hotkey %s -> %s", text, action)
                else:
                    LOGGER.warning(
                        "Could not register %s (%s); it may be used by another app",
                        text,
                        action,
                    )

        def _on_hotkey(self, hotkey_id: int) -> None:
            action = self._action_for_id.get(hotkey_id)
            if not action:
                return
            LOGGER.info("Hotkey action: %s", action)
            if action in ("participant", "researcher"):
                self.set_mode(action)
                return
            if action == "hidden":
                self.toggle_hidden()
                return
            segment_actions = {
                "segment": None,
                "segment_calm": "CALM",
                "segment_stress": "STRESS",
                "segment_baseline": "BASELINE",
            }
            if action in segment_actions:
                self._toggle_segment(segment_actions[action])
                return
            if action == "marker":
                self._send_marker()

        # ----------------------------------------------------------
        # REST actions (worker threads keep the UI responsive)
        # ----------------------------------------------------------
        def _async(self, func: Callable[[], None]) -> None:
            threading.Thread(target=func, name="hud-action", daemon=True).start()

        def _toast(self, text: str, kind: str = "") -> None:
            self.toast_requested.emit(str(text), str(kind))

        def _toggle_segment(self, condition: Optional[str] = None) -> None:
            def worker() -> None:
                api = str(config.get("api_url")).rstrip("/")
                status, state = http_json(f"{api}/api/state")
                if status != 200:
                    self._toast("NeuroDrive server offline", "error")
                    return
                session = state.get("session") or {}
                if not session.get("active"):
                    self._toast("No active session - start one in the dashboard", "error")
                    return
                segment = state.get("segment") or {}
                if segment.get("active"):
                    status, body = http_json(f"{api}/api/segment/end", payload={})
                    if status == 200:
                        self._segment_active = False
                        self._toast("Segment ended")
                    else:
                        self._toast(str(body.get("error") or "Could not end segment"), "error")
                else:
                    selected = str(condition or config.get("segment_condition") or "CALM").upper()
                    status, body = http_json(
                        f"{api}/api/segment/start",
                        payload={"condition": selected, "label": "HUD hotkey"},
                    )
                    if status == 200:
                        self._segment_active = True
                        self._toast(f"Segment started: {selected}")
                    else:
                        self._toast(str(body.get("error") or "Could not start segment"), "error")

            self._async(worker)

        def _send_marker(self) -> None:
            def worker() -> None:
                api = str(config.get("api_url")).rstrip("/")
                status, state = http_json(f"{api}/api/state")
                if status != 200:
                    self._toast("NeuroDrive server offline", "error")
                    return
                session = state.get("session") or {}
                if not session.get("active"):
                    self._toast("No active session - marker ignored", "error")
                    return
                marker = str(config.get("marker_name") or "HUD_EVENT")
                label = str(config.get("marker_label") or "overlay hotkey")
                status, body = http_json(
                    f"{api}/api/marker",
                    payload={"marker": marker, "label": label},
                )
                if status == 200:
                    self._toast(f"Marker: {marker}")
                else:
                    self._toast(str(body.get("error") or "Marker failed"), "error")

            self._async(worker)

        # ----------------------------------------------------------
        # Cleanup
        # ----------------------------------------------------------
        def closeEvent(self, event):  # noqa: N802 - Qt API
            self._watch_stop.set()
            if sys.platform == "win32":
                hwnd = int(self.winId())
                for hotkey_id in list(self._action_for_id):
                    try:
                        _user32().UnregisterHotKey(hwnd, hotkey_id)
                    except Exception:
                        pass
            super().closeEvent(event)

    stage_config = config.get("stage_overlay") or {}
    stage_enabled = bool(stage_config.get("enabled", True))
    stage_url = str(stage_config.get("url") or "http://127.0.0.1:5000/stage-overlay")

    class StageOverlayWindow(QWebEngineView):
        """Compact click-through top-center protocol prompt banner.

        Never full-screen and never darkens the desktop: the full dark backdrop
        and videos live only inside the browser dashboard tab.
        """

        def __init__(self) -> None:
            super().__init__()
            self.setWindowTitle("NeuroDrive Stage Overlay")
            self.setWindowFlags(
                Qt.FramelessWindowHint
                | Qt.WindowStaysOnTopHint
                | Qt.Tool
                | Qt.WindowDoesNotAcceptFocus
            )
            self.setAttribute(Qt.WA_TranslucentBackground, True)
            self.setAttribute(Qt.WA_NoSystemBackground, True)
            self.setAttribute(Qt.WA_ShowWithoutActivating, True)
            self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            self.setContextMenuPolicy(Qt.NoContextMenu)
            self.setStyleSheet("background: transparent;")
            page = self.page()
            page.setBackgroundColor(QColor(0, 0, 0, 0))
            page.setAudioMuted(True)
            self._visible_enabled = True
            self._loaded = False
            self._place_banner()
            self.loadFinished.connect(self._on_load_finished)
            self.load(QUrl(stage_url))

        def _place_banner(self) -> None:
            geometry = window._screen_geometry()
            if geometry is None:
                return
            margin = int(stage_config.get("margin", 12) or 12)
            width = min(int(stage_config.get("width", 1280) or 1280), max(320, geometry.width() - margin * 2))
            height = min(int(stage_config.get("height", 170) or 170), max(90, geometry.height() - margin * 2))
            x = geometry.center().x() - width // 2
            y = geometry.top() + margin
            self.setGeometry(x, y, width, height)

        def _apply_native_styles(self) -> None:
            hwnd = int(self.winId())
            make_click_through(hwnd)
            make_topmost(hwnd)

        def showEvent(self, event):  # noqa: N802 - Qt API
            super().showEvent(event)
            QTimer.singleShot(0, self._apply_native_styles)

        def _on_load_finished(self, ok: bool) -> None:
            if not ok:
                QTimer.singleShot(2000, lambda: self.load(QUrl(stage_url)))
                return
            self._loaded = True
            self._apply_native_styles()
            self._send_enabled()

        def _send_enabled(self) -> None:
            if not self._loaded:
                return
            flag = "true" if self._visible_enabled else "false"
            try:
                self.page().runJavaScript(f"window.setStageOverlayEnabled && window.setStageOverlayEnabled({flag})")
            except Exception:
                pass

        def show_overlay(self) -> None:
            self._visible_enabled = True
            self._place_banner()
            self.show()
            self._apply_native_styles()
            self._send_enabled()

        def hide_overlay(self) -> None:
            self._visible_enabled = False
            self._send_enabled()
            self.hide()

    class ProtocolControlBar(QWidget):
        """Small clickable always-on-top bar: Pause/Play, Next, Hide HUD, Exit."""

        state_changed = Signal(object)

        def __init__(self) -> None:
            super().__init__()
            from PySide6.QtGui import QKeySequence, QShortcut
            from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton

            controls_config = config.get("protocol_controls") or {}
            self._margin = int(controls_config.get("margin", 16) or 16)
            self._stop_event = threading.Event()
            self._hud_visible = True
            self._state: Optional[Dict[str, Any]] = None
            self._exit_armed_until = 0.0
            self._posting = False
            self._timer_segment = ""
            self._timer_base_remaining: Optional[float] = None
            self._timer_base_at = 0.0
            self._timer_running = False
            self._last_label_text = ""
            self.setWindowTitle("NeuroDrive Protocol Controls")
            self.setObjectName("protocolControlBar")
            self.setWindowFlags(
                Qt.FramelessWindowHint
                | Qt.WindowStaysOnTopHint
                | Qt.Tool
            )
            self.setFocusPolicy(Qt.StrongFocus)
            self.setAttribute(Qt.WA_ShowWithoutActivating, True)
            self.setStyleSheet(
                "#protocolControlBar { background: rgba(4, 1, 3, 0.95); "
                "border: 1px solid rgba(255, 133, 162, 0.55); border-radius: 16px; }"
                "#protocolControlBar QLabel { color: #ffffff; font: 700 14px 'Segoe UI'; "
                "padding: 2px 8px; letter-spacing: 0.3px; }"
                "#protocolControlBar QPushButton { background: rgba(255, 255, 255, 0.09); "
                "color: #ffffff; border: 1px solid rgba(255, 255, 255, 0.22); "
                "border-radius: 10px; padding: 8px 14px; font: 700 13px 'Segoe UI'; }"
                "#protocolControlBar QPushButton:hover { background: rgba(255, 133, 162, 0.3); }"
                "#protocolControlBar QPushButton:disabled { color: rgba(255, 255, 255, 0.32); "
                "border-color: rgba(255, 255, 255, 0.1); background: rgba(255, 255, 255, 0.03); }"
                "#protocolControlBar QPushButton#pcExitBtn { border-color: rgba(248, 113, 113, 0.7); "
                "color: #ffd1d1; }"
                "#protocolControlBar QPushButton#pcHideBtn { border-color: rgba(255, 209, 102, 0.55); "
                "color: #ffe6b0; }"
                "#protocolControlBar QPushButton#pcGateBtn { background: #ffd166; color: #20040c; "
                "border: none; }"
            )
            layout = QHBoxLayout(self)
            layout.setContentsMargins(14, 8, 14, 8)
            layout.setSpacing(8)
            self.stage_label = QLabel("PROTOCOL")
            self.gate_btn = QPushButton("Start Scenario")
            self.gate_btn.setObjectName("pcGateBtn")
            self.pause_btn = QPushButton("Pause")
            self.next_btn = QPushButton("Next Stage")
            self.hide_btn = QPushButton("Hide HUD")
            self.hide_btn.setObjectName("pcHideBtn")
            self.exit_btn = QPushButton("Exit")
            self.exit_btn.setObjectName("pcExitBtn")
            for widget in (
                self.stage_label,
                self.gate_btn,
                self.pause_btn,
                self.next_btn,
                self.hide_btn,
                self.exit_btn,
            ):
                layout.addWidget(widget)
            self.gate_btn.clicked.connect(self._on_gate)
            self.pause_btn.clicked.connect(self._on_pause)
            self.next_btn.clicked.connect(self._on_next)
            self.hide_btn.clicked.connect(self._on_hide_hud)
            self.exit_btn.clicked.connect(self._on_exit)
            self._esc_shortcut = QShortcut(QKeySequence(Qt.Key_Escape), self)
            self._esc_shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            self._esc_shortcut.activated.connect(self._on_hide_hud)
            self.gate_btn.hide()
            self.adjustSize()
            self.state_changed.connect(self._apply_state, Qt.QueuedConnection)
            self._timer = QTimer(self)
            self._timer.timeout.connect(self._refresh_timer)
            self._timer.start(500)
            threading.Thread(
                target=self._poll_loop,
                name="protocol-controls-poll",
                daemon=True,
            ).start()

        def _fmt_clock(self, seconds: Any) -> str:
            try:
                value = max(0, int(math.ceil(float(seconds))))
            except Exception:
                return "--:--"
            return f"{value // 60:02d}:{value % 60:02d}"

        def _set_stage_label(self, text: str) -> None:
            if text != self._last_label_text:
                self._last_label_text = text
                self.stage_label.setText(text)

        def _refresh_timer(self) -> None:
            if not self._timer_running or self._timer_base_remaining is None:
                return
            elapsed = max(0.0, time.monotonic() - self._timer_base_at)
            remaining = max(0.0, self._timer_base_remaining - elapsed)
            self._set_stage_label(f"{self._timer_segment} · {self._fmt_clock(remaining)}")

        def _poll_loop(self) -> None:
            api = str(config.get("api_url", "http://127.0.0.1:5000")).rstrip("/")
            while not self._stop_event.wait(1.0):
                try:
                    status, state = http_json(f"{api}/api/state", timeout=1.0)
                    self.state_changed.emit(state if status == 200 and isinstance(state, dict) else None)
                except Exception:
                    self.state_changed.emit(None)

        def _post(self, path: str, payload: Optional[Dict[str, Any]] = None) -> None:
            if self._posting:
                return
            self._posting = True
            api = str(config.get("api_url", "http://127.0.0.1:5000")).rstrip("/")

            def worker() -> None:
                try:
                    http_json(f"{api}{path}", payload=payload or {}, timeout=5.0)
                finally:
                    self._posting = False

            threading.Thread(target=worker, name="protocol-control-action", daemon=True).start()

        def _on_pause(self) -> None:
            protocol = self._state or {}
            path = "/api/protocol/resume" if protocol.get("state") == "user_paused" else "/api/protocol/pause"
            self._post(path)

        def _on_next(self) -> None:
            self._post("/api/protocol/next-stage")

        def _on_exit(self) -> None:
            if time.monotonic() < self._exit_armed_until:
                self._exit_armed_until = 0.0
                self.exit_btn.setText("Exit")
                self._post("/api/protocol/exit")
            else:
                self._exit_armed_until = time.monotonic() + 3.0
                self.exit_btn.setText("Confirm Exit")
                QTimer.singleShot(3100, self._reset_exit_label)

        def _reset_exit_label(self) -> None:
            if time.monotonic() >= self._exit_armed_until:
                self._exit_armed_until = 0.0
                self.exit_btn.setText("Exit")

        def _on_gate(self) -> None:
            protocol = self._state or {}
            if not protocol.get("manual_gate") or protocol.get("state") != "paused":
                return
            stage_id = str(protocol.get("stage_id") or "")
            if stage_id:
                self._post("/api/protocol/start-scenario", {"gate": stage_id})

        def _on_hide_hud(self) -> None:
            try:
                window.hide_hud()
            except Exception:
                self.hide()

        def keyPressEvent(self, event):  # noqa: N802 - Qt API
            if event.key() == Qt.Key_Escape:
                self._on_hide_hud()
                event.accept()
                return
            super().keyPressEvent(event)

        def _apply_state(self, state: Any) -> None:
            protocol = state.get("protocol") if isinstance(state, dict) else None
            self._state = protocol if isinstance(protocol, dict) else None
            if not self._state:
                self._timer_running = False
                self._apply_visibility()
                return
            protocol = self._state
            state_name = str(protocol.get("state") or "")
            if state_name in ("completed", "exited", "aborted"):
                self._timer_running = False
                # Dismiss the whole overlay cleanly once the protocol is done/exited.
                try:
                    window.hide_hud()
                except Exception:
                    self.hide()
                return
            stage_id = str(protocol.get("stage_id") or "")
            gate_info = protocol.get("questionnaire_gate") if isinstance(protocol.get("questionnaire_gate"), dict) else None
            if state_name == "questionnaire_gate" and gate_info:
                segment = "QUESTIONNAIRE"
            else:
                segment = str(protocol.get("segment_label") or stage_id or "PROTOCOL")
            self._timer_segment = segment
            if state_name == "running":
                try:
                    base = max(0.0, float(protocol.get("stage_remaining_s")))
                except Exception:
                    base = 0.0
                self._timer_running = True
                self._timer_base_remaining = base
                self._timer_base_at = time.monotonic()
                timer_text = self._fmt_clock(base)
            else:
                self._timer_running = False
                if state_name == "paused":
                    timer_text = "PAUSED"
                elif state_name == "questionnaire_gate":
                    timer_text = "FORM DUE"
                elif state_name == "completed":
                    timer_text = "DONE"
                elif state_name == "waiting_for_stream":
                    timer_text = "WAIT"
                else:
                    timer_text = self._fmt_clock(protocol.get("stage_remaining_s"))
            self._set_stage_label(f"{segment} · {timer_text}")

            paused_by_user = state_name == "user_paused" or bool(protocol.get("paused_by_user"))
            self.pause_btn.setText("Play" if paused_by_user else "Pause")
            self.pause_btn.setEnabled(bool(protocol.get("can_resume") if paused_by_user else protocol.get("can_pause")))
            self.next_btn.setEnabled(bool(protocol.get("can_next")))
            self.exit_btn.setEnabled(bool(protocol.get("can_exit")))
            if time.monotonic() < self._exit_armed_until:
                self.exit_btn.setText("Confirm Exit")
            else:
                self.exit_btn.setText("Exit")
            is_gate = bool(protocol.get("manual_gate") and state_name == "paused")
            self.gate_btn.setVisible(is_gate)
            if is_gate:
                self.gate_btn.setText(str(protocol.get("button_label") or "Start Scenario"))
                self.gate_btn.setEnabled(True)
            self.adjustSize()
            self._apply_visibility()

        def _active(self) -> bool:
            if not self._state or not self._state.get("enabled"):
                return False
            return str(self._state.get("state") or "") in ("running", "user_paused", "paused", "questionnaire_gate")

        def _apply_visibility(self) -> None:
            if self._hud_visible and self._active():
                self._place()
                if not self.isVisible():
                    self.show()
                self.raise_()
                self._apply_topmost()
            else:
                self.hide()

        def _place(self) -> None:
            geometry = window._screen_geometry()
            if geometry is None:
                return
            self.adjustSize()
            width = self.width()
            height = self.height()
            x = geometry.center().x() - width // 2
            y = geometry.bottom() - height - self._margin + 1
            self.move(x, y)

        def _apply_topmost(self) -> None:
            try:
                make_topmost(int(self.winId()))
            except Exception:
                pass

        def showEvent(self, event):  # noqa: N802 - Qt API
            super().showEvent(event)
            QTimer.singleShot(0, self._apply_topmost)

        def set_hud_visible(self, visible: bool) -> None:
            self._hud_visible = bool(visible)
            self._apply_visibility()

        def stop(self) -> None:
            self._stop_event.set()
            self.hide()

    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("NeuroDrive HUD")

    window = HudWindow()
    stage_window: Optional[StageOverlayWindow] = None
    if stage_enabled:
        stage_window = StageOverlayWindow()
        window.stage_window = stage_window
    controls_config = config.get("protocol_controls") or {}
    controls_enabled = bool(controls_config.get("enabled", True))
    control_bar: Optional[ProtocolControlBar] = None
    if controls_enabled:
        control_bar = ProtocolControlBar()
        window.control_bar = control_bar
    window.set_mode(str(config.get("mode", "participant")))
    if stage_window is not None and window._current_mode != "hidden":
        stage_window.show_overlay()
    if control_bar is not None:
        app.aboutToQuit.connect(control_bar.stop)
    window.register_hotkeys()

    if args.selftest_seconds:
        LOGGER.info("Selftest mode: quitting after %.1fs", args.selftest_seconds)
        QTimer.singleShot(int((args.selftest_seconds + 2) * 1000), app.quit)

    return int(app.exec())


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Transparent NeuroDrive HUD overlay for City Car Driving 2.0"
    )
    parser.add_argument("--config", help=f"config path (default: {DEFAULT_CONFIG_PATH})")
    parser.add_argument("--url", help="HUD page URL (default: http://127.0.0.1:5000/hud)")
    parser.add_argument("--api-url", help="NeuroDrive API base URL")
    parser.add_argument(
        "--mode",
        choices=("participant", "researcher", "hidden"),
        help="initial HUD mode",
    )
    parser.add_argument("--position", help="override anchor, e.g. bottom-left or top-right")
    parser.add_argument("--width", type=int, help="override window width")
    parser.add_argument("--height", type=int, help="override window height")
    parser.add_argument("--opacity", type=float, help="window opacity 0.1-1.0")
    parser.add_argument("--no-hotkeys", action="store_true", help="disable global hotkeys")
    parser.add_argument(
        "--selftest-seconds",
        type=float,
        default=0.0,
        help="load the page, print SELFTEST OK, then exit",
    )
    return parser


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )
    args = build_parser().parse_args()
    return run_overlay(args)


if __name__ == "__main__":
    sys.exit(main())
