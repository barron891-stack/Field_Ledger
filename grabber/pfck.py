"""Read the PokéForce client.pfck pack: directory, zstd payloads, and MessagePack."""

from __future__ import annotations

import os
import struct
from pathlib import Path

_ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"
_HEADER = 64


def default_pack_path() -> Path:
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return Path(local) / "PokeForce" / "assets" / "client.pfck"
    return Path.home() / "AppData" / "Local" / "PokeForce" / "assets" / "client.pfck"


def default_clientlib_path() -> Path:
    return default_pack_path().parent.parent / "clientlib.dll"


def read_pack(path: Path | None = None) -> tuple[bytes, list[dict]]:
    pack = Path(path) if path else default_pack_path()
    if not pack.is_file():
        raise FileNotFoundError(f"Game pack not found: {pack}")
    data = pack.read_bytes()
    if data[:4] != b"PFCK":
        raise ValueError(f"{pack.name} is not a PokéForce PFCK pack.")
    return data, parse_directory(data)


def parse_directory(data: bytes) -> list[dict]:
    marker = data.find(b"definitions/0/1")
    if marker < _HEADER:
        marker = data.find(b"definitions/")
    if marker < _HEADER:
        raise ValueError("The game pack directory was not found.")
    start = _directory_start(data, marker)
    entries = []
    pos = start
    while pos + _HEADER < len(data):
        path_len = struct.unpack_from("<I", data, pos + 26)[0]
        if path_len < 3 or path_len > 180:
            break
        name = data[pos + _HEADER:pos + _HEADER + path_len]
        if not name or any(byte < 32 or byte > 126 for byte in name):
            break
        entries.append(
            {
                "name": name.decode("ascii"),
                "offset": struct.unpack_from("<Q", data, pos + 8)[0],
                "compressed": struct.unpack_from("<I", data, pos + 16)[0],
                "raw": struct.unpack_from("<I", data, pos + 20)[0],
            }
        )
        pos += _HEADER + path_len
    if not entries:
        raise ValueError("The game pack directory was empty.")
    return entries


def entry_bytes(data: bytes, entry: dict) -> bytes:
    """Return one unpacked pack payload, including image assets."""
    blob = data[entry["offset"]:entry["offset"] + entry["compressed"]]
    if blob.startswith(_ZSTD_MAGIC):
        blob = _decompress(blob)
    if entry.get("raw") and len(blob) != int(entry["raw"]):
        raise ValueError(f"{entry['name']} did not unpack to the expected size.")
    return blob


def load_entry(data: bytes, entry: dict):
    return unpack_msgpack(entry_bytes(data, entry))


def unpack_msgpack(blob: bytes):
    reader = _MsgUnpacker(blob)
    value = reader.read()
    if reader.pos != len(blob):
        raise ValueError("MessagePack record had trailing bytes.")
    return value


def _directory_start(data: bytes, marker: int) -> int:
    start = marker - _HEADER
    while start >= _HEADER:
        found = None
        for path_len in range(3, 181):
            candidate = start - _HEADER - path_len
            if candidate < 0:
                continue
            if struct.unpack_from("<I", data, candidate + 26)[0] != path_len:
                continue
            name = data[candidate + _HEADER:candidate + _HEADER + path_len]
            if name and all(32 < byte < 127 for byte in name):
                found = candidate
                break
        if found is None:
            break
        start = found
    return start


def _decompress(blob: bytes) -> bytes:
    try:
        import zstandard
    except ImportError:
        zstandard = None
    if zstandard is not None:
        return zstandard.ZstdDecompressor().decompress(blob)
    try:
        from compression import zstd
    except ImportError as exc:
        raise RuntimeError(
            "Reading the game pack needs the zstandard package. Install it with: python -m pip install zstandard"
        ) from exc
    return zstd.decompress(blob)


class _MsgUnpacker:
    def __init__(self, blob: bytes):
        self.blob = blob
        self.pos = 0

    def read(self):
        code = self._u8()
        if code <= 0x7F:
            return code
        if code >= 0xE0:
            return code - 0x100
        if 0x80 <= code <= 0x8F:
            return {self.read(): self.read() for _ in range(code & 0x0F)}
        if 0x90 <= code <= 0x9F:
            return [self.read() for _ in range(code & 0x0F)]
        if 0xA0 <= code <= 0xBF:
            return self._str(code & 0x1F)
        if code == 0xC0:
            return None
        if code == 0xC2:
            return False
        if code == 0xC3:
            return True
        if code == 0xC4:
            return self._take(self._u8())
        if code == 0xC5:
            return self._take(self._u16())
        if code == 0xC6:
            return self._take(self._u32())
        if code == 0xCA:
            return struct.unpack(">f", self._take(4))[0]
        if code == 0xCB:
            return struct.unpack(">d", self._take(8))[0]
        if code == 0xCC:
            return self._u8()
        if code == 0xCD:
            return self._u16()
        if code == 0xCE:
            return self._u32()
        if code == 0xCF:
            return self._u64()
        if code == 0xD0:
            return struct.unpack(">b", self._take(1))[0]
        if code == 0xD1:
            return struct.unpack(">h", self._take(2))[0]
        if code == 0xD2:
            return struct.unpack(">i", self._take(4))[0]
        if code == 0xD3:
            return struct.unpack(">q", self._take(8))[0]
        if code == 0xD9:
            return self._str(self._u8())
        if code == 0xDA:
            return self._str(self._u16())
        if code == 0xDB:
            return self._str(self._u32())
        if code == 0xDC:
            return [self.read() for _ in range(self._u16())]
        if code == 0xDD:
            return [self.read() for _ in range(self._u32())]
        if code == 0xDE:
            return {self.read(): self.read() for _ in range(self._u16())}
        if code == 0xDF:
            return {self.read(): self.read() for _ in range(self._u32())}
        raise ValueError(f"Unsupported MessagePack code 0x{code:02x}.")

    def _u8(self) -> int:
        return self._take(1)[0]

    def _u16(self) -> int:
        return struct.unpack(">H", self._take(2))[0]

    def _u32(self) -> int:
        return struct.unpack(">I", self._take(4))[0]

    def _u64(self) -> int:
        return struct.unpack(">Q", self._take(8))[0]

    def _take(self, size: int) -> bytes:
        chunk = self.blob[self.pos:self.pos + size]
        if len(chunk) != size:
            raise ValueError("MessagePack record ended early.")
        self.pos += size
        return chunk

    def _str(self, size: int) -> str:
        return self._take(size).decode("utf-8")
