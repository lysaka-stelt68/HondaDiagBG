"""Изгражда HondaDiagBG.exe (PyInstaller, onedir) и инсталатора (Inno Setup).

Употреба:
    python build.py            # exe + инсталатор (ако ISCC.exe е намерен)
    python build.py --exe      # само exe
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
APP_NAME = "HondaDiagBG"


def find_iscc() -> str | None:
    cands = [
        shutil.which("ISCC.exe") or shutil.which("iscc"),
        r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        r"C:\Program Files\Inno Setup 6\ISCC.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Inno Setup 5\ISCC.exe"),
    ]
    for c in cands:
        if c and os.path.exists(c):
            return c
    return None


def build_exe() -> None:
    sep = ";" if os.name == "nt" else ":"
    args = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--onedir", "--windowed",
        "--contents-directory", ".",
        "--name", APP_NAME,
        "--icon", str(ROOT / "assets" / "icon.ico"),
        "--version-file", str(ROOT / "version_info.txt"),
        "--add-data", f"{ROOT / 'hd' / 'data' / 'honda_dtc.json.gz'}{sep}hd/data",
        "--add-data", f"{ROOT / 'hd' / 'data' / 'honda_systems.json'}{sep}hd/data",
        "--add-data", f"{ROOT / 'assets'}{sep}assets",
        "--exclude-module", "matplotlib",
        "--exclude-module", "numpy",
        "--exclude-module", "PIL",
        "--exclude-module", "pandas",
        "--exclude-module", "scipy",
        "--exclude-module", "pytest",
        "--paths", str(ROOT),
        str(ROOT / "app.py"),
    ]
    print("PyInstaller:", " ".join(args[2:]))
    subprocess.run(args, cwd=str(ROOT), check=True)
    exe = DIST / APP_NAME / f"{APP_NAME}.exe"
    if not exe.exists():
        raise SystemExit(f"Не е намерен {exe}")
    print(f"Готово: {exe} ({exe.stat().st_size / 1048576:.1f} MB)")


def build_installer() -> None:
    iscc = find_iscc()
    if not iscc:
        print("Inno Setup (ISCC.exe) не е намерен - инсталаторът не е изграден.")
        print("Инсталирайте с:  winget install JRSoftware.InnoSetup")
        return
    iss = ROOT / "installer" / "HondaDiagBG.iss"
    print("Inno Setup:", iscc, iss)
    subprocess.run([iscc, str(iss)], cwd=str(ROOT), check=True)
    for f in sorted(DIST.glob("HondaDiagBG-Setup-*.exe")):
        print(f"Инсталатор: {f} ({f.stat().st_size / 1048576:.1f} MB)")


def main() -> None:
    t0 = time.time()
    build_exe()
    if "--exe" not in sys.argv:
        build_installer()
    print(f"Завършено за {time.time() - t0:.0f} s.")


if __name__ == "__main__":
    main()
