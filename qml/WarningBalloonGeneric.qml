import QtQuick
import QtQuick.Window

Window {
    id: balloon
    required property var targetScreen

    visible: controller.warningVisible
    color: "transparent"
    flags: Qt.FramelessWindowHint | Qt.ToolTip | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus
    width: 392
    height: 158
    x: targetScreen ? (targetScreen.availableGeometry.x + targetScreen.availableGeometry.width - width - 22) : 200
    y: targetScreen ? (targetScreen.availableGeometry.y + targetScreen.availableGeometry.height - height - 56) : 200

    WarningBalloonContent {}
}
