// MemoPage.qml: 语音速记 inside /oem/bin/dicpen. Hold the button and talk; the
// recording goes to the home hub, which hears it and files it as a memo (the
// owner sees it on the 速记 page and can export it). The pen repeats what was filed.
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"

Item {
    id: memo

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    property bool slidePopEnabled: true
    property bool hideStockStatusBar: true

    property string status: "按住音量键说一句话，松开就记下"
    property string lastText: ""
    property bool busy: false
    property bool recording: false

    function call(verb, body, onDone) {
        var xhr = new XMLHttpRequest()
        xhr.open("POST", "http://127.0.0.1:18791/" + verb, true)
        xhr.timeout = 40000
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
        xhr.ontimeout = function() {
            memo.busy = false
            memo.recording = false
            memo.status = "等太久了，请再试一次"
        }
        xhr.send(body)
    }

    function goBack() {
        memo.call("stop-tts", "", function() {})
        PenSettings.pageStack.pop()
    }

    // The helper that starts the recording stops the speech first; the page
    // says it listens once arecord really runs.
    function startRecording() {
        if (memo.busy && !memo.recording)
            return
        memo.busy = true
        memo.recording = true
        memo.status = "正在打开麦克风..."
        memo.call("voice-start", "", function(status) {
            if (status !== 200) {
                memo.busy = false
                memo.recording = false
                memo.status = "录音没有开始，请再试一次"
            } else if (memo.recording) {
                memo.status = "正在听，松开就记下..."
            }
        })
    }

    function stopRecording() {
        if (!memo.recording)
            return
        memo.recording = false
        memo.status = "正在记..."
        memo.call("voice-memo", "", function(status, data) {
            memo.busy = false
            if (status === 200 && data && data.ok && data.text) {
                memo.lastText = data.text
                memo.status = "记下了"
            } else if (data && data.error === "offline") {
                memo.status = "没有连上家里服务器，速记要在家里的网络保存"
            } else {
                memo.status = "没有听清，请再说一遍"
            }
        })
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
            onClicked: memo.goBack()
        }

        Text {
            x: 66
            anchors.verticalCenter: parent.verticalCenter
            text: "语音速记"
            font.pixelSize: 16
            font.bold: true
            color: "#ffe9ad"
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
        width: parent.width - 68
        height: 20
        verticalAlignment: Text.AlignVCenter
        text: memo.status
        font.pixelSize: 14
        font.bold: true
        color: memo.busy ? "#ffd35e" : "#8b94c8"
        elide: Text.ElideRight
    }

    Rectangle {
        x: 8
        y: 54
        width: parent.width - 16
        height: 64
        radius: 8
        color: "#111638"
        border.color: memo.busy ? "#ffd35e" : "#3f4882"
        border.width: 1

        Text {
            anchors.fill: parent
            anchors.margins: 8
            text: memo.lastText !== "" ? memo.lastText : (memo.recording ? "请说话..." : "上一条速记会显示在这里")
            font.pixelSize: 14
            color: memo.lastText !== "" ? "#fff7df" : "#8b94c8"
            wrapMode: Text.Wrap
            elide: Text.ElideRight
        }
    }

    Rectangle {
        x: 8
        y: 122
        width: parent.width - 16
        height: 44
        radius: 22
        color: memo.recording ? "#e5a92e" : (talkArea.pressed ? "#e5a92e" : "#ffd35e")
        border.color: memo.recording ? "#fff7df" : "#ffd35e"
        border.width: memo.recording ? 2 : 1

        Text {
            anchors.centerIn: parent
            text: memo.recording ? "松开，记下这句话" : (memo.busy ? "请稍等..." : "按住说话（音量键也行）")
            font.pixelSize: 16
            font.bold: true
            color: "#0a0d22"
        }

        MouseArea {
            id: talkArea
            anchors.fill: parent
            enabled: !memo.busy || memo.recording
            onPressed: memo.startRecording()
            onReleased: memo.stopRecording()
            onCanceled: memo.stopRecording()
        }
    }

    VolumeKeys {
        page: memo
        onTalkPressed: memo.startRecording()
        onTalkReleased: memo.stopRecording()
        onBack: memo.goBack()
    }
}
