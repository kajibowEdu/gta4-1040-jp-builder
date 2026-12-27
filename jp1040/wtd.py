"""Read the texture list of an RSC5 texture dictionary (.wtd) without decoding pixels."""
from __future__ import annotations

import struct
import zlib


def textures(raw: bytes):
    """Return {name: (width, height, fourcc, payload_offset, payload_size, data)}."""
    if raw[:4] not in (b"RSC\x05", b"\x05CSR"):
        raise ValueError("not an RSC5 resource")
    flags = struct.unpack_from("<I", raw, 8)[0]
    data = zlib.decompress(raw[12:])
    sys_size = (flags & 0x7FF) * (256 << ((flags >> 11) & 15))
    gfx_size = ((flags >> 15) & 0x7FF) * (256 << ((flags >> 26) & 15))
    if len(data) != sys_size + gfx_size:
        raise ValueError("unexpected resource size")

    def off(p):
        if p >> 28 == 5:
            return p - 0x50000000
        if p >> 28 == 6:
            return sys_size + p - 0x60000000
        raise ValueError(f"bad pointer {p:08X}")

    u32 = lambda a: struct.unpack_from("<I", data, a)[0]
    count = struct.unpack_from("<H", data, 0x1C)[0]
    table = off(u32(0x18))
    out = {}
    for i in range(count):
        base = off(u32(table + 4 * i))
        name_at = off(u32(base + 0x14))
        name = data[name_at:data.index(b"\0", name_at)].decode("ascii")
        name = name.removeprefix("pack:/").removesuffix(".dds")
        w, h = struct.unpack_from("<HH", data, base + 0x1C)
        fourcc = data[base + 0x20:base + 0x24].decode("ascii", "replace")
        size = ((w + 3) // 4) * ((h + 3) // 4) * (8 if fourcc == "DXT1" else 16)
        ptr = next(u32(base + n) for n in (0x48, 0x44) if u32(base + n) >> 28 == 6)
        out[name] = (w, h, fourcc, off(ptr), size, data)
    return out


def check_japanese_font(raw: bytes):
    t = textures(raw)
    if "font4" not in t:
        raise ValueError("font4 (Japanese glyph sheet) not found in fonts_j.wtd")
    w, h, fourcc = t["font4"][:3]
    if (w, h) != (2048, 2048):
        raise ValueError(f"unexpected font4 size {w}x{h}")
    return {name: f"{v[0]}x{v[1]} {v[2]}" for name, v in t.items()}
