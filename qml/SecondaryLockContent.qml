import QtQuick
import AquaLumbar 1.0

FocusScope {
    id: keyGuard
    required property var hostWindow

    property bool videoFailed: false
    property bool view3DFailed: false

    // Secondary displays always render pure full-screen screensavers (no XP guide WinUI overlay)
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

    Keys.onPressed: function(event) {
        if (event.key === Qt.Key_F7) {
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

    // Pure full-screen screensaver layer on secondary displays (no XP HUD / WinUI cards)
    Item {
        id: aquariumLayer
        anchors.fill: parent

        // Deep-ocean backdrop (prevents flash while async 3D or video initializes)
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

    // Synchronized black transition curtain matching primary screen during Random rotation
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
}
