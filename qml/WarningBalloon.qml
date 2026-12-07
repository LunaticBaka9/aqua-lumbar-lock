import QtQuick
import QtQuick.Window
import org.kde.layershell 1.0 as LayerShell

Window {
    id: balloon
    required property var targetScreen

    visible: controller.warningVisible
    color: "transparent"
    flags: Qt.FramelessWindowHint | Qt.ToolTip
    width: 392
    height: 158

    LayerShell.Window.screen: targetScreen
    LayerShell.Window.layer: LayerShell.Window.LayerOverlay
    LayerShell.Window.anchors: LayerShell.Window.AnchorBottom | LayerShell.Window.AnchorRight
    LayerShell.Window.margins.bottom: 56
    LayerShell.Window.margins.right: 22
    LayerShell.Window.keyboardInteractivity: LayerShell.Window.KeyboardInteractivityNone
    LayerShell.Window.activateOnShow: false
    LayerShell.Window.scope: "aqua-lumbar-warning-balloon"

    WarningBalloonContent {}
}
