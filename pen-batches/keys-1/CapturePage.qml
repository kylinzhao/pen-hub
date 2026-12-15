// CapturePage.qml: 识图朗读 inside /oem/bin/dicpen. The pen's side keys come
// first: a volume key, tapped or held, takes the shot; the back key returns.
// The screen's button does the same for a finger. The shot goes through
// capture_once.sh (the lamp on, the exposure at rest, the frame read at home
// by the hub and away by GLM Vision), and what the camera saw stays in
// /tmp/vibewand-capture-once/last.jpg: the page shows it, so that a person
// sees where the line has to lie. The pen speaks through capture_once.sh.
// Keys: VolumeKeys.qml.
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"

Item {
    id: capPage

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    property bool slidePopEnabled: true
    property bool hideStockStatusBar: true

    readonly property string shotFile: "file:///tmp/vibewand-capture-once/last.jpg"

    property bool busy: false
    property string headline: "把笔尖贴住一行字，拍一张"
    property string resultText: ""

    function postControl(path) {
        var xhr = new XMLHttpRequest()
        xhr.open("POST", "http://127.0.0.1:18791" + path, true)
        xhr.timeout = 4000
        xhr.send("")
    }

    function goBack() {
        capPage.postControl("/stop-tts")
        ttsManager.stop()
        PenSettings.pageStack.pop()
    }

    // The file is read again although its name is the same: the source goes
    // empty first, and the image is not cached.
    function showShot() {
        shot.source = ""
        Qt.callLater(function() { shot.source = capPage.shotFile })
    }

    // What went wrong, in words; empty when something was read.
    function explain(data) {
        if (data && data.error === "camera_failed")
            return "没有拍到画面，请再拍一次"
        if (data && data.error === "too_dark")
            return "太暗了，看看镜头有没有被挡住"
        if (data && data.error === "empty")
            return "没看到字，笔尖贴住字再拍一次"
        if (data && data.error === "hub_down")
            return "家里服务器没有回应，请稍后再拍"
        if (data && data.error === "offline")
            return "现在没有网络，连不上大脑"
        return "没有看清，请再拍一次"
    }

    function takePhoto() {
        if (capPage.busy)
            return
        capPage.busy = true
        capPage.headline = "正在看，请拿稳..."
        ttsManager.stop()

        var xhr = new XMLHttpRequest()
        xhr.open("POST", "http://127.0.0.1:18791/capture", true)
        xhr.timeout = 40000
        xhr.onreadystatechange = function() {
            if (xhr.readyState !== XMLHttpRequest.DONE)
                return
            capPage.busy = false
            capPage.showShot()
            if (xhr.status !== 200) {
                capPage.headline = "拍照服务没有回应，请重试"
                return
            }
            var data = null
            try {
                data = JSON.parse(xhr.responseText)
            } catch (e) {
                data = null
            }
            if (data && data.ok && data.text && data.text.length > 0) {
                capPage.resultText = data.text
                capPage.headline = "我读到的是"
            } else {
                capPage.headline = capPage.explain(data)
            }
        }
        xhr.ontimeout = function() {
            capPage.busy = false
            capPage.headline = "超时了，请再拍一次"
        }
        xhr.send("")
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#080c24" }
            GradientStop { position: 1.0; color: "#151b42" }
        }
    }

    // Header bar; the back key's target is 56 by 44, the pill only its picture.
    Item {
        id: header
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
            onClicked: capPage.goBack()
        }

        Text {
            x: 66
            anchors.verticalCenter: parent.verticalCenter
            text: "识图朗读"
            font.pixelSize: 16
            font.bold: true
            color: "#ffe9ad"
        }

        Text {
            anchors.right: parent.right
            anchors.rightMargin: 8
            anchors.verticalCenter: parent.verticalCenter
            text: globalManager.curTime + "  " + globalManager.batPercent + "%"
            font.pixelSize: 14
            font.bold: true
            color: "#c9cff2"
        }

        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: 1
            color: "#38417a"
        }
    }

    // What happened, or what to do
    Text {
        id: headLabel
        x: 60
        y: 32
        width: parent.width - 68
        height: 20
        text: capPage.headline
        font.pixelSize: 14
        font.bold: true
        color: capPage.busy ? "#ffd35e" : "#c9cff2"
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
    }

    // The shot, as the camera saw it
    Rectangle {
        id: shotBox
        x: 8
        y: 54
        width: 88
        height: 66
        radius: 6
        color: "#05071a"
        border.color: capPage.busy ? "#ffd35e" : "#3f4882"
        border.width: 1

        Image {
            id: shot
            anchors.fill: parent
            anchors.margins: 2
            source: ""
            fillMode: Image.PreserveAspectFit
            cache: false
            asynchronous: false
        }

        Text {
            anchors.centerIn: parent
            visible: shot.status !== Image.Ready
            text: "拍到的画面"
            font.pixelSize: 14
            color: "#8b94c8"
        }
    }

    // What was read
    Rectangle {
        id: card
        x: 102
        y: 54
        width: parent.width - 110
        height: 66
        radius: 8
        color: "#111638"
        border.color: capPage.busy ? "#ffd35e" : "#3f4882"
        border.width: 1

        Text {
            anchors.fill: parent
            anchors.margins: 8
            text: capPage.resultText !== "" ? capPage.resultText
                  : (capPage.busy ? "笔尖亮灯，正在看..." : "笔尖贴住字，按音量键或下面的按钮")
            font.pixelSize: 14
            color: capPage.resultText !== "" ? "#fff7df" : "#8b94c8"
            wrapMode: Text.Wrap
            elide: Text.ElideRight
            verticalAlignment: Text.AlignVCenter
        }
    }

    // Action buttons, 44 high for a finger; the same as a volume key.
    Row {
        x: 8
        y: 124
        spacing: 8

        Rectangle {
            width: capPage.resultText !== "" ? 196 : 304
            height: 44
            radius: 22
            color: capPage.busy ? "#5c4d24" : (shootArea.pressed ? "#e5a92e" : "#ffd35e")

            Text {
                anchors.centerIn: parent
                text: capPage.busy ? "正在识别..." : (capPage.resultText !== "" ? "再拍一张" : "拍一张，读给我听")
                font.pixelSize: 16
                font.bold: true
                color: "#0a0d22"
            }

            MouseArea {
                id: shootArea
                anchors.fill: parent
                enabled: !capPage.busy
                onClicked: capPage.takePhoto()
            }
        }

        Rectangle {
            visible: capPage.resultText !== ""
            width: 100
            height: 44
            radius: 22
            color: replayArea.pressed ? "#303a72" : "#1f2756"
            border.color: "#ffd35e"
            border.width: 1

            Text {
                anchors.centerIn: parent
                text: "再读一遍"
                font.pixelSize: 16
                font.bold: true
                color: "#ffe9ad"
            }

            MouseArea {
                id: replayArea
                anchors.fill: parent
                onClicked: capPage.postControl("/replay")
            }
        }
    }

    VolumeKeys {
        page: capPage
        onTalkPressed: capPage.takePhoto()
        onTapped: capPage.takePhoto()
        onBack: capPage.goBack()
    }
}
