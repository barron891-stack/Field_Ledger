"""Global Windows shortcuts that work while the game is in front."""

from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
PM_REMOVE = 0x0001
VK_OEM_3 = 0xC0

_MODIFIERS = {
    "shift": MOD_SHIFT,
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "alt": MOD_ALT,
    "win": MOD_WIN,
}

_KEYS = {str(i): 0x30 + i for i in range(10)}
_KEYS.update({chr(ord("a") + i): 0x41 + i for i in range(26)})
_KEYS.update({f"f{i}": 0x6F + i for i in range(1, 25)})
_KEYS.update({"`": VK_OEM_3, "~": VK_OEM_3, "tilde": VK_OEM_3, "backquote": VK_OEM_3})

DEFAULT_SCREENSHOT_HOTKEY = "Shift+~"
DEFAULT_ITEM_SCAN_HOTKEY = "Alt+1"
DEFAULT_POKEDEX_SCAN_HOTKEY = "Alt+2"


def parse_hotkey(text: str) -> tuple[int, int] | None:
    """Return (modifiers, virtual key) for a shortcut such as Shift+~ or Ctrl+F9.

    An empty string means the shortcut is off.
    """
    raw = text.strip()
    if not raw:
        return None
    parts = [part.strip() for part in raw.split("+") if part.strip()]
    modifiers = 0
    virtual_key = None
    for part in parts:
        token = part.lower()
        if token in _MODIFIERS:
            modifiers |= _MODIFIERS[token]
            continue
        if token not in _KEYS:
            raise ValueError(f"Unknown key '{part}'. Use Shift+~, Ctrl+F9, Alt+1, and similar.")
        if virtual_key is not None:
            raise ValueError(f"'{text}' has more than one key.")
        virtual_key = _KEYS[token]
    if virtual_key is None:
        raise ValueError(f"'{text}' has no key.")
    return modifiers | MOD_NOREPEAT, virtual_key


_MODIFIER_KEYSYMS = {
    "Shift_L",
    "Shift_R",
    "Control_L",
    "Control_R",
    "Alt_L",
    "Alt_R",
    "Win_L",
    "Win_R",
    "Meta_L",
    "Meta_R",
}


def binding_from_keycode(keycode: int, state: int, keysym: str = "") -> str | None:
    """Turn a Tk key press into a shortcut such as Alt+1.

    Modifier-only presses return None so a rebind dialog can keep waiting.
    """
    if keysym in _MODIFIER_KEYSYMS:
        return None
    key = None
    if 0x30 <= keycode <= 0x39:
        key = str(keycode - 0x30)
    elif 0x41 <= keycode <= 0x5A:
        key = chr(keycode).lower()
    elif 0x70 <= keycode <= 0x87:
        key = f"F{keycode - 0x6F}"
    elif keycode == VK_OEM_3:
        key = "~" if state & 0x0001 else "`"
    if key is None:
        return None
    parts = []
    if state & 0x0001:
        parts.append("Shift")
    if state & 0x0004:
        parts.append("Ctrl")
    if state & 0x20000 or state & 0x0008:
        parts.append("Alt")
    if state & 0x40000:
        parts.append("Win")
    if not parts:
        raise ValueError("Use a modifier such as Alt, Ctrl, or Shift.")
    parts.append(key)
    return "+".join(parts)


class GlobalHotkey:
    """Listen for one system-wide shortcut and call back on the hotkey thread."""

    def __init__(self, binding: str, on_press, on_error, hotkey_id: int = 1, thread_name: str = "screenshot-hotkey"):
        self.binding = binding
        self._on_press = on_press
        self._on_error = on_error
        self._hotkey_id = hotkey_id
        self._thread_name = thread_name
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        parsed = parse_hotkey(self.binding)
        if parsed is None:
            return
        self._thread = threading.Thread(target=self._run, args=parsed, name=self._thread_name, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.5)
            self._thread = None

    def _run(self, modifiers: int, virtual_key: int) -> None:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
        user32.RegisterHotKey.restype = wintypes.BOOL
        user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.UnregisterHotKey.restype = wintypes.BOOL
        user32.PeekMessageW.argtypes = [
            ctypes.POINTER(wintypes.MSG),
            wintypes.HWND,
            ctypes.c_uint,
            ctypes.c_uint,
            ctypes.c_uint,
        ]
        user32.PeekMessageW.restype = wintypes.BOOL
        hotkey_id = self._hotkey_id
        if not user32.RegisterHotKey(None, hotkey_id, modifiers, virtual_key):
            code = ctypes.get_last_error()
            self._on_error(f"Could not register {self.binding} (Windows error {code}). It may already be in use.")
            return
        message = wintypes.MSG()
        try:
            while not self._stop.is_set():
                while user32.PeekMessageW(ctypes.byref(message), None, 0, 0, PM_REMOVE):
                    if message.message == WM_HOTKEY and not self._stop.is_set():
                        self._on_press()
                self._stop.wait(0.05)
        finally:
            user32.UnregisterHotKey(None, hotkey_id)
