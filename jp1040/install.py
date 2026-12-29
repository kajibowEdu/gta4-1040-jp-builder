"""Apply the generated pack to a 1.0.4.0 game folder (with backup) and restore it."""
from __future__ import annotations

import hashlib
import json
import shutil
import time
from pathlib import Path

EXE_1040_SHA256 = "9b97e454eb445e6467a70c1867c532e4de328d1dc35b2261ff35f669eb409873"
EN_GXT_1040_SHA256 = "1f69fc293daba3be91ccf82e80329887169a2d71befc3cb789c065e4392d6898"
EN_FONTS_WTD_SHA256 = "e62bddba5af89072ba55b1a94754d859044465890015fd4e2bc6bbaff860cbfd"
PACK_FILES = ("common/text/american.gxt", "pc/textures/fonts.wtd", "GTAIV_1040_JapaneseFont.asi")
BACKUP_DIR = "_jp1040_backup"
MANIFEST = "backup-manifest.json"
ASI_LOADERS = ("dinput8.dll", "xlive.dll", "version.dll", "winmm.dll", "d3d9.dll", "vorbisFile.dll")
ASI_NAME = "GTAIV_1040_JapaneseFont.asi"
ASI_SUBDIRS = ("scripts", "plugins", "asi")
LOG_NAME = "jp_font_1040.log"


class InstallError(RuntimeError):
    pass


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_game_dir(game: Path, force=False, steam_dirs=()):
    exe = game / "GTAIV.exe"
    if not exe.is_file():
        raise InstallError(f"GTAIV.exe が見つかりません: {game}")
    for s in steam_dirs:
        if Path(s).resolve() == game.resolve():
            raise InstallError("Steam の Complete Edition 本体フォルダには適用できません。"
                               "1.0.4.0 にダウングレードしたコピーを指定してください。")
    digest = sha256(exe)
    if digest != EXE_1040_SHA256 and not force:
        raise InstallError("GTAIV.exe が 1.0.4.0 (patch 4) ではありません "
                           f"(SHA-256 {digest[:16]}…)。--force で強制できます。")
    warnings = []
    dupes = [str(game / d / ASI_NAME) for d in ASI_SUBDIRS if (game / d / ASI_NAME).is_file()]
    if dupes and not force:
        raise InstallError("同じ ASI が別の場所にもあります (二重読み込みになります): " + ", ".join(dupes))
    if not any((game / n).is_file() for n in ASI_LOADERS):
        warnings.append("ASI Loader (dinput8.dll / xlive.dll など) が見つかりません。"
                        "ASI が読み込まれないと日本語は表示されません。")
    return digest, warnings


def _manifest(game: Path):
    p = game / BACKUP_DIR / MANIFEST
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


def apply(game: Path, pack: Path, force=False, steam_dirs=(), log=print):
    _, warnings = check_game_dir(game, force, steam_dirs)
    for w in warnings:
        log("警告: " + w)
    for rel in PACK_FILES:
        if not (pack / rel).is_file():
            raise InstallError(f"パックにファイルがありません: {pack / rel}")
    bdir = game / BACKUP_DIR
    man = _manifest(game)
    if man is None:
        man = {"created": time.strftime("%Y-%m-%d %H:%M:%S"), "files": {}}
        bdir.mkdir(exist_ok=True)
        for rel in PACK_FILES:
            src = game / rel
            if src.is_file():
                dst = bdir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                if sha256(dst) != sha256(src):
                    raise InstallError(f"バックアップの検証に失敗: {rel}")
                man["files"][rel] = {"original": sha256(src)}
            else:
                man["files"][rel] = {"original": None}
        log(f"バックアップを作成しました: {bdir}")
    else:
        log(f"既存のバックアップを使います: {bdir}")
        for rel in PACK_FILES:
            cur = game / rel
            cur_sha = sha256(cur) if cur.is_file() else None
            info = man["files"][rel]
            if cur_sha not in (info.get("original"), info.get("installed")) and not force:
                raise InstallError(f"{rel} がバックアップ後に別の変更を受けています。"
                                   "上書きを中止しました (--force で強制)。")
    for rel in PACK_FILES:
        dst = game / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pack / rel, dst)
        digest = sha256(dst)
        if digest != sha256(pack / rel):
            raise InstallError(f"コピーの検証に失敗: {rel}")
        man["files"][rel]["installed"] = digest
        log(f"適用: {rel}")
    (bdir / MANIFEST).write_text(json.dumps(man, indent=2), encoding="utf-8")
    return man


def restore(game: Path, force=False, log=print):
    man = _manifest(game)
    if man is None:
        raise InstallError(f"バックアップがありません: {game / BACKUP_DIR}")
    bdir = game / BACKUP_DIR
    for rel, info in man["files"].items():
        cur = game / rel
        cur_sha = sha256(cur) if cur.is_file() else None
        if cur_sha not in (info.get("original"), info.get("installed")) and not force:
            raise InstallError(f"{rel} が適用後に変更されています。復元を中止しました (--force で強制)。")
    for rel, info in man["files"].items():
        cur = game / rel
        if info["original"] is None:
            if cur.is_file():
                cur.unlink()
            log(f"削除: {rel}")
        else:
            shutil.copy2(bdir / rel, cur)
            if sha256(cur) != info["original"]:
                raise InstallError(f"復元後のハッシュが一致しません: {rel}")
            log(f"復元: {rel}")
    shutil.rmtree(bdir)
    log("元の状態に戻しました (バックアップフォルダは削除しました)。")


def status(game: Path, pack: Path | None = None, log=print):
    man = _manifest(game)
    log(f"対象: {game}")
    log("バックアップ: " + ("あり (" + man["created"] + ")" if man else "なし"))
    for rel in PACK_FILES:
        cur = game / rel
        cur_sha = sha256(cur) if cur.is_file() else None
        state = "なし" if cur_sha is None else "不明な内容"
        if man and cur_sha == man["files"][rel].get("installed"):
            state = "日本語パック適用中"
        elif man and cur_sha == man["files"][rel].get("original"):
            state = "元のファイル"
        elif pack and (pack / rel).is_file() and cur_sha == sha256(pack / rel):
            state = "日本語パックと同じ"
        elif rel.endswith("american.gxt") and cur_sha == EN_GXT_1040_SHA256:
            state = "1.0.4.0 純正 (英語)"
        elif rel.endswith("fonts.wtd") and cur_sha == EN_FONTS_WTD_SHA256:
            state = "純正 (英語フォント)"
        log(f"  {rel}: {state}")
    check_log(game, log)


def check_log(game: Path, log=print):
    """Read jp_font_1040.log written by the ASI at game start. Returns True if hooks are OK."""
    p = game / LOG_NAME
    if not p.is_file():
        log(f"  {LOG_NAME}: まだありません (ゲームを一度起動すると作られます)")
        return None
    text = p.read_text(encoding="ascii", errors="replace")
    checks = {
        "フック 8 箇所": "All 8 hooks installed: ok=1" in text,
        "font4 の読み込み": "Captured font4 texture" in text,
        "日本語グリフの描画": "First JP glyph drawn" in text,
    }
    for name, ok in checks.items():
        log(f"  {LOG_NAME}: {name} … {'OK' if ok else '未確認'}")
    if "Signature mismatch" in text:
        log("  エラー: GTAIV.exe が 1.0.4.0 ではないため ASI は何もしていません。")
        return False
    return all(checks.values())
