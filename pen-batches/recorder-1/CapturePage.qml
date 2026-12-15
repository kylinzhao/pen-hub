// CapturePage.qml: 识图朗读 running inside /oem/bin/dicpen's own StackView.
// Calls libqthook.so's local 127.0.0.1:18791/capture endpoint (which runs
// capture_once.sh -> /dev/video1 -> pen-hub /api/pen/read-photo) and reads
// the result aloud through the stock app's own ttsManager.
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"

Item {
    id: capPage

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    property bool slidePopEnabled: true
    property bool hideStockStatusBar: true

    property bool busy: false
    property string headline: "把笔尖对准一行字"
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

    function takePhoto() {
        if (capPage.busy)
            return
        capPage.busy = true
        capPage.headline = "正在看，请拿稳..."
        ttsManager.stop()

        var xhr = new XMLHttpRequest()
        xhr.open("POST", "http://127.0.0.1:18791/capture", true)
        xhr.timeout = 22000
        xhr.onreadystatechange = function() {
            if (xhr.readyState !== XMLHttpRequest.DONE)
                return
            capPage.busy = false
            if (xhr.status !== 200) {
                capPage.headline = "拍照服务没有回应，请重试"
                return
            }
            var data = null
            try {
                data = JSON.parse(xhr.responseText)
            } catch (e) {
                capPage.headline = "没有看清，请再拍一次"
                return
            }
            if (data && data.ok && data.text && data.text.length > 0) {
                capPage.resultText = data.text
                capPage.headline = "我读到的是"
            } else if (data && data.error === "offline") {
                capPage.headline = "没有连上家里服务器"
            } else if (data && data.error === "camera_failed") {
                capPage.headline = "没有拍到画面，请重试"
            } else {
                capPage.headline = "没有看清，请再拍一次"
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

    // Header bar
    Item {
        id: header
        x: 0
        y: 0
        width: parent.width
        height: 28

        Rectangle {
            id: backBtn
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
                font.pixelSize: 13
                font.bold: true
                color: "#ffe9ad"
            }

            MouseArea {
                id: backArea
                anchors.fill: parent
                onClicked: capPage.goBack()
            }
        }

        Text {
            x: 66
            anchors.verticalCenter: parent.verticalCenter
            text: "识图朗读"
            font.pixelSize: 15
            font.bold: true
            color: "#ffe9ad"
        }

        Text {
            anchors.right: parent.right
            anchors.rightMargin: 8
            anchors.verticalCenter: parent.verticalCenter
            text: globalManager.curTime + "  " + globalManager.batPercent + "%"
            font.pixelSize: 11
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

    // Headline + recognized text card
    Text {
        id: headLabel
        x: 10
        y: 33
        width: parent.width - 20
        text: capPage.headline
        font.pixelSize: 13
        font.bold: true
        color: capPage.busy ? "#ffd35e" : "#c9cff2"
        elide: Text.ElideRight
    }

    Rectangle {
        id: card
        x: 8
        y: 53
        width: parent.width - 16
        height: 68
        radius: 8
        color: "#111638"
        border.color: capPage.busy ? "#ffd35e" : "#3f4882"
        border.width: 1

        Text {
            anchors.fill: parent
            anchors.margins: 8
            text: capPage.resultText !== "" ? capPage.resultText
                  : (capPage.busy ? "笔尖亮灯拍照识别中..." : "把笔尖贴近一行印刷字，按音量键或下面的按钮")
            font.pixelSize: 14
            color: capPage.resultText !== "" ? "#fff7df" : "#8b94c8"
            wrapMode: Text.Wrap
            elide: Text.ElideRight
        }
    }

    // Action buttons at bottom
    Row {
        x: 8
        y: 127
        spacing: 8

        Rectangle {
            width: capPage.resultText !== "" ? 196 : 304
            height: 36
            radius: 18
            color: capPage.busy ? "#5c4d24" : (shootArea.pressed ? "#e5a92e" : "#ffd35e")

            Text {
                anchors.centerIn: parent
                text: capPage.busy ? "正在识别..." : (capPage.resultText !== "" ? "再拍一张（音量键）" : "拍一张，读给我听（音量键）")
                font.pixelSize: 15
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
            height: 36
            radius: 18
            color: replayArea.pressed ? "#303a72" : "#1f2756"
            border.color: "#ffd35e"
            border.width: 1

            Text {
                anchors.centerIn: parent
                text: "再读一遍"
                font.pixelSize: 14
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
