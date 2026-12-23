import QtQuick
import QtQuick.Window
import org.kde.layershell 1.0 as LayerShell

Window {
    id: root
    required property var targetScreen
    property int screenIndex: 0

    visible: false
    color: "#001433"
    flags: Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
    width: targetScreen ? targetScreen.size.width : 1280
    height: targetScreen ? targetScreen.size.height : 800

    LayerShell.Window.screen: targetScreen
    LayerShell.Window.layer: LayerShell.Window.LayerOverlay
    LayerShell.Window.anchors: LayerShell.Window.AnchorTop | LayerShell.Window.AnchorBottom | LayerShell.Window.AnchorLeft | LayerShell.Window.AnchorRight
    LayerShell.Window.exclusionZone: -1
    LayerShell.Window.keyboardInteractivity: LayerShell.Window.KeyboardInteractivityExclusive
    LayerShell.Window.activateOnShow: true
    LayerShell.Window.scope: "aqua-lumbar-lock-primary"

    onClosing: function(close) {
        if (controller.locked) {
            close.accepted = false
        }
    }

    onActiveChanged: {
        if (!active && controller.locked && visible) {
            requestActivate()
            content.forceActiveFocus()
        }
    }

    onVisibleChanged: {
        if (visible && controller.locked) {
            requestActivate()
            content.forceActiveFocus()
        }
    }

    Component.onDestruction: {
        content.stopMedia()
    }

    PrimaryLockContent {
        id: content
        anchors.fill: parent
        hostWindow: root
    }
}
