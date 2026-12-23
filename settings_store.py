"""Persistent settings storage under XDG_CONFIG_HOME / APPDATA."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

SCREENSAVER_AQUARIUM = "aquarium"
SCREENSAVER_MAZE = "maze"
SCREENSAVER_PIPES = "pipes"
SCREENSAVER_RETRO3D = "retro3d"
SCREENSAVER_RANDOM = "random"
SCREENSAVER_STATIC = "static"

DEFAULT_SCREENSAVER = SCREENSAVER_AQUARIUM
DEFAULT_RANDOM_INTERVAL_SECONDS = 15 * 60  # 900s (15 min) default auto-rotation for Random mode
RANDOM_SCREENSAVER_POOL = (
    SCREENSAVER_AQUARIUM,
    SCREENSAVER_MAZE,
    SCREENSAVER_PIPES,
    SCREENSAVER_RETRO3D,
)
VALID_SCREENSAVERS = (
    SCREENSAVER_AQUARIUM,
    SCREENSAVER_MAZE,
    SCREENSAVER_PIPES,
    SCREENSAVER_RETRO3D,
    SCREENSAVER_RANDOM,
    SCREENSAVER_STATIC,
)
# Backward-compatible export for legacy imports
VALID_BACKGROUND_MODES = VALID_SCREENSAVERS

_SCREENSAVER_ALIASES: dict[str, str] = {
    "aquarium": SCREENSAVER_AQUARIUM,
    "aquarium3d": SCREENSAVER_AQUARIUM,
    "aquarium_3d": SCREENSAVER_AQUARIUM,
    "aquarium-3d": SCREENSAVER_AQUARIUM,
    "ma3": SCREENSAVER_AQUARIUM,
    "3d": SCREENSAVER_AQUARIUM,
    "video": SCREENSAVER_AQUARIUM,
    "maze": SCREENSAVER_MAZE,
    "maze3d": SCREENSAVER_MAZE,
    "maze_3d": SCREENSAVER_MAZE,
    "maze-3d": SCREENSAVER_MAZE,
    "3dmaze": SCREENSAVER_MAZE,
    "3d_maze": SCREENSAVER_MAZE,
    "3d-maze": SCREENSAVER_MAZE,
    "pipes": SCREENSAVER_PIPES,
    "pipe": SCREENSAVER_PIPES,
    "pipes3d": SCREENSAVER_PIPES,
    "pipes_3d": SCREENSAVER_PIPES,
    "pipes-3d": SCREENSAVER_PIPES,
    "3dpipes": SCREENSAVER_PIPES,
    "3d_pipes": SCREENSAVER_PIPES,
    "3d-pipes": SCREENSAVER_PIPES,
    "retro3d": SCREENSAVER_RETRO3D,
    "retro_3d": SCREENSAVER_RETRO3D,
    "retro-3d": SCREENSAVER_RETRO3D,
    "retro": SCREENSAVER_RETRO3D,
    "3dtext": SCREENSAVER_RETRO3D,
    "3d_text": SCREENSAVER_RETRO3D,
    "3d-text": SCREENSAVER_RETRO3D,
    "logo3d": SCREENSAVER_RETRO3D,
    "logo": SCREENSAVER_RETRO3D,
    "random": SCREENSAVER_RANDOM,
    "shuffle": SCREENSAVER_RANDOM,
    "auto": SCREENSAVER_RANDOM,
    "static": SCREENSAVER_STATIC,
    "2d": SCREENSAVER_STATIC,
    "none": SCREENSAVER_STATIC,
    "off": SCREENSAVER_STATIC,
    "low-power": SCREENSAVER_STATIC,
    "low_power": SCREENSAVER_STATIC,
    "lowpower": SCREENSAVER_STATIC,
    "backdrop": SCREENSAVER_STATIC,
}


def parse_screensaver_mode(raw: str | None) -> str | None:
    """Return canonical screensaver id for known values/aliases, or None if invalid."""
    if raw is None:
        return None
    key = str(raw).strip().lower()
    if not key:
        return None
    return _SCREENSAVER_ALIASES.get(key)


def normalize_screensaver_mode(
    raw: str | None, *, default: str = DEFAULT_SCREENSAVER
) -> str:
    """Normalize a screensaver or legacy background_mode string to a canonical id."""
    parsed = parse_screensaver_mode(raw)
    if parsed is not None:
        return parsed
    return default if default in VALID_SCREENSAVERS else DEFAULT_SCREENSAVER


@dataclass
class AppSettings:
    focus_seconds: int = 45 * 60
    break_seconds: int = 5 * 60
    warn_seconds: int = 60
    show_countdown: bool = False
    screensaver: str = DEFAULT_SCREENSAVER
    background_mode: str = DEFAULT_SCREENSAVER
    multi_monitor_aquarium: bool = True
    random_interval_seconds: int = DEFAULT_RANDOM_INTERVAL_SECONDS

    def clamp(self) -> AppSettings:
        self.focus_seconds = max(5, min(24 * 3600, int(self.focus_seconds)))
        self.break_seconds = max(5, min(4 * 3600, int(self.break_seconds)))
        self.warn_seconds = max(5, min(300, int(self.warn_seconds)))
        self.show_countdown = bool(self.show_countdown)
        self.random_interval_seconds = max(
            0, min(24 * 3600, int(self.random_interval_seconds))
        )

        norm_screen = parse_screensaver_mode(self.screensaver)
        norm_bg = parse_screensaver_mode(self.background_mode)
        if norm_screen is None:
            resolved = norm_bg if norm_bg is not None else DEFAULT_SCREENSAVER
        elif (
            norm_screen == DEFAULT_SCREENSAVER
            and norm_bg is not None
            and norm_bg != DEFAULT_SCREENSAVER
        ):
            resolved = norm_bg
        else:
            resolved = norm_screen

        self.screensaver = resolved
        self.background_mode = resolved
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
            raw_mode = (
                raw.get("screensaver")
                if "screensaver" in raw and raw.get("screensaver") is not None
                else raw.get("background_mode", DEFAULT_SCREENSAVER)
            )
            mode = normalize_screensaver_mode(str(raw_mode))
            multi_raw = (
                raw.get("multi_monitor_screensaver")
                if "multi_monitor_screensaver" in raw
                else raw.get("multi_monitor_aquarium", True)
            )
            return AppSettings(
                focus_seconds=int(raw.get("focus_seconds", 45 * 60)),
                break_seconds=int(raw.get("break_seconds", 5 * 60)),
                warn_seconds=int(raw.get("warn_seconds", 60)),
                show_countdown=bool(raw.get("show_countdown", False)),
                screensaver=mode,
                background_mode=mode,
                multi_monitor_aquarium=bool(multi_raw),
                random_interval_seconds=int(
                    raw.get("random_interval_seconds", DEFAULT_RANDOM_INTERVAL_SECONDS)
                ),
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
