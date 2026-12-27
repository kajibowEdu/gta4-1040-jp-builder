"""Find the Steam copy of GTA IV: The Complete Edition (app 12210)."""
from __future__ import annotations

import os
import re
from pathlib import Path

APP_DIR = "Grand Theft Auto IV"
REQUIRED = ("common/text/japanese.gxt", "pc/textures/fonts_j.wtd")


def game_dir_of(path: Path) -> Path | None:
    """Accept '.../Grand Theft Auto IV' or '.../Grand Theft Auto IV/GTAIV'."""
    for cand in (path, path / "GTAIV"):
        if all((cand / r).is_file() for r in REQUIRED):
            return cand
    return None


def _steam_roots():
    roots = []
    try:
        import winreg  # Windows only
        for hive, sub, name in (
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
        ):
            try:
                with winreg.OpenKey(hive, sub) as k:
                    roots.append(Path(winreg.QueryValueEx(k, name)[0]))
            except OSError:
                pass
    except ImportError:
        pass
    for env in ("ProgramFiles(x86)", "ProgramFiles"):
        if os.environ.get(env):
            roots.append(Path(os.environ[env]) / "Steam")
    roots += [Path(r"C:\Steam"), Path(r"D:\Steam"), Path(r"D:\SteamLibrary"), Path(r"E:\SteamLibrary")]
    return roots


def _libraries(root: Path):
    yield root
    vdf = root / "steamapps" / "libraryfolders.vdf"
    if vdf.is_file():
        text = vdf.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r'"path"\s+"([^"]+)"', text):
            yield Path(m.group(1).replace("\\\\", "\\"))


def find_steam_ce():
    """Return a list of candidate CE game directories (the folder holding GTAIV.exe)."""
    seen, found = set(), []
    for root in _steam_roots():
        for lib in _libraries(root):
            cand = lib / "steamapps" / "common" / APP_DIR
            key = str(cand).lower()
            if key in seen:
                continue
            seen.add(key)
            g = game_dir_of(cand)
            if g:
                found.append(g)
    return found
