"""Live web window for the grabber."""

from __future__ import annotations

import json
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from grabber.paths import frozen, source_root
from grabber.store import get_setting, set_setting
from grabber.web_api import GrabberApi
from grabber.web_session import WebSession

WINDOW_TITLE = "Field Ledger"

PREVIEW_HOST = "127.0.0.1"
PREVIEW_PORT = 8765


def web_root() -> Path:
    if frozen():
        packed = getattr(sys, "_MEIPASS", None)
        if packed:
            candidate = Path(packed) / "web"
            if candidate.is_dir():
                return candidate
        beside = Path(sys.executable).resolve().parent / "web"
        if beside.is_dir():
            return beside
    return source_root() / "web"


def run_web(db_path: Path, out_dir: Path, client: Path | None, *, preview: bool = False) -> None:
    session = WebSession(db_path, out_dir, client, live=not preview)
    try:
        if preview:
            session.media_mode = "http"
            _run_preview(session)
            return
        _run_window(session)
    finally:
        restart = session.restart_requested
        session.close()
        if restart:
            from grabber.web_actions import launch_restart, restart_command

            command, cwd = restart_command()
            launch_restart(command, cwd)


def app_icon_path() -> Path | None:
    """Windows icon used by the live window, desktop shortcut, and Start menu."""
    candidates = []
    if frozen():
        candidates.append(Path(sys.executable).resolve().parent / "grabber.ico")
        packed = getattr(sys, "_MEIPASS", None)
        if packed:
            candidates.append(Path(packed) / "grabber.ico")
    candidates.append(source_root() / "packaging" / "grabber.ico")
    for path in candidates:
        if path.is_file():
            return path
    return None


def _apply_windows_icon() -> None:
    """Set the taskbar and title-bar icon when the grabber is started with Python."""
    if sys.platform != "win32":
        return
    icon = app_icon_path()
    if icon is None:
        return
    import ctypes

    user32 = ctypes.windll.user32
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("BarronDevWorks.WikiGrabber")
    except Exception:
        pass
    hwnd = 0
    for _ in range(50):
        hwnd = user32.FindWindowW(None, WINDOW_TITLE)
        if hwnd:
            break
        threading.Event().wait(0.1)
    if not hwnd:
        return
    image_icon = 1
    load_from_file = 0x0010
    wm_seticon = 0x0080
    big = user32.LoadImageW(None, str(icon), image_icon, 32, 32, load_from_file)
    small = user32.LoadImageW(None, str(icon), image_icon, 16, 16, load_from_file)
    if big:
        user32.SendMessageW(hwnd, wm_seticon, 1, big)
    if small:
        user32.SendMessageW(hwnd, wm_seticon, 0, small)


def _usable_window_geometry(value: str) -> tuple[int, int, int | None, int | None] | None:
    match = re.fullmatch(r"(\d+)x(\d+)(?:([+-]\d+)([+-]\d+))?", (value or "").strip())
    if match is None:
        return None
    width = int(match.group(1))
    height = int(match.group(2))
    if width < 640 or height < 480:
        return None
    x = int(match.group(3)) if match.group(3) else None
    y = int(match.group(4)) if match.group(4) else None
    return width, height, x, y


def _saved_window(session: WebSession) -> dict:
    with session._lock:
        geometry = _usable_window_geometry(get_setting(session.conn, "window_geometry", ""))
        zoomed = get_setting(session.conn, "window_state", "") == "zoomed"
    width, height, x, y = geometry or (1440, 900, None, None)
    return {"width": width, "height": height, "x": x, "y": y, "zoomed": zoomed, "geometry": geometry}


def _remember_window(session: WebSession, window, memory: dict) -> None:
    save_after: list[threading.Timer | None] = [None]

    def snapshot() -> None:
        try:
            width = int(window.width)
            height = int(window.height)
            x = int(window.x)
            y = int(window.y)
        except Exception:
            return
        if memory["zoomed"]:
            return
        overlay = getattr(session, "overlay", None)
        if overlay is not None and not overlay.remember_main_geometry():
            return
        geometry = _usable_window_geometry(f"{width}x{height}{x:+d}{y:+d}")
        if geometry is None:
            return
        memory["geometry"] = geometry
        memory["width"], memory["height"], memory["x"], memory["y"] = geometry

    def persist() -> None:
        save_after[0] = None
        snapshot()
        geometry = memory.get("geometry")
        if not geometry:
            return
        width, height, x, y = geometry
        place = "" if x is None or y is None else f"{x:+d}{y:+d}"
        with session._lock:
            set_setting(session.conn, "window_geometry", f"{width}x{height}{place}")
            set_setting(session.conn, "window_state", "zoomed" if memory["zoomed"] else "normal")
            session.conn.commit()

    def schedule(*_args) -> None:
        timer = save_after[0]
        if timer is not None:
            timer.cancel()
        save_after[0] = threading.Timer(0.4, persist)
        save_after[0].daemon = True
        save_after[0].start()

    def on_maximized() -> None:
        memory["zoomed"] = True
        schedule()

    def on_restored() -> None:
        memory["zoomed"] = False
        schedule()

    def on_closing() -> None:
        timer = save_after[0]
        if timer is not None:
            timer.cancel()
            save_after[0] = None
        persist()

    window.events.resized += schedule
    window.events.moved += schedule
    window.events.maximized += on_maximized
    window.events.restored += on_restored
    window.events.closing += on_closing


def _run_window(session: WebSession) -> None:
    import webview

    page = web_root() / "index.html"
    if not page.is_file():
        raise FileNotFoundError(f"Missing web UI file: {page}")
    api = GrabberApi(session)
    saved = _saved_window(session)
    window = webview.create_window(
        WINDOW_TITLE,
        page.as_uri(),
        js_api=api,
        width=saved["width"],
        height=saved["height"],
        x=saved["x"],
        y=saved["y"],
        maximized=saved["zoomed"],
        background_color="#070d16",
    )
    from grabber.compact_wheel import CompactWheelOverlay

    if window is not None:
        _remember_window(session, window, saved)
        overlay = CompactWheelOverlay(session, window, saved, api, web_root())
        session.overlay = overlay
        window.events.closing += overlay.on_main_closing
        window.events.loaded += overlay.apply_startup
    webview.start(_apply_windows_icon)


def _run_preview(session: WebSession) -> None:
    api = GrabberApi(session)
    root = web_root()

    class PreviewHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            return

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/media":
                raw = parse_qs(parsed.query).get("path", [""])[0]
                path = session.allowed_media(unquote(raw))
                if path is None:
                    self.send_error(404)
                    return
                data = path.read_bytes()
                suffix = path.suffix.lower()
                mime = {
                    ".png": "image/png",
                    ".webp": "image/webp",
                    ".jpg": "image/jpeg",
                    ".jpeg": "image/jpeg",
                }.get(suffix, "application/octet-stream")
                self.send_response(200)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            relative = "index.html" if parsed.path in {"", "/"} else parsed.path.lstrip("/")
            target = (root / relative).resolve()
            try:
                target.relative_to(root.resolve())
            except ValueError:
                self.send_error(403)
                return
            if not target.is_file():
                self.send_error(404)
                return
            data = target.read_bytes()
            mime = {
                ".html": "text/html; charset=utf-8",
                ".css": "text/css; charset=utf-8",
                ".js": "application/javascript; charset=utf-8",
                ".png": "image/png",
                ".svg": "image/svg+xml",
            }.get(target.suffix.lower(), "application/octet-stream")
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            if not parsed.path.startswith("/api/"):
                self.send_error(404)
                return
            method = parsed.path.split("/", 2)[-1]
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            try:
                payload = json.loads(raw.decode("utf-8") or "{}")
            except json.JSONDecodeError:
                payload = {}
            handler = getattr(api, method, None)
            if handler is None or method.startswith("_"):
                self.send_error(404)
                return
            try:
                if method in {"get_item", "get_skill", "get_craft", "get_pokemon", "get_move", "get_ability", "get_shunt", "search_all"}:
                    result = handler(payload.get("name") or payload.get("query") or "")
                elif method in {"get_status", "get_settings", "list_log_filters"}:
                    result = handler()
                else:
                    result = handler(payload)
                body = json.dumps(result).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except Exception as exc:
                body = json.dumps({"error": str(exc)}).encode("utf-8")
                self.send_response(500)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

    server = ThreadingHTTPServer((PREVIEW_HOST, PREVIEW_PORT), PreviewHandler)
    print(f"Web UI preview: http://{PREVIEW_HOST}:{PREVIEW_PORT}")
    print("Grabber preview: the live window is python grabber.py")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        thread.join()
    except KeyboardInterrupt:
        server.shutdown()
