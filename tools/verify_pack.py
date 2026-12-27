#!/usr/bin/env python3
"""Independent checks of a generated pack.

    python tools/verify_pack.py <pack dir> <1.0.4.0 English american.gxt>

Checks: header/table/key set and order equal the 1.0.4.0 English file, every
byte >= 0x80 is part of a valid two-byte glyph pair, no NUL, every glyph code
has a non-empty cell in font4 of the pack's fonts.wtd, tags balanced and the
format/input tags of each Japanese entry match the English entry.
"""
import struct
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from jp1040 import convert, gxt, wtd  # noqa: E402


def _lum565(c):
    return (((c >> 11) & 31) * 255 // 31 * 299 + ((c >> 5) & 63) * 255 // 63 * 587 + (c & 31) * 255 // 31 * 114) // 1000


def font4_ink(raw, threshold=96):
    """Return the set of glyph codes whose 41x41 cell has visible pixels (DXT1)."""
    w, h, fourcc, off, size, data = wtd.textures(raw)["font4"]
    assert fourcc == "DXT1"
    payload = data[off:off + size]
    bw = w // 4
    inked = set()
    for code in range(0x20, convert.GLYPH_MAX + 1):
        r, c = divmod(code - 32, 49)
        x0, y0 = c * 41 + 1, r * 41 + 1          # skip the shared border pixel
        found = False
        for y in range(y0, y0 + 39):
            if found:
                break
            for x in range(x0, x0 + 39):
                c0, c1, bits = struct.unpack_from("<HHI", payload, ((y // 4) * bw + x // 4) * 8)
                idx = (bits >> (2 * ((y % 4) * 4 + x % 4))) & 3
                l0, l1 = _lum565(c0), _lum565(c1)
                if c0 > c1:
                    lum = (l0, l1, (2 * l0 + l1) // 3, (l0 + 2 * l1) // 3)[idx]
                else:
                    lum = (l0, l1, (l0 + l1) // 2, 0)[idx]
                if lum >= threshold:
                    found = True
                    break
        if found:
            inked.add(code)
    return inked


def main(pack, en_path):
    pack = Path(pack)
    en_bits, en = gxt.parse(Path(en_path).read_bytes())
    blob = (pack / "common/text/american.gxt").read_bytes()
    bits, jp = gxt.parse(blob)
    errors = Counter()
    if bits != 8 or en_bits != 8:
        errors["bits"] += 1
    if list(jp) != list(en) or any(list(jp[t]) != list(en[t]) for t in en):
        errors["key_set_or_order"] += 1
    inked = font4_ink((pack / "pc/textures/fonts.wtd").read_bytes())
    vocab = {t for r in en.values() for u in r.values() for t in convert.tokens(bytes(u).decode("cp1252"))}
    used = Counter()
    jp_entries = 0
    for t, rows in jp.items():
        for k, raw in rows.items():
            d = bytes(raw)
            i = 0
            while i < len(d):
                b = d[i]
                if b >= 0x80:
                    if not (0xC0 <= b <= 0xE3 and i + 1 < len(d) and 0x80 <= d[i + 1] <= 0xBF):
                        errors["stray_high_byte"] += 1
                        break
                    i += 2
                else:
                    i += 1
            units = convert.decode_8bit(d)
            for u in units:
                if u >= 0x80:
                    used[u] += 1
                    if u != 0x99 and u not in inked:
                        errors["glyph_without_ink"] += 1
            s = convert.units_to_check_str(units)
            e = bytes(en[t][k]).decode("cp1252")
            if convert.TOKEN.sub("", s).count("~"):
                errors["unpaired_tilde"] += 1
            if set(convert.tokens(s)) - vocab:
                errors["unknown_tag"] += 1
            if convert.has_japanese(units):
                jp_entries += 1
                if convert.critical(s) != convert.critical(e):
                    errors["tag_mismatch"] += 1
    print(f"tables={len(jp)} keys={sum(len(r) for r in jp.values())} japanese_entries={jp_entries}")
    print(f"distinct glyph codes used={len(used)} font4 inked cells={len(inked)}")
    for name in ("bits", "key_set_or_order", "stray_high_byte", "glyph_without_ink",
                 "unpaired_tilde", "unknown_tag", "tag_mismatch"):
        print(f"  {name}: {errors[name]}")
    return 1 if sum(errors.values()) else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
