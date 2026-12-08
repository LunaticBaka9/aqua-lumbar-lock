import QtQuick
import QtQuick.Window

Window {
    id: root
    required property var targetScreen

    visible: false
    color: controller.multiMonitorAquarium ? "#001433" : "#003399"
    flags: Qt.platform.os === "windows"
        ? (Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        : (Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.BypassWindowManagerHint)
    x: targetScreen ? targetScreen.geometry.x : 0
    y: targetScreen ? targetScreen.geometry.y : 0
    width: targetScreen ? targetScreen.geometry.width : 1280
    height: targetScreen ? targetScreen.geometry.height : 720

    onClosing: function(close) {
        if (controller.locked) {
            close.accepted = false
        }
    }

    onActiveChanged: {
        if (!active && controller.locked && visible) {
            raise()
            requestActivate()
            content.forceActiveFocus()
        }
    }

    onVisibleChanged: {
        if (visible && controller.locked) {
            raise()
            requestActivate()
            content.forceActiveFocus()
        }
    }

    Component.onDestruction: {
        content.stopMedia()
    }

    SecondaryLockContent {
        id: content
        anchors.fill: parent
        hostWindow: root
    }
}
