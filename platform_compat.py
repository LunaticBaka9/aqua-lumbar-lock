"""Cross-platform (Linux Wayland/X11 & Windows) display and resource helpers."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QLibraryInfo


def get_app_dir() -> Path:
    """Return directory containing writable user assets (e.g. aquarium.mp4)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_bundle_dir() -> Path:
    """Return directory containing bundled read-only resources (e.g. qml/)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return Path(__file__).resolve().parent


def resolve_resource(*parts: str) -> Path:
    """Resolve resource from app_dir first, falling back to bundled dir."""
    app_candidate = get_app_dir().joinpath(*parts)
    if app_candidate.exists():
        return app_candidate
    return get_bundle_dir().joinpath(*parts)


def get_user_cache_dir(*parts: str) -> Path:
    """Return a guaranteed writable per-user cache directory on Linux and Windows."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        root = Path(base) if base else (Path.home() / "AppData" / "Local")
    else:
        base = os.environ.get("XDG_CACHE_HOME")
        root = Path(base) if base else (Path.home() / ".cache")
    return root.joinpath("aqua-lumbar-lock", *parts)


def detect_session_type() -> str:
    """Return 'offscreen', 'windows', 'wayland', 'x11', or 'unknown'."""
    qpa = os.environ.get("QT_QPA_PLATFORM", "").strip().lower()
    if qpa == "offscreen":
        return "offscreen"
    if sys.platform == "win32":
        return "windows"
    if qpa == "xcb":
        return "x11"
    if qpa.startswith("wayland"):
        return "wayland"

    xdg_session = os.environ.get("XDG_SESSION_TYPE", "").strip().lower()
    if xdg_session in ("wayland", "x11"):
        return xdg_session
    if os.environ.get("WAYLAND_DISPLAY"):
        return "wayland"
    if os.environ.get("DISPLAY"):
        return "x11"
    return "unknown"


def supports_layer_shell() -> bool:
    """Return True when Linux Wayland wlr-layer-shell + org.kde.layershell are usable."""
    if not sys.platform.startswith("linux"):
        return False
    session = detect_session_type()
    if session != "wayland":
        return False

    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").upper()
    if "GNOME" in desktop or "UNITY" in desktop:
        return False

    qml_paths = [Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.QmlImportsPath))]
    for extra in os.environ.get("QML2_IMPORT_PATH", "").split(":"):
        if extra:
            qml_paths.append(Path(extra))
    for extra in os.environ.get("QML_IMPORT_PATH", "").split(":"):
        if extra:
            qml_paths.append(Path(extra))

    has_qml_module = any(
        (p / "org" / "kde" / "layershell" / "qmldir").is_file() for p in qml_paths
    )
    if not has_qml_module:
        return False

    plugin_roots = [Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath))]
    for extra in os.environ.get("QT_PLUGIN_PATH", "").split(":"):
        if extra:
            plugin_roots.append(Path(extra))

    return any(
        (p / "wayland-shell-integration" / "liblayer-shell.so").is_file()
        for p in plugin_roots
    )


def supports_quick3d() -> bool:
    """Return True when PySide6.QtQuick3D and its QML module are both usable."""
    if os.environ.get("QT_QUICK_BACKEND", "").strip().lower() == "software":
        return False

    try:
        import PySide6
        import PySide6.QtQuick3D
    except ImportError:
        return False

    qml_paths = [
        Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.QmlImportsPath)),
        Path(PySide6.__file__).resolve().parent / "Qt" / "qml",
        Path(PySide6.__file__).resolve().parent / "qml",
        get_bundle_dir() / "PySide6" / "Qt" / "qml",
        get_bundle_dir() / "PySide6" / "qml",
    ]
    sep = ";" if sys.platform == "win32" else ":"
    for env_key in ("QML2_IMPORT_PATH", "QML_IMPORT_PATH"):
        for extra in os.environ.get(env_key, "").split(sep):
            if extra:
                qml_paths.append(Path(extra))

    return any((p / "QtQuick3D" / "qmldir").is_file() for p in qml_paths)


def describe_environment() -> str:
    """Return a concise human-readable display/backend description."""
    session = detect_session_type()
    if session == "windows":
        return "Windows · 原生全屏置顶锁屏"
    desktop = os.environ.get("XDG_CURRENT_DESKTOP") or "Unknown"
    if session == "wayland":
        backend = (
            "Wayland (LayerShell Overlay)"
            if supports_layer_shell()
            else "Wayland (通用全屏模式)"
        )
    elif session == "x11":
        backend = "X11 (全局置顶 + 键盘抓取)"
    elif session == "offscreen":
        backend = "Offscreen (无头测试)"
    else:
        backend = "通用桌面全屏模式"
    return f"{desktop} · {backend}"
