"""Aqua Lumbar Lock — Cross-distro Windows XP style break locker."""

from __future__ import annotations

import argparse
import logging
import os
import random
import signal
import sys
import time
from datetime import datetime
from pathlib import Path

from platform_compat import (
    detect_session_type,
    get_app_dir,
    resolve_resource,
    supports_layer_shell,
    supports_quick3d,
)

if sys.platform.startswith("linux"):
    # Avoid CUDA/VAAPI/Vulkan DMABUF interop stalls on hybrid-GPU Wayland surfaces.
    os.environ.setdefault("QT_FFMPEG_DECODING_HW_DEVICE_TYPES", "none")

# Direct lock modes need layer-shell before QApplication starts; normal GUI mode
# keeps xdg-shell/X11 so the XP Control Panel behaves as a standard window and
# spawns the lock worker with layer-shell only while locked.
_LOCK_DIRECT_FLAGS = ("--lock-now", "--instant-lock", "--lock-worker", "--check")
if (
    sys.platform.startswith("linux")
    and any(flag in sys.argv[1:] for flag in _LOCK_DIRECT_FLAGS)
    and detect_session_type() == "wayland"
    and supports_layer_shell()
):
    os.environ.setdefault("QT_WAYLAND_SHELL_INTEGRATION", "layer-shell")

from PySide6.QtCore import (
    Property,
    QObject,
    QProcess,
    QProcessEnvironment,
    Qt,
    QTimer,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent, qmlRegisterType
from PySide6.QtQuick import QSGRendererInterface
from PySide6.QtWidgets import QApplication

from control_panel import ControlPanelWindow
from kde_lock_bridge import KdeScreenSaverBridge
from settings_store import (
    DEFAULT_RANDOM_INTERVAL_SECONDS,
    DEFAULT_SCREENSAVER,
    RANDOM_SCREENSAVER_POOL,
    SCREENSAVER_AQUARIUM,
    SCREENSAVER_MAZE,
    SCREENSAVER_PIPES,
    SCREENSAVER_RANDOM,
    SCREENSAVER_RETRO3D,
    SCREENSAVER_STATIC,
    AppSettings,
    load_settings,
    normalize_screensaver_mode,
    parse_screensaver_mode,
    save_settings,
)
from single_instance import (
    CMD_INSTANT_LOCK,
    CMD_LOCK_NOW,
    CMD_SHOW_PANEL,
    SingleInstanceGuard,
)
from sound_notify import play_break_finished
from tray_icon import TrayManager
from video_player import AquariumVideoPlayer

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("aqua-lumbar-lock")

ESCAPE_TARGET_CLICKS = 20
ESCAPE_MAX_GAP_SEC = 1.5
SNOOZE_SECONDS = 5 * 60
EXIT_CODE_NORMAL_COMPLETE = 0
EXIT_CODE_EARLY_EXIT = 2
EXIT_CODE_SNOOZED = 3
WEEKDAYS_ZH = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")

# Synchronized dual-screen black fade transition phases for Random screensaver rotation
_TRANS_IDLE = 0
_TRANS_FADE_OUT = 1
_TRANS_HOLD_BLACK = 2
_TRANS_FADE_IN = 3
_TRANS_FADE_OUT_SEC = 0.70
_TRANS_HOLD_BLACK_SEC = 0.18
_TRANS_FADE_IN_SEC = 0.70


def _smootherstep(t: float) -> float:
    u = max(0.0, min(1.0, float(t)))
    return u * u * u * (u * (u * 6.0 - 15.0) + 10.0)


def format_mmss(total_seconds: int) -> str:
    secs = max(0, int(total_seconds))
    mins, rem = divmod(secs, 60)
    return f"{mins:02d}:{rem:02d}"


class PomodoroController(QObject):
    """Coordinates Pomodoro timers, multi-screen lock overlays, and XP UI."""

    stateChanged = Signal()
    clockChanged = Signal()
    escapeClicksChanged = Signal()
    videoStateChanged = Signal()
    transitionChanged = Signal()

    def __init__(
        self,
        engine: QQmlApplicationEngine,
        focus_seconds: int,
        break_seconds: int,
        warn_seconds: int = 60,
        *,
        show_countdown: bool = False,
        background_mode: str = DEFAULT_SCREENSAVER,
        multi_monitor_aquarium: bool = True,
        random_interval_seconds: int = DEFAULT_RANDOM_INTERVAL_SECONDS,
        quick3d_available: bool = False,
        aquarium_world: object | None = None,
        maze_manager: object | None = None,
        pipes_world: object | None = None,
        retro3d_world: object | None = None,
        screensaver_bridge: KdeScreenSaverBridge | None = None,
        use_subprocess_worker: bool = False,
        worker_mode: bool = False,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.engine = engine
        self.focus_seconds = max(5, focus_seconds)
        self.break_seconds = max(5, break_seconds)
        self.warn_seconds = warn_seconds
        self.warn_threshold = min(warn_seconds, self.focus_seconds)
        self.use_subprocess_worker = use_subprocess_worker
        self.worker_mode = worker_mode

        self._use_layer_shell = (
            sys.platform.startswith("linux")
            and os.environ.get("QT_WAYLAND_SHELL_INTEGRATION") == "layer-shell"
            and supports_layer_shell()
        )
        self._is_x11 = (
            sys.platform.startswith("linux") and detect_session_type() == "x11"
        )

        self._locked = False
        self._paused = False
        self._instant_mode = False
        self._break_ready_to_unlock = False
        self._show_countdown = bool(show_countdown)
        self._background_mode = normalize_screensaver_mode(background_mode)
        self._active_random_screensaver = SCREENSAVER_AQUARIUM
        self._random_bag: list[str] = []
        self._random_interval_seconds = max(0, min(24 * 3600, int(random_interval_seconds)))
        self._trans_state = _TRANS_IDLE
        self._trans_elapsed = 0.0
        self._trans_opacity = 0.0
        self._pending_random_target: str | None = None
        self._multi_monitor_aquarium = bool(multi_monitor_aquarium)
        self._quick3d_available = bool(quick3d_available)
        self._aquarium_world = aquarium_world
        self._maze_manager = maze_manager
        self._pipes_world = pipes_world
        self._retro3d_world = retro3d_world
        self._screensaver_bridge = screensaver_bridge
        self._system_locked = (
            bool(screensaver_bridge.system_locked)
            if screensaver_bridge is not None
            else False
        )
        self._quick3d_failed = False
        self._video_failed = False
        self._warning_dismissed = False
        self._remaining_seconds = self.focus_seconds
        self._escape_clicks = 0
        self._last_escape_ts = 0.0

        self._use_video = False
        self._video_url = ""
        self._clock_time_text = ""
        self._clock_date_text = ""

        self._lock_windows: list[object] = []
        self._balloon_window: object | None = None
        self._worker_process: QProcess | None = None
        self._worker_exit_code = EXIT_CODE_NORMAL_COMPLETE

        primary_qml = (
            "PrimaryLockWindow.qml"
            if self._use_layer_shell
            else "PrimaryLockGenericWindow.qml"
        )
        secondary_qml = (
            "SecondaryLockWindow.qml"
            if self._use_layer_shell
            else "SecondaryLockGenericWindow.qml"
        )
        balloon_qml = (
            "WarningBalloon.qml"
            if self._use_layer_shell
            else "WarningBalloonGeneric.qml"
        )

        self._primary_comp = self._load_component(resolve_resource("qml", primary_qml))
        self._secondary_comp = self._load_component(
            resolve_resource("qml", secondary_qml)
        )
        self._balloon_comp = self._load_component(resolve_resource("qml", balloon_qml))

        self.tray_manager: TrayManager | None = None
        self.control_panel: ControlPanelWindow | None = None

        self._refresh_clock()
        self._refresh_video_source()

        self._pomodoro_timer = QTimer(self)
        self._pomodoro_timer.setInterval(1000)
        self._pomodoro_timer.timeout.connect(self._on_second_tick)
        self._pomodoro_timer.start()

        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(500)
        self._clock_timer.timeout.connect(self._refresh_clock)
        self._clock_timer.start()

        self._escape_decay_timer = QTimer(self)
        self._escape_decay_timer.setInterval(250)
        self._escape_decay_timer.timeout.connect(self._check_escape_decay)

        # Timed auto-rotation & synchronized dual-screen black transition timers (Random mode only)
        self._random_rotate_timer = QTimer(self)
        self._random_rotate_timer.setSingleShot(True)
        self._random_rotate_timer.timeout.connect(self._on_random_rotate_timeout)

        self._trans_timer = QTimer(self)
        self._trans_timer.setInterval(20)
        self._trans_timer.timeout.connect(self._on_transition_tick)

        if self._screensaver_bridge is not None:
            self._screensaver_bridge.activeChanged.connect(self._on_system_lock_changed)

    def _load_component(self, path: Path) -> QQmlComponent:
        comp = QQmlComponent(self.engine, QUrl.fromLocalFile(str(path)))
        if comp.isError():
            msgs = "; ".join(err.toString() for err in comp.errors())
            raise RuntimeError(f"Failed to load QML {path.name}: {msgs}")
        return comp

    # ---- Qt Properties exposed to QML ----

    @Property(bool, notify=stateChanged)
    def locked(self) -> bool:
        return self._locked

    @Property(bool, notify=stateChanged)
    def paused(self) -> bool:
        return self._paused

    @Property(bool, notify=stateChanged)
    def instantMode(self) -> bool:
        return self._instant_mode

    @Property(bool, notify=stateChanged)
    def breakReadyToUnlock(self) -> bool:
        return self._break_ready_to_unlock

    @Property(bool, notify=stateChanged)
    def showCountdown(self) -> bool:
        return self._show_countdown

    @Property(bool, notify=stateChanged)
    def systemLocked(self) -> bool:
        return self._system_locked

    @Property(bool, notify=stateChanged)
    def warningVisible(self) -> bool:
        return (
            not self._locked
            and not self._paused
            and not self._system_locked
            and not self.worker_mode
            and not self._warning_dismissed
            and 0 < self._remaining_seconds <= self.warn_threshold
        )

    @Property(int, notify=stateChanged)
    def warningSecondsLeft(self) -> int:
        return max(0, self._remaining_seconds)

    @Property(str, notify=stateChanged)
    def breakTimeText(self) -> str:
        return format_mmss(
            self._remaining_seconds if self._locked else self.break_seconds
        )

    @Property(float, notify=stateChanged)
    def breakProgress(self) -> float:
        if not self._locked or self.break_seconds <= 0:
            return 0.0
        elapsed = self.break_seconds - self._remaining_seconds
        return max(0.0, min(1.0, elapsed / float(self.break_seconds)))

    @Property(int, notify=escapeClicksChanged)
    def escapeClicks(self) -> int:
        return self._escape_clicks

    @Property(bool, notify=videoStateChanged)
    def useVideo(self) -> bool:
        return self.resolvedBackgroundMode == "video"

    @Property(str, notify=videoStateChanged)
    def backgroundMode(self) -> str:
        return self._background_mode

    @Property(str, notify=videoStateChanged)
    def screensaver(self) -> str:
        return self._background_mode

    @Property(bool, notify=videoStateChanged)
    def multiMonitorAquarium(self) -> bool:
        return self._multi_monitor_aquarium

    @Property(str, notify=videoStateChanged)
    def resolvedBackgroundMode(self) -> str:
        q3d_ready = self._quick3d_available and not self._quick3d_failed
        mode = self._background_mode
        if mode == SCREENSAVER_RANDOM:
            if not self._locked:
                if q3d_ready:
                    return SCREENSAVER_RANDOM
                video_ready = self._use_video and not self._video_failed
                return "video" if video_ready else SCREENSAVER_STATIC
            mode = self._active_random_screensaver

        if mode == SCREENSAVER_STATIC:
            return SCREENSAVER_STATIC
        if mode == SCREENSAVER_MAZE:
            return SCREENSAVER_MAZE if q3d_ready else SCREENSAVER_STATIC
        if mode == SCREENSAVER_PIPES:
            return SCREENSAVER_PIPES if q3d_ready else SCREENSAVER_STATIC
        if mode == SCREENSAVER_RETRO3D:
            return SCREENSAVER_RETRO3D if q3d_ready else SCREENSAVER_STATIC
        if q3d_ready:
            return SCREENSAVER_AQUARIUM
        video_ready = self._use_video and not self._video_failed
        return "video" if video_ready else SCREENSAVER_STATIC

    @Property(str, notify=videoStateChanged)
    def videoUrl(self) -> str:
        return self._video_url

    @Property(float, notify=transitionChanged)
    def transitionOpacity(self) -> float:
        return self._trans_opacity

    @Property(int, notify=videoStateChanged)
    def randomIntervalSeconds(self) -> int:
        return self._random_interval_seconds

    @Property(str, notify=clockChanged)
    def clockTimeText(self) -> str:
        return self._clock_time_text

    @Property(str, notify=clockChanged)
    def clockDateText(self) -> str:
        return self._clock_date_text

    @property
    def traySummary(self) -> str:
        if self._locked:
            if self._instant_mode:
                return f"立马锁屏中 — 剩余 {format_mmss(self._remaining_seconds)}"
            if self._break_ready_to_unlock:
                return "护腰休息已完成 — 请点击解除锁屏"
            return f"护腰休息锁定中 — 剩余 {format_mmss(self._remaining_seconds)}"
        if self._system_locked:
            return "系统已锁屏 — 护腰计时已自动暂停"
        if self._paused:
            if self._show_countdown:
                return f"已暂停 — 剩余 {format_mmss(self._remaining_seconds)}"
            return "已暂停 — 护腰守护"
        if 0 < self._remaining_seconds <= self.warn_threshold:
            return f"约 {self._remaining_seconds} 秒后进入护腰休息"
        if self._show_countdown:
            return f"护腰守护中 — 剩余 {format_mmss(self._remaining_seconds)}"
        return "护腰守护运行中（静默计时）"

    # ---- Slots & Actions ----

    @Slot()
    def ensureActiveGuarding(self) -> None:
        """Ensure focus countdown is actively guarding when the app is opened."""
        if self._locked:
            return
        if self._system_locked and self._screensaver_bridge is not None:
            self._screensaver_bridge.sync_active()
        if self._paused:
            self._paused = False
            self._sync_balloon()
            self.stateChanged.emit()
            self._update_ui()
            logger.info("Switched state to active guarding upon opening.")

    @Slot()
    def onAppRelaunched(self) -> None:
        """Reset focus countdown and resume active guarding when the app is relaunched."""
        if not self._locked:
            if self._system_locked and self._screensaver_bridge is not None:
                self._screensaver_bridge.sync_active()
            self._paused = False
            self._warning_dismissed = False
            self._remaining_seconds = self.focus_seconds
            self._sync_balloon()
            self.stateChanged.emit()
            self._update_ui()
            logger.info(
                "App relaunched; reset focus countdown to %ds and resumed guarding.",
                self.focus_seconds,
            )
        self.showControlPanel()

    @Slot()
    def showControlPanel(self) -> None:
        self.ensureActiveGuarding()
        if self.control_panel is not None:
            self.control_panel.setWindowState(
                (self.control_panel.windowState() & ~Qt.WindowState.WindowMinimized)
                | Qt.WindowState.WindowActive
            )
            self.control_panel.showNormal()
            self.control_panel.raise_()
            self.control_panel.activateWindow()

    @Slot()
    def lockNow(self) -> None:
        if self._locked:
            return
        self._enter_break(instant=False)

    @Slot()
    def lockInstantNow(self) -> None:
        if self._locked:
            return
        self._enter_break(instant=True)

    @Slot()
    def exitInstantLock(self) -> None:
        if self._locked and self._instant_mode:
            logger.info("Instant lock exited via user click.")
            self._finish_break(early=True)

    @Slot()
    def unlockCompletedBreak(self) -> None:
        if self._locked and not self._instant_mode and self._break_ready_to_unlock:
            logger.info("Break unlock confirmed via user button click.")
            self._finish_break(early=False)

    def _save_current_settings(self) -> None:
        save_settings(
            AppSettings(
                focus_seconds=self.focus_seconds,
                break_seconds=self.break_seconds,
                warn_seconds=self.warn_seconds,
                show_countdown=self._show_countdown,
                screensaver=self._background_mode,
                background_mode=self._background_mode,
                multi_monitor_aquarium=self._multi_monitor_aquarium,
                random_interval_seconds=self._random_interval_seconds,
            )
        )

    @Slot(bool)
    def setShowCountdown(self, visible: bool) -> None:
        val = bool(visible)
        if val == self._show_countdown:
            return
        self._show_countdown = val
        self._save_current_settings()
        self.stateChanged.emit()
        self._update_ui()

    @Slot(str)
    def setBackgroundMode(self, mode: str) -> None:
        normalized = parse_screensaver_mode(mode)
        if self._locked or normalized is None:
            return
        if normalized == self._background_mode:
            return
        self._background_mode = normalized
        self._video_failed = False
        self._quick3d_failed = False
        self._save_current_settings()
        self._refresh_video_source()
        self._update_ui()
        logger.info(
            "Updated screensaver mode: %s (resolved=%s)",
            self._background_mode,
            self.resolvedBackgroundMode,
        )

    @Slot(str)
    def setScreensaver(self, mode: str) -> None:
        self.setBackgroundMode(mode)

    @Slot(bool)
    def setMultiMonitorAquarium(self, enabled: bool) -> None:
        val = bool(enabled)
        if self._locked or val == self._multi_monitor_aquarium:
            return
        self._multi_monitor_aquarium = val
        self._save_current_settings()
        self.videoStateChanged.emit()
        self._update_ui()
        logger.info("Updated multi-monitor aquarium mode: %s", val)

    @Slot(int, int)
    def applyDurations(self, focus_sec: int, break_sec: int) -> None:
        if self._locked:
            return
        self.focus_seconds = max(5, focus_sec)
        self.break_seconds = max(5, break_sec)
        self.warn_threshold = min(self.warn_seconds, self.focus_seconds)
        self._paused = False
        self._warning_dismissed = False
        self._remaining_seconds = self.focus_seconds
        self._save_current_settings()
        self._sync_balloon()
        self.stateChanged.emit()
        self._update_ui()
        logger.info(
            "Updated durations: focus=%ds, break=%ds",
            self.focus_seconds,
            self.break_seconds,
        )

    @Slot()
    def snoozeFiveMinutes(self) -> None:
        if self._locked:
            if not self._instant_mode and not self._break_ready_to_unlock:
                logger.info("Break snoozed for 5 minutes.")
                self._finish_break(early=True, snoozed=True)
            return
        self._paused = False
        self._warning_dismissed = False
        self._remaining_seconds = max(0, self._remaining_seconds) + SNOOZE_SECONDS
        self._sync_balloon()
        self.stateChanged.emit()
        self._update_ui()
        logger.info(
            "Snoozed next lock by 5 minutes (remaining=%ds).", self._remaining_seconds
        )

    @Slot()
    def dismissWarning(self) -> None:
        self._warning_dismissed = True
        self._sync_balloon()
        self.stateChanged.emit()

    @Slot()
    def togglePause(self) -> None:
        if self._locked:
            return
        self._paused = not self._paused
        self._sync_balloon()
        self.stateChanged.emit()
        self._update_ui()

    @Slot()
    def resetFocus(self) -> None:
        if self._locked:
            return
        self._paused = False
        self._warning_dismissed = False
        self._remaining_seconds = self.focus_seconds
        self._sync_balloon()
        self.stateChanged.emit()
        self._update_ui()
        logger.info("Focus countdown reset to %ds.", self.focus_seconds)

    @Slot()
    def registerEscapeClick(self) -> None:
        if not self._locked:
            return
        if self._instant_mode:
            self.exitInstantLock()
            return
        if self._break_ready_to_unlock:
            self.unlockCompletedBreak()
            return
        now = time.monotonic()
        if (
            self._escape_clicks == 0
            or (now - self._last_escape_ts) > ESCAPE_MAX_GAP_SEC
        ):
            self._escape_clicks = 1
        else:
            self._escape_clicks += 1
        self._last_escape_ts = now

        if not self._escape_decay_timer.isActive():
            self._escape_decay_timer.start()

        self.escapeClicksChanged.emit()
        if self._escape_clicks >= ESCAPE_TARGET_CLICKS:
            logger.info("Emergency 20-click unlock triggered.")
            self._finish_break(early=True)

    # ---- Shuffle Bag & Synchronized Dual-Screen Random Screensaver Rotation ----

    def _draw_next_random_screensaver(self, *, avoid: str | None = None) -> str:
        """Draw next screensaver from 4-item Shuffle Bag without consecutive repeats."""
        if not self._random_bag:
            bag = list(RANDOM_SCREENSAVER_POOL)
            random.shuffle(bag)
            if avoid is not None and len(bag) > 1 and bag[0] == avoid:
                swap_idx = random.randrange(1, len(bag))
                bag[0], bag[swap_idx] = bag[swap_idx], bag[0]
            self._random_bag = bag
        picked = self._random_bag.pop(0)
        if avoid is not None and picked == avoid and self._random_bag:
            self._random_bag.append(picked)
            picked = self._random_bag.pop(0)
        return picked

    def _schedule_next_random_rotation(self) -> None:
        self._random_rotate_timer.stop()
        if (
            self._locked
            and not self.use_subprocess_worker
            and self._background_mode == SCREENSAVER_RANDOM
            and self._random_interval_seconds > 0
            and self._quick3d_available
            and not self._quick3d_failed
        ):
            self._random_rotate_timer.start(self._random_interval_seconds * 1000)

    def _cancel_random_rotation(self) -> None:
        self._random_rotate_timer.stop()
        self._trans_timer.stop()
        self._pending_random_target = None
        self._trans_state = _TRANS_IDLE
        self._trans_elapsed = 0.0
        if self._trans_opacity != 0.0:
            self._trans_opacity = 0.0
            self.transitionChanged.emit()

    def _stop_all_3d_worlds(self, *, release_pipes_buffers: bool = False) -> None:
        if self._aquarium_world is not None:
            self._aquarium_world.set_running(False)
        if self._maze_manager is not None:
            self._maze_manager.set_running(False)
        if self._pipes_world is not None:
            if release_pipes_buffers:
                self._pipes_world.release_buffers()
            else:
                self._pipes_world.set_running(False)
        if self._retro3d_world is not None:
            self._retro3d_world.set_running(False)

    def _prepare_active_3d_world(self, mode: str) -> None:
        """Reset & initialize the incoming 3D screensaver state before it fades in."""
        if mode == SCREENSAVER_MAZE and self._maze_manager is not None:
            screen_count = max(1, len(QGuiApplication.screens()))
            self._maze_manager.start_race(screen_count=screen_count)
        elif mode == SCREENSAVER_PIPES and self._pipes_world is not None:
            self._pipes_world.reset_sculpture(initial_fade=False)
        elif mode == SCREENSAVER_RETRO3D and self._retro3d_world is not None:
            self._retro3d_world.start_session(randomize_logo=True)

    def _begin_random_rotation(self, *, reason: str) -> bool:
        """Start synchronized dual-screen fade-out -> hot-swap -> fade-in for Random mode."""
        if (
            not self._locked
            or self.use_subprocess_worker
            or self._background_mode != SCREENSAVER_RANDOM
            or not self._quick3d_available
            or self._quick3d_failed
            or self._trans_state != _TRANS_IDLE
        ):
            return False
        self._random_rotate_timer.stop()
        target = self._draw_next_random_screensaver(avoid=self._active_random_screensaver)
        self._pending_random_target = target
        self._trans_state = _TRANS_FADE_OUT
        self._trans_elapsed = 0.0
        self._trans_opacity = 0.0
        self.transitionChanged.emit()
        self._trans_timer.start()
        logger.info(
            "Random rotation (%s): fading out %s -> %s (bag remaining=%s).",
            reason,
            self._active_random_screensaver,
            target,
            self._random_bag,
        )
        return True

    def _on_random_rotate_timeout(self) -> None:
        self._begin_random_rotation(reason=f"timer {self._random_interval_seconds}s")

    def _perform_screensaver_hot_swap(self, target_mode: str) -> None:
        """Teardown old screensaver cleanly and initialize target_mode while screens are black."""
        old_mode = self._active_random_screensaver
        # 1. Stop every old engine & release large dynamic 3D Pipes geometry buffers if leaving Pipes
        self._stop_all_3d_worlds(release_pipes_buffers=(old_mode == SCREENSAVER_PIPES))

        # 2. Switch active mode & initialize fresh target scene state
        self._active_random_screensaver = target_mode
        self._video_failed = False
        self._quick3d_failed = False
        self._refresh_video_source()
        self._prepare_active_3d_world(target_mode)

        # 3. Re-sync camera topologies (off-axis for Aquarium/Pipes vs per-screen for Maze/Retro3D)
        #    and start ONLY the newly active screensaver's driver timer
        self._sync_3d_worlds()

        # 4. Notify QML Loaders & XP HUD canvas description to mount the new View3D cleanly
        self.videoStateChanged.emit()
        self.stateChanged.emit()
        self._update_ui()
        logger.info("Random hot-swap completed while black: %s -> %s.", old_mode, target_mode)

    def _on_transition_tick(self) -> None:
        self.step_transition(0.020)

    def step_transition(self, dt: float) -> None:
        """Advance synchronized black transition curtain (0.70s out -> 0.18s swap -> 0.70s in)."""
        if not self._locked:
            self._cancel_random_rotation()
            return
        if self._trans_state == _TRANS_IDLE:
            self._trans_timer.stop()
            return
        safe_dt = max(0.0, min(0.1, float(dt)))
        self._trans_elapsed += safe_dt

        if self._trans_state == _TRANS_FADE_OUT:
            u = min(1.0, self._trans_elapsed / _TRANS_FADE_OUT_SEC)
            self._trans_opacity = _smootherstep(u)
            self.transitionChanged.emit()
            if u >= 1.0:
                self._trans_opacity = 1.0
                self.transitionChanged.emit()
                target = self._pending_random_target
                self._pending_random_target = None
                if target is not None:
                    self._perform_screensaver_hot_swap(target)
                self._trans_state = _TRANS_HOLD_BLACK
                self._trans_elapsed = 0.0
        elif self._trans_state == _TRANS_HOLD_BLACK:
            self._trans_opacity = 1.0
            if self._trans_elapsed >= _TRANS_HOLD_BLACK_SEC:
                self._trans_state = _TRANS_FADE_IN
                self._trans_elapsed = 0.0
        elif self._trans_state == _TRANS_FADE_IN:
            u = min(1.0, self._trans_elapsed / _TRANS_FADE_IN_SEC)
            self._trans_opacity = 1.0 - _smootherstep(u)
            self.transitionChanged.emit()
            if u >= 1.0:
                self._trans_opacity = 0.0
                self._trans_state = _TRANS_IDLE
                self._trans_elapsed = 0.0
                self._trans_timer.stop()
                self.transitionChanged.emit()
                self._schedule_next_random_rotation()

    @Slot()
    def triggerDebugF7(self) -> None:
        """Debug hotkey F7: immediately trigger next Random screensaver fade rotation."""
        if not self._locked or self._background_mode != SCREENSAVER_RANDOM:
            return
        self._begin_random_rotation(reason="F7")

    @Slot()
    def triggerDebugF8(self) -> None:
        """Debug hotkey F8: sync-cycle 3D Maze pixel divisor across all screens, or Retro 3D VGA."""
        if not self._locked:
            return
        mode = self.resolvedBackgroundMode
        if mode == SCREENSAVER_MAZE and self._maze_manager is not None:
            div = self._maze_manager.cycle_pixel_divisor()
            logger.info(
                "Debug F8: 3D Maze pixel divisor switched to ÷%d across all screens.",
                div,
            )
        elif mode == SCREENSAVER_RETRO3D and self._retro3d_world is not None:
            vga = self._retro3d_world.toggleVgaMode()
            logger.info(
                "Debug F8: Retro 3D display switched to %s.",
                "VGA 640x480 Nearest" if vga else "Native Sharp NoAA",
            )

    @Slot()
    def triggerDebugF9(self) -> None:
        """Debug hotkey F9: per-screen Maze easter eggs, Pipes easter egg, or Retro 3D swap."""
        if not self._locked:
            return
        mode = self.resolvedBackgroundMode
        if mode == SCREENSAVER_PIPES and self._pipes_world is not None:
            self._pipes_world.triggerDebugEasterEgg()
            logger.info("Debug F9: triggered 3D Pipes Evil Neuro easter egg + Filtered. flash.")
        elif mode == SCREENSAVER_MAZE and self._maze_manager is not None:
            self._maze_manager.trigger_debug_easter_egg_all()
            logger.info("Debug F9: triggered independent 3D Maze Vedal + poster + flip on all screens.")
        elif mode == SCREENSAVER_RETRO3D and self._retro3d_world is not None:
            self._retro3d_world.toggleLogo()
            logger.info(
                "Debug F9: Retro 3D switched logos -> primary=%s, secondary=%s.",
                self._retro3d_world.logo0Name,
                self._retro3d_world.logo1Name,
            )

    @Slot()
    def triggerDebugF10(self) -> None:
        """Debug hotkey F10: advance all 3D Maze screens, Pipes Teapot, or Retro 3D motion."""
        if not self._locked:
            return
        mode = self.resolvedBackgroundMode
        if mode == SCREENSAVER_MAZE and self._maze_manager is not None:
            summary = self._maze_manager.advance_all_floors()
            logger.info("Debug F10: advanced all 3D Maze screens -> %s", summary)
        elif mode == SCREENSAVER_PIPES and self._pipes_world is not None:
            self._pipes_world.triggerDebugTeapot()
            logger.info(
                "Debug F10: spawned Utah Teapot (pipes=%d, segments=%d, sprite=%s).",
                self._pipes_world.pipeCount,
                self._pipes_world.segmentCount,
                self._pipes_world.evilSpriteUrl,
            )
        elif mode == SCREENSAVER_RETRO3D and self._retro3d_world is not None:
            self._retro3d_world.cycleMotionMode()
            logger.info(
                "Debug F10: Retro 3D motion mode switched to %s.",
                self._retro3d_world.motionModeName,
            )

    @Slot()
    def triggerDebugShiftF10(self) -> None:
        """Debug hotkey Shift+F10: advance ONLY secondary 3D Maze screens to test theme isolation."""
        if not self._locked:
            return
        if self.resolvedBackgroundMode == SCREENSAVER_MAZE and self._maze_manager is not None:
            summary = self._maze_manager.advance_secondary_floors()
            if summary:
                logger.info(
                    "Debug Shift+F10: advanced secondary 3D Maze screens -> %s (primary stayed at floor %d %s)",
                    summary,
                    self._maze_manager.primary_world.level,
                    self._maze_manager.primary_world.themeName,
                )
            else:
                logger.info("Debug Shift+F10: single-screen mode (no secondary 3D Maze screen to advance).")

    @Slot(str)
    def reportVideoError(self, error_string: str) -> None:
        logger.warning(
            "aquarium.mp4 playback failed (%s); falling back to %s.",
            error_string,
            "Qt Quick 3D"
            if (self._quick3d_available and not self._quick3d_failed)
            else "deep-ocean backdrop",
        )
        self._video_failed = True
        self._use_video = False
        self.videoStateChanged.emit()
        self._update_ui()

    @Slot(str)
    def report3DError(self, error_string: str) -> None:
        effective_mode = (
            self._active_random_screensaver
            if self._background_mode == SCREENSAVER_RANDOM
            else self._background_mode
        )
        fallback_desc = (
            "aquarium.mp4"
            if (
                effective_mode == SCREENSAVER_AQUARIUM
                and self._use_video
                and not self._video_failed
            )
            else "static underwater backdrop"
        )
        logger.warning(
            "Qt Quick 3D screensaver unavailable (%s); falling back to %s.",
            error_string,
            fallback_desc,
        )
        self._quick3d_failed = True
        self._sync_3d_worlds()
        self.videoStateChanged.emit()
        self._update_ui()

    # ---- Internal Lifecycle ----

    def _refresh_clock(self) -> None:
        now = datetime.now()
        t_str = now.strftime("%H:%M:%S")
        d_str = f"{now.strftime('%Y-%m-%d')}  {WEEKDAYS_ZH[now.weekday()]}"
        if t_str != self._clock_time_text or d_str != self._clock_date_text:
            self._clock_time_text = t_str
            self._clock_date_text = d_str
            self.clockChanged.emit()

    def _refresh_video_source(self) -> None:
        video_path = resolve_resource("aquarium.mp4")
        if video_path.is_file() and video_path.stat().st_size > 0:
            self._use_video = True
            self._video_url = QUrl.fromLocalFile(str(video_path)).toString()
        else:
            self._use_video = False
            self._video_url = ""
        self.videoStateChanged.emit()

    def _check_escape_decay(self) -> None:
        if not self._locked or self._escape_clicks == 0:
            self._escape_decay_timer.stop()
            return
        if (time.monotonic() - self._last_escape_ts) > ESCAPE_MAX_GAP_SEC:
            self._escape_clicks = 0
            self.escapeClicksChanged.emit()
            self._escape_decay_timer.stop()

    @Slot(bool)
    def _on_system_lock_changed(self, active: bool) -> None:
        state = bool(active)
        if state == self._system_locked:
            return
        self._system_locked = state
        self._sync_balloon()
        self.stateChanged.emit()
        self._update_ui()
        if not self._locked:
            if state:
                logger.info(
                    "System KDE lock screen active; focus countdown auto-paused at %ds.",
                    self._remaining_seconds,
                )
            else:
                logger.info(
                    "System KDE lock screen unlocked; focus countdown %s at %ds.",
                    "remains manually paused" if self._paused else "resumed",
                    self._remaining_seconds,
                )

    def _on_second_tick(self) -> None:
        if (self._paused or self._system_locked) and not self._locked:
            return

        if self._locked and (self._instant_mode or self._break_ready_to_unlock):
            # Instant lock mode and completed breaks wait for explicit user unlock.
            self._update_ui()
            return

        self._remaining_seconds -= 1

        if self._locked:
            if self._remaining_seconds <= 0:
                self._remaining_seconds = 0
                self._break_ready_to_unlock = True
                if self._escape_clicks > 0:
                    self._escape_clicks = 0
                    self._escape_decay_timer.stop()
                    self.escapeClicksChanged.emit()
                self.stateChanged.emit()
                self._update_ui()
                if not self.worker_mode:
                    play_break_finished(get_app_dir())
                    logger.info(
                        "Break countdown finished; awaiting user click to unlock."
                    )
                return
        else:
            if self._remaining_seconds <= 0:
                self._enter_break(instant=False)
                return
            self._sync_balloon()

        self.stateChanged.emit()
        self._update_ui()

    def _ensure_balloon(self) -> object | None:
        screens = QGuiApplication.screens()
        primary = QGuiApplication.primaryScreen() or (screens[0] if screens else None)
        if primary is None:
            return None
        if self._balloon_window is None:
            win = self._balloon_comp.createWithInitialProperties(
                {"targetScreen": primary}
            )
            if win is None:
                errs = "; ".join(e.toString() for e in self._balloon_comp.errors())
                logger.error("Failed to create WarningBalloon: %s", errs)
                return None
            win.setScreen(primary)
            self._balloon_window = win
        else:
            self._balloon_window.setScreen(primary)
        return self._balloon_window

    def _sync_balloon(self) -> None:
        if self.warningVisible:
            win = self._ensure_balloon()
            if win is not None and not win.isVisible():
                win.show()
        elif self._balloon_window is not None and self._balloon_window.isVisible():
            self._balloon_window.hide()

    def _enter_break(self, *, instant: bool) -> None:
        self._locked = True
        self._paused = False
        self._instant_mode = instant
        self._break_ready_to_unlock = False
        self._remaining_seconds = 0 if instant else self.break_seconds
        self._escape_clicks = 0
        self._last_escape_ts = 0.0
        self._escape_decay_timer.stop()

        if self._balloon_window is not None and self._balloon_window.isVisible():
            self._balloon_window.hide()

        if self._screensaver_bridge is not None:
            reason = (
                "屏保锁屏展示中，暂缓系统屏保"
                if instant
                else "护腰强制休息锁屏中，暂缓系统屏保"
            )
            self._screensaver_bridge.inhibit("Aqua Lumbar Lock", reason)

        self._video_failed = False
        self._quick3d_failed = False
        self._cancel_random_rotation()
        if self._background_mode == SCREENSAVER_RANDOM:
            self._active_random_screensaver = self._draw_next_random_screensaver(
                avoid=self._active_random_screensaver if self._random_bag else None
            )
            logger.info(
                "Random screensaver selected for this lock: %s (interval=%ds, bag=%s)",
                self._active_random_screensaver,
                self._random_interval_seconds,
                self._random_bag,
            )
        self._refresh_video_source()

        if not self.use_subprocess_worker:
            self._prepare_active_3d_world(self.resolvedBackgroundMode)

        if self.use_subprocess_worker:
            self._launch_lock_worker(instant=instant)
        else:
            self._create_and_show_lock_windows()
            self._schedule_next_random_rotation()

        self.escapeClicksChanged.emit()
        self.stateChanged.emit()
        self._update_ui()
        logger.info(
            "Entered %s lock (background=%s).",
            "INSTANT" if instant else f"FORCED {self.break_seconds}s",
            self.resolvedBackgroundMode,
        )

    def _launch_lock_worker(self, *, instant: bool) -> None:
        if self._worker_process is not None:
            return
        proc = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        if (
            sys.platform.startswith("linux")
            and detect_session_type() == "wayland"
            and supports_layer_shell()
        ):
            env.insert("QT_WAYLAND_SHELL_INTEGRATION", "layer-shell")
        if sys.platform.startswith("linux"):
            env.insert("QT_FFMPEG_DECODING_HW_DEVICE_TYPES", "none")
        proc.setProcessEnvironment(env)
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.ForwardedChannels)
        proc.finished.connect(self._on_worker_finished)

        program = sys.executable
        args = [] if getattr(sys, "frozen", False) else [str(Path(__file__).resolve())]
        # Pass 'random' through to the worker so Shuffle Bag, 15-min timer & F7 run in-lock
        args.extend(
            [
                "--lock-worker",
                "--break-seconds",
                str(self.break_seconds),
                "--screensaver",
                self._background_mode,
                "--random-interval",
                str(self._random_interval_seconds),
                "--multi-monitor-aquarium"
                if self._multi_monitor_aquarium
                else "--no-multi-monitor-aquarium",
            ]
        )
        if instant:
            args.append("--instant-lock")

        self._worker_process = proc
        proc.start(program, args)
        if not proc.waitForStarted(3000):
            logger.error("Failed to start lock worker subprocess; falling back inline.")
            self._worker_process = None
            self._create_and_show_lock_windows()

    def _on_worker_finished(self, exit_code: int, _exit_status) -> None:
        if self._worker_process is not None:
            self._worker_process.deleteLater()
            self._worker_process = None
        if not self._locked:
            return
        if exit_code == EXIT_CODE_SNOOZED:
            self._finish_break(early=True, snoozed=True)
        else:
            early = exit_code != EXIT_CODE_NORMAL_COMPLETE
            self._finish_break(early=early, snoozed=False)

    def _sync_3d_worlds(self) -> None:
        screens = QGuiApplication.screens()
        rects = [
            (
                float(s.geometry().x()),
                float(s.geometry().y()),
                float(s.geometry().width()),
                float(s.geometry().height()),
            )
            for s in screens
        ]
        resolved = self.resolvedBackgroundMode
        has_multi_screen = len(rects) >= 2
        if self._aquarium_world is not None:
            self._aquarium_world.configure_topology(
                rects, multi_monitor=has_multi_screen
            )
            self._aquarium_world.set_running(
                self._locked and resolved == SCREENSAVER_AQUARIUM
            )
        if self._maze_manager is not None:
            self._maze_manager.ensure_screens(max(1, len(screens)))
            self._maze_manager.set_running(self._locked and resolved == SCREENSAVER_MAZE)
        if self._pipes_world is not None:
            self._pipes_world.configure_topology(
                rects, multi_monitor=has_multi_screen
            )
            self._pipes_world.set_running(self._locked and resolved == SCREENSAVER_PIPES)
        if self._retro3d_world is not None:
            primary = QGuiApplication.primaryScreen()
            ordered_screens = (
                [primary] + [s for s in screens if s != primary]
                if primary is not None
                else list(screens)
            )
            ordered_rects = [
                (
                    float(s.geometry().x()),
                    float(s.geometry().y()),
                    float(s.geometry().width()),
                    float(s.geometry().height()),
                )
                for s in ordered_screens
            ]
            self._retro3d_world.configure_topology(
                ordered_rects, multi_monitor=has_multi_screen
            )
            self._retro3d_world.set_running(
                self._locked and resolved == SCREENSAVER_RETRO3D
            )

    def _sync_aquarium_world(self) -> None:
        self._sync_3d_worlds()

    def _create_and_show_lock_windows(self) -> None:
        self._destroy_lock_windows()
        self._sync_3d_worlds()
        screens = QGuiApplication.screens()
        primary = QGuiApplication.primaryScreen() or (screens[0] if screens else None)

        secondary_idx = 1
        for screen in screens:
            is_primary = screen == primary
            scr_idx = 0 if is_primary else secondary_idx
            if not is_primary:
                secondary_idx += 1
            comp = self._primary_comp if is_primary else self._secondary_comp
            win = comp.createWithInitialProperties(
                {"targetScreen": screen, "screenIndex": scr_idx}
            )
            if win is None:
                errs = "; ".join(e.toString() for e in comp.errors())
                logger.error(
                    "Failed creating lock window for %s: %s", screen.name(), errs
                )
                continue
            win.setScreen(screen)
            if is_primary:
                win.sceneGraphInitialized.connect(
                    self._check_primary_rhi_support,
                    Qt.ConnectionType.QueuedConnection,
                )
            if not self._use_layer_shell:
                win.setGeometry(screen.geometry())
                win.showFullScreen()
                win.raise_()
                if self._is_x11 and is_primary:
                    win.setKeyboardGrabEnabled(True)
            else:
                win.show()
            win.requestActivate()
            self._lock_windows.append(win)
            logger.info(
                "Mapped %s lock overlay on screen %s (%dx%d @ %.2fx, layer_shell=%s)",
                "PRIMARY" if is_primary else "SECONDARY",
                screen.name(),
                screen.size().width(),
                screen.size().height(),
                screen.devicePixelRatio(),
                self._use_layer_shell,
            )

    @Slot()
    def _check_primary_rhi_support(self) -> None:
        if (
            self.resolvedBackgroundMode
            not in (
                SCREENSAVER_AQUARIUM,
                SCREENSAVER_MAZE,
                SCREENSAVER_PIPES,
                SCREENSAVER_RETRO3D,
            )
            or not self._lock_windows
        ):
            return
        win = self._lock_windows[0]
        try:
            rif = win.rendererInterface()
            if rif is None:
                return
            api = rif.graphicsApi()
            if not QSGRendererInterface.isApiRhiBased(api):
                self.report3DError(f"Non-RHI graphics backend ({api})")
        except RuntimeError:
            pass

    def _destroy_lock_windows(self) -> None:
        self._cancel_random_rotation()
        self._stop_all_3d_worlds(release_pipes_buffers=True)
        for win in self._lock_windows:
            try:
                if self._is_x11:
                    win.setKeyboardGrabEnabled(False)
                win.close()
                win.deleteLater()
            except RuntimeError:
                pass
        self._lock_windows.clear()

    def _finish_break(self, early: bool, *, snoozed: bool = False) -> None:
        was_instant = self._instant_mode
        self._locked = False
        self._paused = False
        self._instant_mode = False
        self._break_ready_to_unlock = False
        self._warning_dismissed = False
        self._escape_clicks = 0
        self._escape_decay_timer.stop()
        self._cancel_random_rotation()
        self._remaining_seconds = SNOOZE_SECONDS if snoozed else self.focus_seconds

        self.escapeClicksChanged.emit()
        self.stateChanged.emit()
        self.videoStateChanged.emit()
        self._destroy_lock_windows()
        if self._screensaver_bridge is not None:
            self._screensaver_bridge.uninhibit()
        self._update_ui()

        if self.worker_mode:
            if snoozed:
                self._worker_exit_code = EXIT_CODE_SNOOZED
            elif early:
                self._worker_exit_code = EXIT_CODE_EARLY_EXIT
            else:
                self._worker_exit_code = EXIT_CODE_NORMAL_COMPLETE
            QTimer.singleShot(0, lambda: QApplication.exit(self._worker_exit_code))
            return

        if snoozed:
            logger.info("Lock snoozed for 5 minutes (remaining=300s).")
        elif not early and not was_instant:
            logger.info(
                "Break unlocked by user; starting next focus timer (%ds).",
                self.focus_seconds,
            )
        else:
            logger.info("Lock exited early; focus timer reset.")

    def _update_ui(self) -> None:
        if self.tray_manager is not None:
            self.tray_manager.update_status()
        if self.control_panel is not None:
            if self._locked:
                t_text = (
                    self._clock_time_text
                    if self._instant_mode
                    else format_mmss(self._remaining_seconds)
                )
                prog = 1.0 if self._instant_mode else self.breakProgress
            else:
                t_text = format_mmss(self._remaining_seconds)
                elapsed = self.focus_seconds - self._remaining_seconds
                prog = max(0.0, min(1.0, elapsed / float(self.focus_seconds)))
            self.control_panel.update_state(
                locked=self._locked,
                paused=self._paused,
                system_locked=self._system_locked,
                instant_mode=self._instant_mode,
                break_ready_to_unlock=self._break_ready_to_unlock,
                show_countdown=self._show_countdown,
                warning_active=0 < self._remaining_seconds <= self.warn_threshold,
                focus_minutes_approx=max(1, round(self.focus_seconds / 60)),
                time_text=t_text,
                progress=prog,
                background_mode=self._background_mode,
                resolved_background=self.resolvedBackgroundMode,
                multi_monitor_aquarium=self._multi_monitor_aquarium,
                random_interval_seconds=self._random_interval_seconds,
            )

    @Slot()
    def shutdown(self) -> None:
        self._locked = False
        self._pomodoro_timer.stop()
        self._clock_timer.stop()
        self._escape_decay_timer.stop()
        self._cancel_random_rotation()
        if self._worker_process is not None:
            try:
                self._worker_process.terminate()
                self._worker_process.waitForFinished(1000)
            except RuntimeError:
                pass
            self._worker_process = None
        if self._balloon_window is not None:
            try:
                self._balloon_window.close()
                self._balloon_window.deleteLater()
            except RuntimeError:
                pass
            self._balloon_window = None
        self._destroy_lock_windows()
        if self._screensaver_bridge is not None:
            self._screensaver_bridge.shutdown()


def _parse_screensaver_cli_arg(value: str) -> str:
    parsed = parse_screensaver_mode(value)
    if parsed is None:
        raise argparse.ArgumentTypeError(
            f"不支持的屏保模式: {value!r}（可选: aquarium / maze / pipes / retro3d / random / static，兼容旧值 3d / video / none）"
        )
    return parsed


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Aqua Lumbar Lock — Windows XP style forced Pomodoro break locker"
    )
    parser.add_argument(
        "--test",
        action="store_true",
        help="测试模式: 5 秒专注 + 15 秒休息",
    )
    parser.add_argument(
        "--lock-now",
        action="store_true",
        help="启动后立即进入定时强制锁屏画面",
    )
    parser.add_argument(
        "--instant-lock",
        action="store_true",
        help="启动后立即进入立马锁屏模式（点击任意处退出）",
    )
    parser.add_argument(
        "--lock-worker",
        action="store_true",
        help="内部锁屏子进程模式",
    )
    parser.add_argument(
        "--focus-minutes",
        type=float,
        default=None,
        help="自定义专注时长(分钟)",
    )
    parser.add_argument(
        "--break-minutes",
        type=float,
        default=None,
        help="自定义锁屏时长(分钟)",
    )
    parser.add_argument(
        "--break-seconds",
        type=int,
        default=None,
        help="自定义锁屏时长(秒)",
    )
    parser.add_argument(
        "--minimized",
        action="store_true",
        help="启动时隐藏控制面板到系统托盘",
    )
    parser.add_argument(
        "--no-tray",
        action="store_true",
        help="禁用系统托盘图标",
    )
    parser.add_argument(
        "--screensaver",
        type=_parse_screensaver_cli_arg,
        default=None,
        metavar="{aquarium,maze,pipes,retro3d,random,static}",
        help="选择屏保: aquarium (Marine Aquarium 3) / maze (3D Maze) / pipes (3D Pipes) / retro3d (Retro 3D 经典立体 Logo) / random (随机选择屏保) / static (静态水底背景)",
    )
    parser.add_argument(
        "--background-mode",
        type=_parse_screensaver_cli_arg,
        default=None,
        metavar="{aquarium,maze,pipes,retro3d,random,static,3d,video,none}",
        help="兼容旧版参数，等同于 --screensaver",
    )
    parser.add_argument(
        "--random-interval",
        type=int,
        default=None,
        metavar="SECONDS",
        help="随机屏保自动轮换间隔（秒，默认 900 即 15 分钟；设为 0 表示仅启动随机一次、不定时轮换）",
    )
    parser.add_argument(
        "--multi-monitor-screensaver",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="所有屏幕（含副屏）均显示纯净屏保背景（可用 --no-multi-monitor-screensaver 关闭）",
    )
    parser.add_argument(
        "--multi-monitor-aquarium",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="兼容旧版参数，等同于 --multi-monitor-screensaver",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="执行非阻塞初始化与 QML 校验后退出",
    )
    return parser.parse_args(argv)


def main() -> int:
    args = parse_args(sys.argv[1:])
    settings = load_settings()

    if args.test:
        focus_seconds = 5
        break_seconds = 15
    else:
        focus_seconds = (
            max(5, round(args.focus_minutes * 60))
            if args.focus_minutes is not None
            else settings.focus_seconds
        )
        if args.break_seconds is not None:
            break_seconds = max(5, args.break_seconds)
        elif args.break_minutes is not None:
            break_seconds = max(5, round(args.break_minutes * 60))
        else:
            break_seconds = settings.break_seconds

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName("Aqua Lumbar Lock")
    app.setQuitOnLastWindowClosed(False)

    instance_guard: SingleInstanceGuard | None = None
    if not args.lock_worker and not args.check:
        instance_guard = SingleInstanceGuard(parent=app)
        dup_cmd = (
            CMD_LOCK_NOW
            if args.lock_now
            else (CMD_INSTANT_LOCK if args.instant_lock else CMD_SHOW_PANEL)
        )
        if not instance_guard.try_acquire(command_if_running=dup_cmd):
            sys.exit(0)
        app.aboutToQuit.connect(instance_guard.release)

    qmlRegisterType(AquariumVideoPlayer, "AquaLumbar", 1, 0, "AquariumVideoPlayer")

    quick3d_ready = supports_quick3d()
    aquarium_world = None
    maze_manager = None
    pipes_world = None
    retro3d_world = None
    if quick3d_ready:
        try:
            from aquarium_3d import AquariumWorldState, register_quick3d_types
            from maze_3d import MazeFleetManager, register_maze_quick3d_types
            from pipes_3d import PipesWorldState, register_pipes_quick3d_types
            from retro_3d import Retro3DWorldState, register_retro3d_quick3d_types

            register_quick3d_types()
            register_maze_quick3d_types()
            register_pipes_quick3d_types()
            register_retro3d_quick3d_types()
            aquarium_world = AquariumWorldState(parent=app)
            maze_manager = MazeFleetManager(parent=app)
            maze_manager.ensure_screens(max(1, len(app.screens())))
            pipes_world = PipesWorldState(parent=app)
            retro3d_world = Retro3DWorldState(parent=app)
        except (ImportError, RuntimeError) as exc:
            logger.warning("Failed to initialize Qt Quick 3D types: %s", exc)
            quick3d_ready = False
            aquarium_world = None
            maze_manager = None
            pipes_world = None
            retro3d_world = None

    if args.screensaver is not None:
        bg_mode = args.screensaver
    elif args.background_mode is not None:
        bg_mode = args.background_mode
    else:
        bg_mode = settings.screensaver

    if args.multi_monitor_screensaver is not None:
        multi_monitor_aquarium = args.multi_monitor_screensaver
    elif args.multi_monitor_aquarium is not None:
        multi_monitor_aquarium = args.multi_monitor_aquarium
    else:
        multi_monitor_aquarium = settings.multi_monitor_aquarium

    random_interval_seconds = (
        max(0, min(24 * 3600, int(args.random_interval)))
        if args.random_interval is not None
        else settings.random_interval_seconds
    )

    direct_lock = args.lock_worker or args.lock_now or args.instant_lock or args.check
    screensaver_bridge = KdeScreenSaverBridge(
        parent=app, enabled=not args.lock_worker and not args.check
    )
    engine = QQmlApplicationEngine(app)
    controller = PomodoroController(
        engine=engine,
        focus_seconds=focus_seconds,
        break_seconds=break_seconds,
        warn_seconds=settings.warn_seconds,
        show_countdown=settings.show_countdown,
        background_mode=bg_mode,
        multi_monitor_aquarium=multi_monitor_aquarium,
        random_interval_seconds=random_interval_seconds,
        quick3d_available=quick3d_ready,
        aquarium_world=aquarium_world,
        maze_manager=maze_manager,
        pipes_world=pipes_world,
        retro3d_world=retro3d_world,
        screensaver_bridge=screensaver_bridge,
        use_subprocess_worker=not direct_lock,
        worker_mode=args.lock_worker,
        parent=app,
    )
    engine.rootContext().setContextProperty("controller", controller)
    if aquarium_world is not None:
        engine.rootContext().setContextProperty("aquariumWorld", aquarium_world)
    if maze_manager is not None:
        engine.rootContext().setContextProperty("mazeManager", maze_manager)
        engine.rootContext().setContextProperty("mazeWorld", maze_manager.primary_world)
    if pipes_world is not None:
        engine.rootContext().setContextProperty("pipesWorld", pipes_world)
    if retro3d_world is not None:
        engine.rootContext().setContextProperty("retro3dWorld", retro3d_world)
    if (
        aquarium_world is not None
        or maze_manager is not None
        or pipes_world is not None
        or retro3d_world is not None
    ):
        def _watch_screen(screen) -> None:
            screen.geometryChanged.connect(lambda _r: controller._sync_3d_worlds())

        for scr in app.screens():
            _watch_screen(scr)
        app.screenAdded.connect(
            lambda s: (_watch_screen(s), controller._sync_3d_worlds())
        )
        app.screenRemoved.connect(lambda _s: controller._sync_3d_worlds())
    app.aboutToQuit.connect(controller.shutdown)
    if instance_guard is not None:
        instance_guard.set_handlers(
            on_show_panel=controller.onAppRelaunched,
            on_lock_now=controller.lockNow,
            on_instant_lock=controller.lockInstantNow,
        )

    if not args.lock_worker and not args.check:
        if not args.no_tray:
            controller.tray_manager = TrayManager(controller, app)
        panel = ControlPanelWindow(
            focus_seconds,
            break_seconds,
            show_countdown=settings.show_countdown,
            background_mode=bg_mode,
            multi_monitor_aquarium=multi_monitor_aquarium,
            quick3d_available=quick3d_ready,
        )
        panel.applyDurationRequested.connect(controller.applyDurations)
        panel.backgroundModeChanged.connect(controller.setBackgroundMode)
        panel.multiMonitorAquariumToggled.connect(controller.setMultiMonitorAquarium)
        panel.showCountdownToggled.connect(controller.setShowCountdown)
        panel.resetTimerRequested.connect(controller.resetFocus)
        panel.snoozeRequested.connect(controller.snoozeFiveMinutes)
        panel.togglePauseRequested.connect(controller.togglePause)
        panel.instantLockRequested.connect(controller.lockInstantNow)
        panel.forcedLockRequested.connect(controller.lockNow)
        panel.quitRequested.connect(lambda: (not controller.locked) and app.quit())
        controller.control_panel = panel
        controller.ensureActiveGuarding()
        controller._update_ui()
        if not args.minimized and not args.lock_now and not args.instant_lock:
            controller.showControlPanel()

    signal.signal(signal.SIGINT, lambda *_: app.quit())
    signal.signal(signal.SIGTERM, lambda *_: app.quit())
    sig_pump = QTimer()
    sig_pump.setInterval(300)
    sig_pump.timeout.connect(lambda: None)
    sig_pump.start()

    if args.check:
        controller.lockNow()
        QTimer.singleShot(
            150,
            lambda: (
                controller.registerEscapeClick(),
                controller._finish_break(early=True),
                app.quit(),
            ),
        )
        return app.exec()

    if args.lock_worker:
        QTimer.singleShot(
            20,
            controller.lockInstantNow if args.instant_lock else controller.lockNow,
        )
    elif args.instant_lock:
        QTimer.singleShot(50, controller.lockInstantNow)
    elif args.lock_now:
        QTimer.singleShot(50, controller.lockNow)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
