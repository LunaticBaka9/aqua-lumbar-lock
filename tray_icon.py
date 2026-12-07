"""System tray icon and menu management for Aqua Lumbar Lock."""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import (
    QAction,
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import QMenu, QSystemTrayIcon


def create_aquarium_tray_icon() -> QIcon:
    """Render a crisp WinXP-inspired mini aquarium icon for the system tray."""
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    bezel_grad = QLinearGradient(0, 4, 0, 60)
    bezel_grad.setColorAt(0.0, QColor("#3D95FF"))
    bezel_grad.setColorAt(0.5, QColor("#0054E3"))
    bezel_grad.setColorAt(1.0, QColor("#003399"))
    painter.setBrush(bezel_grad)
    painter.setPen(QPen(QColor("#001E66"), 2.5))
    painter.drawRoundedRect(4, 6, 56, 52, 9, 9)

    water_grad = QLinearGradient(0, 11, 0, 53)
    water_grad.setColorAt(0.0, QColor("#1FA2E8"))
    water_grad.setColorAt(0.6, QColor("#05529C"))
    water_grad.setColorAt(1.0, QColor("#022452"))
    painter.setBrush(water_grad)
    painter.setPen(QPen(QColor("#80C8FF"), 1.2))
    painter.drawRoundedRect(9, 11, 46, 42, 5, 5)

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#FF7A1A"))
    painter.drawEllipse(22, 26, 22, 13)
    tail = QPolygonF([QPointF(24, 32.5), QPointF(15, 25.5), QPointF(15, 39.5)])
    painter.drawPolygon(tail)

    painter.setBrush(QColor("#FFF8EE"))
    painter.drawRoundedRect(31, 26.5, 4, 12, 1.5, 1.5)

    painter.setBrush(QColor("#111111"))
    painter.drawEllipse(39, 30, 3, 3)

    painter.setBrush(QColor(220, 248, 255, 215))
    painter.drawEllipse(45, 16, 5, 5)
    painter.drawEllipse(39, 19, 3.5, 3.5)
    painter.drawEllipse(20, 17, 4, 4)

    painter.end()
    return QIcon(pixmap)


class TrayManager:
    """Manages the KDE/Wayland/X11 system tray icon and actions."""

    def __init__(self, controller, app) -> None:
        self.controller = controller
        self.app = app
        self.tray: QSystemTrayIcon | None = None

        if not QSystemTrayIcon.isSystemTrayAvailable():
            return

        self.tray = QSystemTrayIcon(create_aquarium_tray_icon(), app)
        self.menu = QMenu()

        self.status_action = QAction("Aqua Lumbar Lock", self.menu)
        self.status_action.setEnabled(False)
        self.menu.addAction(self.status_action)
        self.menu.addSeparator()

        self.show_panel_action = QAction("打开控制面板 (Control Panel)", self.menu)
        self.show_panel_action.triggered.connect(self.controller.showControlPanel)
        self.menu.addAction(self.show_panel_action)

        self.toggle_cd_action = QAction("显示平时倒计时", self.menu)
        self.toggle_cd_action.setCheckable(True)
        self.toggle_cd_action.toggled.connect(self.controller.setShowCountdown)
        self.menu.addAction(self.toggle_cd_action)

        self.snooze_action = QAction("推迟 5 分钟 (Snooze 5m)", self.menu)
        self.snooze_action.triggered.connect(self.controller.snoozeFiveMinutes)
        self.menu.addAction(self.snooze_action)

        self.menu.addSeparator()

        self.instant_lock_action = QAction("立马锁屏 (点击可退出)", self.menu)
        self.instant_lock_action.triggered.connect(self.controller.lockInstantNow)
        self.menu.addAction(self.instant_lock_action)

        self.lock_now_action = QAction("立即开始强制休息 (Lock Now)", self.menu)
        self.lock_now_action.triggered.connect(self.controller.lockNow)
        self.menu.addAction(self.lock_now_action)

        self.pause_action = QAction("暂停计时 (Pause)", self.menu)
        self.pause_action.triggered.connect(self.controller.togglePause)
        self.menu.addAction(self.pause_action)

        self.reset_action = QAction("重置锁屏倒计时 (Reset)", self.menu)
        self.reset_action.triggered.connect(self.controller.resetFocus)
        self.menu.addAction(self.reset_action)

        self.menu.addSeparator()
        self.quit_action = QAction("退出 (Quit)", self.menu)
        self.quit_action.triggered.connect(self._on_quit_requested)
        self.menu.addAction(self.quit_action)

        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self._on_activated)
        self.tray.show()
        self.update_status()

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.controller.showControlPanel()
        elif reason == QSystemTrayIcon.ActivationReason.Context:
            self.update_status()

    def _on_quit_requested(self) -> None:
        if not self.controller.locked:
            self.app.quit()

    def update_status(self) -> None:
        if self.tray is None:
            return
        summary = self.controller.traySummary
        self.status_action.setText(summary)
        self.tray.setToolTip(f"Aqua Lumbar Lock\n{summary}")

        if self.toggle_cd_action.isChecked() != self.controller.showCountdown:
            self.toggle_cd_action.blockSignals(True)
            self.toggle_cd_action.setChecked(self.controller.showCountdown)
            self.toggle_cd_action.blockSignals(False)

        is_locked = self.controller.locked
        self.snooze_action.setEnabled(not is_locked)
        self.instant_lock_action.setEnabled(not is_locked)
        self.lock_now_action.setEnabled(not is_locked)
        self.pause_action.setEnabled(not is_locked)
        self.reset_action.setEnabled(not is_locked)
        self.quit_action.setEnabled(not is_locked)
        self.pause_action.setText(
            "继续专注计时 (Resume)"
            if self.controller.paused
            else "暂停专注计时 (Pause)"
        )
