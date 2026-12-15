// ReadaloudPage.qml: 朗读 inside /oem/bin/dicpen. The texts the owner pushed on
// the backend's 推送朗读 page, newest first; a tap reads one whole on the pen.
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"

Item {
    id: read

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    property bool slidePopEnabled: true
    property bool hideStockStatusBar: true

    property var items: []
    property string status: "正在取推送的文字..."
    property string readingId: ""

    function call(verb, body, onDone) {
        var xhr = new XMLHttpRequest()
        xhr.open("POST", "http://127.0.0.1:18791/" + verb, true)
        xhr.timeout = 15000
        xhr.onreadystatechange = function() {
            if (xhr.readyState !== XMLHttpRequest.DONE)
                return
            var data = null
            try {
                data = JSON.parse(xhr.responseText)
            } catch (e) {
                data = null
            }
            onDone(xhr.status, data)
        }
        xhr.send(body)
    }

    function goBack() {
        read.call("stop-tts", "", function() {})
        PenSettings.pageStack.pop()
    }

    // Reads the text "steps" places away from the one being read; the key
    // nearer the tip goes forward, and the list goes round.
    function stepBy(steps) {
        var count = read.items.length
        if (count === 0)
            return
        var at = 0
        for (var i = 0; i < count; i++) {
            if (read.items[i].id === read.readingId)
                at = i
        }
        var next = read.items[(at + steps + count) % count]
        read.readingId = next.id
        read.call("readaloud-read", next.id, function() {})
    }

    function load() {
        read.status = "正在取推送的文字..."
        read.call("readaloud", "", function(status, data) {
            if (status === 200 && data && data.ok) {
                read.items = data.items
                read.status = data.items.length > 0 ? "按音量键换一条，也可以点" : "还没有推送的文字"
            } else {
                read.items = []
                read.status = "没有连上家里服务器"
            }
        })
    }

    Component.onCompleted: read.load()

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#080c24" }
            GradientStop { position: 1.0; color: "#151b42" }
        }
    }

    // Header bar; the back key's target is 56 by 44 and the reload's 68 by 44,
    // the pills only their pictures.
    Item {
        x: 0
        y: 0
        width: parent.width
        height: 28

        Rectangle {
            x: 6
            y: 3
            width: 52
            height: 22
            radius: 11
            color: backArea.pressed ? "#303a72" : "#1a214a"
            border.color: "#5b659e"
            border.width: 1

            Text {
                anchors.centerIn: parent
                text: "返回"
                font.pixelSize: 14
                font.bold: true
                color: "#ffe9ad"
            }
        }

        MouseArea {
            id: backArea
            x: 0
            y: 0
            width: 56
            height: 44
            onClicked: read.goBack()
        }

        Text {
            x: 66
            anchors.verticalCenter: parent.verticalCenter
            text: "朗读"
            font.pixelSize: 16
            font.bold: true
            color: "#ffe9ad"
        }

        Rectangle {
            x: 250
            y: 3
            width: 56
            height: 22
            radius: 11
            color: reloadArea.pressed ? "#303a72" : "#1f2756"
            border.color: "#5b659e"
            border.width: 1

            Text {
                anchors.centerIn: parent
                text: "重新取"
                font.pixelSize: 14
                font.bold: true
                color: "#ffe9ad"
            }
        }

        MouseArea {
            id: reloadArea
            x: 244
            y: 0
            width: 68
            height: 44
            onClicked: read.load()
        }

        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: 1
            color: "#38417a"
        }
    }

    Text {
        x: 60
        y: 32
        width: 178
        height: 20
        verticalAlignment: Text.AlignVCenter
        text: read.status
        font.pixelSize: 14
        color: "#8b94c8"
        elide: Text.ElideRight
    }

    // One text a row, 44 high for a finger; the rows scroll when there are many.
    ListView {
        x: 8
        y: 54
        width: parent.width - 16
        height: parent.height - 58
        clip: true
        spacing: 4
        model: read.items

        delegate: Rectangle {
            width: parent.width
            height: 44
            radius: 8
            color: read.readingId === modelData.id ? "#3a2f14" : (rowArea.pressed ? "#303a72" : "#161c44")
            border.color: read.readingId === modelData.id ? "#ffd35e" : "#3f4882"
            border.width: 1

            Text {
                anchors.fill: parent
                anchors.leftMargin: 8
                anchors.rightMargin: 8
                verticalAlignment: Text.AlignVCenter
                text: modelData.text
                font.pixelSize: 14
                color: "#fff7df"
                elide: Text.ElideRight
            }

            MouseArea {
                id: rowArea
                anchors.fill: parent
                onClicked: {
                    read.readingId = modelData.id
                    read.call("readaloud-read", modelData.id, function() {})
                }
            }
        }
    }

    VolumeKeys {
        page: read
        onTapped: read.stepBy(key === "down" ? 1 : -1)
        onTalkReleased: read.stepBy(key === "down" ? 1 : -1)
        onBack: read.goBack()
    }
}
