import QtQuick 2.9
import "ShareQr.js" as Qr

Rectangle {
    id: panel

    property string address: ""
    signal closeRequested()

    color: "#111638"
    onAddressChanged: code.requestPaint()

    MouseArea {
        anchors.fill: parent
    }

    Canvas {
        id: code
        x: 6
        width: 148
        height: 148
        anchors.verticalCenter: parent.verticalCenter
        antialiasing: false
        onAvailableChanged: if (available) requestPaint()
        onPaint: {
            var ctx = getContext("2d")
            ctx.fillStyle = "white"
            ctx.fillRect(0, 0, width, height)
            if (!panel.address)
                return

            var qr = Qr.qrcode(0, "M")
            qr.addData(panel.address)
            qr.make()
            var size = qr.getModuleCount()
            var cell = Math.floor(width / (size + 8))
            var offset = Math.floor((width - size * cell) / 2)
            ctx.fillStyle = "black"
            for (var row = 0; row < size; row++) {
                for (var col = 0; col < size; col++) {
                    if (qr.isDark(row, col))
                        ctx.fillRect(offset + col * cell, offset + row * cell, cell, cell)
                }
            }
        }
    }

    Text {
        x: 164
        y: 12
        text: "手机相机扫码"
        font.pixelSize: 19
        font.bold: true
        color: "#fff7df"
    }

    Text {
        x: 164
        y: 42
        text: "和笔连同一 Wi-Fi"
        font.pixelSize: 14
        color: "#bfc7ee"
    }

    Text {
        x: 164
        y: 66
        text: panel.address.replace(/^http:\/\//, "").replace("/", "\n/")
        font.pixelSize: 15
        color: "#ffd35e"
        textFormat: Text.PlainText
    }

    Rectangle {
        x: 164
        y: 115
        width: 148
        height: 44
        radius: 22
        color: closeArea.pressed ? "#303a72" : "#1a214a"
        border.color: "#5b659e"

        Text {
            anchors.centerIn: parent
            text: "关闭传输"
            font.pixelSize: 16
            font.bold: true
            color: "#fff7df"
        }

        MouseArea {
            id: closeArea
            anchors.fill: parent
            onClicked: panel.closeRequested()
        }
    }
}
