"""Classic Windows XP Luna skeuomorphic Control Panel window."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from platform_compat import describe_environment
from settings_store import (
    DEFAULT_SCREENSAVER,
    SCREENSAVER_AQUARIUM,
    SCREENSAVER_MAZE,
    SCREENSAVER_PIPES,
    SCREENSAVER_RANDOM,
    SCREENSAVER_RETRO3D,
    SCREENSAVER_STATIC,
    normalize_screensaver_mode,
)
from tray_icon import create_aquarium_tray_icon

XP_QSS = """
QWidget#XpControlPanel {
    background-color: #ECE9D8;
    color: #1A1A1A;
    font-family: "Tahoma", "Microsoft YaHei UI", "Noto Sans CJK SC", sans-serif;
    font-size: 12px;
}
QGroupBox {
    background-color: #F4F2E8;
    border: 1px solid #ACA899;
    border-radius: 5px;
    margin-top: 12px;
    padding: 12px 10px 10px 10px;
    font-weight: normal;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 6px;
    background-color: #ECE9D8;
    color: #0046D5;
}
QFrame#SunkenLcd {
    background-color: #FCFBF7;
    border-top: 2px solid #7E7A6B;
    border-left: 2px solid #7E7A6B;
    border-right: 2px solid #FFFFFF;
    border-bottom: 2px solid #FFFFFF;
    border-radius: 3px;
}
QFrame#RaisedStrip {
    background-color: #E4E0CE;
    border-top: 1px solid #FFFFFF;
    border-left: 1px solid #FFFFFF;
    border-right: 1px solid #9A9585;
    border-bottom: 1px solid #9A9585;
    border-radius: 3px;
}
QSpinBox, QComboBox {
    background-color: #FFFFFF;
    border: 1px solid #7F9DB9;
    border-radius: 2px;
    padding: 3px 6px;
    min-height: 22px;
    color: #111111;
    font-family: "Tahoma", "Microsoft YaHei UI", "Noto Sans CJK SC", sans-serif;
}
QSpinBox {
    font-family: "Consolas", "DejaVu Sans Mono", monospace;
}
QCheckBox {
    spacing: 6px;
    color: #2A2822;
}
QProgressBar {
    background-color: #FFFFFF;
    border-top: 1px solid #6E6E6E;
    border-left: 1px solid #6E6E6E;
    border-right: 1px solid #FFFFFF;
    border-bottom: 1px solid #FFFFFF;
    border-radius: 3px;
    height: 16px;
    text-align: center;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #9BF58E, stop:0.45 #2EC92E, stop:1 #1A8C1A);
    border-radius: 1px;
    margin: 2px 1px;
}
QPushButton {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #FFFFFF, stop:0.48 #ECE9D8, stop:1 #D0CBBA);
    border: 1px solid #003C74;
    border-radius: 4px;
    padding: 6px 12px;
    color: #111111;
    min-height: 22px;
}
QPushButton:hover {
    border: 1px solid #E6971E;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #FFFDF5, stop:0.5 #F6EED9, stop:1 #E3D6B8);
}
QPushButton:pressed {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #CFCAB9, stop:1 #EAE6D8);
}
QPushButton#InstantBtn {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #E6FFE8, stop:0.5 #BEEAC4, stop:1 #8FD398);
    border: 1px solid #1E6B28;
    color: #0B4515;
}
QPushButton#InstantBtn:hover {
    border: 1px solid #E6971E;
}
QPushButton#PresetBtn {
    padding: 3px 8px;
    min-height: 18px;
    font-size: 11px;
}
"""


class ControlPanelWindow(QWidget):
    """Windows XP themed desktop control panel for calm lumbar care & locks."""

    applyDurationRequested = Signal(int, int)
    backgroundModeChanged = Signal(str)
    multiMonitorAquariumToggled = Signal(bool)
    showCountdownToggled = Signal(bool)
    resetTimerRequested = Signal()
    snoozeRequested = Signal()
    togglePauseRequested = Signal()
    instantLockRequested = Signal()
    forcedLockRequested = Signal()
    quitRequested = Signal()

    def __init__(
        self,
        focus_seconds: int,
        break_seconds: int,
        show_countdown: bool = False,
        background_mode: str = DEFAULT_SCREENSAVER,
        multi_monitor_aquarium: bool = True,
        quick3d_available: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("XpControlPanel")
        self.setWindowTitle("Aqua Lumbar Lock · Windows XP 护腰定时锁屏")
        self.setWindowIcon(create_aquarium_tray_icon())
        self.setMinimumWidth(540)
        self.setStyleSheet(XP_QSS)

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Classic XP Luna glossy header banner
        banner = QFrame()
        banner.setFixedHeight(58)
        banner.setStyleSheet(
            "background: qlineargradient(x1:0, y1:0, x2:0, y2:1,"
            "stop:0 #5AA5FF, stop:0.18 #1A6EF2, stop:0.55 #0054E3, stop:1 #003299);"
            "border-bottom: 2px solid #002470;"
        )
        banner_layout = QHBoxLayout(banner)
        banner_layout.setContentsMargins(16, 8, 16, 8)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title_lbl = QLabel("Aqua Lumbar Lock · Windows XP 护腰守护")
        title_lbl.setStyleSheet(
            "color: #FFFFFF; font-size: 15px; background: transparent;"
        )
        env_lbl = QLabel(f"运行环境: {describe_environment()}")
        env_lbl.setStyleSheet(
            "color: #CBE2FF; font-size: 11px; background: transparent;"
        )
        title_col.addWidget(title_lbl)
        title_col.addWidget(env_lbl)
        banner_layout.addLayout(title_col)
        banner_layout.addStretch()

        xp_badge = QLabel("XP Luna")
        xp_badge.setStyleSheet(
            "color: #FFFFFF; background: rgba(255,255,255,40);"
            "border: 1px solid #9AC7FF; border-radius: 4px; padding: 3px 8px;"
            "font-family: 'Consolas', monospace; font-size: 11px;"
        )
        banner_layout.addWidget(xp_badge)
        root_layout.addWidget(banner)

        # Body container
        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(14, 10, 14, 12)
        body_layout.setSpacing(10)

        # 1. Calm Status GroupBox (countdown numbers hidden by default)
        status_grp = QGroupBox("当前守护状态")
        status_layout = QVBoxLayout(status_grp)
        status_layout.setSpacing(8)

        lcd_frame = QFrame()
        lcd_frame.setObjectName("SunkenLcd")
        lcd_layout = QHBoxLayout(lcd_frame)
        lcd_layout.setContentsMargins(14, 10, 14, 10)

        left_status = QVBoxLayout()
        left_status.setSpacing(4)
        self.phase_label = QLabel("状态: 护腰守护运行中（平时静默计时，不催促）")
        self.phase_label.setStyleSheet(
            "color: #0046D5; font-size: 13px; background: transparent;"
        )
        self.video_label = QLabel("背景源: 检测中...")
        self.video_label.setStyleSheet(
            "color: #555248; font-size: 11px; background: transparent;"
        )
        left_status.addWidget(self.phase_label)
        left_status.addWidget(self.video_label)

        self.countdown_label = QLabel("守护中")
        self.countdown_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self.countdown_label.setStyleSheet(
            "color: #003399; font-family: 'Consolas', 'DejaVu Sans Mono', monospace;"
            "font-size: 28px; font-weight: bold; background: transparent;"
        )

        lcd_layout.addLayout(left_status, 1)
        lcd_layout.addWidget(self.countdown_label)
        status_layout.addWidget(lcd_frame)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        status_layout.addWidget(self.progress_bar)

        self.show_cd_checkbox = QCheckBox("显示平时倒计时数字")
        self.show_cd_checkbox.setChecked(show_countdown)
        self.show_cd_checkbox.toggled.connect(self.showCountdownToggled.emit)
        status_layout.addWidget(self.show_cd_checkbox)

        body_layout.addWidget(status_grp)

        # 2. Custom Duration Settings GroupBox
        cfg_grp = QGroupBox("自定义护腰定时参数")
        cfg_grid = QGridLayout(cfg_grp)
        cfg_grid.setVerticalSpacing(8)
        cfg_grid.setHorizontalSpacing(8)

        cfg_grid.addWidget(QLabel("使用电脑多久锁屏:"), 0, 0)
        self.focus_min_spin = QSpinBox()
        self.focus_min_spin.setRange(0, 240)
        self.focus_min_spin.setSuffix(" 分")
        self.focus_sec_spin = QSpinBox()
        self.focus_sec_spin.setRange(0, 59)
        self.focus_sec_spin.setSuffix(" 秒")
        cfg_grid.addWidget(self.focus_min_spin, 0, 1)
        cfg_grid.addWidget(self.focus_sec_spin, 0, 2)

        focus_presets = QHBoxLayout()
        focus_presets.setSpacing(4)
        for label, secs in (
            ("25分", 1500),
            ("45分(推荐)", 2700),
            ("60分", 3600),
            ("10秒(测)", 10),
        ):
            btn = QPushButton(label)
            btn.setObjectName("PresetBtn")
            btn.clicked.connect(lambda _=False, s=secs: self._set_focus_inputs(s))
            focus_presets.addWidget(btn)
        cfg_grid.addLayout(focus_presets, 0, 3)

        cfg_grid.addWidget(QLabel("每次锁屏时长:"), 1, 0)
        self.break_min_spin = QSpinBox()
        self.break_min_spin.setRange(0, 60)
        self.break_min_spin.setSuffix(" 分")
        self.break_sec_spin = QSpinBox()
        self.break_sec_spin.setRange(0, 59)
        self.break_sec_spin.setSuffix(" 秒")
        cfg_grid.addWidget(self.break_min_spin, 1, 1)
        cfg_grid.addWidget(self.break_sec_spin, 1, 2)

        break_presets = QHBoxLayout()
        break_presets.setSpacing(4)
        for label, secs in (
            ("1分", 60),
            ("3分", 180),
            ("5分", 300),
            ("15秒(测)", 15),
        ):
            btn = QPushButton(label)
            btn.setObjectName("PresetBtn")
            btn.clicked.connect(lambda _=False, s=secs: self._set_break_inputs(s))
            break_presets.addWidget(btn)
        cfg_grid.addLayout(break_presets, 1, 3)

        apply_row = QHBoxLayout()
        hint_lbl = QLabel("默认 45 分钟温和护腰提醒，锁屏前 1 分钟气球提示保存")
        hint_lbl.setStyleSheet("color: #5C594F; font-size: 11px;")
        self.apply_btn = QPushButton("应用设置并重置倒计时")
        self.apply_btn.clicked.connect(self._on_apply_clicked)
        apply_row.addWidget(hint_lbl, 1)
        apply_row.addWidget(self.apply_btn)
        cfg_grid.addLayout(apply_row, 2, 0, 1, 4)

        cfg_grid.addWidget(QLabel("选择屏保："), 3, 0)
        self.bg_mode_combo = QComboBox()
        label_aquarium = (
            "Marine Aquarium 3 (实时 3D 水族馆)"
            if quick3d_available
            else "Marine Aquarium 3 (实时 3D 水族馆 · 当前环境不可用)"
        )
        label_maze = (
            "3D Maze (经典三维迷宫)"
            if quick3d_available
            else "3D Maze (经典三维迷宫 · 当前环境不可用)"
        )
        label_pipes = (
            "3D Pipes (经典三维管道)"
            if quick3d_available
            else "3D Pipes (经典三维管道 · 当前环境不可用)"
        )
        label_retro3d = (
            "Retro 3D (经典立体 Logo)"
            if quick3d_available
            else "Retro 3D (经典立体 Logo · 当前环境不可用)"
        )
        label_random = (
            "随机选择屏保 (水族馆 / 3D 迷宫 / 3D 管道 / Retro 3D)"
            if quick3d_available
            else "随机选择屏保 (当前环境不可用)"
        )
        self.bg_mode_combo.addItem(label_aquarium, SCREENSAVER_AQUARIUM)
        self.bg_mode_combo.addItem(label_maze, SCREENSAVER_MAZE)
        self.bg_mode_combo.addItem(label_pipes, SCREENSAVER_PIPES)
        self.bg_mode_combo.addItem(label_retro3d, SCREENSAVER_RETRO3D)
        self.bg_mode_combo.addItem(label_random, SCREENSAVER_RANDOM)
        self.bg_mode_combo.addItem("静态水底背景 (低功耗模式)", SCREENSAVER_STATIC)
        normalized_mode = normalize_screensaver_mode(background_mode)
        idx = self.bg_mode_combo.findData(normalized_mode)
        self.bg_mode_combo.setCurrentIndex(max(idx, 0))
        self.bg_mode_combo.currentIndexChanged.connect(self._on_bg_mode_changed)
        cfg_grid.addWidget(self.bg_mode_combo, 3, 1, 1, 3)

        self.multi_monitor_checkbox = QCheckBox(
            "所有屏幕均显示屏保背景（副屏仅显示纯净屏保，关闭则显示护腰指南）"
        )
        self.multi_monitor_checkbox.setChecked(multi_monitor_aquarium)
        self.multi_monitor_checkbox.toggled.connect(
            self.multiMonitorAquariumToggled.emit
        )
        cfg_grid.addWidget(self.multi_monitor_checkbox, 4, 0, 1, 4)

        body_layout.addWidget(cfg_grp)

        # 3. Core Actions GroupBox
        act_grp = QGroupBox("快捷控制与锁屏模式")
        act_layout = QGridLayout(act_grp)
        act_layout.setSpacing(8)

        self.reset_btn = QPushButton("重置锁屏倒计时")
        self.reset_btn.clicked.connect(self.resetTimerRequested.emit)

        self.snooze_btn = QPushButton("推迟 5 分钟")
        self.snooze_btn.clicked.connect(self.snoozeRequested.emit)

        self.pause_btn = QPushButton("暂停计时")
        self.pause_btn.clicked.connect(self.togglePauseRequested.emit)

        self.instant_lock_btn = QPushButton("立马锁屏（点击可退出）")
        self.instant_lock_btn.setObjectName("InstantBtn")
        self.instant_lock_btn.clicked.connect(self.instantLockRequested.emit)

        self.forced_lock_btn = QPushButton("测试定时强制锁屏（连击20次退出）")
        self.forced_lock_btn.clicked.connect(self.forcedLockRequested.emit)

        act_layout.addWidget(self.reset_btn, 0, 0)
        act_layout.addWidget(self.snooze_btn, 0, 1)
        act_layout.addWidget(self.pause_btn, 0, 2)
        act_layout.addWidget(self.instant_lock_btn, 1, 0, 1, 2)
        act_layout.addWidget(self.forced_lock_btn, 1, 2)
        body_layout.addWidget(act_grp)

        # Bottom XP status strip + Tray/Quit buttons
        footer = QFrame()
        footer.setObjectName("RaisedStrip")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(10, 6, 10, 6)

        self.footer_note = QLabel(
            "“立马锁屏”支持点击任意区域退出；定时锁屏支持提前 1 分钟提醒及推迟 5 分钟"
        )
        self.footer_note.setStyleSheet(
            "color: #3E3C35; font-size: 11px; background: transparent;"
        )
        footer_layout.addWidget(self.footer_note, 1)

        self.tray_btn = QPushButton("最小化到托盘")
        self.tray_btn.clicked.connect(self.hide)
        self.quit_btn = QPushButton("退出程序")
        self.quit_btn.clicked.connect(self.quitRequested.emit)
        footer_layout.addWidget(self.tray_btn)
        footer_layout.addWidget(self.quit_btn)
        body_layout.addWidget(footer)

        root_layout.addWidget(body)

        self.sync_inputs(focus_seconds, break_seconds)

    def _set_focus_inputs(self, total_seconds: int) -> None:
        mins, secs = divmod(max(5, total_seconds), 60)
        self.focus_min_spin.setValue(mins)
        self.focus_sec_spin.setValue(secs)

    def _set_break_inputs(self, total_seconds: int) -> None:
        mins, secs = divmod(max(5, total_seconds), 60)
        self.break_min_spin.setValue(mins)
        self.break_sec_spin.setValue(secs)

    def sync_inputs(self, focus_seconds: int, break_seconds: int) -> None:
        self._set_focus_inputs(focus_seconds)
        self._set_break_inputs(break_seconds)

    def _on_apply_clicked(self) -> None:
        focus_sec = max(
            5, self.focus_min_spin.value() * 60 + self.focus_sec_spin.value()
        )
        break_sec = max(
            5, self.break_min_spin.value() * 60 + self.break_sec_spin.value()
        )
        self.sync_inputs(focus_sec, break_sec)
        self.applyDurationRequested.emit(focus_sec, break_sec)

    def _on_bg_mode_changed(self, _index: int) -> None:
        mode = self.bg_mode_combo.currentData()
        if isinstance(mode, str):
            self.backgroundModeChanged.emit(mode)

    def update_state(
        self,
        *,
        locked: bool,
        paused: bool,
        system_locked: bool = False,
        instant_mode: bool,
        break_ready_to_unlock: bool = False,
        show_countdown: bool,
        warning_active: bool,
        focus_minutes_approx: int,
        time_text: str,
        progress: float,
        background_mode: str,
        resolved_background: str,
        multi_monitor_aquarium: bool,
        random_interval_seconds: int = 900,
    ) -> None:
        if self.show_cd_checkbox.isChecked() != show_countdown:
            self.show_cd_checkbox.blockSignals(True)
            self.show_cd_checkbox.setChecked(show_countdown)
            self.show_cd_checkbox.blockSignals(False)

        if self.multi_monitor_checkbox.isChecked() != multi_monitor_aquarium:
            self.multi_monitor_checkbox.blockSignals(True)
            self.multi_monitor_checkbox.setChecked(multi_monitor_aquarium)
            self.multi_monitor_checkbox.blockSignals(False)

        mode_idx = self.bg_mode_combo.findData(normalize_screensaver_mode(background_mode))
        if mode_idx >= 0 and self.bg_mode_combo.currentIndex() != mode_idx:
            self.bg_mode_combo.blockSignals(True)
            self.bg_mode_combo.setCurrentIndex(mode_idx)
            self.bg_mode_combo.blockSignals(False)

        if locked:
            if instant_mode:
                self.phase_label.setText("状态: 立马锁屏预览中（点击屏幕可退出）")
            elif break_ready_to_unlock:
                self.phase_label.setText(
                    "状态: 护腰休息已完成（等待点击锁屏面板解除锁屏）"
                )
            else:
                self.phase_label.setText("状态: 强制护腰锁屏休息中")
            self.countdown_label.setText(time_text)
        elif system_locked:
            self.phase_label.setText("状态: 系统已锁屏 · 护腰计时已自动暂停")
            self.countdown_label.setText(time_text if show_countdown else "系统锁屏")
        elif paused:
            self.phase_label.setText("状态: 护腰定时已暂停")
            self.countdown_label.setText(time_text if show_countdown else "已暂停")
        elif warning_active:
            self.phase_label.setText("状态: 即将进入护腰休息 · 请先保存工作")
            self.countdown_label.setText(time_text)
        else:
            self.phase_label.setText(
                f"状态: 护腰守护中（约 {focus_minutes_approx} 分钟周期，静默计时不催促）"
            )
            self.countdown_label.setText(time_text if show_countdown else "守护中")

        self.progress_bar.setVisible(locked or show_countdown or warning_active)
        if random_interval_seconds <= 0:
            rand_cadence = "仅启动随机一次"
        elif random_interval_seconds % 60 == 0:
            rand_cadence = f"每 {random_interval_seconds // 60} 分钟自动轮换"
        else:
            rand_cadence = f"每 {random_interval_seconds} 秒自动轮换"

        if resolved_background == SCREENSAVER_RANDOM:
            bg_desc = f"当前屏保: 随机选择屏保 ({rand_cadence} · 水族馆 / 3D 迷宫 / 3D 管道 / Retro 3D)"
        elif resolved_background == SCREENSAVER_AQUARIUM:
            if background_mode == SCREENSAVER_RANDOM:
                bg_desc = f"当前屏保: 随机轮换 ({rand_cadence}) · 当前: Marine Aquarium 3"
            else:
                bg_desc = "当前屏保: Marine Aquarium 3 (实时 3D 水族馆 + 焦散气泡柱)"
        elif resolved_background == SCREENSAVER_MAZE:
            if background_mode == SCREENSAVER_RANDOM:
                bg_desc = f"当前屏保: 随机轮换 ({rand_cadence}) · 当前: 3D Maze"
            else:
                bg_desc = "当前屏保: 3D Maze (经典三维迷宫 · 第一人称自动巡航)"
        elif resolved_background == SCREENSAVER_PIPES:
            if background_mode == SCREENSAVER_RANDOM:
                bg_desc = f"当前屏保: 随机轮换 ({rand_cadence}) · 当前: 3D Pipes"
            else:
                bg_desc = "当前屏保: 3D Pipes (经典三维管道 · 实时三维网格生长)"
        elif resolved_background == SCREENSAVER_RETRO3D:
            if background_mode == SCREENSAVER_RANDOM:
                bg_desc = f"当前屏保: 随机轮换 ({rand_cadence}) · 当前: Retro 3D"
            else:
                bg_desc = "当前屏保: Retro 3D (经典立体 Logo · 双屏姐妹配对金属挤出)"
        elif resolved_background == "video":
            bg_desc = "当前屏保: aquarium.mp4 实景视频 (3D 不可用回退)"
        else:
            bg_desc = "当前屏保: 静态水底背景 (低功耗 2D 护眼模式)"
        self.video_label.setText(bg_desc)
        self.progress_bar.setValue(max(0, min(1000, round(progress * 1000))))
        self.pause_btn.setText("继续计时" if paused else "暂停计时")

        controls_idle = not locked
        self.apply_btn.setEnabled(controls_idle)
        self.bg_mode_combo.setEnabled(controls_idle)
        self.multi_monitor_checkbox.setEnabled(controls_idle)
        self.reset_btn.setEnabled(controls_idle)
        self.snooze_btn.setEnabled(controls_idle)
        self.pause_btn.setEnabled(controls_idle)
        self.instant_lock_btn.setEnabled(controls_idle)
        self.forced_lock_btn.setEnabled(controls_idle)
        self.quit_btn.setEnabled(controls_idle)

    def closeEvent(self, event: QCloseEvent) -> None:
        if QSystemTrayIcon.isSystemTrayAvailable():
            event.ignore()
            self.hide()
        else:
            event.accept()
            self.quitRequested.emit()
