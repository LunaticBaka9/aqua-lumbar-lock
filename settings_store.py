"""Persistent settings storage under XDG_CONFIG_HOME / APPDATA."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

VALID_BACKGROUND_MODES = ("video", "3d")


@dataclass
class AppSettings:
    focus_seconds: int = 45 * 60
    break_seconds: int = 5 * 60
    warn_seconds: int = 60
    show_countdown: bool = False
    background_mode: str = "video"
    multi_monitor_aquarium: bool = True

    def clamp(self) -> AppSettings:
        self.focus_seconds = max(5, min(24 * 3600, int(self.focus_seconds)))
        self.break_seconds = max(5, min(4 * 3600, int(self.break_seconds)))
        self.warn_seconds = max(5, min(300, int(self.warn_seconds)))
        self.show_countdown = bool(self.show_countdown)
        if self.background_mode not in VALID_BACKGROUND_MODES:
            self.background_mode = "video"
        self.multi_monitor_aquarium = bool(self.multi_monitor_aquarium)
        return self


def get_config_path() -> Path:
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        cfg_root = Path(appdata) if appdata else (Path.home() / "AppData" / "Roaming")
    else:
        cfg_root = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return cfg_root / "aqua-lumbar-lock" / "settings.json"


def load_settings() -> AppSettings:
    path = get_config_path()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return AppSettings(
                focus_seconds=int(raw.get("focus_seconds", 45 * 60)),
                break_seconds=int(raw.get("break_seconds", 5 * 60)),
                warn_seconds=int(raw.get("warn_seconds", 60)),
                show_countdown=bool(raw.get("show_countdown", False)),
                background_mode=str(raw.get("background_mode", "video")),
                multi_monitor_aquarium=bool(raw.get("multi_monitor_aquarium", True)),
            ).clamp()
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        pass
    return AppSettings()


def save_settings(settings: AppSettings) -> None:
    path = get_config_path()
    settings.clamp()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(asdict(settings), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError:
        pass
