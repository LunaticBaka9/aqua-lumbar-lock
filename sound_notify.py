"""Cross-platform audio notification helper (Linux pw-play/paplay & Windows winsound)."""

from __future__ import annotations

import logging
import shutil
import subprocess
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

logger = logging.getLogger("aqua-lumbar-lock")

SOUND_CANDIDATES = (
    "chime.wav",
    "chime.ogg",
    "chime.oga",
    "chime.mp3",
    "/usr/share/sounds/freedesktop/stereo/complete.oga",
    "/usr/share/sounds/Oxygen-Sys-App-Positive.ogg",
    "/usr/share/sounds/freedesktop/stereo/bell.oga",
    "/usr/share/sounds/freedesktop/stereo/dialog-information.oga",
    "/usr/share/sounds/gnome/default/alerts/glass.ogg",
    "/usr/share/sounds/ubuntu/stereo/dialog-information.ogg",
)


def _find_sound_file(base_dir: Path) -> Path | None:
    for candidate in SOUND_CANDIDATES:
        path = Path(candidate)
        if not path.is_absolute():
            path = base_dir / candidate
        if path.is_file():
            return path
    return None


def play_break_finished(base_dir: Path) -> None:
    """Play a completion chime asynchronously without blocking the UI thread."""
    sound_file = _find_sound_file(base_dir)

    if sys.platform == "win32":
        try:
            import winsound

            if sound_file is not None and sound_file.suffix.lower() == ".wav":
                winsound.PlaySound(
                    str(sound_file),
                    winsound.SND_FILENAME | winsound.SND_ASYNC,
                )
            else:
                winsound.MessageBeep(winsound.MB_ICONASTERISK)
            return
        except (ImportError, RuntimeError):
            pass
    elif sound_file is not None:
        players = ["pw-play", "paplay"]
        if sound_file.suffix.lower() == ".wav":
            players.append("aplay")
        for player in players:
            player_bin = shutil.which(player)
            if player_bin:
                try:
                    subprocess.Popen(
                        [player_bin, str(sound_file)],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        start_new_session=True,
                    )
                    return
                except OSError as exc:
                    logger.warning("Failed to launch %s: %s", player_bin, exc)

    try:
        QApplication.beep()
    except RuntimeError:
        pass
