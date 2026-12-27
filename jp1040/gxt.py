"""Reader / writer for GTA IV GXT files (version 4, 8-bit or 16-bit).

Layout (little endian)::

    u16 version (4), u16 bits_per_char (8 or 16)
    'TABL' u32 size, then size/12 entries of (char[8] name, u32 offset)
    each table at offset: [char[8] name, unless MAIN] 'TKEY' u32 size,
        size/8 entries of (u32 data_offset, u32 key_hash), 'TDAT' u32 size, data

Strings are NUL-terminated runs of 8-bit or 16-bit code units.
Only the standard library is used.
"""
from __future__ import annotations

import struct
from collections import OrderedDict

Tables = "OrderedDict[str, OrderedDict[int, list[int]]]"


class GxtError(ValueError):
    pass


def parse(blob: bytes):
    """Return (bits, tables) where tables maps name -> OrderedDict(hash -> code units)."""
    if len(blob) < 12:
        raise GxtError("file too small to be a GXT")
    version, bits = struct.unpack_from("<HH", blob, 0)
    if version != 4 or bits not in (8, 16):
        raise GxtError(f"unsupported GXT header version={version} bits={bits}")
    if blob[4:8] != b"TABL":
        raise GxtError("missing TABL block")
    tabl_size = struct.unpack_from("<I", blob, 8)[0]
    tables: "OrderedDict[str, OrderedDict[int, list[int]]]" = OrderedDict()
    for i in range(tabl_size // 12):
        raw_name, offset = struct.unpack_from("<8sI", blob, 12 + i * 12)
        name = raw_name.split(b"\0", 1)[0].decode("ascii")
        pos = offset if name == "MAIN" else offset + 8
        if blob[pos:pos + 4] != b"TKEY":
            raise GxtError(f"table {name}: TKEY not found")
        tkey_size = struct.unpack_from("<I", blob, pos + 4)[0]
        keys_at = pos + 8
        tdat_at = keys_at + tkey_size
        if blob[tdat_at:tdat_at + 4] != b"TDAT":
            raise GxtError(f"table {name}: TDAT not found")
        data_at = tdat_at + 8
        rows: "OrderedDict[int, list[int]]" = OrderedDict()
        for k in range(tkey_size // 8):
            data_off, key_hash = struct.unpack_from("<II", blob, keys_at + k * 8)
            p = data_at + data_off
            if bits == 8:
                end = blob.index(b"\0", p)
                units = list(blob[p:end])
            else:
                units = []
                while True:
                    (u,) = struct.unpack_from("<H", blob, p)
                    p += 2
                    if u == 0:
                        break
                    units.append(u)
            rows[key_hash] = units
        tables[name] = rows
    return bits, tables


def build_8bit(tables, encode) -> bytes:
    """Serialize tables (name -> hash -> units) as an 8-bit GXT.

    ``encode(units) -> bytes`` turns a list of code units into the stored byte
    string (without the terminating NUL).
    """
    blocks = []
    for name, rows in tables.items():
        tkey = bytearray()
        tdat = bytearray()
        for key_hash, units in rows.items():
            data = encode(units)
            if b"\0" in data:
                raise GxtError(f"NUL inside string {name}:{key_hash:08X}")
            tkey += struct.pack("<II", len(tdat), key_hash)
            tdat += data + b"\0"
        while len(tdat) % 4:
            tdat.append(0)
        block = bytearray()
        if name != "MAIN":
            block += name.encode("ascii").ljust(8, b"\0")
        block += b"TKEY" + struct.pack("<I", len(tkey)) + tkey
        block += b"TDAT" + struct.pack("<I", len(tdat)) + tdat
        blocks.append((name, bytes(block)))
    header_size = 4 + 8 + 12 * len(blocks)
    tabl = bytearray()
    body = bytearray()
    for name, block in blocks:
        tabl += struct.pack("<8sI", name.encode("ascii").ljust(8, b"\0"), header_size + len(body))
        body += block
    return struct.pack("<HH", 4, 8) + b"TABL" + struct.pack("<I", len(tabl)) + bytes(tabl) + bytes(body)
