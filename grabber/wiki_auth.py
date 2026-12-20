"""Per-editor wiki login for grabber publishes. Never prints the password."""

from __future__ import annotations

import base64
import ctypes
from ctypes import wintypes
from pathlib import Path

from grabber.paths import data_dir

RESERVED_ACCOUNTS = {"barrondevworksbot"}


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def login_path() -> Path:
    return data_dir() / "wiki-login.secret"


def wiki_account(username: str) -> str:
    """Return the wiki user name, without a bot-password suffix."""
    name = (username or "").strip()
    if "@" in name:
        name = name.split("@", 1)[0].strip()
    return name


def reserved_account(username: str) -> bool:
    return wiki_account(username).casefold() in RESERVED_ACCOUNTS


def saved_username() -> str:
    loaded = load_login()
    return loaded[0] if loaded else ""


def load_login() -> tuple[str, str] | None:
    path = login_path()
    if not path.is_file():
        return None
    lines = path.read_text(encoding="utf-8").splitlines()
    if len(lines) < 2 or not lines[0].strip() or not lines[1].strip():
        return None
    username = lines[0].strip()
    secret = lines[1].strip()
    if reserved_account(username):
        return None
    if secret.startswith("dpapi:"):
        password = _unprotect(base64.b64decode(secret[6:].encode("ascii"))).decode("utf-8")
    else:
        return None
    if not password:
        return None
    return username, password


def save_login(username: str, password: str) -> None:
    name = (username or "").strip()
    secret = password or ""
    if not name or not secret:
        raise RuntimeError("Enter your wiki username and password.")
    if reserved_account(name):
        raise RuntimeError(
            "The grabber will not publish as BarronDevWorksBot. Sign in with your own wiki account's bot password."
        )
    blob = base64.b64encode(_protect(secret.encode("utf-8"))).decode("ascii")
    login_path().write_text(f"{name}\ndpapi:{blob}\n", encoding="utf-8")


def clear_login() -> None:
    path = login_path()
    if path.is_file():
        path.unlink()


def _protect(data: bytes) -> bytes:
    return _crypt(data, protect=True)


def _unprotect(data: bytes) -> bytes:
    return _crypt(data, protect=False)


def _crypt(data: bytes, *, protect: bool) -> bytes:
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buffer = ctypes.create_string_buffer(data, len(data))
    inbound = DATA_BLOB(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    outbound = DATA_BLOB()
    if protect:
        ok = crypt32.CryptProtectData(
            ctypes.byref(inbound),
            None,
            None,
            None,
            None,
            0,
            ctypes.byref(outbound),
        )
    else:
        ok = crypt32.CryptUnprotectData(
            ctypes.byref(inbound),
            None,
            None,
            None,
            None,
            0,
            ctypes.byref(outbound),
        )
    if not ok:
        raise RuntimeError("Windows could not protect the wiki login on this computer.")
    try:
        return ctypes.string_at(outbound.pbData, outbound.cbData)
    finally:
        kernel32.LocalFree(outbound.pbData)
