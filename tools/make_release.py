#!/usr/bin/env python3
"""Create the release ZIP: tracked source files + bin/GTAIV_1040_JapaneseFont.asi.

    python tools/make_release.py 1.0.0 <output dir>
"""
import hashlib
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASI = ROOT / "bin" / "GTAIV_1040_JapaneseFont.asi"


def main(version, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    if not ASI.is_file():
        sys.exit("bin/GTAIV_1040_JapaneseFont.asi がありません。asi/build_asi.bat でビルドしてコピーしてください。")
    files = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], capture_output=True, check=True).stdout
    names = sorted(f.decode() for f in files.split(b"\0") if f)
    prefix = f"gta4-1040-jp-builder-v{version}/"
    zpath = out / f"gta4-1040-jp-builder-v{version}.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for n in names:
            z.write(ROOT / n, prefix + n)
        z.write(ASI, prefix + "bin/" + ASI.name)
    digest = hashlib.sha256(zpath.read_bytes()).hexdigest()
    print(f"{zpath}  {len(names) + 1} files  sha256 {digest}")
    print(f"asi sha256 {hashlib.sha256(ASI.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
