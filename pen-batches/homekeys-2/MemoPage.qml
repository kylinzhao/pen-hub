// MemoPage.qml: 语音速记 inside /oem/bin/dicpen. Hold the button and talk; the
// sound is kept on the pen with the recorder's recordings, and the home hub
// hears it and files it as a memo (the owner sees it on the 速记 page and can
// export it). Away from home the memo waits on the pen, is sent when the hub is
// next there, and can be taken off with the recorder's 传到手机 all the same.
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"

Item {
    id: memo

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    property bool slidePopEnabled: !memo.busy && !memo.shareOn
    property bool hideStockStatusBar: true

    property string status: "按住音量键说一句话，松开就记下"
    property string lastText: ""
    property bool busy: false
    property bool recording: false
    property bool starting: false
    property bool releasePending: false
    property int kept: 0
    property int waiting: 0
    property bool shareOn: false
    property string shareUrl: ""
    property string shareError: ""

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
            if (verb !== "rec-memo-sync-start" && verb !== "rec-memo-state") {
                memo.busy = false
                memo.recording = false
                memo.starting = false
                memo.status = "等太久了，请再试一次"
            }
        }
        xhr.send(body)
    }

    function goBack() {
        if (memo.busy)
            return
        if (memo.shareOn) {
            memo.toggleShare()
            return
        }
        memo.call("stop-tts", "", function() {})
        PenSettings.pageStack.pop()
    }

    // A hold of a side key on the home opened the page: the memo begins at
    // once (the owner, 2026-12-19: the hold goes into the function already
    // recording, not merely into the page). Letting the key go is this
    // page's own stop, through its VolumeKeys.
    function beginByKey() {
        memo.startRecording()
    }

    // The helper that starts the recording stops the speech first; the page
    // says it listens once arecord really runs.
    function startRecording() {
        if (memo.busy || memo.shareOn)
            return
        memo.busy = true
        memo.recording = true
        memo.starting = true
        memo.releasePending = false
        memo.status = "正在打开麦克风..."
        memo.call("voice-start", "", function(status, data) {
            memo.starting = false
            if (status !== 200 || !data || !data.ok) {
                memo.busy = false
                memo.recording = false
                memo.status = "录音没有开始，请再试一次"
            } else if (memo.releasePending) {
                memo.stopRecording()
            } else if (memo.recording) {
                memo.status = "正在听，松开就记下..."
            }
        })
    }

    function stopRecording() {
        if (!memo.recording)
            return
        if (memo.starting) {
            memo.releasePending = true
            return
        }
        memo.recording = false
        memo.status = "正在记..."
        memo.call("voice-memo", "", function(status, data) {
            memo.busy = false
            if (status === 200 && data && data.ok && data.text) {
                memo.lastText = data.text
                memo.status = "记下了"
            } else if (data && data.id) {
                // The sound is on the pen: it is a memo already, only without its words yet.
                memo.lastText = ""
                memo.status = data.error === "no_speech" ? "声音已保存，没转成字" : "记在笔上了，回家再变成字"
            } else if (data && data.error !== "no_speech") {
                memo.status = "保存失败，请再试一次"
            } else {
                memo.status = "没有听清，请再说一遍"
            }
            memo.refresh()
        })
    }

    function showState(data) {
        if (!data || !data.ok)
            return
        memo.kept = data.count
        memo.waiting = data.waiting
        memo.shareOn = data.share && data.share.on === true
        memo.shareUrl = data.share && data.share.url ? data.share.url : ""
        memo.shareError = data.share && data.share.error ? data.share.error : ""
    }

    function refresh() {
        memo.call("rec-memo-state", "", function(status, data) {
            if (status === 200)
                memo.showState(data)
        })
    }

    function sync() {
        memo.call("rec-memo-sync-start", "", function() {})
    }

    function toggleShare() {
        if (memo.busy)
            return
        memo.busy = true
        memo.call(memo.shareOn ? "rec-share-off" : "rec-share-on", "", function(status, data) {
            memo.busy = false
            if (status === 200 && data && data.ok && data.share) {
                memo.shareOn = data.share.on === true
                memo.shareUrl = data.share.url || ""
            } else if (data && !data.ok) {
                memo.status = data.error === "no_wifi" ? "请先连上同一个 Wi-Fi" : "传输没有开启，请重试"
            }
            memo.refresh()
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
        y: 30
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
        y: 52
        width: parent.width - 16
        height: 48
        radius: 8
        color: "#111638"
        border.color: memo.busy ? "#ffd35e" : "#3f4882"
        border.width: 1

        Text {
            anchors.fill: parent
            anchors.margins: 8
            text: memo.recording ? "请说话..." :
                  (memo.lastText !== "" ? memo.lastText : "上一条速记会显示在这里")
            font.pixelSize: 14
            color: memo.lastText !== "" ? "#fff7df" : "#8b94c8"
            wrapMode: Text.Wrap
            elide: Text.ElideRight
        }
    }

    // The say button keeps its height and gives half its width to 传到手机.
    Rectangle {
        x: 8
        y: 106
        width: 148
        height: 44
        radius: 22
        color: memo.recording ? "#e5a92e" : (talkArea.pressed ? "#e5a92e" : "#ffd35e")
        border.color: memo.recording ? "#fff7df" : "#ffd35e"
        border.width: memo.recording ? 2 : 1

        Text {
            anchors.centerIn: parent
            text: memo.recording ? "松开，记下" : (memo.busy ? "请稍等..." : "按住说话")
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

    // 传到手机: the recorder's own share, the same word and the same verbs.
    Rectangle {
        x: 164
        y: 106
        width: 148
        height: 44
        radius: 22
        color: shareArea.pressed ? "#303a72" : "#1a214a"
        border.color: memo.shareOn ? "#ffd35e" : "#5b659e"
        border.width: memo.shareOn ? 2 : 1

        Text {
            anchors.centerIn: parent
            text: "传到手机"
            font.pixelSize: 16
            font.bold: true
            color: "#ffe9ad"
        }

        MouseArea {
            id: shareArea
            anchors.fill: parent
            enabled: !memo.busy
            onClicked: memo.toggleShare()
        }
    }

    Text {
        x: 8
        y: 152
        width: parent.width - 16
        height: 18
        text: memo.shareError === "no_wifi" ? "笔和手机连同一个 Wi-Fi 后可导出"
              : (memo.kept > 0 ? "笔上存着 " + memo.kept + " 条速记" + (memo.waiting > 0 ? "，" + memo.waiting + " 条等回家变成字" : "")
                 : "速记的声音留在笔上，和录音一起")
        font.pixelSize: 14
        color: "#8b94c8"
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
    }

    ShareQrPanel {
        anchors.fill: parent
        z: 1
        visible: memo.shareOn && memo.shareUrl !== ""
        address: visible ? memo.shareUrl : ""
        onCloseRequested: memo.toggleShare()
    }

    Timer {
        interval: 3000
        repeat: true
        running: memo.visible && !memo.busy && (memo.waiting > 0 || memo.shareOn)
        onTriggered: memo.refresh()
    }

    Component.onCompleted: {
        memo.refresh()
        memo.sync()
    }

    VolumeKeys {
        page: memo
        onTalkPressed: memo.startRecording()
        onTalkReleased: memo.stopRecording()
        onBack: memo.goBack()
    }
}
