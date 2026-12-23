import QtQuick
import AquaLumbar 1.0

FocusScope {
    id: keyGuard
    required property var hostWindow

    property bool videoFailed: false
    property bool view3DFailed: false

    readonly property bool useAquariumMode: controller.multiMonitorAquarium
    readonly property bool useVideoLayer: useAquariumMode && controller.resolvedBackgroundMode === "video" && !videoFailed
    readonly property bool useAquarium3DLayer: useAquariumMode && controller.resolvedBackgroundMode === "aquarium" && !view3DFailed
    readonly property bool useMaze3DLayer: useAquariumMode && controller.resolvedBackgroundMode === "maze" && !view3DFailed
    readonly property bool usePipes3DLayer: useAquariumMode && controller.resolvedBackgroundMode === "pipes" && !view3DFailed
    readonly property bool useRetro3DLayer: useAquariumMode && controller.resolvedBackgroundMode === "retro3d" && !view3DFailed
    readonly property rect screenGeometry: (hostWindow && hostWindow.targetScreen)
        ? hostWindow.targetScreen.geometry
        : Qt.rect(0, 0, Math.max(1, width), Math.max(1, height))
    readonly property real screenDevicePixelRatio: (hostWindow && hostWindow.targetScreen && hostWindow.targetScreen.devicePixelRatio > 0)
        ? hostWindow.targetScreen.devicePixelRatio
        : ((hostWindow && hostWindow.devicePixelRatio > 0) ? hostWindow.devicePixelRatio : 1.0)

    focus: true

    Keys.onPressed: function(event) {
        if (event.key === Qt.Key_F8) {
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
                keyGuard.videoFailed = false
                keyGuard.view3DFailed = false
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

    // Pure full-screen aquarium layer on secondary displays (no duplicated XP HUD cards)
    Item {
        id: aquariumLayer
        anchors.fill: parent
        visible: keyGuard.useAquariumMode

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
                    controller.report3DError("Failed to load Aquarium3DView.qml on secondary screen")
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

        Loader {
            id: maze3DLoader
            anchors.fill: parent
            asynchronous: true
            active: controller.locked && keyGuard.useMaze3DLayer
            visible: active && status === Loader.Ready
            source: active ? "Maze3DView.qml" : ""
            onLoaded: {
                if (item !== null) {
                    item.screenIndex = (hostWindow && hostWindow.screenIndex !== undefined) ? hostWindow.screenIndex : 1
                    item.screenGeometry = keyGuard.screenGeometry
                    item.screenDevicePixelRatio = keyGuard.screenDevicePixelRatio
                }
            }
            onStatusChanged: {
                if (status === Loader.Error) {
                    keyGuard.view3DFailed = true
                    controller.report3DError("Failed to load Maze3DView.qml on secondary screen")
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
                    controller.report3DError("Failed to load Pipes3DView.qml on secondary screen")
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

        // Secondary screen Retro 3D independent sister-paired logo (slot 1 = opposite sister)
        Loader {
            id: retro3DLoader
            anchors.fill: parent
            asynchronous: true
            active: controller.locked && keyGuard.useRetro3DLayer
            visible: active && status === Loader.Ready
            source: active ? "Retro3DView.qml" : ""
            onLoaded: {
                if (item !== null) {
                    item.isPrimaryScreen = false
                    item.screenGeometry = keyGuard.screenGeometry
                    item.screenDevicePixelRatio = keyGuard.screenDevicePixelRatio
                }
            }
            onStatusChanged: {
                if (status === Loader.Error) {
                    keyGuard.view3DFailed = true
                    controller.report3DError("Failed to load Retro3DView.qml on secondary screen")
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
    }

    // Classic Windows XP deep-blue gradient backdrop (only when multi-monitor aquarium is off)
    Rectangle {
        anchors.fill: parent
        visible: !keyGuard.useAquariumMode
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#002A7A" }
            GradientStop { position: 0.16; color: "#003399" }
            GradientStop { position: 0.84; color: "#003399" }
            GradientStop { position: 1.0; color: "#002266" }
        }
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

    // Classic XP Stretching Guide overlay (shown on secondary screen only when aquarium mode is off)
    Item {
        id: classicGuideLayer
        anchors.fill: parent
        visible: !keyGuard.useAquariumMode

    // Top classic XP Setup header stripe
    Rectangle {
        id: topBand
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        height: 76
        color: "#002266"

        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: 3
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0; color: "#5895F6" }
                GradientStop { position: 0.5; color: "#FF9E2C" }
                GradientStop { position: 1.0; color: "#5895F6" }
            }
        }

        Row {
            anchors.verticalCenter: parent.verticalCenter
            anchors.left: parent.left
            anchors.leftMargin: 38
            spacing: 16

            Rectangle {
                width: 42
                height: 42
                radius: 7
                border.color: "#A4CEFF"
                border.width: 2
                anchors.verticalCenter: parent.verticalCenter
                gradient: Gradient {
                    GradientStop { position: 0.0; color: "#3A94FF" }
                    GradientStop { position: 1.0; color: "#0046C7" }
                }

                Text {
                    anchors.centerIn: parent
                    text: "XP"
                    color: "#FFFFFF"
                    font.family: "Tahoma, sans-serif"
                    font.pixelSize: 16
                    font.bold: true
                }
            }

            Column {
                anchors.verticalCenter: parent.verticalCenter
                spacing: 2

                Text {
                    text: "Windows XP 护腰拉伸指南 · Lumbar Protection"
                    color: "#FFFFFF"
                    font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
                    font.pixelSize: 22
                }

                Text {
                    text: controller.instantMode
                        ? "立马锁屏预览模式 · 点击任意区域即可退出"
                        : "久坐伤腰 · 请离开电脑完成右侧三组舒展动作"
                    color: controller.instantMode ? "#A5F7B8" : "#A9C8FF"
                    font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
                    font.pixelSize: 13
                }
            }
        }

        Column {
            anchors.verticalCenter: parent.verticalCenter
            anchors.right: parent.right
            anchors.rightMargin: 38
            spacing: 2

            Text {
                anchors.right: parent.right
                text: controller.clockTimeText
                color: "#74FFE0"
                font.family: "Consolas, DejaVu Sans Mono, monospace"
                font.pixelSize: 26
                font.bold: true
            }

            Text {
                anchors.right: parent.right
                text: controller.clockDateText
                color: "#C4DAFF"
                font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
                font.pixelSize: 12
            }
        }
    }

    // Two-column layout: Left Status Window + Right Skeuomorphic XP Stretching Window
    Row {
        anchors.top: topBand.bottom
        anchors.bottom: bottomBand.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: 36
        spacing: 26

        // LEFT: XP Luna Status & Countdown Window
        Rectangle {
            id: leftPanel
            width: Math.max(320, (parent.width - 26) * 0.36)
            height: parent.height
            radius: 8
            color: "#ECE9D8"
            border.color: "#002B8A"
            border.width: 2

            Rectangle {
                anchors.fill: parent
                anchors.margins: 2
                radius: 6
                color: "transparent"
                border.color: "#FFFFFF"
                border.width: 1
            }

            Rectangle {
                id: leftTitle
                anchors.top: parent.top
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.margins: 3
                height: 36
                radius: 6
                gradient: Gradient {
                    GradientStop { position: 0.00; color: "#58A4FF" }
                    GradientStop { position: 0.45; color: "#0054E3" }
                    GradientStop { position: 1.00; color: "#002F91" }
                }

                Rectangle {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    height: 6
                    color: "#003AA8"
                }

                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.left: parent.left
                    anchors.leftMargin: 12
                    text: controller.instantMode
                        ? "即时锁屏状态"
                        : (controller.breakReadyToUnlock ? "护腰休息已完成" : "护腰休息倒计时")
                    color: "#FFFFFF"
                    font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
                    font.pixelSize: 13
                }
            }

            Column {
                anchors.top: leftTitle.bottom
                anchors.bottom: parent.bottom
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.margins: 18
                spacing: 18

                // Sunken LCD timer display
                Rectangle {
                    width: parent.width
                    height: 126
                    radius: 3
                    color: "#FFFFFF"
                    border.color: "#7E7A6B"
                    border.width: 1

                    Rectangle {
                        anchors.fill: parent
                        anchors.margins: 1
                        color: "#FCFBF7"
                        border.color: "#ACA899"
                        border.width: 1
                    }

                    Column {
                        anchors.centerIn: parent
                        spacing: 4

                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: controller.instantMode
                                ? "CURRENT TIME · 立马锁屏"
                                : (controller.breakReadyToUnlock
                                    ? "BREAK COMPLETE · 请点击解除锁屏"
                                    : "REMAINING BREAK TIME")
                            color: controller.breakReadyToUnlock ? "#0B6623" : "#57544B"
                            font.family: "Consolas, Noto Sans CJK SC, sans-serif"
                            font.pixelSize: 12
                        }

                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: controller.instantMode ? controller.clockTimeText : controller.breakTimeText
                            color: controller.breakReadyToUnlock ? "#0B6623" : "#003399"
                            font.family: "Consolas, DejaVu Sans Mono, monospace"
                            font.pixelSize: 52
                            font.bold: true
                            font.letterSpacing: 3.0
                        }
                    }
                }

                // Sunken glossy XP segmented progress track
                Rectangle {
                    visible: !controller.instantMode
                    width: parent.width
                    height: 24
                    radius: 3
                    color: "#F9F8F3"
                    border.color: "#6E6E6E"
                    border.width: 1

                    Row {
                        anchors.fill: parent
                        anchors.margins: 3
                        spacing: 2

                        Repeater {
                            model: 20
                            Rectangle {
                                required property int index
                                property bool filled: (index / 20.0) < controller.breakProgress
                                width: Math.max(4, (parent.width - 19 * 2) / 20)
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

                // Raised XP info card
                Rectangle {
                    width: parent.width
                    height: infoCol.implicitHeight + 24
                    radius: 4
                    color: "#F4F2E8"
                    border.color: "#ACA899"
                    border.width: 1

                    Rectangle {
                        anchors.top: parent.top
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.margins: 1
                        height: 1
                        color: "#FFFFFF"
                    }

                    Column {
                        id: infoCol
                        anchors.fill: parent
                        anchors.margins: 12
                        spacing: 8

                        Text {
                            width: parent.width
                            text: controller.instantMode
                                ? "当前处于【立马锁屏模式】，点击任意区域或下方按钮即可立即返回桌面。"
                                : (controller.breakReadyToUnlock
                                    ? "本次护腰休息倒计时已结束，点击下方「解除锁屏」按钮即可结束锁屏并开始下一轮守护倒计时。"
                                    : "主屏正在显示屏保护眼画面。请利用这段时间活动腰椎与肩颈，倒计时结束后将播放提示音并等待你点击「解除锁屏」。")
                            color: "#222222"
                            font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
                            font.pixelSize: 13
                            lineHeight: 1.45
                            wrapMode: Text.WordWrap
                        }
                    }
                }

                // Snooze 5 minutes buffer button while forced break countdown is running
                Rectangle {
                    visible: !controller.instantMode && !controller.breakReadyToUnlock
                    width: parent.width
                    height: 40
                    radius: 5
                    border.color: secSnoozeMouse.containsMouse ? "#E6971E" : "#8A6D1C"
                    border.width: 1.4
                    gradient: Gradient {
                        GradientStop { position: 0.0; color: secSnoozeMouse.pressed ? "#D4CFC0" : "#FFFDF4" }
                        GradientStop { position: 0.5; color: secSnoozeMouse.pressed ? "#E3DFD0" : "#F5E7B8" }
                        GradientStop { position: 1.0; color: secSnoozeMouse.pressed ? "#EDEAE0" : "#E0C97E" }
                    }

                    Rectangle {
                        anchors.fill: parent
                        anchors.margins: 1.5
                        radius: 3.5
                        color: "transparent"
                        border.color: secSnoozeMouse.pressed ? "#8E8A7A" : "#FFFFFF"
                        border.width: 1
                    }

                    Text {
                        anchors.centerIn: parent
                        text: "推迟 5 分钟 (先保存/忙完手头事)"
                        color: "#3A2800"
                        font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
                        font.pixelSize: 13
                    }

                    MouseArea {
                        id: secSnoozeMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: controller.snoozeFiveMinutes()
                    }
                }

                // Unlock / Exit button on secondary monitor (instant lock or completed break)
                Rectangle {
                    visible: controller.instantMode || controller.breakReadyToUnlock
                    width: parent.width
                    height: 44
                    radius: 5
                    border.color: secExitMouse.containsMouse ? "#E6971E" : "#1E6B28"
                    border.width: 1.5
                    gradient: Gradient {
                        GradientStop { position: 0.0; color: secExitMouse.pressed ? "#D4CFC0" : "#E6FFE8" }
                        GradientStop { position: 0.5; color: secExitMouse.pressed ? "#E2DFD0" : "#BEEAC4" }
                        GradientStop { position: 1.0; color: secExitMouse.pressed ? "#EDEAE0" : "#92D69B" }
                    }

                    Rectangle {
                        anchors.fill: parent
                        anchors.margins: 1.5
                        radius: 3.5
                        color: "transparent"
                        border.color: secExitMouse.pressed ? "#8E8A7A" : "#FFFFFF"
                        border.width: 1
                    }

                    Text {
                        anchors.centerIn: parent
                        text: controller.instantMode
                            ? "退出立马锁屏 (点击返回桌面)"
                            : "解除锁屏 (开始下一轮护腰守护)"
                        color: "#0C4A17"
                        font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
                        font.pixelSize: 13
                    }

                    MouseArea {
                        id: secExitMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            if (controller.instantMode) {
                                controller.exitInstantLock()
                            } else {
                                controller.unlockCompletedBreak()
                            }
                        }
                    }
                }
            }
        }

        // RIGHT: Skeuomorphic Windows XP 3D Guide & Action Panel (锁屏右侧强化拟物立体感)
        Rectangle {
            id: rightPanel
            width: Math.max(420, (parent.width - 26) * 0.64)
            height: parent.height
            radius: 8
            color: "#ECE9D8"
            border.color: "#002B8A"
            border.width: 2

            // Raised outer white highlight
            Rectangle {
                anchors.fill: parent
                anchors.margins: 2
                radius: 6
                color: "transparent"
                border.color: "#FFFFFF"
                border.width: 1
            }

            // Inner blue Luna accent border
            Rectangle {
                anchors.fill: parent
                anchors.margins: 3
                radius: 5
                color: "transparent"
                border.color: "#7BA5EE"
                border.width: 1
            }

            // Glossy XP Luna title bar
            Rectangle {
                id: rightTitle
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

                Rectangle {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    height: 6
                    color: "#003AA8"
                }

                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.left: parent.left
                    anchors.leftMargin: 12
                    text: "护腰拉伸动作指南 · Lumbar Stretching Wizard"
                    color: "#FFFFFF"
                    font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
                    font.pixelSize: 13
                }

                // Classic XP caption buttons
                Row {
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.right: parent.right
                    anchors.rightMargin: 8
                    spacing: 4

                    Repeater {
                        model: ["_", "□"]
                        Rectangle {
                            required property string modelData
                            width: 21
                            height: 21
                            radius: 3
                            border.color: "#FFFFFF"
                            border.width: 1
                            opacity: 0.75
                            gradient: Gradient {
                                GradientStop { position: 0.0; color: "#60A3FF" }
                                GradientStop { position: 1.0; color: "#0042B8" }
                            }

                            Text {
                                anchors.centerIn: parent
                                text: modelData
                                color: "#FFFFFF"
                                font.family: "Tahoma, sans-serif"
                                font.pixelSize: 11
                                font.bold: true
                            }
                        }
                    }
                }
            }

            // Inner sunken XP Group container
            Rectangle {
                anchors.top: rightTitle.bottom
                anchors.bottom: parent.bottom
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.margins: 16
                radius: 4
                color: "#F6F4EC"
                border.color: "#8E8A7C"
                border.width: 1

                // Bottom-right bright highlight (sunken groove)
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

                Column {
                    anchors.fill: parent
                    anchors.margins: 14
                    spacing: 12

                    Repeater {
                        model: [
                            {
                                step: "STEP 01",
                                badgeTop: "#42C97D",
                                badgeBot: "#1B8749",
                                title: "起身离开座椅 (Stand Up & Unload Spine)",
                                desc: "立刻站起离开座椅，双脚与肩同宽自然踩实地面，双臂自然下垂轻晃放松，让受压的腰椎间盘完全卸荷。"
                            },
                            {
                                step: "STEP 02",
                                badgeTop: "#FFB347",
                                badgeBot: "#D97514",
                                title: "双手叉腰向后仰 10 秒 (Lumbar Extension × 3)",
                                desc: "双手拇指朝后托住后腰两侧，骨盆保持稳定，缓缓向后仰伸展脊柱至舒适微酸感，保持 10 秒深呼吸，重复 3 组。"
                            },
                            {
                                step: "STEP 03",
                                badgeTop: "#62B6FF",
                                badgeBot: "#1972CC",
                                title: "远眺放松眼睛与肩颈 (20-20-20 Eye Care)",
                                desc: "望向 6 米以外的窗外远景至少 20 秒，主动多眨眼缓解干涩；同时沉肩、轻缓左右转动颈部缓解僵硬。"
                            }
                        ]

                        // Raised 3D Skeuomorphic XP Step Card
                        Rectangle {
                            id: stepCard
                            required property var modelData
                            width: parent.width
                            height: Math.max(96, (parent.height - 24) / 3)
                            radius: 5
                            border.color: "#9A9585"
                            border.width: 1
                            gradient: Gradient {
                                GradientStop { position: 0.0; color: "#FFFFFF" }
                                GradientStop { position: 0.12; color: "#F7F5EC" }
                                GradientStop { position: 1.0; color: "#E2DEC9" }
                            }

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

                            Column {
                                anchors.fill: parent
                                anchors.margins: 14
                                spacing: 7

                                Row {
                                    spacing: 10

                                    Rectangle {
                                        width: 74
                                        height: 24
                                        radius: 4
                                        border.color: "#FFFFFF"
                                        border.width: 1
                                        anchors.verticalCenter: parent.verticalCenter
                                        gradient: Gradient {
                                            GradientStop { position: 0.0; color: stepCard.modelData.badgeTop }
                                            GradientStop { position: 1.0; color: stepCard.modelData.badgeBot }
                                        }

                                        Text {
                                            anchors.centerIn: parent
                                            text: stepCard.modelData.step
                                            color: "#FFFFFF"
                                            font.family: "Consolas, monospace"
                                            font.pixelSize: 12
                                            font.bold: true
                                        }
                                    }

                                    Text {
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: stepCard.modelData.title
                                        color: "#003399"
                                        font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
                                        font.pixelSize: 16
                                    }
                                }

                                // Classic XP etched divider groove
                                Rectangle {
                                    width: parent.width
                                    height: 2
                                    color: "#ACA899"

                                    Rectangle {
                                        anchors.left: parent.left
                                        anchors.right: parent.right
                                        anchors.bottom: parent.bottom
                                        height: 1
                                        color: "#FFFFFF"
                                    }
                                }

                                Text {
                                    width: parent.width
                                    text: stepCard.modelData.desc
                                    color: "#222222"
                                    font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
                                    font.pixelSize: 14
                                    lineHeight: 1.4
                                    wrapMode: Text.WordWrap
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // Bottom status strip
    Rectangle {
        id: bottomBand
        anchors.bottom: parent.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        height: 44
        color: "#002266"

        Rectangle {
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.right: parent.right
            height: 2
            color: "#4B83E8"
        }

        Text {
            anchors.verticalCenter: parent.verticalCenter
            anchors.left: parent.left
            anchors.leftMargin: 38
            text: controller.instantMode
                ? "立马锁屏模式已激活 · 点击屏幕任意位置或退出按钮即可解锁"
                : (controller.breakReadyToUnlock
                    ? "本次护腰休息倒计时已结束 · 点击面板「解除锁屏」按钮即可结束锁屏并开始下一轮倒计时"
                    : "多屏同步锁屏防护中 · 如需提前解锁请操作主屏 20 次连击紧急逃生按钮")
            color: "#B4CEFF"
            font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
            font.pixelSize: 13
        }

        Text {
            anchors.verticalCenter: parent.verticalCenter
            anchors.right: parent.right
            anchors.rightMargin: 38
            text: "Aqua Lumbar Lock"
            color: "#80AFFF"
            font.family: "Consolas, monospace"
            font.pixelSize: 13
        }
    }
    }
}
