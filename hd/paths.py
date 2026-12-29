"""Папки за отчети, логове, изтегляния (по потребител, без нужда от администратор)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_FOLDER = "HondaDiag BG"


def app_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
    if base:
        p = Path(base) / "HondaDiagBG"
    else:
        p = Path.home() / ".hondadiagbg"
    p.mkdir(parents=True, exist_ok=True)
    return p


def documents_dir() -> Path:
    docs = Path.home() / "Documents"
    if not docs.exists():
        docs = Path.home()
    p = docs / APP_FOLDER
    p.mkdir(parents=True, exist_ok=True)
    return p


def reports_dir() -> Path:
    p = documents_dir() / "Отчети"
    p.mkdir(parents=True, exist_ok=True)
    return p


def logs_dir() -> Path:
    p = documents_dir() / "Логове"
    p.mkdir(parents=True, exist_ok=True)
    return p


def downloads_dir() -> Path:
    p = documents_dir() / "Изтегляния"
    p.mkdir(parents=True, exist_ok=True)
    return p


def resource_path(relative: str) -> str:
    """Път до ресурс както при работа от изходния код, така и в PyInstaller еднократен exe."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, relative)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, relative)
