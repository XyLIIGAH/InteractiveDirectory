"""Centralized resource paths: bundled assets, user-writable data, logs."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path


def app_base_dir() -> Path:
    """Directory with bundled resources (dev: project folder; PyInstaller: _MEIPASS)."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def user_data_dir() -> Path:
    """Persistent per-user directory (for .exe and shared logs/materials copy)."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    else:
        base = str(Path.home() / ".local" / "share")
    d = Path(base) / "SpravochnikRF"
    d.mkdir(parents=True, exist_ok=True)
    return d


def resource_path(filename: str) -> Path:
    """Read-only bundled file (e.g. templates, icons shipped with app)."""
    return app_base_dir() / filename


def materials_json_path() -> Path:
    """
    Writable materials database path.
    In frozen app, copy default from bundle to user_data_dir on first run.
    """
    bundled = app_base_dir() / "materials.json"
    if getattr(sys, "frozen", False):
        target = user_data_dir() / "materials.json"
        if not target.exists() and bundled.is_file():
            shutil.copy2(bundled, target)
        return target
    return bundled


def app_log_path() -> Path:
    """Log file path (user dir when frozen so temp folder stays clean)."""
    if getattr(sys, "frozen", False):
        return user_data_dir() / "app.log"
    return app_base_dir() / "app.log"


def app_version() -> str:
    """Application version string from VERSION.txt if present."""
    vf = app_base_dir() / "VERSION.txt"
    if vf.is_file():
        return vf.read_text(encoding="utf-8").strip()
    return "0.0.0"


def build_number() -> str | None:
    """Номер CI-сборки из BUILD_NUMBER.txt (кладётся в пайплайне)."""
    bf = app_base_dir() / "BUILD_NUMBER.txt"
    if bf.is_file():
        s = bf.read_text(encoding="utf-8").strip()
        return s or None
    return None


def app_display_version() -> str:
    """Строка для заголовка окна: версия и при наличии номер сборки."""
    v = app_version()
    b = build_number()
    if b:
        return f"{v} · сборка {b}"
    return v


def materials_schema_path() -> Path:
    """JSON Schema для materials.json (рядом с бандлом или в каталоге проекта)."""
    bundled = app_base_dir() / "materials.schema.json"
    if bundled.is_file():
        return bundled
    return Path(__file__).resolve().parent / "materials.schema.json"


def icon_path() -> Path | None:
    """Optional window/icon asset; None if missing."""
    for name in ("app.ico", "icon.ico"):
        p = app_base_dir() / name
        if p.is_file():
            return p
    return None
