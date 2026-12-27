#!/usr/bin/env python3
"""Check that no game data, third-party table or secret is in the tree, the Git
history or a release ZIP.

    python tools/cleanroom_audit.py [--zip release.zip ...] [--allow-asi <sha256>]

Exit code 0 means nothing was found.
"""
import argparse
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BAD_EXT = {".gxt", ".wtd", ".wft", ".wdr", ".wdd", ".wbd", ".wbn", ".rpf", ".img", ".dds",
           ".exe", ".dll", ".dat", ".zip", ".7z", ".rar", ".png", ".jpg", ".obj", ".lib"}
ASI = "GTAIV_1040_JapaneseFont.asi"
MAGIC = {
    b"\x04\x00\x08\x00TABL": "GXT (8-bit)",
    b"\x04\x00\x10\x00TABL": "GXT (16-bit)",
    b"RSC\x05": "RAGE resource (wtd/wdr/...)",
    b"RPF2": "RPF archive", b"RPF3": "RPF archive",
    b"VER2": "IMG archive",
    b"DDS ": "DDS texture",
}
TABLE_LINE = re.compile(rb"^\s*[0-9A-Fa-f]{4,6}\s*=\s*[0-9A-Fa-f]{4}\s*$", re.M)
SECRETS = [
    (re.compile(rb"gh[pousr]_[A-Za-z0-9]{30,}"), "GitHub token"),
    (re.compile(rb"github_pat_[A-Za-z0-9_]{30,}"), "GitHub token"),
    (re.compile(rb"sk-[A-Za-z0-9_-]{20,}"), "API key"),
    (re.compile(rb"AKIA[0-9A-Z]{16}"), "AWS key"),
    (re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "private key"),
    (re.compile(rb"[A-Za-z]:\\\\?Users\\\\?(?!<|%|\.\.\.)[A-Za-z0-9._-]+", re.I), "user profile path"),
    (re.compile(rb"[A-Za-z0-9._%+-]+@(?!users\.noreply\.github\.com|anthropic\.com)[A-Za-z0-9.-]+\.(?:com|net|org|jp|io)\b"),
     "e-mail address"),
]


def scan_blob(name, data, problems, allow_asi):
    ext = Path(name).suffix.lower()
    if Path(name).name == ASI:
        import hashlib
        digest = hashlib.sha256(data).hexdigest()
        if not (allow_asi and digest in allow_asi):
            problems.append(f"{name}: .asi not built from this source (sha256 {digest})")
        return
    if ext in BAD_EXT:
        problems.append(f"{name}: forbidden file type {ext}")
    for magic, what in MAGIC.items():
        if data.startswith(magic):
            problems.append(f"{name}: looks like {what}")
    if len(TABLE_LINE.findall(data)) > 50:
        problems.append(f"{name}: looks like a character table (code=code lines)")
    for rx, what in SECRETS:
        m = rx.search(data)
        if m:
            problems.append(f"{name}: {what}: {m.group(0)[:40]!r}")


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=True).stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", action="append", default=[])
    ap.add_argument("--allow-asi", action="append", default=[], help="sha256 of the .asi built from asi/")
    a = ap.parse_args()
    allow = {x.lower() for x in a.allow_asi}
    problems = []
    me = Path(__file__).resolve()

    # 1. working tree (tracked + untracked, minus ignored build output)
    files = git("ls-files", "-co", "--exclude-standard", "-z").split(b"\0")
    for f in filter(None, files):
        p = ROOT / f.decode()
        if p.resolve() == me or not p.is_file():
            continue
        scan_blob("tree:" + f.decode(), p.read_bytes(), problems, allow)
    n_tree = len([f for f in files if f])

    # 2. every blob in every commit
    n_hist = 0
    try:
        objs = git("rev-list", "--all", "--objects").decode().splitlines()
    except subprocess.CalledProcessError:
        objs = []
    seen = set()
    for line in objs:
        parts = line.split(" ", 1)
        if len(parts) != 2 or parts[0] in seen:
            continue
        sha, path = parts
        seen.add(sha)
        if git("cat-file", "-t", sha).strip() != b"blob":
            continue
        n_hist += 1
        if path == "tools/cleanroom_audit.py":
            continue
        scan_blob(f"history:{path}@{sha[:8]}", git("cat-file", "blob", sha), problems, allow)

    # 3. release ZIPs
    n_zip = 0
    for z in a.zip:
        with zipfile.ZipFile(z) as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                n_zip += 1
                if info.filename.endswith("tools/cleanroom_audit.py"):
                    continue
                scan_blob(f"zip:{Path(z).name}:{info.filename}", zf.read(info), problems, allow)

    print(f"scanned: tree {n_tree} files, history {n_hist} blobs, zip {n_zip} files")
    for p in problems:
        print("  PROBLEM", p)
    print("result:", "CLEAN (0 problems)" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
