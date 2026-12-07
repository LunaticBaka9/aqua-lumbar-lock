"""Video background player backed by QMediaPlayer + QVideoSink + QQuickPaintedItem."""

from __future__ import annotations

from PySide6.QtCore import Property, QRectF, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtMultimedia import QMediaPlayer, QVideoFrame, QVideoSink
from PySide6.QtQuick import QQuickPaintedItem


class AquariumVideoPlayer(QQuickPaintedItem):
    """Renders looping video via QVideoSink onto a QQuickPaintedItem.

    Avoids QML VideoOutput / QRhi hardware texture stalls and null-window bugs
    on Wayland layer-shell surfaces.
    """

    sourceChanged = Signal()
    activeChanged = Signal()
    videoError = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setOpaquePainting(True)

        self._source = ""
        self._active = False
        self._current_image: QImage | None = None

        self._sink = QVideoSink(self)
        self._sink.videoFrameChanged.connect(self._on_video_frame)

        self._player = QMediaPlayer(self)
        self._player.setVideoOutput(self._sink)
        self._player.setLoops(QMediaPlayer.Loops.Infinite)
        self._player.mediaStatusChanged.connect(self._on_media_status_changed)
        self._player.errorOccurred.connect(self._on_error)

        self.visibleChanged.connect(self._sync_playback)

    @Property(str, notify=sourceChanged)
    def source(self) -> str:
        return self._source

    @source.setter
    def source(self, value: str) -> None:
        if value != self._source:
            self._source = value
            self.sourceChanged.emit()
            self._sync_playback()

    @Property(bool, notify=activeChanged)
    def active(self) -> bool:
        return self._active

    @active.setter
    def active(self, value: bool) -> None:
        val = bool(value)
        if val != self._active:
            self._active = val
            self.activeChanged.emit()
            self._sync_playback()

    @Slot()
    def stop(self) -> None:
        self._player.stop()
        self._player.setSource(QUrl())
        self._current_image = None
        self.update()

    def _sync_playback(self) -> None:
        should_run = self._active and self.isVisible() and bool(self._source)
        if not should_run:
            if self._player.playbackState() != QMediaPlayer.PlaybackState.StoppedState:
                self._player.stop()
            if not self._active and not self._player.source().isEmpty():
                self._player.setSource(QUrl())
                self._current_image = None
            return

        target_url = QUrl(self._source)
        if self._player.source() != target_url:
            self._player.setSource(target_url)

        if self._player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
            self._player.play()

    def _on_media_status_changed(self, status: QMediaPlayer.MediaStatus) -> None:
        if status == QMediaPlayer.MediaStatus.InvalidMedia:
            self.videoError.emit("Invalid or unsupported media stream")
            return

        if not (self._active and self.isVisible()):
            return

        if status == QMediaPlayer.MediaStatus.LoadedMedia:
            if self._player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
                self._player.play()
        elif status == QMediaPlayer.MediaStatus.EndOfMedia:
            # Extra loop safeguard in case backend pauses at EOF
            self._player.setPosition(0)
            self._player.play()

    def _on_error(self, error: QMediaPlayer.Error, error_string: str) -> None:
        self.videoError.emit(error_string or str(error))

    def _on_video_frame(self, frame: QVideoFrame) -> None:
        if not (self._active and self.isVisible()) or not frame.isValid():
            return
        img = frame.toImage()
        if not img.isNull():
            self._current_image = img
            self.update()

    def paint(self, painter: QPainter) -> None:
        w = float(self.width())
        h = float(self.height())
        if w <= 1 or h <= 1:
            return

        img = self._current_image
        if img is None or img.isNull():
            painter.fillRect(QRectF(0, 0, w, h), QColor("#001433"))
            return

        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        iw = float(img.width())
        ih = float(img.height())
        if iw <= 0 or ih <= 0:
            return

        # Center-crop (PreserveAspectCrop) to fill screen cleanly without distortion
        scale = max(w / iw, h / ih)
        src_w = w / scale
        src_h = h / scale
        src_x = (iw - src_w) * 0.5
        src_y = (ih - src_h) * 0.5
        painter.drawImage(QRectF(0, 0, w, h), img, QRectF(src_x, src_y, src_w, src_h))
