#!/usr/bin/env python3
"""Clean-room helper that derived data/glyph_map.tsv (developer tool, Windows).

It never reads any third-party character table. Inputs are only:
  * the user's own Steam CE file pc/textures/fonts_j.wtd (font4 glyph sheet)
  * glyphs of Windows' own Japanese fonts, rendered with System.Drawing

Method
  1. Decode font4 (DXT1, 2048x2048) into 41x41 cells; glyph code c is cell c-32.
  2. Render every wanted character with several Windows fonts.
  3. Compare shapes (bounding-box normalised 20x20 correlation, with a size term
     so small kana differ from large kana).
  4. From code 0xA1 on, the sheet is ordered by Unicode code point (with unused
     characters left out), so a monotonic alignment (dynamic programming) picks
     the cell for each wanted character.
  5. Write derived.tsv and check_sheet.png (font4 cell | Windows glyph) so a
     person can confirm every pair by eye. The symbol rows 0x80..0xA0 and the
     kana rows were read by eye from the decoded image; the alignment result
     was used for the kanji, and each pair was checked on the sheet.

    python tools/derive_glyph_map.py --wtd "...\\GTAIV\\pc\\textures\\fonts_j.wtd" \
        --chars data/translations.tsv --out derive-out
"""
import argparse
import math
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from jp1040 import wtd  # noqa: E402

S = 41
FONTS = ("MS Gothic", "Meiryo", "Yu Gothic", "BIZ UDGothic")
RENDER_PS1 = r"""
param([string]$CharsFile, [string]$OutFile, [string]$FontName)
Add-Type -AssemblyName System.Drawing
$chars = [System.IO.File]::ReadAllText($CharsFile, [System.Text.Encoding]::UTF8)
$font = New-Object System.Drawing.Font($FontName, 34, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Pixel)
$bmp = New-Object System.Drawing.Bitmap(41, 41, [System.Drawing.Imaging.PixelFormat]::Format24bppRgb)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit
$fmt = New-Object System.Drawing.StringFormat
$fmt.Alignment = 'Center'; $fmt.LineAlignment = 'Center'
$rect = New-Object System.Drawing.RectangleF(0, 0, 41, 41)
$out = New-Object System.IO.MemoryStream
foreach ($c in $chars.ToCharArray()) {
  $g.Clear([System.Drawing.Color]::Black)
  $g.DrawString([string]$c, $font, [System.Drawing.Brushes]::White, $rect, $fmt)
  $d = $bmp.LockBits((New-Object System.Drawing.Rectangle(0,0,41,41)), 'ReadOnly', $bmp.PixelFormat)
  $buf = New-Object byte[] ($d.Stride * 41)
  [System.Runtime.InteropServices.Marshal]::Copy($d.Scan0, $buf, 0, $buf.Length)
  $bmp.UnlockBits($d)
  for ($y=0; $y -lt 41; $y++) { for ($x=0; $x -lt 41; $x++) { $out.WriteByte($buf[$y*$d.Stride + $x*3 + 1]) } }
}
[System.IO.File]::WriteAllBytes($OutFile, $out.ToArray())
"""


def decode_dxt1_gray(w, h, payload):
    img = bytearray(w * h)
    bw = w // 4

    def lum(c):
        return (((c >> 11) & 31) * 255 // 31 * 299 + ((c >> 5) & 63) * 255 // 63 * 587
                + (c & 31) * 255 // 31 * 114) // 1000
    for by in range(h // 4):
        for bx in range(bw):
            c0, c1, bits = struct.unpack_from("<HHI", payload, (by * bw + bx) * 8)
            l0, l1 = lum(c0), lum(c1)
            pal = ((l0, l1, (2 * l0 + l1) // 3, (l0 + 2 * l1) // 3) if c0 > c1
                   else (l0, l1, (l0 + l1) // 2, 0))
            for i in range(16):
                img[(by * 4 + i // 4) * w + bx * 4 + i % 4] = pal[(bits >> (2 * i)) & 3]
    return img


def feature(px, n=20, thr=60):
    pts = [i for i, v in enumerate(px) if v > thr]
    if not pts:
        return None
    xs = [i % S for i in pts]
    ys = [i // S for i in pts]
    x0, x1, y0, y1 = min(xs), max(xs) + 1, min(ys), max(ys) + 1
    side = max(x1 - x0, y1 - y0)
    sx, sy = (x0 + x1 - side) / 2, (y0 + y1 - side) / 2
    v = []
    for i in range(n):
        for j in range(n):
            ya, xa = sy + (i + .5) * side / n, sx + (j + .5) * side / n
            yi, xi = int(ya), int(xa)
            fy, fx = ya - yi, xa - xi
            acc = 0.0
            for dy, wy in ((0, 1 - fy), (1, fy)):
                for dx, wx in ((0, 1 - fx), (1, fx)):
                    yy, xx = yi + dy, xi + dx
                    if 0 <= yy < S and 0 <= xx < S:
                        acc += wy * wx * px[yy * S + xx]
            v.append(acc)
    m = sum(v) / len(v)
    v = [a - m for a in v]
    nn = math.sqrt(sum(a * a for a in v)) or 1
    return [a / nn for a in v], (x1 - x0, y1 - y0)


def median(a):
    a = sorted(a)
    return a[len(a) // 2]


def save_png(path, w, h, gray):
    raw = b"".join(b"\0" + bytes(gray[y * w:(y + 1) * w]) for y in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
                           + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wtd", required=True)
    ap.add_argument("--chars", required=True, help="text file; every character >= U+3041 in it is mapped")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    w, h, fourcc, off, size, data = wtd.textures(Path(a.wtd).read_bytes())["font4"]
    sheet = decode_dxt1_gray(w, h, data[off:off + size])

    def cell(code):
        r, c = divmod(code - 32, 49)
        return [sheet[(r * S + y) * w + c * S + x] for y in range(S) for x in range(S)]
    cells = {}
    for code in range(0xA1, 0x948):
        f = feature(cell(code))
        if f:
            cells[code] = f
    text = Path(a.chars).read_text(encoding="utf-8")
    wanted = sorted({ch for ch in text if 0x3041 <= ord(ch) <= 0xFFEF})
    renders = {}
    with tempfile.TemporaryDirectory() as tmp:
        ps1 = Path(tmp) / "render.ps1"
        ps1.write_text(RENDER_PS1, encoding="utf-8-sig")
        chars_file = Path(tmp) / "chars.txt"
        chars_file.write_text("".join(wanted), encoding="utf-8")
        for font in FONTS:
            raw_file = Path(tmp) / "r.raw"
            subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1),
                            str(chars_file), str(raw_file), font], check=True)
            raw = raw_file.read_bytes()
            renders[font] = {ch: feature(list(raw[i * S * S:(i + 1) * S * S])) for i, ch in enumerate(wanted)}
    codes = sorted(cells)
    hc = median([cells[c][1][1] for c in codes])
    hf = {f: median([r[1][1] for r in renders[f].values() if r]) for f in FONTS}

    def score(ch, code):
        best = -9.0
        vec, (cw, chh) = cells[code]
        for f in FONTS:
            r = renders[f][ch]
            if not r:
                continue
            gd = abs(r[1][0] / hf[f] - cw / hc) + abs(r[1][1] / hf[f] - chh / hc)
            best = max(best, sum(x * y for x, y in zip(r[0], vec)) - 0.6 * max(0.0, gd - 0.12))
        return best
    n, m, thr = len(wanted), len(codes), 0.45
    sc = [[score(ch, c) for c in codes] for ch in wanted]
    dp = [[0.0] * (m + 1) for _ in range(n + 1)]
    bt = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            opts = (dp[i - 1][j - 1] + sc[i - 1][j - 1] - thr, dp[i - 1][j], dp[i][j - 1])
            k = max(range(3), key=lambda z: opts[z])
            dp[i][j], bt[i][j] = opts[k], k
    result, i, j = {}, n, m
    while i and j:
        if bt[i][j] == 0:
            result[wanted[i - 1]] = (codes[j - 1], sc[i - 1][j - 1])
            i, j = i - 1, j - 1
        elif bt[i][j] == 1:
            i -= 1
        else:
            j -= 1
    lines = [f"U+{ord(ch):04X}\t{c:04X}\t{ch}\t{s:.3f}\n" for ch, (c, s) in sorted(result.items(), key=lambda x: x[1][0])]
    (out / "derived.tsv").write_text("".join(lines), encoding="utf-8")
    missing = [ch for ch in wanted if ch not in result]
    # verification sheet: font4 cell | Windows glyph, 16 pairs per row
    items = sorted(result, key=lambda ch: result[ch][0])
    raw_ms = None
    per = 16
    rows = (len(items) + per - 1) // per
    W, H = per * (2 * S + 6), max(1, rows) * (S + 4)
    img = bytearray([255]) * (W * H)
    with tempfile.TemporaryDirectory() as tmp:
        ps1 = Path(tmp) / "render.ps1"
        ps1.write_text(RENDER_PS1, encoding="utf-8-sig")
        cf = Path(tmp) / "c.txt"
        cf.write_text("".join(items), encoding="utf-8")
        rf = Path(tmp) / "r.raw"
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1),
                        str(cf), str(rf), FONTS[0]], check=True)
        raw_ms = rf.read_bytes()
    for k, ch in enumerate(items):
        r, c = divmod(k, per)
        x0, y0 = c * (2 * S + 6), r * (S + 4)
        a_px = cell(result[ch][0])
        b_px = raw_ms[k * S * S:(k + 1) * S * S]
        for y in range(S):
            for x in range(S):
                img[(y0 + y) * W + x0 + x] = 255 - a_px[y * S + x]
                img[(y0 + y) * W + x0 + S + x] = 255 - b_px[y * S + x]
    save_png(out / "check_sheet.png", W, H, img)
    print(f"mapped {len(result)} of {n}; not found: {''.join(missing) or '-'}")
    print(f"wrote {out / 'derived.tsv'} and {out / 'check_sheet.png'} (check every pair by eye)")


if __name__ == "__main__":
    main()
