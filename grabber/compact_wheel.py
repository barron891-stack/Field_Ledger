"""Compact wheel overlay windows for the live Field Ledger app."""

from __future__ import annotations

import ctypes
import json
import threading
import time
from ctypes import wintypes
from pathlib import Path

from grabber.store import get_setting, set_setting

COMPACT_WHEEL_KEY = "compact_wheel"
WHEEL_TITLE = "Field Ledger Wheel"
PANEL_TITLE = "Field Ledger Tab"
WHEEL_SIZE = 125
PANEL_WIDTH = 680
PANEL_HEIGHT = 520
PANEL_IDLE_OPACITY = 0.5
VK_LBUTTON = 0x01
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
LWA_ALPHA = 0x00000002
DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)
ALLOWED_VIEWS = (
    "dashboard",
    "logs",
    "items",
    "skills",
    "crafting",
    "pokemon",
    "shunting",
    "moves",
    "abilities",
)


def compact_wheel_on(conn) -> bool:
    return get_setting(conn, COMPACT_WHEEL_KEY, "0") == "1"


def set_compact_wheel_flag(conn, enabled: bool) -> None:
    set_setting(conn, COMPACT_WHEEL_KEY, "1" if enabled else "0")


def _game_client_rect() -> tuple[int, int, int, int] | None:
    """Return the game-client window rect in logical pixels."""
    user32 = ctypes.windll.user32
    found: dict[str, int] = {}

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _enum(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        title = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, title, 512)
        if "game-client" not in title.value.lower():
            return True
        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return True
        dpi = 96
        try:
            dpi = int(user32.GetDpiForWindow(hwnd) or 96)
        except Exception:
            dpi = 96
        scale = max(dpi / 96.0, 1.0)
        found["x"] = int(rect.left / scale)
        found["y"] = int(rect.top / scale)
        found["w"] = int((rect.right - rect.left) / scale)
        found["h"] = int((rect.bottom - rect.top) / scale)
        return False

    try:
        user32.EnumWindows(_enum, 0)
    except Exception:
        return None
    if found.get("w", 0) < 50 or found.get("h", 0) < 50:
        return None
    return found["x"], found["y"], found["w"], found["h"]


def _point_on_screen(x: int, y: int) -> bool:
    user32 = ctypes.windll.user32
    left = int(user32.GetSystemMetrics(76))
    top = int(user32.GetSystemMetrics(77))
    width = int(user32.GetSystemMetrics(78))
    height = int(user32.GetSystemMetrics(79))
    return left <= x <= left + width - 40 and top <= y <= top + height - 40


class _Margins(ctypes.Structure):
    _fields_ = (
        ("cxLeftWidth", ctypes.c_int),
        ("cxRightWidth", ctypes.c_int),
        ("cyTopHeight", ctypes.c_int),
        ("cyBottomHeight", ctypes.c_int),
    )


def _wheel_hwnd(window, title: str = WHEEL_TITLE) -> int:
    native = getattr(window, "native", None)
    if native is not None:
        try:
            handle = native.Handle
            return int(handle.ToInt64() if hasattr(handle, "ToInt64") else handle.ToInt32())
        except Exception:
            pass
    try:
        return int(ctypes.windll.user32.FindWindowW(None, title) or 0)
    except Exception:
        return 0


def _clip_round(hwnd: int) -> None:
    user32 = ctypes.windll.user32
    rect = wintypes.RECT()
    if not hwnd or not user32.GetClientRect(hwnd, ctypes.byref(rect)):
        return
    width = int(rect.right - rect.left)
    height = int(rect.bottom - rect.top)
    if width < 8 or height < 8:
        return
    region = ctypes.windll.gdi32.CreateEllipticRgn(0, 0, width + 1, height + 1)
    if region:
        user32.SetWindowRgn(hwnd, region, True)


def _shape_wheel_window(window) -> None:
    """Drop the square native box so only the round wheel stays visible."""
    native = getattr(window, "native", None)
    hwnd = _wheel_hwnd(window)
    if native is None or not hwnd:
        return
    try:
        from System import Func, Type
        from System.Drawing import Color

        key = Color.FromArgb(255, 255, 0, 255)

        def paint() -> None:
            native.AllowTransparency = True
            native.BackColor = key
            native.TransparencyKey = key
            webview = getattr(native, "webview", None)
            if webview is not None:
                webview.DefaultBackgroundColor = key
            browser = getattr(native, "browser", None)
            if browser is not None:
                browser.DefaultBackgroundColor = key

        if getattr(native, "InvokeRequired", False):
            native.Invoke(Func[Type](paint))
        else:
            paint()
    except Exception:
        pass
    _clip_round(hwnd)


class CompactWheelOverlay:
    """Keep a small always-on-top wheel, and open tabs in a panel beside it."""

    def __init__(self, session, main, saved: dict, api, root: Path):
        self.session = session
        self.main = main
        self.saved = saved
        self.api = api
        self.root = Path(root)
        self.wheel = None
        self.panel = None
        self.enabled = False
        self.expanded = False
        self.view = ""
        self._lock = threading.Lock()
        self._job = 0
        self._wheel_shaped = False
        self._panel_opacity = 1.0
        self._watch_started = False
        self._watch_stop = threading.Event()
        self.started = False

    def set_enabled(self, enabled: bool) -> None:
        with self._lock:
            if enabled:
                self._enter_wheel()
            else:
                self._leave_wheel()

    def schedule_enabled(self, enabled: bool) -> None:
        self._later(lambda: self.set_enabled(enabled))

    def open_tab(self, view: str) -> str:
        name = str(view or "").strip()
        if name not in ALLOWED_VIEWS:
            raise ValueError("Choose a Field Ledger tab.")
        with self._lock:
            if not self.enabled:
                self._enter_wheel()
            if self.expanded and self.view == name:
                self._hide_panel()
            else:
                self._show_tab(name)
        return name

    def schedule_tab(self, view: str) -> str:
        name = str(view or "").strip()
        if name not in ALLOWED_VIEWS:
            raise ValueError("Choose a Field Ledger tab.")
        self._later(lambda: self.open_tab(name))
        return name

    def collapse(self) -> None:
        with self._lock:
            if not self.enabled:
                return
            self._hide_panel()

    def move_by(self, dx: int, dy: int) -> None:
        if not self.enabled or self.wheel is None:
            return
        try:
            x = int(self.wheel.x) + int(dx)
            y = int(self.wheel.y) + int(dy)
            self.wheel.move(x, y)
        except Exception:
            return
        self.remember_wheel_place()

    def remember_main_geometry(self) -> bool:
        return not self.enabled

    def apply_startup(self) -> None:
        enabled = False
        with self.session._lock:
            enabled = compact_wheel_on(self.session.conn)
        self.started = True
        if enabled:
            self.schedule_enabled(True)

    def _persist_enabled(self, enabled: bool) -> None:
        try:
            with self.session._lock:
                set_compact_wheel_flag(self.session.conn, enabled)
        except Exception:
            return

    def remember_wheel_place(self) -> None:
        if not self.enabled or self.wheel is None:
            return
        try:
            x = int(self.wheel.x)
            y = int(self.wheel.y)
            expanded = bool(self.expanded)
        except Exception:
            return

        def save() -> None:
            try:
                with self.session._lock:
                    set_setting(self.session.conn, "compact_wheel_place", f"{x},{y}")
                    self.session.conn.commit()
                if expanded:
                    self._place_panel()
            except Exception:
                return

        threading.Thread(target=save, daemon=True).start()

    def on_main_closing(self) -> None:
        self._destroy(self.panel)
        self._destroy(self.wheel)

    def on_wheel_closing(self) -> None:
        if self.enabled:
            self.enabled = False
            self.expanded = False
            self._persist_enabled(False)
            self._destroy(self.panel)
            self._show(self.main)
            self._set_on_top(self.main, False)
            self._restore_main()

    def _later(self, fn) -> None:
        self._job += 1
        job = self._job

        def run() -> None:
            if job != self._job:
                return
            try:
                fn()
            except Exception:
                self._show(self.main)

        timer = threading.Timer(0.25, run)
        timer.daemon = True
        timer.start()

    def _enter_wheel(self) -> None:
        if not self.enabled:
            self._snapshot_main()
        self.enabled = True
        self._persist_enabled(True)
        self._ensure_watch()
        self._ensure_wheel()
        if self.wheel is None:
            self.enabled = False
            self._persist_enabled(False)
            self._show(self.main)
            return
        self._hide_panel()
        self._place_wheel()
        self._set_on_top(self.wheel, True)
        self._reveal_wheel()
        self._hide(self.main)
        self._set_on_top(self.main, False)

    def _leave_wheel(self) -> None:
        self.enabled = False
        self.expanded = False
        self.view = ""
        self._persist_enabled(False)
        self._hide(self.panel)
        self._hide(self.wheel)
        self._restore_main()
        self._set_on_top(self.main, False)
        self._show(self.main)

    def _show_tab(self, view: str) -> None:
        self.expanded = True
        self.view = view
        self._ensure_panel(view)
        self._place_panel()
        self._set_on_top(self.panel, True)
        self._show(self.panel)
        self._set_panel_opacity(1.0 if self._pointer_over_overlay() else PANEL_IDLE_OPACITY)
        self._set_on_top(self.wheel, True)
        self._reveal_wheel()

    def _hide_panel(self) -> None:
        self.expanded = False
        self.view = ""
        self._set_panel_opacity(1.0)
        self._hide(self.panel)
        if self.enabled:
            self._set_on_top(self.wheel, True)
            self._reveal_wheel()

    def _ensure_wheel(self) -> None:
        if self.wheel is not None:
            return
        from grabber.native_wheel import NativeWheel

        self.wheel = NativeWheel(
            self.root,
            on_tab=lambda view: self.schedule_tab(view),
            on_off=lambda: self.schedule_enabled(False),
            on_move=self.remember_wheel_place,
            on_center=self.collapse,
            on_close=self.on_wheel_closing,
        )

    def _ensure_panel(self, view: str) -> None:
        url = self._tab_url(view)
        if self.panel is None:
            self.panel = self._create_window(
                PANEL_TITLE,
                url,
                width=PANEL_WIDTH,
                height=PANEL_HEIGHT,
                frameless=True,
                easy_drag=True,
                shadow=True,
                on_top=True,
                hidden=False,
                background_color="#070d16",
                min_size=(420, 320),
            )
            if self.panel is not None:
                try:
                    self.panel.events.loaded += self._on_panel_loaded
                except Exception:
                    pass
            return
        self._open_panel_view(view)

    def _on_panel_loaded(self) -> None:
        if self.expanded and self.view:
            self._open_panel_view(self.view)

    def _open_panel_view(self, view: str) -> None:
        if self.panel is None:
            return
        # load_url() clears pywebview's ready flag. A hash-only change often does not
        # reload the page, so later API replies never reach the tab and it stays on Loading.
        script = (
            "(function(){"
            f"var view={json.dumps(view)};"
            "var next='compact_tab='+view;"
            "if(((location.hash||'').replace(/^#/,''))===next){"
            "if(window.FieldLedgerOpenCompactTab){window.FieldLedgerOpenCompactTab(view);}"
            "}else{location.hash=next;}"
            "})()"
        )
        try:
            self.panel.run_js(script)
        except Exception:
            return

    def _tab_url(self, view: str) -> str:
        # WebView2 treats a file URL query string as part of the path and shows File not found.
        return (self.root / "index.html").resolve().as_uri() + "#compact_tab=" + view

    def _create_window(self, title: str, url: str, **kwargs):
        import webview

        def build():
            return webview.create_window(title, url, js_api=self.api, **kwargs)

        if threading.current_thread() is not threading.main_thread():
            return build()
        holder: dict = {}
        done = threading.Event()

        def run() -> None:
            try:
                holder["window"] = build()
            finally:
                done.set()

        threading.Thread(target=run, daemon=True).start()
        done.wait(8)
        return holder.get("window")

    def _place_wheel(self) -> None:
        if self.wheel is None:
            return
        place = ""
        with self.session._lock:
            place = get_setting(self.session.conn, "compact_wheel_place", "")
        parts = place.split(",")
        x = y = None
        if len(parts) == 2:
            try:
                saved_x = int(parts[0])
                saved_y = int(parts[1])
            except ValueError:
                saved_x = saved_y = None
            if saved_x is not None and _point_on_screen(saved_x, saved_y):
                game = _game_client_rect()
                if game is None or (
                    game[0] - 40 <= saved_x <= game[0] + game[2]
                    and game[1] - 40 <= saved_y <= game[1] + game[3]
                ):
                    x, y = saved_x, saved_y
        if x is None or y is None:
            game = _game_client_rect()
            if game is not None:
                x = game[0] + game[2] - WHEEL_SIZE - 18
                y = game[1] + max(18, (game[3] - WHEEL_SIZE) // 2)
            elif self.saved.get("x") is not None and self.saved.get("y") is not None:
                x = int(self.saved["x"]) + 24
                y = int(self.saved["y"]) + 24
        try:
            self.wheel.resize(WHEEL_SIZE, WHEEL_SIZE)
            if x is not None and y is not None:
                self.wheel.move(int(x), int(y))
        except Exception:
            return

    def _place_panel(self) -> None:
        if self.panel is None or self.wheel is None:
            return
        try:
            wheel_x = int(self.wheel.x)
            wheel_y = int(self.wheel.y)
        except Exception:
            return
        panel_x = wheel_x - PANEL_WIDTH - 10
        if panel_x < 0:
            panel_x = wheel_x + WHEEL_SIZE + 10
        panel_y = wheel_y + (WHEEL_SIZE // 2) - (PANEL_HEIGHT // 2)
        if panel_y < 0:
            panel_y = 0
        try:
            self.panel.resize(PANEL_WIDTH, PANEL_HEIGHT)
            self.panel.move(panel_x, panel_y)
        except Exception:
            return

    def _snapshot_main(self) -> None:
        try:
            self.saved["width"] = int(self.main.width)
            self.saved["height"] = int(self.main.height)
            self.saved["x"] = int(self.main.x)
            self.saved["y"] = int(self.main.y)
        except Exception:
            return

    def _restore_main(self) -> None:
        width = int(self.saved.get("width") or 1440)
        height = int(self.saved.get("height") or 900)
        x = self.saved.get("x")
        y = self.saved.get("y")
        try:
            if self.saved.get("zoomed"):
                self.main.maximize()
                return
            self.main.resize(width, height)
            if x is not None and y is not None:
                self.main.move(int(x), int(y))
        except Exception:
            return

    def _reveal_wheel(self) -> None:
        if self.wheel is None:
            return
        self._show(self.wheel)

    def _show(self, window) -> None:
        if window is None:
            return
        try:
            window.show()
        except Exception:
            return

    def _hide(self, window) -> None:
        if window is None:
            return
        try:
            window.hide()
        except Exception:
            return

    def _set_on_top(self, window, on_top: bool) -> None:
        if window is None:
            return
        native = getattr(window, "native", None)
        if native is not None:
            try:
                from System import Func, Type

                flag = bool(on_top)

                def apply() -> None:
                    native.TopMost = flag

                # pywebview's TopMost setter is not marshaled. Calling it from the
                # compact-wheel timer thread can freeze the tab window.
                if getattr(native, "InvokeRequired", False):
                    native.Invoke(Func[Type](apply))
                else:
                    apply()
                return
            except Exception:
                pass
        try:
            window.on_top = bool(on_top)
        except Exception:
            return

    def _destroy(self, window) -> None:
        if window is None:
            return
        try:
            window.destroy()
        except Exception:
            return

    def _ensure_watch(self) -> None:
        if self._watch_started:
            return
        self._watch_started = True
        self._watch_stop.clear()
        threading.Thread(target=self._watch_pointer, daemon=True).start()

    def _watch_pointer(self) -> None:
        user32 = ctypes.windll.user32
        try:
            user32.SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)
        except Exception:
            pass
        was_down = False
        while not self._watch_stop.is_set():
            try:
                state = int(user32.GetAsyncKeyState(VK_LBUTTON))
                down = bool(state & 0x8000)
                pressed = bool(state & 0x0001) or (down and not was_down)
                if self.enabled and self.expanded and self.panel is not None:
                    over = self._pointer_over_overlay()
                    wanted = 1.0 if over else PANEL_IDLE_OPACITY
                    if wanted != self._panel_opacity:
                        self._set_panel_opacity(wanted)
                    if pressed and not over:
                        self.collapse()
                was_down = down
            except Exception:
                pass
            time.sleep(0.01)

    def _pointer_over_overlay(self) -> bool:
        from grabber.native_wheel import POINT

        user32 = ctypes.windll.user32
        point = POINT()
        if not user32.GetCursorPos(ctypes.byref(point)):
            return False
        return self._point_in_window(self._panel_hwnd(), point) or self._point_in_window(self._live_wheel_hwnd(), point)

    def _point_in_window(self, hwnd: int, point) -> bool:
        if not hwnd:
            return False
        user32 = ctypes.windll.user32
        if not user32.IsWindowVisible(hwnd):
            return False
        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return False
        return rect.left <= point.x < rect.right and rect.top <= point.y < rect.bottom

    def _panel_hwnd(self) -> int:
        return _wheel_hwnd(self.panel, PANEL_TITLE) if self.panel is not None else 0

    def _live_wheel_hwnd(self) -> int:
        wheel = self.wheel
        if wheel is None:
            return 0
        hwnd = int(getattr(wheel, "hwnd", 0) or 0)
        if hwnd:
            return hwnd
        return _wheel_hwnd(wheel)

    def _set_panel_opacity(self, opacity: float) -> None:
        self._panel_opacity = float(opacity)
        panel = self.panel
        if panel is None:
            return
        native = getattr(panel, "native", None)
        alpha = max(0, min(255, int(round(float(opacity) * 255))))

        def apply() -> None:
            hwnd = self._panel_hwnd()
            if native is not None:
                try:
                    native.Opacity = float(opacity)
                except Exception:
                    pass
            if not hwnd:
                return
            user32 = ctypes.windll.user32
            style = int(user32.GetWindowLongW(hwnd, GWL_EXSTYLE))
            if opacity < 0.999:
                user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED)
                user32.SetLayeredWindowAttributes(hwnd, 0, alpha, LWA_ALPHA)
            elif style & WS_EX_LAYERED:
                user32.SetLayeredWindowAttributes(hwnd, 0, 255, LWA_ALPHA)

        if native is not None and getattr(native, "InvokeRequired", False):
            try:
                from System import Func, Type

                native.Invoke(Func[Type](apply))
                return
            except Exception:
                pass
        apply()
