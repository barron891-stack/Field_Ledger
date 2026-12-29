"""Native layered Compact Wheel window with a transparent background."""

from __future__ import annotations

import ctypes
import math
import threading
from ctypes import wintypes
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

WHEEL_TITLE = "Field Ledger Wheel"
SIZE = 125
TABS = (
    ("dashboard", "Dashboard", "#1f8f56"),
    ("logs", "Log", "#8a6a22"),
    ("items", "Items", "#245a8a"),
    ("skills", "Skills", "#6a4a9a"),
    ("crafting", "Crafting", "#1f8f56"),
    ("pokemon", "Pokémon", "#1a7a62"),
    ("shunting", "Shunting", "#8a6a22"),
    ("moves", "Moves", "#245a8a"),
    ("abilities", "Abilities", "#6a4a9a"),
    ("off", "Off", "#8a3030"),
)
TAB_LABELS = {view: label for view, label, _color in TABS}

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.CreateWindowExW.restype = wintypes.HWND

WS_POPUP = 0x80000000
WS_EX_LAYERED = 0x00080000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
ULW_ALPHA = 0x00000002
AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01
SW_HIDE = 0
SW_SHOW = 5
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
HWND_TOPMOST = -1
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_MOUSELEAVE = 0x02A3
WM_CAPTURECHANGED = 0x0215
WM_DPICHANGED = 0x02E0
WM_APP_REDRAW = 0x8001
WM_APP_SHOW = 0x8002
WM_APP_HIDE = 0x8003
WM_APP_MOVE = 0x8004
WM_APP_QUIT = 0x8005
TME_LEAVE = 0x00000002
PM_REMOVE = 0x0001
DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)


class POINT(ctypes.Structure):
    _fields_ = (("x", wintypes.LONG), ("y", wintypes.LONG))


class MONITORINFO(ctypes.Structure):
    _fields_ = (
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    )


class SIZE_(ctypes.Structure):
    _fields_ = (("cx", wintypes.LONG), ("cy", wintypes.LONG))


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = (
        ("BlendOp", ctypes.c_byte),
        ("BlendFlags", ctypes.c_byte),
        ("SourceConstantAlpha", ctypes.c_byte),
        ("AlphaFormat", ctypes.c_byte),
    )


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = (
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    )


class BITMAPINFO(ctypes.Structure):
    _fields_ = (("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3))


class TRACKMOUSEEVENT(ctypes.Structure):
    _fields_ = (
        ("cbSize", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("hwndTrack", wintypes.HWND),
        ("dwHoverTime", wintypes.DWORD),
    )


WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class WNDCLASS(ctypes.Structure):
    _fields_ = (
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    )


user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASS)]
user32.RegisterClassW.restype = wintypes.ATOM
user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
user32.GetCursorPos.restype = wintypes.BOOL
user32.MonitorFromPoint.argtypes = [POINT, wintypes.DWORD]
user32.MonitorFromPoint.restype = wintypes.HANDLE
user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MONITORINFO)]
user32.GetMonitorInfoW.restype = wintypes.BOOL
user32.PeekMessageW.argtypes = [
    ctypes.POINTER(wintypes.MSG),
    wintypes.HWND,
    wintypes.UINT,
    wintypes.UINT,
    wintypes.UINT,
]
user32.PeekMessageW.restype = wintypes.BOOL
user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
user32.GetDpiForWindow.argtypes = [wintypes.HWND]
user32.GetDpiForWindow.restype = wintypes.UINT
MONITOR_DEFAULTTONEAREST = 2


def _hex_rgb(value: str) -> tuple[int, int, int]:
    raw = value.lstrip("#")
    return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)


def _dpi_scale() -> float:
    try:
        return max(user32.GetDpiForSystem() / 96.0, 1.0)
    except Exception:
        return 1.0


class NativeWheel:
    """A round always-on-top wheel drawn onto a per-pixel transparent window."""

    def __init__(self, root: Path, on_tab, on_off, on_move, on_center, on_close):
        self.root = Path(root)
        self.on_tab = on_tab
        self.on_off = on_off
        self.on_move = on_move
        self.on_center = on_center
        self.on_close = on_close
        self.hwnd = 0
        self._x = 80
        self._y = 80
        self._px = 80
        self._py = 80
        self._hot = False
        self._hover = ""
        self._confirm = False
        self._drag = None
        self._suppress = False
        self._closed = False
        self._scale = _dpi_scale()
        self._pixel = max(int(round(SIZE * self._scale)), SIZE)
        self._surface_pixel = 0
        self._screen_dc = 0
        self._mem_dc = 0
        self._bitmap = 0
        self._old_bitmap = 0
        self._bits_ptr = ctypes.c_void_p()
        self._ready = threading.Event()
        self._wndproc = WNDPROC(self._proc)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._ready.wait(4)

    @property
    def x(self) -> int:
        return self._x

    @property
    def y(self) -> int:
        return self._y

    @property
    def width(self) -> int:
        return SIZE

    @property
    def height(self) -> int:
        return SIZE

    @property
    def on_top(self) -> bool:
        return True

    @on_top.setter
    def on_top(self, _value: bool) -> None:
        if self.hwnd:
            user32.SetWindowPos(self.hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)

    def move(self, x: int, y: int) -> None:
        self._x = int(x)
        self._y = int(y)
        self._px = int(round(self._x * self._scale))
        self._py = int(round(self._y * self._scale))
        self._clamp_to_monitor()
        if self.hwnd:
            user32.PostMessageW(self.hwnd, WM_APP_MOVE, 0, 0)

    def resize(self, _width: int, _height: int) -> None:
        return

    def show(self) -> None:
        if self.hwnd:
            user32.PostMessageW(self.hwnd, WM_APP_SHOW, 0, 0)

    def hide(self) -> None:
        if self.hwnd:
            user32.PostMessageW(self.hwnd, WM_APP_HIDE, 0, 0)

    def destroy(self) -> None:
        if self.hwnd and not self._closed:
            user32.PostMessageW(self.hwnd, WM_APP_QUIT, 0, 0)

    def _run(self) -> None:
        try:
            user32.SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)
        except Exception:
            pass
        class_name = "FieldLedgerNativeWheel"
        hinstance = kernel32.GetModuleHandleW(None)
        wndclass = WNDCLASS()
        wndclass.lpfnWndProc = self._wndproc
        wndclass.hInstance = hinstance
        wndclass.hCursor = user32.LoadCursorW(None, 32512)
        wndclass.lpszClassName = class_name
        user32.RegisterClassW(ctypes.byref(wndclass))
        self._scale = _dpi_scale()
        self._pixel = self._pixel_size()
        self._px = int(round(self._x * self._scale))
        self._py = int(round(self._y * self._scale))
        self.hwnd = user32.CreateWindowExW(
            WS_EX_LAYERED | WS_EX_TOPMOST | WS_EX_TOOLWINDOW,
            class_name,
            WHEEL_TITLE,
            WS_POPUP,
            self._px,
            self._py,
            self._pixel,
            self._pixel,
            None,
            None,
            hinstance,
            None,
        )
        self._ready.set()
        if not self.hwnd:
            return
        self._paint()
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def _proc(self, hwnd, msg, wparam, lparam):
        if msg == WM_APP_REDRAW:
            self._paint()
            return 0
        if msg == WM_APP_SHOW:
            user32.ShowWindow(hwnd, SW_SHOW)
            user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
            self._paint()
            return 0
        if msg == WM_APP_HIDE:
            user32.ShowWindow(hwnd, SW_HIDE)
            return 0
        if msg == WM_APP_MOVE:
            self._place_hwnd(hwnd)
            return 0
        if msg == WM_APP_QUIT or msg == WM_CLOSE:
            self._closed = True
            user32.DestroyWindow(hwnd)
            return 0
        if msg == WM_DESTROY:
            self._release_surface()
            self.hwnd = 0
            user32.PostQuitMessage(0)
            if self.on_close:
                self.on_close()
            return 0
        if msg == WM_DPICHANGED:
            self._refresh_scale()
            self._clamp_to_monitor()
            self._paint()
            return 0
        if msg == WM_MOUSEMOVE:
            self._track_leave(hwnd)
            if self._drag is not None:
                self._follow_drag()
                return 0
            x = ctypes.c_short(lparam & 0xFFFF).value
            y = ctypes.c_short((lparam >> 16) & 0xFFFF).value
            hover = self._hit(x, y)
            changed = (not self._hot) or hover != self._hover
            self._hot = True
            self._hover = hover
            if changed:
                self._paint()
            return 0
        if msg == WM_MOUSELEAVE:
            if self._drag is not None:
                return 0
            self._hot = False
            self._hover = ""
            self._paint()
            return 0
        if msg == WM_LBUTTONDOWN:
            x = ctypes.c_short(lparam & 0xFFFF).value
            y = ctypes.c_short((lparam >> 16) & 0xFFFF).value
            if self._hit(x, y) == "center" and not self._confirm:
                sx, sy = self._cursor_screen()
                self._drag = {"sx": sx, "sy": sy, "px": self._px, "py": self._py, "moved": False}
                user32.SetCapture(hwnd)
            return 0
        if msg == WM_LBUTTONUP:
            x = ctypes.c_short(lparam & 0xFFFF).value
            y = ctypes.c_short((lparam >> 16) & 0xFFFF).value
            dragged = bool(self._drag and self._drag["moved"])
            self._drag = None
            user32.ReleaseCapture()
            if dragged:
                self._clamp_to_monitor()
                self._paint()
                if self.on_move:
                    self.on_move()
                return 0
            self._click(x, y)
            return 0
        if msg == WM_CAPTURECHANGED and self._drag is not None:
            dragged = bool(self._drag.get("moved"))
            self._drag = None
            if dragged:
                self._clamp_to_monitor()
                self._paint()
                if self.on_move:
                    self.on_move()
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _track_leave(self, hwnd) -> None:
        track = TRACKMOUSEEVENT(ctypes.sizeof(TRACKMOUSEEVENT), TME_LEAVE, hwnd, 0)
        user32.TrackMouseEvent(ctypes.byref(track))

    def _cursor_screen(self) -> tuple[int, int]:
        point = POINT()
        user32.GetCursorPos(ctypes.byref(point))
        return int(point.x), int(point.y)

    def _refresh_scale(self) -> None:
        dpi = 0
        if self.hwnd:
            try:
                dpi = int(user32.GetDpiForWindow(self.hwnd) or 0)
            except Exception:
                dpi = 0
        self._scale = max((dpi or user32.GetDpiForSystem()) / 96.0, 1.0)
        self._pixel = self._pixel_size()

    def _pixel_size(self) -> int:
        return max(int(round(SIZE * self._scale)), SIZE)

    def _sync_logical(self) -> None:
        scale = max(self._scale, 1.0)
        self._x = int(round(self._px / scale))
        self._y = int(round(self._py / scale))

    def _clamp_to_monitor(self, cursor_x: int | None = None, cursor_y: int | None = None) -> None:
        size = self._pixel_size()
        if cursor_x is None or cursor_y is None:
            point = POINT(int(self._px + size // 2), int(self._py + size // 2))
        else:
            point = POINT(int(cursor_x), int(cursor_y))
        monitor = user32.MonitorFromPoint(point, MONITOR_DEFAULTTONEAREST)
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)
        if not monitor or not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            return
        left = int(info.rcMonitor.left)
        top = int(info.rcMonitor.top)
        right = int(info.rcMonitor.right)
        bottom = int(info.rcMonitor.bottom)
        self._px = min(max(int(self._px), left), max(left, right - size))
        self._py = min(max(int(self._py), top), max(top, bottom - size))
        self._sync_logical()

    def _place_hwnd(self, hwnd) -> None:
        self._blit()

    def _drain_mouse_moves(self) -> None:
        pending = wintypes.MSG()
        while user32.PeekMessageW(ctypes.byref(pending), self.hwnd, WM_MOUSEMOVE, WM_MOUSEMOVE, PM_REMOVE):
            continue

    def _follow_drag(self) -> None:
        if self._drag is None:
            return
        self._drain_mouse_moves()
        sx, sy = self._cursor_screen()
        dx = sx - self._drag["sx"]
        dy = sy - self._drag["sy"]
        if not self._drag["moved"] and abs(dx) < 2 and abs(dy) < 2:
            return
        self._drag["moved"] = True
        self._px = self._drag["px"] + dx
        self._py = self._drag["py"] + dy
        self._clamp_to_monitor(sx, sy)
        self._blit()

    def _logical(self, x: int, y: int) -> tuple[float, float]:
        scale = max(self._scale, 1.0)
        return x / scale, y / scale

    def _hit(self, x: int, y: int) -> str:
        lx, ly = self._logical(x, y)
        dx = lx - SIZE / 2
        dy = ly - SIZE / 2
        dist = math.hypot(dx, dy)
        if self._confirm and dist <= 28:
            return "confirm"
        if dist <= 28:
            return "center"
        if dist > SIZE / 2 - 1:
            return ""
        angle = (math.degrees(math.atan2(dy, dx)) + 90) % 360
        index = int(angle / (360 / len(TABS))) % len(TABS)
        return TABS[index][0]

    def _click(self, x: int, y: int) -> None:
        target = self._hit(x, y)
        if target == "confirm":
            self._confirm = False
            self._paint()
            if self.on_off:
                self.on_off()
            return
        if target == "off":
            self._confirm = True
            self._paint()
            return
        if target == "center":
            if self._confirm:
                self._confirm = False
                self._paint()
                return
            if self.on_center:
                self.on_center()
            return
        if target:
            if self._confirm:
                self._confirm = False
                self._paint()
            if self.on_tab:
                self.on_tab(target)

    def _release_surface(self) -> None:
        if self._mem_dc and self._old_bitmap:
            gdi32.SelectObject(self._mem_dc, self._old_bitmap)
        if self._bitmap:
            gdi32.DeleteObject(self._bitmap)
        if self._mem_dc:
            gdi32.DeleteDC(self._mem_dc)
        if self._screen_dc:
            user32.ReleaseDC(None, self._screen_dc)
        self._screen_dc = 0
        self._mem_dc = 0
        self._bitmap = 0
        self._old_bitmap = 0
        self._bits_ptr = ctypes.c_void_p()
        self._surface_pixel = 0

    def _ensure_surface(self, pixel: int) -> bool:
        if self._mem_dc and self._bitmap and self._surface_pixel == pixel and self._bits_ptr:
            return True
        self._release_surface()
        self._surface_pixel = pixel
        self._pixel = pixel
        self._screen_dc = user32.GetDC(None)
        self._mem_dc = gdi32.CreateCompatibleDC(self._screen_dc)
        info = BITMAPINFO()
        info.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        info.bmiHeader.biWidth = pixel
        info.bmiHeader.biHeight = -pixel
        info.bmiHeader.biPlanes = 1
        info.bmiHeader.biBitCount = 32
        info.bmiHeader.biCompression = 0
        bits_ptr = ctypes.c_void_p()
        self._bitmap = gdi32.CreateDIBSection(self._mem_dc, ctypes.byref(info), 0, ctypes.byref(bits_ptr), None, 0)
        self._bits_ptr = bits_ptr
        if not self._bitmap or not self._bits_ptr:
            self._release_surface()
            return False
        self._old_bitmap = gdi32.SelectObject(self._mem_dc, self._bitmap)
        return True

    def _blit(self) -> None:
        if not self.hwnd:
            return
        pixel = self._pixel_size()
        if not self._ensure_surface(pixel):
            return
        blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
        src = POINT(0, 0)
        dst = POINT(int(self._px), int(self._py))
        size = SIZE_(pixel, pixel)
        user32.UpdateLayeredWindow(
            self.hwnd,
            self._screen_dc,
            ctypes.byref(dst),
            ctypes.byref(size),
            self._mem_dc,
            ctypes.byref(src),
            0,
            ctypes.byref(blend),
            ULW_ALPHA,
        )

    def _paint(self) -> None:
        if not self.hwnd:
            return
        self._refresh_scale()
        pixel = self._pixel_size()
        if not self._ensure_surface(pixel):
            return
        bits = self._premultiply(self._draw(pixel))
        ctypes.memmove(self._bits_ptr, bits, len(bits))
        self._blit()

    def _draw(self, pixel: int) -> Image.Image:
        image = Image.new("RGBA", (pixel, pixel), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        cx = cy = pixel / 2
        outer = pixel / 2 - 1
        inner = pixel * 0.30
        step = 360 / len(TABS)
        alpha = 255 if self._hot or self._confirm else 128
        for index, (view, label, color) in enumerate(TABS):
            start = index * step - 90
            end = start + step
            fill = _hex_rgb(color) + (alpha,)
            if view == self._hover and not self._confirm:
                fill = tuple(min(255, channel + 28) for channel in fill[:3]) + (alpha,)
            draw.pieslice((cx - outer, cy - outer, cx + outer, cy + outer), start, end, fill=fill)
            mid = math.radians(start + step / 2)
            icon_r = pixel * 0.40
            self._draw_icon(
                draw,
                view,
                cx + icon_r * math.cos(mid),
                cy + icon_r * math.sin(mid),
                max(pixel * 0.055, 6),
                (244, 239, 228, alpha),
            )
        draw.ellipse((cx - inner, cy - inner, cx + inner, cy + inner), fill=(16, 26, 43, alpha), outline=(224, 180, 74, alpha), width=max(int(pixel * 0.02), 1))
        try:
            font = ImageFont.truetype("segoeui.ttf", max(int(pixel * 0.09), 10))
            small = ImageFont.truetype("segoeui.ttf", max(int(pixel * 0.075), 9))
        except Exception:
            font = ImageFont.load_default()
            small = font
        hover_label = TAB_LABELS.get(self._hover, "")
        if hover_label and not self._confirm:
            draw.text((cx, cy), hover_label, fill=(244, 239, 228, alpha), font=small, anchor="mm")
        else:
            logo_path = self.root / "logo.png"
            if logo_path.is_file():
                logo = Image.open(logo_path).convert("RGBA")
                logo_size = int(inner * 1.35)
                logo = logo.resize((logo_size, logo_size), Image.Resampling.LANCZOS)
                if alpha < 255:
                    faded = logo.split()[-1].point(lambda value: int(value * alpha / 255))
                    logo.putalpha(faded)
                image.alpha_composite(logo, (int(cx - logo_size / 2), int(cy - logo_size / 2)))
        if self._confirm:
            box = (cx - pixel * 0.22, cy - pixel * 0.12, cx + pixel * 0.22, cy + pixel * 0.12)
            draw.rounded_rectangle(box, radius=8, fill=(138, 48, 48, 255), outline=(244, 239, 228, 255), width=2)
            draw.text((cx, cy), "Confirm Off", fill=(244, 239, 228, 255), font=small, anchor="mm")
        return image

    def _draw_icon(self, draw: ImageDraw.ImageDraw, view: str, x: float, y: float, size: float, color: tuple[int, int, int, int]) -> None:
        s = size
        width = max(int(round(s * 0.18)), 1)
        if view == "dashboard":
            draw.polygon([(x, y - s), (x + s, y - s * 0.15), (x + s * 0.7, y - s * 0.15), (x + s * 0.7, y + s), (x - s * 0.7, y + s), (x - s * 0.7, y - s * 0.15), (x - s, y - s * 0.15)], outline=color)
            return
        if view == "logs":
            draw.rounded_rectangle((x - s * 0.7, y - s, x + s * 0.7, y + s), radius=2, outline=color, width=width)
            draw.line((x - s * 0.35, y - s * 0.35, x + s * 0.35, y - s * 0.35), fill=color, width=width)
            draw.line((x - s * 0.35, y, x + s * 0.35, y), fill=color, width=width)
            draw.line((x - s * 0.35, y + s * 0.35, x + s * 0.15, y + s * 0.35), fill=color, width=width)
            return
        if view == "items":
            draw.rounded_rectangle((x - s * 0.85, y - s * 0.25, x + s * 0.85, y + s * 0.85), radius=2, outline=color, width=width)
            draw.arc((x - s * 0.45, y - s * 0.95, x + s * 0.45, y - s * 0.05), 200, 340, fill=color, width=width)
            return
        if view == "skills":
            points = []
            for index in range(10):
                angle = math.radians(-90 + index * 36)
                radius = s if index % 2 == 0 else s * 0.42
                points.append((x + radius * math.cos(angle), y + radius * math.sin(angle)))
            draw.polygon(points, outline=color)
            return
        if view == "crafting":
            draw.line((x - s * 0.7, y + s * 0.7, x + s * 0.55, y - s * 0.55), fill=color, width=width + 1)
            draw.polygon([(x + s * 0.15, y - s * 0.95), (x + s * 0.95, y - s * 0.95), (x + s * 0.95, y - s * 0.15)], outline=color)
            return
        if view == "pokemon":
            draw.ellipse((x - s, y - s, x + s, y + s), outline=color, width=width)
            draw.line((x - s, y, x + s, y), fill=color, width=width)
            draw.ellipse((x - s * 0.28, y - s * 0.28, x + s * 0.28, y + s * 0.28), outline=color, width=width)
            return
        if view == "shunting":
            draw.ellipse((x - s * 0.45, y - s * 0.45, x + s * 0.45, y + s * 0.45), outline=color, width=width)
            draw.line((x, y - s, x, y - s * 0.55), fill=color, width=width)
            draw.line((x, y + s * 0.55, x, y + s), fill=color, width=width)
            draw.line((x - s, y, x - s * 0.55, y), fill=color, width=width)
            draw.line((x + s * 0.55, y, x + s, y), fill=color, width=width)
            return
        if view == "moves":
            draw.line((x - s, y - s * 0.55, x + s, y - s * 0.55), fill=color, width=width)
            draw.line((x - s, y, x + s * 0.45, y), fill=color, width=width)
            draw.line((x - s, y + s * 0.55, x + s, y + s * 0.55), fill=color, width=width)
            return
        if view == "abilities":
            draw.polygon([(x, y - s), (x + s * 0.7, y + s * 0.15), (x, y + s), (x - s * 0.7, y + s * 0.15)], outline=color)
            return
        if view == "off":
            draw.arc((x - s * 0.75, y - s * 0.55, x + s * 0.75, y + s * 0.95), 40, 320, fill=color, width=width)
            draw.line((x, y - s, x, y - s * 0.05), fill=color, width=width)

    def _premultiply(self, image: Image.Image) -> bytes:
        red, green, blue, alpha = image.split()
        return Image.merge(
            "RGBA",
            (
                ImageChops.multiply(blue, alpha),
                ImageChops.multiply(green, alpha),
                ImageChops.multiply(red, alpha),
                alpha,
            ),
        ).tobytes()
