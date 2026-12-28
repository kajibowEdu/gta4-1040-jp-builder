"""Build the 1.0.4.0 Japanese american.gxt from the user's own game files.

Inputs (read-only, all from the user's own legal copy):
  * Steam Complete Edition  GTAIV/common/text/japanese.gxt  (16-bit, official)
  * Steam Complete Edition  GTAIV/common/text/american.gxt  (16-bit, used only to
    match keys that moved between tables)
  * 1.0.4.0                 common/text/american.gxt         (8-bit, official)

Output: an 8-bit GXT with exactly the key set and order of the 1.0.4.0 English
file. Japanese glyph codes 0x0080..0x0947 are stored as two bytes
(0xC0 + (i >> 6), 0x80 + (i & 0x3F)) with i = code - 0x80, which is what
GTAIV_1040_JapaneseFont.asi decodes.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter, OrderedDict
from pathlib import Path

from . import gxt

DATA = Path(__file__).resolve().parent.parent / "data"
GLYPH_MIN, GLYPH_MAX = 0x80, 0x947
JP_MIN = 0x9A           # 、 and everything after it is Japanese text
LOGO_GLYPH = 0x81       # Rockstar logo cell (byte 0xAC in the English GXT)
TOKEN = re.compile(r"~([A-Za-z_0-9]*)~")
PUA = 0xE000            # glyph codes are shown as U+E000+code inside check strings


# --------------------------------------------------------------------------- data
def _rows(path: Path):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            yield line.split("\t")


def load_glyph_map(path: Path = DATA / "glyph_map.tsv"):
    u2g, g2u = {}, {}
    for cols in _rows(path):
        u, g = int(cols[0][2:], 16), int(cols[1], 16)
        if not GLYPH_MIN <= g <= GLYPH_MAX:
            raise ValueError(f"glyph out of range in {path.name}: {cols}")
        if chr(u) in u2g or g in g2u:
            raise ValueError(f"duplicate glyph map row: {cols}")
        u2g[chr(u)] = g
        g2u[g] = chr(u)
    return u2g, g2u


def load_translations(path: Path = DATA / "translations.tsv"):
    out = {}
    for cols in _rows(path):
        table, key, text = cols
        out[(table, int(key, 16))] = text
    return out


def load_tag_fixes(path: Path = DATA / "ce_tag_fixes.tsv"):
    out = {}
    for cols in _rows(path):
        table, key, find, repl = cols[:4]
        if not (find.isascii() and repl.isascii()):
            raise ValueError(f"tag fixes must be ASCII markup only: {cols}")
        out.setdefault((table, int(key, 16)), []).append((find, repl))
    return out


def load_aliases(path: Path = DATA / "ce_aliases.tsv"):
    out = {}
    for cols in _rows(path):
        table, key, ce_table, ce_key = cols[:4]
        out[(table, int(key, 16))] = (ce_table, int(ce_key, 16))
    return out


def load_keep_english(path: Path = DATA / "keep_english.tsv"):
    out = set()
    for cols in _rows(path):
        table, key = cols[:2]
        out.add((table, int(key, 16)))
    return out


# ---------------------------------------------------------------- unit helpers
def units_to_check_str(units):
    return "".join(chr(u) if u < 0x80 else chr(PUA + u) for u in units)


def has_japanese(units):
    return any(JP_MIN <= u <= GLYPH_MAX for u in units)


def ce_units(units):
    """Official CE Japanese strings mark ASCII as 0x8000|c; clear that flag."""
    return [u & 0x7FFF for u in units]


def unicode_to_units(text, u2g):
    out = []
    for ch in text:
        o = ord(ch)
        if 0 < o < 0x80:
            out.append(o)
        elif ch in u2g:
            out.append(u2g[ch])
        else:
            raise KeyError(f"character not in glyph map: {ch!r} U+{o:04X}")
    return out


def english_to_units(raw, u2g, stats=None):
    """Convert a 1.0.4.0 English (cp1252) string to code units the ASI can draw."""
    out = []
    for b in raw:
        if b < 0x80:
            out.append(b)
            continue
        if b == 0xAC:                       # Rockstar logo in the English font
            out.append(LOGO_GLYPH)
            continue
        ch = bytes([b]).decode("cp1252", "replace")
        if ch in u2g:
            out.append(u2g[ch])
        elif ch == "\u00a0":
            out.append(0x20)
        else:
            folded = unicodedata.normalize("NFKD", ch).encode("ascii", "ignore")
            out.extend(folded or b"?")
            if stats is not None:
                stats[f"ascii_fold:{ch}"] += 1
    return out


def encode_8bit(units):
    out = bytearray()
    for u in units:
        if 0 < u < 0x80:
            out.append(u)
        elif GLYPH_MIN <= u <= GLYPH_MAX:
            i = u - GLYPH_MIN
            out += bytes((0xC0 + (i >> 6), 0x80 + (i & 0x3F)))
        else:
            raise ValueError(f"code unit out of range: 0x{u:04X}")
    return bytes(out)


def decode_8bit(data):
    units, i = [], 0
    while i < len(data):
        b = data[i]
        if 0xC0 <= b <= 0xE3 and i + 1 < len(data) and 0x80 <= data[i + 1] <= 0xBF:
            units.append(((b - 0xC0) << 6 | (data[i + 1] - 0x80)) + GLYPH_MIN)
            i += 2
        else:
            units.append(b)
            i += 1
    return units


def count_japanese_8bit(tables):
    """Number of 8-bit entries holding two-byte Japanese glyphs (an applied pack)."""
    n = 0
    for rows in tables.values():
        for units in rows.values():
            d = bytes(units)
            for i in range(len(d) - 1):
                if 0xC0 <= d[i] <= 0xE3 and 0x80 <= d[i + 1] <= 0xBF:
                    if ((d[i] - 0xC0) << 6 | (d[i + 1] - 0x80)) + GLYPH_MIN >= 0xA1:
                        n += 1
                        break
    return n


# ------------------------------------------------------------------- checking
def tokens(s):
    return TOKEN.findall(s)


def critical(s):
    return Counter(t for t in tokens(s)
                   if t in ("1", "a", "ACCEPT", "CANCEL")
                   or t.startswith(("INPUT_", "PAD_", "BLIP_", "COL_", "MOUSE")))


def normalize(en, ja):
    """Small, mechanical fixes so CE markup fits the 1.0.4.0 engine."""
    en_tokens = set(tokens(en))
    if "~v~" in ja and "v" not in en_tokens:
        ja = ja.replace("~v~", "~y~")
    if "x" not in en_tokens:
        ja = ja.replace("~x~", "")
    if "z" in en_tokens and "~z~" not in ja:
        ja = "~z~" + ja
    if en.startswith("~s~") and not ja.startswith(("~s~", "~z~")):
        ja = "~s~" + ja
    return ja


def problems(en, ja, vocab):
    errs = []
    if critical(en) != critical(ja):
        errs.append("placeholder/input tags differ")
    unknown = set(tokens(ja)) - vocab
    if unknown:
        errs.append("unknown tags " + ",".join(sorted(unknown)))
    if TOKEN.sub("", ja).count("~"):
        errs.append("unpaired ~")
    for ch in ja:
        o = ord(ch)
        if o < 0x20 or (0x80 <= o < PUA + GLYPH_MIN) or o > PUA + GLYPH_MAX:
            errs.append(f"bad code unit U+{o:04X}")
            break
    return errs


def check_str_to_units(s):
    return [ord(c) if ord(c) < 0x80 else ord(c) - PUA for c in s]


# ------------------------------------------------------------------- building
def build(en_blob: bytes, ce_ja_blob: bytes, ce_en_blob: bytes | None = None, log=print):
    """Return (gxt_bytes, report dict, per-key sources)."""
    u2g, _ = load_glyph_map()
    translations = load_translations()
    aliases = load_aliases()
    tag_fixes = load_tag_fixes()
    keep_english = load_keep_english()

    en_bits, en_tables = gxt.parse(en_blob)
    if en_bits != 8:
        raise gxt.GxtError("the 1.0.4.0 american.gxt must be the original 8-bit English file")
    ja_bits, ja_tables = gxt.parse(ce_ja_blob)
    if ja_bits != 16:
        raise gxt.GxtError("CE japanese.gxt must be 16-bit")
    if not any(has_japanese(ce_units(u)) for r in ja_tables.values() for u in r.values()):
        raise gxt.GxtError("CE japanese.gxt does not contain Japanese glyphs")

    en_str = {t: {k: bytes(u).decode("cp1252", "replace") for k, u in r.items()}
              for t, r in en_tables.items()}
    vocab = {tok for r in en_str.values() for s in r.values() for tok in tokens(s)}

    # Keys that live in a different table in CE: accept only when the hash is
    # unique in CE and the CE English text equals the 1.0.4.0 English text.
    moved = {}
    if ce_en_blob is not None:
        _, ce_en_tables = gxt.parse(ce_en_blob)
        where = {}
        for t, r in ce_en_tables.items():
            for k in r:
                where.setdefault(k, []).append(t)
        for t, r in en_tables.items():
            for k, raw in r.items():
                if k in ja_tables.get(t, {}):
                    continue
                places = where.get(k, [])
                if len(places) != 1 or places[0] not in ja_tables or k not in ja_tables[places[0]]:
                    continue
                ce_en = ce_en_tables[places[0]][k]
                if all(c < 0x100 for c in ce_en) and bytes(ce_en) == bytes(raw):
                    moved[(t, k)] = (places[0], k)

    stats = Counter()
    sources = {}
    out_tables = OrderedDict()
    unused = set(translations) | set(aliases) | set(tag_fixes) | keep_english
    for t, rows in en_tables.items():
        out_rows = OrderedDict()
        for k, raw in rows.items():
            en = en_str[t][k]
            cands = []
            if (t, k) in translations:
                cands.append(("original", unicode_to_units(translations[(t, k)], u2g)))
            if (t, k) in aliases:
                at, ak = aliases[(t, k)]
                if ak in ja_tables.get(at, {}):
                    cands.append(("ce-alias", ce_units(ja_tables[at][ak])))
            if k in ja_tables.get(t, {}):
                cands.append(("ce", ce_units(ja_tables[t][k])))
            if (t, k) in moved:
                mt, mk = moved[(t, k)]
                cands.append(("ce-moved", ce_units(ja_tables[mt][mk])))
            if (t, k) in keep_english:
                # drawn inside key icons by a 1-byte-only code path: stay ASCII
                cands = []
                stats["kept_english"] += 1
            chosen = None
            for name, units in cands:
                if not has_japanese(units):
                    continue
                s = units_to_check_str(units)
                if name == "ce":
                    for find, repl in tag_fixes.get((t, k), ()):
                        if find in s:
                            s = s.replace(find, repl)
                            stats["ce_tag_fix_applied"] += 1
                s = normalize(en, s)
                if problems(en, s, vocab):
                    stats[f"rejected:{name}"] += 1
                    continue
                chosen = (name, check_str_to_units(s))
                break
            if chosen is None:
                chosen = ("english", english_to_units(raw, u2g, stats))
            unused.discard((t, k))
            stats[f"source:{chosen[0]}"] += 1
            sources[(t, k)] = chosen[0]
            out_rows[k] = chosen[1]
        out_tables[t] = out_rows
    if unused:
        stats["data_rows_without_key"] = len(unused)
    blob = gxt.build_8bit(out_tables, encode_8bit)

    # self-check: re-parse and round-trip every string
    bits, back = gxt.parse(blob)
    assert bits == 8 and list(back) == list(en_tables)
    for t, rows in back.items():
        assert list(rows) == list(en_tables[t]), f"key order changed in {t}"
        for k, data in rows.items():
            assert decode_8bit(bytes(data)) == out_tables[t][k], f"round trip {t}:{k:08X}"
    report = {
        "tables": len(out_tables),
        "keys": sum(len(r) for r in out_tables.values()),
        "japanese_entries": sum(has_japanese(u) for r in out_tables.values() for u in r.values()),
        "stats": dict(sorted(stats.items())),
    }
    return blob, report, sources
