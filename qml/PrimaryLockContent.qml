import QtQuick
import AquaLumbar 1.0

FocusScope {
    id: keyGuard
    required property var hostWindow

    property bool videoFailed: false
    property bool view3DFailed: false
    property bool hudVisible: false
    property bool hudAutoRestoredForUnlock: false
    property bool tipShownByMouse: false
    property real lastMouseX: -1
    property real lastMouseY: -1

    readonly property bool useVideoLayer: controller.resolvedBackgroundMode === "video" && !videoFailed
    readonly property bool useAquarium3DLayer: controller.resolvedBackgroundMode === "aquarium" && !view3DFailed
    readonly property bool useMaze3DLayer: controller.resolvedBackgroundMode === "maze" && !view3DFailed
    readonly property bool usePipes3DLayer: controller.resolvedBackgroundMode === "pipes" && !view3DFailed
    readonly property bool useRetro3DLayer: controller.resolvedBackgroundMode === "retro3d" && !view3DFailed
    readonly property rect screenGeometry: (hostWindow && hostWindow.targetScreen)
        ? hostWindow.targetScreen.geometry
        : Qt.rect(0, 0, Math.max(1, width), Math.max(1, height))
    readonly property real screenDevicePixelRatio: (hostWindow && hostWindow.targetScreen && hostWindow.targetScreen.devicePixelRatio > 0)
        ? hostWindow.targetScreen.devicePixelRatio
        : ((hostWindow && hostWindow.devicePixelRatio > 0) ? hostWindow.devicePixelRatio : 1.0)

    focus: true
    Component.onCompleted: forceActiveFocus()

    Keys.onPressed: function(event) {
        if (event.key === Qt.Key_H || event.key === Qt.Key_Tab) {
            keyGuard.hudVisible = !keyGuard.hudVisible
        } else if (event.key === Qt.Key_F7) {
            controller.triggerDebugF7()
        } else if (event.key === Qt.Key_F8) {
            controller.triggerDebugF8()
        } else if (event.key === Qt.Key_F9) {
            controller.triggerDebugF9()
        } else if (event.key === Qt.Key_F10) {
            if (event.modifiers & Qt.ShiftModifier) {
                controller.triggerDebugShiftF10()
            } else {
                controller.triggerDebugF10()
            }
        }
        event.accepted = true
    }
    Keys.onReleased: function(event) {
        event.accepted = true
    }

    Connections {
        target: controller
        function onStateChanged() {
            if (!controller.locked) {
                keyGuard.hudVisible = false
                keyGuard.hudAutoRestoredForUnlock = false
                keyGuard.tipShownByMouse = false
                keyGuard.lastMouseX = -1
                keyGuard.lastMouseY = -1
                tipAutoHideTimer.stop()
                keyGuard.videoFailed = false
                keyGuard.view3DFailed = false
            } else if (controller.breakReadyToUnlock && !keyGuard.hudAutoRestoredForUnlock) {
                keyGuard.hudVisible = true
                keyGuard.hudAutoRestoredForUnlock = true
            }
        }
    }

    // Auto-fade bottom-left tips pill 30s after the last mouse movement
    Timer {
        id: tipAutoHideTimer
        interval: 30000
        repeat: false
        onTriggered: {
            keyGuard.tipShownByMouse = false
        }
    }

    // Passive full-screen pointer watcher: reveals bottom-left tips only when mouse actually moves
    HoverHandler {
        id: globalMouseWatcher
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        onPointChanged: {
            var px = point.position.x
            var py = point.position.y
            if (keyGuard.lastMouseX < 0) {
                keyGuard.lastMouseX = px
                keyGuard.lastMouseY = py
                return
            }
            var dx = px - keyGuard.lastMouseX
            var dy = py - keyGuard.lastMouseY
            if (dx * dx + dy * dy >= 9.0) {
                keyGuard.lastMouseX = px
                keyGuard.lastMouseY = py
                keyGuard.tipShownByMouse = true
                tipAutoHideTimer.restart()
            }
        }
    }

    function stopMedia() {
        if (typeof videoPlayer !== "undefined" && videoPlayer !== null) {
            videoPlayer.stop()
        }
        if (typeof aquarium3DLoader !== "undefined" && aquarium3DLoader !== null) {
            aquarium3DLoader.source = ""
        }
        if (typeof maze3DLoader !== "undefined" && maze3DLoader !== null) {
            maze3DLoader.source = ""
        }
        if (typeof pipes3DLoader !== "undefined" && pipes3DLoader !== null) {
            pipes3DLoader.source = ""
        }
        if (typeof retro3DLoader !== "undefined" && retro3DLoader !== null) {
            retro3DLoader.source = ""
        }
    }

    // Deep-ocean backdrop (prevents black flash while async 3D or video initializes)
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.00; color: "#083A6E" }
            GradientStop { position: 0.28; color: "#042754" }
            GradientStop { position: 0.68; color: "#02183A" }
            GradientStop { position: 1.00; color: "#010D22" }
        }
    }

    // Video layer when aquarium.mp4 is active and valid (QVideoSink -> QQuickPaintedItem)
    AquariumVideoPlayer {
        id: videoPlayer
        anchors.fill: parent
        visible: keyGuard.useVideoLayer
        source: (controller.locked && keyGuard.useVideoLayer) ? controller.videoUrl : ""
        active: keyGuard.hostWindow.visible && controller.locked && keyGuard.useVideoLayer
        onVideoError: function(errorString) {
            keyGuard.videoFailed = true
            controller.reportVideoError(errorString)
        }
    }

    // Lazy-loaded Qt Quick 3D real-time aquarium layer (Marine Aquarium 3)
    Loader {
        id: aquarium3DLoader
        anchors.fill: parent
        asynchronous: true
        active: controller.locked && keyGuard.useAquarium3DLayer
        visible: active && status === Loader.Ready
        source: active ? "Aquarium3DView.qml" : ""
        onStatusChanged: {
            if (status === Loader.Error) {
                keyGuard.view3DFailed = true
                controller.report3DError("Failed to load Aquarium3DView.qml")
            }
        }
    }

    Connections {
        target: aquarium3DLoader.item
        ignoreUnknownSignals: true
        function onRenderError(errorString) {
            keyGuard.view3DFailed = true
            controller.report3DError(errorString)
        }
    }

    Binding {
        target: aquarium3DLoader.item
        property: "screenGeometry"
        value: keyGuard.screenGeometry
        when: aquarium3DLoader.status === Loader.Ready && aquarium3DLoader.item !== null
    }

    Binding {
        target: aquarium3DLoader.item
        property: "screenDevicePixelRatio"
        value: keyGuard.screenDevicePixelRatio
        when: aquarium3DLoader.status === Loader.Ready && aquarium3DLoader.item !== null
    }

    // Lazy-loaded Qt Quick 3D classic Windows 95/98/XP 3D Maze layer
    Loader {
        id: maze3DLoader
        anchors.fill: parent
        asynchronous: true
        active: controller.locked && keyGuard.useMaze3DLayer
        visible: active && status === Loader.Ready
        source: active ? "Maze3DView.qml" : ""
        onLoaded: {
            if (item !== null) {
                item.screenIndex = (hostWindow && hostWindow.screenIndex !== undefined) ? hostWindow.screenIndex : 0
                item.screenGeometry = keyGuard.screenGeometry
                item.screenDevicePixelRatio = keyGuard.screenDevicePixelRatio
            }
        }
        onStatusChanged: {
            if (status === Loader.Error) {
                keyGuard.view3DFailed = true
                controller.report3DError("Failed to load Maze3DView.qml")
            }
        }
    }

    Connections {
        target: maze3DLoader.item
        ignoreUnknownSignals: true
        function onRenderError(errorString) {
            keyGuard.view3DFailed = true
            controller.report3DError(errorString)
        }
    }

    Binding {
        target: maze3DLoader.item
        property: "screenGeometry"
        value: keyGuard.screenGeometry
        when: maze3DLoader.status === Loader.Ready && maze3DLoader.item !== null
    }

    Binding {
        target: maze3DLoader.item
        property: "screenDevicePixelRatio"
        value: keyGuard.screenDevicePixelRatio
        when: maze3DLoader.status === Loader.Ready && maze3DLoader.item !== null
    }

    // Lazy-loaded Qt Quick 3D classic Windows 95/98/XP 3D Pipes layer
    Loader {
        id: pipes3DLoader
        anchors.fill: parent
        asynchronous: true
        active: controller.locked && keyGuard.usePipes3DLayer
        visible: active && status === Loader.Ready
        source: active ? "Pipes3DView.qml" : ""
        onLoaded: {
            if (item !== null) {
                item.screenGeometry = keyGuard.screenGeometry
                item.screenDevicePixelRatio = keyGuard.screenDevicePixelRatio
            }
        }
        onStatusChanged: {
            if (status === Loader.Error) {
                keyGuard.view3DFailed = true
                controller.report3DError("Failed to load Pipes3DView.qml")
            }
        }
    }

    Connections {
        target: pipes3DLoader.item
        ignoreUnknownSignals: true
        function onRenderError(errorString) {
            keyGuard.view3DFailed = true
            controller.report3DError(errorString)
        }
    }

    Binding {
        target: pipes3DLoader.item
        property: "screenGeometry"
        value: keyGuard.screenGeometry
        when: pipes3DLoader.status === Loader.Ready && pipes3DLoader.item !== null
    }

    Binding {
        target: pipes3DLoader.item
        property: "screenDevicePixelRatio"
        value: keyGuard.screenDevicePixelRatio
        when: pipes3DLoader.status === Loader.Ready && pipes3DLoader.item !== null
    }

    // Lazy-loaded Qt Quick 3D classic Windows 95/98/XP Retro 3D Extruded Logo layer (slot 0 = primary)
    Loader {
        id: retro3DLoader
        anchors.fill: parent
        asynchronous: true
        active: controller.locked && keyGuard.useRetro3DLayer
        visible: active && status === Loader.Ready
        source: active ? "Retro3DView.qml" : ""
        onLoaded: {
            if (item !== null) {
                item.isPrimaryScreen = true
                item.screenGeometry = keyGuard.screenGeometry
                item.screenDevicePixelRatio = keyGuard.screenDevicePixelRatio
            }
        }
        onStatusChanged: {
            if (status === Loader.Error) {
                keyGuard.view3DFailed = true
                controller.report3DError("Failed to load Retro3DView.qml")
            }
        }
    }

    Connections {
        target: retro3DLoader.item
        ignoreUnknownSignals: true
        function onRenderError(errorString) {
            keyGuard.view3DFailed = true
            controller.report3DError(errorString)
        }
    }

    Binding {
        target: retro3DLoader.item
        property: "screenGeometry"
        value: keyGuard.screenGeometry
        when: retro3DLoader.status === Loader.Ready && retro3DLoader.item !== null
    }

    Binding {
        target: retro3DLoader.item
        property: "screenDevicePixelRatio"
        value: keyGuard.screenDevicePixelRatio
        when: retro3DLoader.status === Loader.Ready && retro3DLoader.item !== null
    }

    // Brief unobtrusive corner status toast when switching 3D Maze pixel divisor (F8) or secondary floor (Shift+F10)
    Text {
        id: mazeToastText
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.topMargin: 28
        anchors.leftMargin: 34
        visible: keyGuard.useMaze3DLayer
            && typeof mazeManager !== "undefined"
            && mazeManager !== null
            && mazeManager.toastOpacity > 0.005
        opacity: (typeof mazeManager !== "undefined" && mazeManager !== null)
            ? mazeManager.toastOpacity
            : 0.0
        text: (typeof mazeManager !== "undefined" && mazeManager !== null)
            ? mazeManager.toastText
            : ""
        color: "#F0ECE0"
        font.family: "Consolas, DejaVu Sans Mono, monospace"
        font.pixelSize: 20
        font.bold: true
        font.letterSpacing: 1.0
        style: Text.Outline
        styleColor: "#141016"
    }

    // Brief unobtrusive corner status toast when switching Retro 3D logo (F9) / motion (F10) / VGA (F8)
    Text {
        id: retro3DToastText
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.topMargin: 28
        anchors.leftMargin: 34
        visible: keyGuard.useRetro3DLayer
            && typeof retro3dWorld !== "undefined"
            && retro3dWorld !== null
            && retro3dWorld.toastOpacity > 0.005
        opacity: (typeof retro3dWorld !== "undefined" && retro3dWorld !== null)
            ? retro3dWorld.toastOpacity
            : 0.0
        text: (typeof retro3dWorld !== "undefined" && retro3dWorld !== null)
            ? retro3dWorld.toastText
            : ""
        color: "#EAE6F2"
        font.family: "Consolas, DejaVu Sans Mono, monospace"
        font.pixelSize: 20
        font.bold: true
        font.letterSpacing: 1.0
        style: Text.Outline
        styleColor: "#141218"
    }

    // Brief retro monospace Evil Neuro meme glitch flash on primary screen (top-left, clear of XP HUD)
    Text {
        id: filteredFlashText
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.topMargin: 28
        anchors.leftMargin: 34
        visible: keyGuard.usePipes3DLayer
            && typeof pipesWorld !== "undefined"
            && pipesWorld !== null
            && pipesWorld.filteredFlashOpacity > 0.005
        opacity: (typeof pipesWorld !== "undefined" && pipesWorld !== null)
            ? pipesWorld.filteredFlashOpacity
            : 0.0
        text: (typeof pipesWorld !== "undefined" && pipesWorld !== null)
            ? pipesWorld.filteredFlashText
            : "Filtered."
        color: (typeof pipesWorld !== "undefined" && pipesWorld !== null && pipesWorld.filteredFlashIsWhite)
            ? "#F2E9EC"
            : "#D81834"
        font.family: "Consolas, DejaVu Sans Mono, monospace"
        font.pixelSize: 24
        font.bold: true
        font.letterSpacing: 1.6
        style: Text.Outline
        styleColor: "#1E0207"
    }

    // Synchronized dual-screen black transition curtain for Random screensaver rotation
    // Layered strictly ABOVE 3D screensaver views and BELOW XP HUD / clock plaque / tips pill
    Rectangle {
        id: randomTransitionCurtain
        anchors.fill: parent
        color: "#000000"
        opacity: controller.transitionOpacity
        visible: opacity > 0.001
    }

    // Click-anywhere exit layer in Instant Lock Mode
    MouseArea {
        anchors.fill: parent
        enabled: controller.instantMode
        cursorShape: controller.instantMode ? Qt.PointingHandCursor : Qt.ArrowCursor
        onClicked: {
            if (controller.instantMode) {
                controller.exitInstantLock()
            }
        }
    }

    // Retro LCD clock plaque overlay: hidden by default, shown on mouse movement, fades after 30s
    XpClockPlaque {
        id: videoClockPlaque
        opacity: keyGuard.tipShownByMouse ? 1.0 : 0.0
        visible: opacity > 0.005
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 42

        Behavior on opacity {
            NumberAnimation {
                duration: keyGuard.tipShownByMouse ? 220 : 850
                easing.type: Easing.InOutQuad
            }
        }
    }

    // Bottom-left floating XP tips pill: hidden by default, shown on mouse movement, fades after 30s
    Rectangle {
        id: bottomLeftPill
        readonly property bool pillShouldShow: (controller.instantMode || !keyGuard.hudVisible) && keyGuard.tipShownByMouse
        opacity: pillShouldShow ? 1.0 : 0.0
        visible: opacity > 0.005
        anchors.left: parent.left
        anchors.bottom: parent.bottom
        anchors.leftMargin: 28
        anchors.bottomMargin: 36
        width: instantTipRow.implicitWidth + 28
        height: 40
        radius: 6
        color: "#F2FFFFE1"
        border.color: "#4A4A4A"
        border.width: 1.5

        Behavior on opacity {
            NumberAnimation {
                duration: bottomLeftPill.pillShouldShow ? 220 : 850
                easing.type: Easing.InOutQuad
            }
        }

        Row {
            id: instantTipRow
            anchors.centerIn: parent
            spacing: 8

            Rectangle {
                width: 18
                height: 18
                radius: 9
                anchors.verticalCenter: parent.verticalCenter
                color: "#1B6EE0"
                border.color: "#0A3A8A"
                border.width: 1

                Text {
                    anchors.centerIn: parent
                    text: "i"
                    color: "#FFFFFF"
                    font.family: "Georgia, serif"
                    font.pixelSize: 12
                    font.bold: true
                }
            }

            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: controller.instantMode
                    ? (keyGuard.hudVisible
                        ? "立马锁屏模式 · 点击空白退出 · 右上角 × 或 H/Tab 隐藏浮窗"
                        : "立马锁屏模式 · 点击空白退出 · 双击此处或按 H/Tab 唤出浮窗")
                    : (controller.breakReadyToUnlock
                        ? "护腰休息已完成 · 双击此处或按 H/Tab 唤出面板解除锁屏"
                        : ("护腰休息中 · 剩余 " + controller.breakTimeText + " · 双击此处或按 H/Tab 唤出浮窗"))
                color: "#1A2540"
                font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
                font.pixelSize: 13
            }
        }

        MouseArea {
            anchors.fill: parent
            enabled: bottomLeftPill.pillShouldShow
            cursorShape: Qt.PointingHandCursor
            onClicked: function(mouse) {
                mouse.accepted = true
            }
            onDoubleClicked: {
                keyGuard.hudVisible = true
            }
        }
    }

    // =========================================================================
    // Right-Side Skeuomorphic Windows XP Luna Control & Posture Panel
    // =========================================================================
    Rectangle {
        id: xpHud
        visible: keyGuard.hudVisible
        width: 396
        height: titleBar.height + hudColumn.implicitHeight + 34
        anchors.top: parent.top
        anchors.right: parent.right
        anchors.topMargin: 26
        anchors.rightMargin: 26
        radius: 8
        color: "#ECE9D8"
        border.color: "#002B8A"
        border.width: 2

        // Absorb stray clicks on the HUD card so they don't fall through to instant-exit backdrop
        MouseArea {
            anchors.fill: parent
            onClicked: function(mouse) {
                mouse.accepted = true
            }
        }

        // Outer raised light bevel rim
        Rectangle {
            anchors.fill: parent
            anchors.margins: 2
            radius: 6
            color: "transparent"
            border.color: "#FFFFFF"
            border.width: 1
        }

        // Inner deep Luna frame outline
        Rectangle {
            anchors.fill: parent
            anchors.margins: 3
            radius: 5
            color: "transparent"
            border.color: "#7BA5EE"
            border.width: 1
        }

        // Classic XP Luna glossy multi-stop blue title bar
        Rectangle {
            id: titleBar
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.margins: 3
            height: 36
            radius: 6
            gradient: Gradient {
                GradientStop { position: 0.00; color: "#58A4FF" }
                GradientStop { position: 0.14; color: "#1B6FF3" }
                GradientStop { position: 0.45; color: "#0054E3" }
                GradientStop { position: 0.85; color: "#0041BA" }
                GradientStop { position: 1.00; color: "#002F91" }
            }

            // Specular highlight bar at very top of Luna caption
            Rectangle {
                anchors.top: parent.top
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.topMargin: 2
                anchors.leftMargin: 6
                anchors.rightMargin: 6
                height: 2
                radius: 1
                color: "#80C8FF"
                opacity: 0.75
            }

            // Flatten bottom corners of title bar
            Rectangle {
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                height: 7
                color: "#003AA8"
            }

            Row {
                anchors.verticalCenter: parent.verticalCenter
                anchors.left: parent.left
                anchors.leftMargin: 10
                spacing: 8

                // Mini 3D aquarium icon
                Rectangle {
                    width: 20
                    height: 20
                    radius: 4
                    anchors.verticalCenter: parent.verticalCenter
                    gradient: Gradient {
                        GradientStop { position: 0.0; color: "#36A8F5" }
                        GradientStop { position: 1.0; color: "#063C80" }
                    }
                    border.color: "#B4DCFF"
                    border.width: 1

                    Rectangle {
                        width: 9
                        height: 5
                        radius: 2.5
                        anchors.centerIn: parent
                        color: "#FF7824"
                    }
                }

                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: controller.instantMode
                        ? "Aqua Lumbar · 立马锁屏模式"
                        : (controller.breakReadyToUnlock
                            ? "Aqua Lumbar · 休息已完成，可解除锁屏"
                            : "Aqua Lumbar · 强制护腰休息")
                    color: "#FFFFFF"
                    font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
                    font.pixelSize: 13
                }
            }

            // Classic XP glossy 3D caption buttons
            Row {
                anchors.verticalCenter: parent.verticalCenter
                anchors.right: parent.right
                anchors.rightMargin: 8
                spacing: 4

                // Help / Mode indicator button
                Rectangle {
                    width: 21
                    height: 21
                    radius: 3
                    border.color: "#FFFFFF"
                    border.width: 1
                    opacity: 0.85
                    gradient: Gradient {
                        GradientStop { position: 0.0; color: "#60A3FF" }
                        GradientStop { position: 1.0; color: "#0042B8" }
                    }

                    Text {
                        anchors.centerIn: parent
                        text: "?"
                        color: "#FFFFFF"
                        font.family: "Tahoma, sans-serif"
                        font.pixelSize: 12
                        font.bold: true
                    }
                }

                // Red glossy XP close button: hides only this floating XP HUD card
                Rectangle {
                    width: 21
                    height: 21
                    radius: 3
                    border.color: closeCapMouse.containsMouse ? "#FFFFFF" : "#F8D7D2"
                    border.width: 1
                    opacity: 1.0
                    gradient: Gradient {
                        GradientStop {
                            position: 0.0
                            color: closeCapMouse.pressed
                                ? "#A52C1E"
                                : (closeCapMouse.containsMouse ? "#FF9A8A" : "#F37E6B")
                        }
                        GradientStop {
                            position: 0.5
                            color: closeCapMouse.containsMouse ? "#EB513A" : "#DC442E"
                        }
                        GradientStop { position: 1.0; color: "#A82414" }
                    }

                    Text {
                        anchors.centerIn: parent
                        text: "×"
                        color: "#FFFFFF"
                        font.pixelSize: 15
                        font.bold: true
                    }

                    MouseArea {
                        id: closeCapMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            keyGuard.hudVisible = false
                        }
                    }
                }
            }
        }

        Column {
            id: hudColumn
            anchors.top: titleBar.bottom
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.topMargin: 12
            anchors.leftMargin: 14
            anchors.rightMargin: 14
            spacing: 11

            // 1. Sunken 3D Bevel Countdown Panel (凹槽立体边框)
            Rectangle {
                width: parent.width
                height: 92
                radius: 3
                color: "#FFFFFF"
                // Outer sunken shadow (top/left dark, bottom/right bright)
                border.color: "#807C6D"
                border.width: 1

                // Bottom/Right bright highlight edge
                Rectangle {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    height: 1
                    color: "#FFFFFF"
                }
                Rectangle {
                    anchors.top: parent.top
                    anchors.bottom: parent.bottom
                    anchors.right: parent.right
                    width: 1
                    color: "#FFFFFF"
                }
                // Inner deep groove
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 1
                    color: "#FCFBF7"
                    border.color: "#ACA899"
                    border.width: 1
                }

                Column {
                    anchors.centerIn: parent
                    spacing: 2

                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: controller.instantMode
                            ? "即时锁屏展示中 · 点击即可解除"
                            : (controller.breakReadyToUnlock
                                ? "本次护腰休息已完成 · 请点击下方按钮解除锁屏"
                                : "距离本次强制护腰休息结束")
                        color: (controller.instantMode || controller.breakReadyToUnlock) ? "#0B6623" : "#49473E"
                        font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
                        font.pixelSize: 12
                    }

                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: controller.instantMode ? controller.clockTimeText : controller.breakTimeText
                        color: controller.breakReadyToUnlock ? "#0B6623" : "#003399"
                        font.family: "Consolas, DejaVu Sans Mono, monospace"
                        font.pixelSize: 38
                        font.bold: true
                        font.letterSpacing: 2.5
                    }
                }
            }

            // 2. Classic XP Skeuomorphic Sunken Progress Track
            Rectangle {
                visible: !controller.instantMode
                width: parent.width
                height: 20
                radius: 3
                color: "#F9F8F3"
                border.color: "#6E6E6E"
                border.width: 1

                // Inner sunken shadow
                Rectangle {
                    anchors.top: parent.top
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.margins: 1
                    height: 2
                    color: "#D3D0C4"
                }
                Rectangle {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    height: 1
                    color: "#FFFFFF"
                }

                Row {
                    anchors.fill: parent
                    anchors.margins: 3
                    spacing: 2

                    Repeater {
                        model: 24
                        Rectangle {
                            required property int index
                            property bool filled: (index / 24.0) < controller.breakProgress
                            width: Math.max(4, (parent.width - 23 * 2) / 24)
                            height: parent.height
                            radius: 1
                            gradient: Gradient {
                                GradientStop { position: 0.0; color: filled ? "#9BF58E" : "#EFECE2" }
                                GradientStop { position: 0.45; color: filled ? "#2EC92E" : "#E5E2D6" }
                                GradientStop { position: 1.0; color: filled ? "#1A8C1A" : "#DCD8CA" }
                            }
                            border.color: filled ? "#167A16" : "#CFCBB9"
                            border.width: 0.5
                        }
                    }
                }
            }

            // 3. Raised 3D XP Skeuomorphic Posture Guide GroupBox (凸起卡片区)
            Rectangle {
                width: parent.width
                height: postureList.implicitHeight + 34
                radius: 4
                color: "#F4F2E8"
                border.color: "#ACA899"
                border.width: 1

                // Top & left bright 3D raised bevel
                Rectangle {
                    anchors.top: parent.top
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.margins: 1
                    height: 1
                    color: "#FFFFFF"
                }
                Rectangle {
                    anchors.top: parent.top
                    anchors.left: parent.left
                    anchors.bottom: parent.bottom
                    anchors.margins: 1
                    width: 1
                    color: "#FFFFFF"
                }

                // XP GroupBox title chip
                Rectangle {
                    x: 10
                    y: -8
                    width: grpTitle.implicitWidth + 10
                    height: 16
                    color: "#ECE9D8"
                    radius: 2

                    Text {
                        id: grpTitle
                        anchors.centerIn: parent
                        text: "护腰舒展动作指南"
                        color: "#0046D5"
                        font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
                        font.pixelSize: 11
                    }
                }

                Column {
                    id: postureList
                    anchors.top: parent.top
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.topMargin: 14
                    anchors.leftMargin: 10
                    anchors.rightMargin: 10
                    spacing: 7

                    Repeater {
                        model: [
                            { num: "01", badge: "#1F9D55", text: "起身离开座椅，双脚与肩同宽站立" },
                            { num: "02", badge: "#E07B18", text: "双手叉腰缓缓后仰，保持 10 秒 × 3 组" },
                            { num: "03", badge: "#1C7ED6", text: "远眺 6 米外景物 20 秒，放松眼颈" }
                        ]

                        Rectangle {
                            id: tipCard
                            required property var modelData
                            width: parent.width
                            height: 30
                            radius: 3
                            gradient: Gradient {
                                GradientStop { position: 0.0; color: "#FFFFFF" }
                                GradientStop { position: 1.0; color: "#E8E4D3" }
                            }
                            border.color: "#C4BFAC"
                            border.width: 1

                            Row {
                                anchors.verticalCenter: parent.verticalCenter
                                anchors.left: parent.left
                                anchors.leftMargin: 7
                                spacing: 8

                                Rectangle {
                                    width: 24
                                    height: 18
                                    radius: 3
                                    color: tipCard.modelData.badge
                                    border.color: "#FFFFFF"
                                    border.width: 1
                                    anchors.verticalCenter: parent.verticalCenter

                                    Text {
                                        anchors.centerIn: parent
                                        text: tipCard.modelData.num
                                        color: "#FFFFFF"
                                        font.family: "Consolas, monospace"
                                        font.pixelSize: 10
                                        font.bold: true
                                    }
                                }

                                Text {
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: tipCard.modelData.text
                                    color: "#222222"
                                    font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
                                    font.pixelSize: 12
                                }
                            }
                        }
                    }
                }
            }

            // 4. Sunken XP Status Strip
            Rectangle {
                width: parent.width
                height: 24
                radius: 2
                color: "#E4E0CE"
                border.color: "#ACA899"
                border.width: 1

                Rectangle {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    height: 1
                    color: "#FFFFFF"
                }

                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.left: parent.left
                    anchors.leftMargin: 8
                    text: keyGuard.useRetro3DLayer && retro3DLoader.status === Loader.Ready
                        ? ("画布: Retro 3D 经典立体 Logo · "
                            + ((typeof retro3dWorld !== "undefined" && retro3dWorld !== null)
                                ? (retro3dWorld.logo0Name + " · " + retro3dWorld.motionModeName)
                                : "金属立体挤出"))
                        : (keyGuard.usePipes3DLayer && pipes3DLoader.status === Loader.Ready
                            ? "画布: 3D Pipes 经典三维管道 · 实时三维网格生长"
                            : (keyGuard.useMaze3DLayer && maze3DLoader.status === Loader.Ready
                                ? ("画布: 3D Maze 经典三维迷宫 · "
                                    + ((typeof mazeWorld !== "undefined" && mazeWorld !== null)
                                        ? ("第 " + mazeWorld.level + " 层 " + mazeWorld.themeName
                                            + (mazeWorld.isUpsideDown ? " · 天花板翻转" : ""))
                                        : "第一人称自动巡航"))
                                : (keyGuard.useAquarium3DLayer && aquarium3DLoader.status === Loader.Ready
                                    ? "画布: Marine Aquarium 3 实时 3D 水族馆 · 焦散与气泡柱"
                                    : (keyGuard.useVideoLayer
                                        ? "画布: 实景水族馆视频循环 · 实时时钟已叠加"
                                        : "画布: 静态水底背景 (低功耗模式) · 实时时钟已叠加"))))
                    color: "#4B473D"
                    font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
                    font.pixelSize: 11
                }
            }

            // 5. Snooze 5 minutes buffer button (only while forced break countdown is running)
            Rectangle {
                id: snoozeLockBtn
                visible: !controller.instantMode && !controller.breakReadyToUnlock
                width: parent.width
                height: 36
                radius: 5
                border.color: snoozeLockMouse.containsMouse ? "#E6971E" : "#8A6D1C"
                border.width: 1.4
                gradient: Gradient {
                    GradientStop { position: 0.0; color: snoozeLockMouse.pressed ? "#D4CFC0" : "#FFFDF4" }
                    GradientStop { position: 0.5; color: snoozeLockMouse.pressed ? "#E3DFD0" : "#F5E7B8" }
                    GradientStop { position: 1.0; color: snoozeLockMouse.pressed ? "#EDEAE0" : "#E0C97E" }
                }

                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 1.5
                    radius: 3.5
                    color: "transparent"
                    border.color: snoozeLockMouse.pressed ? "#8E8A7A" : "#FFFFFF"
                    border.width: 1
                }

                Text {
                    anchors.centerIn: parent
                    text: "推迟 5 分钟 (暂缓本次锁屏，先忙完手头事)"
                    color: "#3A2800"
                    font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
                    font.pixelSize: 12
                }

                MouseArea {
                    id: snoozeLockMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: controller.snoozeFiveMinutes()
                }
            }

            // 6. Skeuomorphic XP 3D Action Button
            //    - Instant Mode: single click exit
            //    - Break Countdown Completed: single click "解除锁屏" to end lock & start next cycle
            //    - Forced Mode (counting down): 20 rapid clicks emergency unlock
            Rectangle {
                id: escapeBtn
                width: parent.width
                height: 40
                radius: 5
                border.color: escapeMouse.containsMouse
                    ? "#E6971E"
                    : ((controller.instantMode || controller.breakReadyToUnlock)
                        ? "#1E6B28"
                        : (controller.escapeClicks > 0 ? "#B83B28" : "#003C74"))
                border.width: 1.5
                gradient: Gradient {
                    GradientStop {
                        position: 0.0
                        color: escapeMouse.pressed
                            ? "#D4CFC0"
                            : ((controller.instantMode || controller.breakReadyToUnlock)
                                ? "#E6FFE8"
                                : (controller.escapeClicks > 0 ? "#FFE8E2" : "#FFFFFF"))
                    }
                    GradientStop {
                        position: 0.48
                        color: escapeMouse.pressed
                            ? "#E2DFD0"
                            : ((controller.instantMode || controller.breakReadyToUnlock)
                                ? "#BEEAC4"
                                : (controller.escapeClicks > 0 ? "#FFD1C7" : "#ECE9D8"))
                    }
                    GradientStop {
                        position: 1.0
                        color: escapeMouse.pressed
                            ? "#EDEAE0"
                            : ((controller.instantMode || controller.breakReadyToUnlock)
                                ? "#92D69B"
                                : (controller.escapeClicks > 0 ? "#F5B8AA" : "#CFCAB6"))
                    }
                }

                // Inner raised highlight rim
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 1.5
                    radius: 3.5
                    color: "transparent"
                    border.color: escapeMouse.pressed ? "#8E8A7A" : "#FFFFFF"
                    border.width: 1
                }

                // Click progress bar along bottom edge of forced escape button
                Rectangle {
                    anchors.left: parent.left
                    anchors.bottom: parent.bottom
                    anchors.margins: 3
                    height: 4
                    radius: 1.5
                    width: Math.max(0, (parent.width - 6) * (controller.escapeClicks / 20.0))
                    color: "#D9361E"
                    visible: !controller.instantMode && !controller.breakReadyToUnlock && controller.escapeClicks > 0
                }

                Text {
                    anchors.centerIn: parent
                    text: controller.instantMode
                        ? "退出立马锁屏 (点击此处或屏幕任意位置)"
                        : (controller.breakReadyToUnlock
                            ? "解除锁屏 (开始下一轮护腰守护)"
                            : (controller.escapeClicks > 0
                                ? ("继续快速连击解锁！还剩 " + (20 - controller.escapeClicks) + " 次")
                                : "紧急逃生解锁 (需连续快击 20 次)"))
                    color: (controller.instantMode || controller.breakReadyToUnlock)
                        ? "#0C4A17"
                        : (controller.escapeClicks > 0 ? "#9C1E0C" : "#111111")
                    font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
                    font.pixelSize: 12
                }

                MouseArea {
                    id: escapeMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        if (controller.instantMode) {
                            controller.exitInstantLock()
                        } else if (controller.breakReadyToUnlock) {
                            controller.unlockCompletedBreak()
                        } else {
                            controller.registerEscapeClick()
                            keyGuard.forceActiveFocus()
                        }
                    }
                }
            }
        }
    }
}
