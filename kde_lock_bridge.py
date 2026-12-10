"""Bidirectional KDE Plasma 6 / FreeDesktop ScreenSaver D-Bus integration.

Provides:
1. System lock monitoring (`ActiveChanged` signal + initial `GetActive` query)
   so Pomodoro countdowns automatically pause while the desktop session is locked.
2. ScreenSaver inhibition (`Inhibit` / `UnInhibit` with cookie tracking + exit
   cleanup) so KDE does not lock over Aqua Lumbar Lock while a break is active.

Gracefully degrades to a silent no-op on non-Linux platforms or when session
D-Bus / ScreenSaver services are unavailable.
"""

from __future__ import annotations

import atexit
import logging
import sys

from PySide6.QtCore import Q_ARG, SLOT, QMetaObject, QObject, Qt, Signal, Slot

logger = logging.getLogger("aqua-lumbar-lock")

# Priority order: standard FreeDesktop ScreenSaver (Plasma 6 kscreenlocker), then KDE aliases.
_SCREENSAVER_ENDPOINTS: tuple[tuple[str, str, str], ...] = (
    (
        "org.freedesktop.ScreenSaver",
        "/org/freedesktop/ScreenSaver",
        "org.freedesktop.ScreenSaver",
    ),
    (
        "org.freedesktop.ScreenSaver",
        "/ScreenSaver",
        "org.freedesktop.ScreenSaver",
    ),
    (
        "org.kde.screensaver",
        "/ScreenSaver",
        "org.freedesktop.ScreenSaver",
    ),
    (
        "org.kde.screensaver",
        "/ScreenSaver",
        "org.kde.screensaver",
    ),
)

_DBUS_TIMEOUT_MS = 1500


class KdeScreenSaverBridge(QObject):
    """Manages D-Bus ActiveChanged monitoring and Inhibit/UnInhibit cookies."""

    activeChanged = Signal(bool)

    def __init__(self, parent: QObject | None = None, *, enabled: bool = True) -> None:
        super().__init__(parent)
        self._available = False
        self._system_locked = False
        self._inhibit_cookie: int | None = None
        self._endpoint: tuple[str, str, str] | None = None
        self._bus = None
        self._interface = None
        self._qtdbus = None
        self._connected_signals: list[tuple[str, str, str]] = []
        self._atexit_registered = False

        if not enabled:
            return
        self._init_dbus()

    @property
    def available(self) -> bool:
        return self._available

    @property
    def system_locked(self) -> bool:
        return self._system_locked

    @property
    def inhibited(self) -> bool:
        return self._inhibit_cookie is not None

    @property
    def active_service(self) -> str:
        return self._endpoint[0] if self._endpoint is not None else ""

    def _init_dbus(self) -> None:
        if not sys.platform.startswith("linux"):
            logger.debug(
                "ScreenSaver D-Bus bridge disabled on non-Linux platform (%s).",
                sys.platform,
            )
            return

        try:
            from PySide6 import QtDBus
        except ImportError as exc:
            logger.info(
                "PySide6.QtDBus unavailable (%s); using no-op lock bridge.", exc
            )
            return

        self._qtdbus = QtDBus
        bus = QtDBus.QDBusConnection.sessionBus()
        if not bus.isConnected():
            logger.info(
                "Session D-Bus is not connected; ScreenSaver integration disabled."
            )
            return

        self._bus = bus
        selected_iface = None
        selected_ep: tuple[str, str, str] | None = None
        for service, path, iface_name in _SCREENSAVER_ENDPOINTS:
            iface = QtDBus.QDBusInterface(service, path, iface_name, bus, self)
            if iface.isValid():
                iface.setTimeout(_DBUS_TIMEOUT_MS)
                selected_iface = iface
                selected_ep = (service, path, iface_name)
                break
            iface.deleteLater()

        if selected_iface is None or selected_ep is None:
            logger.info(
                "No active ScreenSaver D-Bus service found "
                "(org.freedesktop.ScreenSaver / org.kde.screensaver); running in no-op mode."
            )
            return

        self._interface = selected_iface
        self._endpoint = selected_ep
        self._available = True

        # Subscribe to ActiveChanged on the primary endpoint and KDE alias if distinct.
        sub_targets = [selected_ep]
        kde_alias = (
            "org.kde.screensaver",
            "/ScreenSaver",
            "org.freedesktop.ScreenSaver",
        )
        if kde_alias != selected_ep:
            sub_targets.append(kde_alias)

        for service, path, iface_name in sub_targets:
            ok = bus.connect(
                service,
                path,
                iface_name,
                "ActiveChanged",
                self,
                SLOT("_on_dbus_active_changed(bool)"),
            )
            if ok:
                self._connected_signals.append((service, path, iface_name))

        # Query initial lock state so starting while already locked pauses cleanly.
        self._system_locked = self.query_active()
        logger.info(
            "ScreenSaver D-Bus bridge connected (%s %s, initial_locked=%s).",
            selected_ep[0],
            selected_ep[1],
            self._system_locked,
        )

    def query_active(self) -> bool:
        """Query current desktop screen-lock status via GetActive()."""
        if not self._available or self._interface is None or self._qtdbus is None:
            return False
        try:
            reply = self._interface.call(self._qtdbus.QDBus.CallMode.Block, "GetActive")
            if (
                reply.type() == self._qtdbus.QDBusMessage.MessageType.ReplyMessage
                and reply.arguments()
            ):
                return bool(reply.arguments()[0])
        except RuntimeError as exc:
            logger.warning("ScreenSaver GetActive failed: %s", exc)
        return False

    def sync_active(self) -> bool:
        """Re-query desktop lock status and synchronize internal state if changed."""
        if not self._available:
            return self._system_locked
        state = self.query_active()
        if state != self._system_locked:
            self._system_locked = state
            logger.info(
                "Synchronized ScreenSaver state on desktop interaction: %s",
                "LOCKED" if state else "UNLOCKED",
            )
            self.activeChanged.emit(state)
        return self._system_locked

    @Slot(bool)
    def _on_dbus_active_changed(self, active: bool) -> None:
        state = bool(active)
        if state == self._system_locked:
            return
        self._system_locked = state
        logger.info(
            "System ScreenSaver state changed: %s",
            "LOCKED" if state else "UNLOCKED",
        )
        self.activeChanged.emit(state)

    def inhibit(self, app_name: str, reason: str) -> bool:
        """Register a ScreenSaver inhibition cookie while Pomodoro lock is active."""
        if not self._available or self._interface is None or self._qtdbus is None:
            return False
        if self._inhibit_cookie is not None:
            return True

        try:
            reply = self._interface.call(
                self._qtdbus.QDBus.CallMode.Block,
                "Inhibit",
                str(app_name),
                str(reason),
            )
            if (
                reply.type() == self._qtdbus.QDBusMessage.MessageType.ReplyMessage
                and reply.arguments()
            ):
                cookie = int(reply.arguments()[0])
                self._inhibit_cookie = cookie
                if not self._atexit_registered:
                    atexit.register(self.uninhibit)
                    self._atexit_registered = True
                logger.info(
                    "Acquired ScreenSaver inhibition (service=%s, cookie=%d, reason=%s).",
                    self.active_service,
                    cookie,
                    reason,
                )
                return True
            logger.warning(
                "ScreenSaver Inhibit returned error: %s", reply.errorMessage()
            )
        except (RuntimeError, ValueError, TypeError) as exc:
            logger.warning("ScreenSaver Inhibit failed: %s", exc)
        return False

    def uninhibit(self) -> bool:
        """Release the active ScreenSaver inhibition cookie if held."""
        cookie = self._inhibit_cookie
        if cookie is None:
            return False
        self._inhibit_cookie = None

        if not self._available or self._interface is None or self._qtdbus is None:
            return False

        try:
            # PySide6 marshals plain Python int as D-Bus 'i' (int32), whereas
            # org.freedesktop.ScreenSaver.UnInhibit requires 'u' (uint32).
            # Invoking the introspected QMetaObject slot with Q_ARG("uint", ...)
            # transmits the exact 'u' signature on the same D-Bus connection.
            invoked = QMetaObject.invokeMethod(
                self._interface,
                "UnInhibit",
                Qt.ConnectionType.DirectConnection,
                Q_ARG("uint", cookie),
            )
            if invoked:
                logger.info(
                    "Released ScreenSaver inhibition (service=%s, cookie=%d).",
                    self.active_service,
                    cookie,
                )
                return True

            reply = self._interface.call(
                self._qtdbus.QDBus.CallMode.Block,
                "UnInhibit",
                cookie,
            )
            if reply.type() == self._qtdbus.QDBusMessage.MessageType.ErrorMessage:
                logger.warning(
                    "ScreenSaver UnInhibit(cookie=%d) returned error: %s",
                    cookie,
                    reply.errorMessage(),
                )
                return False
            logger.info(
                "Released ScreenSaver inhibition (service=%s, cookie=%d).",
                self.active_service,
                cookie,
            )
            return True
        except RuntimeError as exc:
            logger.warning("ScreenSaver UnInhibit(cookie=%d) failed: %s", cookie, exc)
            return False

    def shutdown(self) -> None:
        """Release any held inhibition and disconnect D-Bus signals."""
        self.uninhibit()
        if self._bus is not None:
            for service, path, iface_name in self._connected_signals:
                try:
                    self._bus.disconnect(
                        service,
                        path,
                        iface_name,
                        "ActiveChanged",
                        self,
                        SLOT("_on_dbus_active_changed(bool)"),
                    )
                except RuntimeError:
                    pass
            self._connected_signals.clear()
