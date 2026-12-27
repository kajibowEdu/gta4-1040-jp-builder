#!/usr/bin/env python3
"""GTA IV 1.0.4.0 日本語化パック ビルダー

正規の Steam 版 GTA IV: The Complete Edition の公式日本語データから、
1.0.4.0 (patch 4) 用の日本語化パックを手元で生成します。Python 3.9+ 標準ライブラリのみ。

    python build_jp_pack.py                      # 対話モード
    python build_jp_pack.py build --game "D:\\GTAIV-1040"
    python build_jp_pack.py apply --game "D:\\GTAIV-1040"
    python build_jp_pack.py restore --game "D:\\GTAIV-1040"
    python build_jp_pack.py status --game "D:\\GTAIV-1040"
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

if sys.version_info < (3, 9):
    sys.exit("Python 3.9 以降が必要です。")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from jp1040 import convert, gxt, install, steam, wtd  # noqa: E402

VERSION = "1.0.2"
ASI_NAME = "GTAIV_1040_JapaneseFont.asi"
PACK_NAME = "GTAIV-1040-JP"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def log(msg=""):
    print(msg, flush=True)


# ------------------------------------------------------------------ inputs
def resolve_steam(arg):
    if arg:
        g = steam.game_dir_of(Path(arg))
        if not g:
            raise SystemExit(f"Steam CE のフォルダとして認識できません: {arg}\n"
                             f"(GTAIV/{steam.REQUIRED[0]} と {steam.REQUIRED[1]} が必要です)")
        return g
    found = steam.find_steam_ce()
    if not found:
        raise SystemExit("Steam 版 GTA IV: The Complete Edition が見つかりませんでした。\n"
                         "--steam \"...\\steamapps\\common\\Grand Theft Auto IV\" で指定してください。")
    return found[0]


def english_gxt_from(game: Path, explicit: str | None):
    if explicit:
        p = Path(explicit)
        return p, p.read_bytes()
    cur = game / "common/text/american.gxt"
    backup = game / install.BACKUP_DIR / "common/text/american.gxt"
    candidates = [cur, backup]
    for p in candidates:
        if not p.is_file():
            continue
        blob = p.read_bytes()
        try:
            bits, tables = gxt.parse(blob)
        except gxt.GxtError:
            continue
        if bits != 8:
            continue
        if convert.count_japanese_8bit(tables) > 100:
            continue  # this is an already-applied Japanese pack
        return p, blob
    raise SystemExit(f"1.0.4.0 の英語 american.gxt が見つかりません: {cur}\n"
                     "1.0.4.0 にダウングレードしたフォルダを --game で指定してください。")


def find_asi(explicit: str | None):
    for p in ([Path(explicit)] if explicit else []) + [HERE / "bin" / ASI_NAME, HERE / "asi" / "build" / ASI_NAME]:
        if p.is_file():
            return p
    return None


# ------------------------------------------------------------------- build
def cmd_build(a):
    ce = resolve_steam(a.steam)
    game = Path(a.game) if a.game else None
    if not game and not a.english_gxt:
        raise SystemExit("--game (1.0.4.0 のフォルダ) か --english-gxt を指定してください。")
    log(f"Steam CE      : {ce}")
    en_path, en_blob = english_gxt_from(game, a.english_gxt) if game else (Path(a.english_gxt), Path(a.english_gxt).read_bytes())
    log(f"1.0.4.0 英語GXT: {en_path}")
    if sha(en_blob) != install.EN_GXT_1040_SHA256:
        log("  注意: 1.0.4.0 純正の american.gxt とハッシュが異なります (改変版の可能性)。続行します。")
    ja_blob = (ce / "common/text/japanese.gxt").read_bytes()
    ce_en_path = ce / "common/text/american.gxt"
    ce_en_blob = ce_en_path.read_bytes() if ce_en_path.is_file() else None
    font_blob = (ce / "pc/textures/fonts_j.wtd").read_bytes()
    fonts = wtd.check_japanese_font(font_blob)
    log(f"fonts_j.wtd   : {', '.join(f'{k} {v}' for k, v in fonts.items())}")

    asi = find_asi(a.asi)
    if not asi:
        raise SystemExit(f"{ASI_NAME} が見つかりません。配布 ZIP の bin\\ に同梱されています。\n"
                         "ソースから作る場合は asi\\build_asi.bat を実行してください。")

    log("american.gxt を生成しています…")
    blob, report, _ = convert.build(en_blob, ja_blob, ce_en_blob, log=log)

    out = Path(a.out) if a.out else HERE / "dist"
    pack = out / PACK_NAME
    if pack.exists():
        shutil.rmtree(pack)
    (pack / "common/text").mkdir(parents=True)
    (pack / "pc/textures").mkdir(parents=True)
    (pack / "common/text/american.gxt").write_bytes(blob)
    (pack / "pc/textures/fonts.wtd").write_bytes(font_blob)
    shutil.copy2(asi, pack / ASI_NAME)
    (pack / "お読みください.txt").write_text(PACK_README, encoding="utf-8")
    manifest = {
        "builder": f"gta4-1040-jp-builder {VERSION}",
        "built": time.strftime("%Y-%m-%d %H:%M:%S"),
        "inputs": {
            "ce_japanese.gxt": sha(ja_blob),
            "ce_american.gxt": sha(ce_en_blob) if ce_en_blob else None,
            "ce_fonts_j.wtd": sha(font_blob),
            "1040_american.gxt": sha(en_blob),
        },
        "gxt": report,
        "files": {rel: sha((pack / rel).read_bytes()) for rel in install.PACK_FILES},
    }
    (pack / "pack-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"テーブル {report['tables']} / キー {report['keys']} / 日本語 {report['japanese_entries']} 件")
    for k, v in report["stats"].items():
        log(f"  {k}: {v}")
    log(f"\n生成しました: {pack}")
    for rel, digest in manifest["files"].items():
        log(f"  {rel}  {digest}")
    return pack, ce


def cmd_apply(a, pack=None, ce=None):
    game = Path(a.game)
    pack = pack or (Path(a.pack) if a.pack else HERE / "dist" / PACK_NAME)
    steam_dirs = [ce] if ce else steam.find_steam_ce()
    install.apply(game, pack, force=a.force, steam_dirs=steam_dirs, log=log)
    log("\n適用しました。" + str(game / "GTAIV.exe") + " を直接起動して (Steam からは起動しない) 日本語表示を確認してください。")
    log("元に戻すとき: build_jp_pack.bat restore --game \"" + str(game) + "\"")


def cmd_restore(a):
    install.restore(Path(a.game), force=a.force, log=log)


def cmd_status(a):
    install.status(Path(a.game), HERE / "dist" / PACK_NAME, log=log)


def interactive():
    log(f"GTA IV 1.0.4.0 日本語化パック ビルダー {VERSION}\n")
    found = steam.find_steam_ce()
    if found:
        log(f"Steam CE を検出しました: {found[0]}")
        ce = str(found[0])
    else:
        ce = input("Steam 版 GTA IV のフォルダ (…\\steamapps\\common\\Grand Theft Auto IV): ").strip().strip('"')
    game = input("1.0.4.0 にダウングレードしたゲームフォルダ (GTAIV.exe があるフォルダ): ").strip().strip('"')
    if not game:
        raise SystemExit("フォルダが指定されませんでした。")
    a = argparse.Namespace(steam=ce, game=game, english_gxt=None, out=None, asi=None, force=False, pack=None)
    pack, ce_dir = cmd_build(a)
    ans = input("\nこのパックを今すぐ 1.0.4.0 フォルダへ適用しますか? (自動バックアップ付き) [y/N]: ").strip().lower()
    if ans in ("y", "yes"):
        cmd_apply(a, pack, ce_dir)
    else:
        log(f"適用していません。手動で入れる場合は {pack} の中身をゲームフォルダへコピーしてください。")


PACK_README = """GTA IV 1.0.4.0 日本語化パック (gta4-1040-jp-builder で生成)

このフォルダの中身は、あなたの Steam 版 GTA IV: The Complete Edition の
公式ファイルから生成したものです。自分の 1.0.4.0 環境でのみ使い、
他人へ配布しないでください (Rockstar Games のデータを含みます)。

入れ方: 3 つのファイルを 1.0.4.0 のゲームフォルダへ同じ配置でコピー
  GTAIV_1040_JapaneseFont.asi   -> GTAIV.exe と同じフォルダ
  common\\text\\american.gxt      -> common\\text\\
  pc\\textures\\fonts.wtd         -> pc\\textures\\
(build_jp_pack.bat apply を使うと自動でバックアップを取ってから入れます)

前提: GTAIV.exe 1.0.4.0 と ASI Loader が入っていること。
起動は 1.0.4.0 フォルダの GTAIV.exe から直接行ってください (Steam からは起動しない)。
Defender に隔離された場合は、1.0.4.0 フォルダだけを除外に登録して保護の履歴から復元してください。
字幕は「オプション > Display > 字幕」で ON にしてください。
"""


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    if not argv:
        try:
            interactive()
        except (KeyboardInterrupt, EOFError):
            log("\n中止しました。")
            return 1
        except (install.InstallError, gxt.GxtError, ValueError) as e:
            log(f"エラー: {e}")
            return 1
        return 0
    p = argparse.ArgumentParser(description="GTA IV 1.0.4.0 日本語化パック ビルダー")
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="パックを dist\\ に生成")
    b.add_argument("--steam", help="Steam CE のフォルダ (省略時は自動検出)")
    b.add_argument("--game", help="1.0.4.0 のゲームフォルダ (英語 american.gxt を読む)")
    b.add_argument("--english-gxt", help="1.0.4.0 の英語 american.gxt を直接指定")
    b.add_argument("--out", help="出力先 (既定: dist)")
    b.add_argument("--asi", help=f"{ASI_NAME} の場所 (既定: bin\\)")
    b.add_argument("--apply", action="store_true", help="生成後にそのまま --game へ適用")
    b.add_argument("--force", action="store_true")
    for name, hlp in (("apply", "生成済みパックを適用 (自動バックアップ)"),
                      ("restore", "バックアップから元に戻す"), ("status", "状態を表示")):
        s = sub.add_parser(name, help=hlp)
        s.add_argument("--game", required=True, help="1.0.4.0 のゲームフォルダ")
        s.add_argument("--force", action="store_true")
        if name == "apply":
            s.add_argument("--pack", help="パックのフォルダ (既定: dist\\GTAIV-1040-JP)")
    a = p.parse_args(argv)
    try:
        if a.cmd == "build":
            pack, ce = cmd_build(a)
            if a.apply:
                if not a.game:
                    raise SystemExit("--apply には --game が必要です。")
                a.pack = None
                cmd_apply(a, pack, ce)
        elif a.cmd == "apply":
            cmd_apply(a)
        elif a.cmd == "restore":
            cmd_restore(a)
        else:
            cmd_status(a)
    except (install.InstallError, gxt.GxtError, ValueError, OSError) as e:
        log(f"エラー: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
