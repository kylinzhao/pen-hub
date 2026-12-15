// ChatPage.qml: AI 聊天 inside /oem/bin/dicpen. The pen's side keys come first:
// hold a volume key and talk, release to ask; tap one to ask the next or the
// previous ready question; the back key returns. The screen's buttons do the
// same for a finger. The pen records (arecord), the helper sends the WAV to the
// home hub, which hears it and answers with Hermes or the GLM fallback; the
// answer is shown and spoken. Away from home the same recording is heard by the
// Ark Agent Plan's recogniser (arkasr.so), and the four ready questions work
// wherever the pen has a network (ask_once.sh). Keys: VolumeKeys.qml.
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"

Item {
    id: chat

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    property bool slidePopEnabled: true
    property bool hideStockStatusBar: true

    property string status: "按住音量键说话，松开就问；轻按换题"
    property string answer: ""
    property bool busy: false
    property bool recording: false
    property bool searched: false
    property int selected: 0

    readonly property var quickQuestions: ["今天天气怎么样？", "为什么天空是蓝色的？", "恐龙为什么会灭绝？", "讲一个笑话"]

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
            chat.busy = false
            chat.recording = false
            chat.status = "等太久了，请再试一次"
        }
        xhr.send(body)
    }

    function showAnswer(data) {
        if (data && data.ok && data.text && data.text.length > 0) {
            chat.answer = data.text
            chat.searched = data.searched === true
            chat.status = data.searched === true ? "查了资料，回答如下" : "回答如下"
        } else if (data && data.error === "offline") {
            chat.status = "现在没有网络，连不上大脑"
        } else if (data && data.error === "no_speech") {
            chat.status = "没有听清，请再说一遍"
        } else if (data && data.error === "asr_unavailable") {
            chat.status = "语音识别暂时用不了，请点下面的问题"
        } else if (data && data.error === "brain_down") {
            chat.answer = ""
            chat.status = "家里的大脑没有回应，请稍后再说"
        } else if (data && data.error === "no_cloud_key") {
            chat.status = "没有网络，也没有可用的大脑"
        } else {
            chat.status = "没有听清，请再说一遍"
        }
    }

    function goBack() {
        chat.call("stop-tts", "", function() {})
        PenSettings.pageStack.pop()
    }

    // The ready question "steps" places away from the one asked last; a tap on
    // the key nearer the tip goes forward.
    function stepBy(steps) {
        if (chat.busy || chat.recording)
            return
        var count = chat.quickQuestions.length
        chat.selected = (chat.selected + steps + count) % count
        chat.ask(chat.quickQuestions[chat.selected])
    }

    // The helper that starts the recording stops the speech first (measured in
    // the real app, 2026-12-15 17:38: arecord ran 0.92 s after the key went
    // down, 0.48 of them the long press); the page says it listens only then.
    function startRecording() {
        if (chat.busy && !chat.recording)
            return
        chat.busy = true
        chat.recording = true
        chat.status = "正在打开麦克风..."
        chat.answer = ""
        chat.call("voice-start", "", function(status, data) {
            if (status !== 200) {
                chat.busy = false
                chat.recording = false
                chat.status = "录音没有开始，请再试一次"
            } else if (chat.recording) {
                chat.status = "正在听，松开就回答..."
            }
        })
    }

    function stopRecording() {
        if (!chat.recording)
            return
        chat.recording = false
        chat.status = "正在想..."
        chat.call("voice-ask", "", function(status, data) {
            chat.busy = false
            chat.showAnswer(status === 200 ? data : null)
        })
    }

    function ask(question) {
        if (chat.busy)
            return
        chat.busy = true
        chat.answer = ""
        chat.status = "正在想..."
        chat.call("ask", question, function(status, data) {
            chat.busy = false
            chat.showAnswer(status === 200 ? data : null)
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
            onClicked: chat.goBack()
        }

        Text {
            x: 66
            anchors.verticalCenter: parent.verticalCenter
            text: "AI 聊天"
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

    // What is happening
    Text {
        x: 60
        y: 32
        width: parent.width - 68
        height: 20
        verticalAlignment: Text.AlignVCenter
        text: chat.status
        font.pixelSize: 14
        font.bold: true
        color: chat.busy ? "#ffd35e" : "#8b94c8"
        elide: Text.ElideRight
    }

    // The answer
    Rectangle {
        x: 8
        y: 54
        width: parent.width - 16
        height: 64
        radius: 8
        color: "#111638"
        border.color: chat.busy ? "#ffd35e" : "#3f4882"
        border.width: 1

        Text {
            anchors.fill: parent
            anchors.margins: 8
            text: chat.answer !== "" ? chat.answer : (chat.recording ? "请说话..." : "答案会显示在这里")
            font.pixelSize: 14
            color: chat.answer !== "" ? "#fff7df" : "#8b94c8"
            wrapMode: Text.Wrap
            elide: Text.ElideRight
        }
    }

    // Hold to talk, the same as holding a volume key.
    Rectangle {
        x: 8
        y: 122
        width: 138
        height: 44
        radius: 22
        color: chat.recording ? "#e5a92e" : (talkArea.pressed ? "#e5a92e" : "#ffd35e")
        border.color: chat.recording ? "#fff7df" : "#ffd35e"
        border.width: chat.recording ? 2 : 1

        Text {
            anchors.centerIn: parent
            text: chat.recording ? "松开，我来回答" : (chat.busy ? "请稍等..." : "按住说话")
            font.pixelSize: 16
            font.bold: true
            color: "#0a0d22"
        }

        MouseArea {
            id: talkArea
            anchors.fill: parent
            enabled: !chat.busy || chat.recording
            onPressed: chat.startRecording()
            onReleased: chat.stopRecording()
            onCanceled: chat.stopRecording()
        }
    }

    // The ready question that a tap on a volume key has brought here: one
    // button asks it, a tap on the key moves to the next.
    Rectangle {
        x: 154
        y: 122
        width: parent.width - 162
        height: 44
        radius: 22
        color: chipArea.pressed ? "#3a2f14" : "#1f2756"
        border.color: "#ffd35e"
        border.width: 1

        Text {
            anchors.fill: parent
            anchors.margins: 6
            verticalAlignment: Text.AlignVCenter
            horizontalAlignment: Text.AlignHCenter
            text: chat.quickQuestions[chat.selected]
            font.pixelSize: 14
            color: "#ffe9ad"
            elide: Text.ElideRight
        }

        MouseArea {
            id: chipArea
            anchors.fill: parent
            enabled: !chat.busy
            onClicked: chat.ask(chat.quickQuestions[chat.selected])
        }
    }

    VolumeKeys {
        page: chat
        onTalkPressed: chat.startRecording()
        onTalkReleased: chat.stopRecording()
        onTapped: chat.stepBy(key === "down" ? 1 : -1)
        onBack: chat.goBack()
    }
}
