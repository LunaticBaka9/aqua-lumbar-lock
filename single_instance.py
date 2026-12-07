"""Single-instance guard using QLockFile + QLocalServer + QLocalSocket."""

from __future__ import annotations

import getpass
import logging
import os
import re
import sys
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QDir, QLockFile, QObject, QStandardPaths, Slot
from PySide6.QtNetwork import QLocalServer, QLocalSocket

logger = logging.getLogger("aqua-lumbar-lock")

CMD_SHOW_PANEL = "SHOW_PANEL"
CMD_LOCK_NOW = "LOCK_NOW"
CMD_INSTANT_LOCK = "INSTANT_LOCK"


def _default_server_name() -> str:
    if hasattr(os, "getuid"):
        ident = str(os.getuid())
    else:
        ident = re.sub(r"[^A-Za-z0-9_-]", "_", getpass.getuser() or "user")
    return f"aqua-lumbar-lock-instance-{ident}"


def _default_lock_path(server_name: str) -> Path:
    if sys.platform.startswith("linux"):
        runtime_dir = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.RuntimeLocation
        ) or os.environ.get("XDG_RUNTIME_DIR", "")
        if (
            runtime_dir
            and os.path.isdir(runtime_dir)
            and os.access(runtime_dir, os.W_OK)
        ):
            return Path(runtime_dir) / f"{server_name}.lock"

    temp_dir = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.TempLocation
    )
    base_dir = Path(temp_dir) if temp_dir else Path(QDir.tempPath())
    base_dir.mkdir(parents=True, exist_ok=True)
    return base_dir / f"{server_name}.lock"


class SingleInstanceGuard(QObject):
    """Enforces single running instance and wakes up the active instance."""

    def __init__(
        self,
        *,
        server_name: str | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.server_name = server_name or _default_server_name()
        self.lock_path = _default_lock_path(self.server_name)
        self._lock_file = QLockFile(str(self.lock_path))
        self._lock_file.setStaleLockTime(0)
        self._server: QLocalServer | None = None

        self._on_show_panel: Callable[[], None] | None = None
        self._on_lock_now: Callable[[], None] | None = None
        self._on_instant_lock: Callable[[], None] | None = None

    def set_handlers(
        self,
        *,
        on_show_panel: Callable[[], None] | None = None,
        on_lock_now: Callable[[], None] | None = None,
        on_instant_lock: Callable[[], None] | None = None,
    ) -> None:
        self._on_show_panel = on_show_panel
        self._on_lock_now = on_lock_now
        self._on_instant_lock = on_instant_lock

    def try_acquire(
        self,
        *,
        command_if_running: str = CMD_SHOW_PANEL,
        on_show_panel: Callable[[], None] | None = None,
        on_lock_now: Callable[[], None] | None = None,
        on_instant_lock: Callable[[], None] | None = None,
    ) -> bool:
        """Acquire primary lock or notify existing instance and return False."""
        if not self._lock_file.tryLock(100):
            self._notify_existing_instance(command_if_running)
            return False

        self.set_handlers(
            on_show_panel=on_show_panel,
            on_lock_now=on_lock_now,
            on_instant_lock=on_instant_lock,
        )

        QLocalServer.removeServer(self.server_name)
        server = QLocalServer(self)
        server.newConnection.connect(self._handle_new_connection)
        if not server.listen(self.server_name):
            logger.warning(
                "QLocalServer failed to listen on %s: %s",
                self.server_name,
                server.errorString(),
            )
        self._server = server
        return True

    def _notify_existing_instance(self, command: str) -> None:
        socket = QLocalSocket(self)
        socket.connectToServer(self.server_name)
        if socket.waitForConnected(1000):
            socket.write(f"{command}\n".encode())
            socket.flush()
            socket.waitForBytesWritten(1000)
            socket.disconnectFromServer()
        else:
            logger.warning(
                "Existing instance lock held, but failed to connect to %s: %s",
                self.server_name,
                socket.errorString(),
            )
        socket.deleteLater()

    @Slot()
    def _handle_new_connection(self) -> None:
        if self._server is None:
            return
        while self._server.hasPendingConnections():
            socket = self._server.nextPendingConnection()
            if socket is None:
                continue
            if socket.bytesAvailable() == 0:
                socket.waitForReadyRead(200)
            raw = bytes(socket.readAll()).decode("utf-8", errors="ignore").strip()
            socket.disconnectFromServer()
            socket.deleteLater()
            self._dispatch_command(raw)

    def _dispatch_command(self, cmd: str) -> None:
        if cmd == CMD_LOCK_NOW and self._on_lock_now is not None:
            self._on_lock_now()
        elif cmd == CMD_INSTANT_LOCK and self._on_instant_lock is not None:
            self._on_instant_lock()
        elif self._on_show_panel is not None:
            self._on_show_panel()

    @Slot()
    def release(self) -> None:
        if self._server is not None:
            self._server.close()
            self._server = None
        if self._lock_file.isLocked():
            self._lock_file.unlock()
