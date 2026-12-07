import QtQuick

Rectangle {
    id: plaque
    width: 340
    height: 124
    radius: 14
    color: "#D92A3947"
    border.color: "#7A93A8"
    border.width: 2

    Rectangle {
        anchors.fill: parent
        anchors.margins: 7
        radius: 10
        color: "#E80A1E26"
        border.color: "#2F5866"
        border.width: 1.5

        Column {
            anchors.centerIn: parent
            spacing: 4

            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "AQUA LUMBAR · SYSTEM CLOCK"
                color: "#69B5AD"
                font.family: "Consolas, DejaVu Sans Mono, monospace"
                font.pixelSize: 10
                font.letterSpacing: 1.6
            }

            Item {
                anchors.horizontalCenter: parent.horizontalCenter
                width: 260
                height: 48

                Text {
                    anchors.centerIn: parent
                    text: "88:88:88"
                    color: "#1472FFDC"
                    font.family: "Consolas, DejaVu Sans Mono, monospace"
                    font.pixelSize: 40
                    font.bold: true
                    font.letterSpacing: 2.0
                }

                Text {
                    anchors.centerIn: parent
                    text: controller.clockTimeText
                    color: "#74FFE0"
                    font.family: "Consolas, DejaVu Sans Mono, monospace"
                    font.pixelSize: 40
                    font.bold: true
                    font.letterSpacing: 2.0
                }
            }

            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: controller.clockDateText
                color: "#B6F5E8"
                font.family: "Tahoma, Noto Sans CJK SC, sans-serif"
                font.pixelSize: 13
            }
        }
    }
}
