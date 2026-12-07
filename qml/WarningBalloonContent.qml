import QtQuick

Item {
    anchors.fill: parent

    Canvas {
        id: bgCanvas
        anchors.fill: parent
        onPaint: {
            var ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)

            var r = 8
            var x = 2
            var y = 2
            var w = width - 4
            var h = height - 16
            var tailX = width - 48

            ctx.beginPath()
            ctx.moveTo(x + r, y)
            ctx.lineTo(x + w - r, y)
            ctx.quadraticCurveTo(x + w, y, x + w, y + r)
            ctx.lineTo(x + w, y + h - r)
            ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h)
            ctx.lineTo(tailX + 12, y + h)
            ctx.lineTo(tailX + 12, y + h + 13)
            ctx.lineTo(tailX - 6, y + h)
            ctx.lineTo(x + r, y + h)
            ctx.quadraticCurveTo(x, y + h, x, y + h - r)
            ctx.lineTo(x, y + r)
            ctx.quadraticCurveTo(x, y, x + r, y)
            ctx.closePath()

            ctx.fillStyle = "rgba(255, 255, 225, 0.96)"
            ctx.fill()
            ctx.lineWidth = 1.4
            ctx.strokeStyle = "#3A3A3A"
            ctx.stroke()
        }
    }

    Column {
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.topMargin: 13
        anchors.leftMargin: 16
        anchors.rightMargin: 16
        spacing: 9

        Row {
            width: parent.width
            spacing: 12

            Rectangle {
                width: 30
                height: 30
                radius: 15
                anchors.top: parent.top
                anchors.topMargin: 2
                color: "#1B6EE0"
                border.color: "#0E4299"
                border.width: 1.5

                Text {
                    anchors.centerIn: parent
                    text: "i"
                    color: "#FFFFFF"
                    font.family: "Georgia, serif"
                    font.pixelSize: 18
                    font.bold: true
                }
            }

            Column {
                width: parent.width - 44
                spacing: 4

                Text {
                    width: parent.width
                    text: "护腰温柔提醒 · 约 " + controller.warningSecondsLeft + " 秒后休息"
                    color: "#003399"
                    font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
                    font.pixelSize: 14
                }

                Text {
                    width: parent.width
                    text: "即将锁屏护腰，请记得按 Ctrl+S 保存当前工作；\n如正忙于关键步骤，可先推迟 5 分钟。"
                    color: "#222222"
                    font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
                    font.pixelSize: 12
                    lineHeight: 1.35
                    wrapMode: Text.WordWrap
                }
            }
        }

        Row {
            anchors.right: parent.right
            spacing: 8

            // XP 3D Snooze 5 minutes button
            Rectangle {
                width: 112
                height: 28
                radius: 4
                border.color: snoozeMouse.containsMouse ? "#E6971E" : "#003C74"
                border.width: 1.2
                gradient: Gradient {
                    GradientStop { position: 0.0; color: snoozeMouse.pressed ? "#D4CFC0" : "#FFFDF4" }
                    GradientStop { position: 0.5; color: snoozeMouse.pressed ? "#E3DFD0" : "#F5E7B8" }
                    GradientStop { position: 1.0; color: snoozeMouse.pressed ? "#EDEAE0" : "#E0C97E" }
                }

                Text {
                    anchors.centerIn: parent
                    text: "推迟 5 分钟"
                    color: "#3A2800"
                    font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
                    font.pixelSize: 12
                }

                MouseArea {
                    id: snoozeMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: controller.snoozeFiveMinutes()
                }
            }

            // Dismiss balloon button
            Rectangle {
                width: 72
                height: 28
                radius: 4
                border.color: dismissMouse.containsMouse ? "#E6971E" : "#7F7B6C"
                border.width: 1.2
                gradient: Gradient {
                    GradientStop { position: 0.0; color: dismissMouse.pressed ? "#D4CFC0" : "#FFFFFF" }
                    GradientStop { position: 0.5; color: dismissMouse.pressed ? "#E3DFD0" : "#ECE9D8" }
                    GradientStop { position: 1.0; color: dismissMouse.pressed ? "#EDEAE0" : "#D4CFC0" }
                }

                Text {
                    anchors.centerIn: parent
                    text: "知道了"
                    color: "#222222"
                    font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
                    font.pixelSize: 12
                }

                MouseArea {
                    id: dismissMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: controller.dismissWarning()
                }
            }
        }
    }
}
