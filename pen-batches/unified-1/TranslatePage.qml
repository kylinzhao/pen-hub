// TranslatePage.qml: 对话翻译 inside /oem/bin/dicpen, our own page (the factory
// one needs the home network). The pen's side keys come first: hold 音量减 and
// speak Chinese, hold 音量加 and speak the other language; release, and the pen
// shows and says it in the other language. A tap on either key moves the other
// language on (英语, 日语, 法语); the two big buttons do the same for a finger.
// At home the hub hears and interprets; away from home the plan hears Chinese
// and English, GLM interprets, and the plan's voice says it (translate_once.sh).
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"

Item {
    id: tr

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    property bool slidePopEnabled: true
    property bool hideStockStatusBar: true

    // The language on the other side: its code, as the hub and the pen name it, and its Chinese name.
    readonly property var others: [["en", "英语"], ["ja", "日语"], ["fr", "法语"]]
    property int other: 0
    // The turn being recorded, "zh>en" or "en>zh"; what was said last and what it is in the other language.
    property string dir: ""
    property string lastIn: ""
    property string lastOut: ""
    property string status: "按住音量键说话，松开就翻译"
    property bool busy: false
    property bool recording: false

    function call(verb, body, onDone) {
        var xhr = new XMLHttpRequest()
        xhr.open("POST", "http://127.0.0.1:18791/" + verb, true)
        // Hearing and interpreting can take a while on a slow link.
        xhr.timeout = 45000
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
            tr.busy = false
            tr.recording = false
            tr.status = "等太久了，请再试一次"
        }
        xhr.send(body)
    }

    function goBack() {
        tr.call("stop-tts", "", function() {})
        PenSettings.pageStack.pop()
    }

    function otherCode() {
        return tr.others[tr.other][0]
    }

    function otherName() {
        return tr.others[tr.other][1]
    }

    function nextLanguage() {
        if (tr.busy)
            return
        tr.other = (tr.other + 1) % tr.others.length
    }

    // which: "zh" to speak Chinese and hear the other language, "other" for the other way round.
    function startTalk(which) {
        if (tr.busy)
            return
        tr.dir = which === "zh" ? "zh>" + tr.otherCode() : tr.otherCode() + ">zh"
        tr.busy = true
        tr.recording = true
        tr.status = "正在打开麦克风..."
        tr.call("tr-start", tr.dir, function(status, data) {
            if (status !== 200 || !data || !data.ok) {
                tr.busy = false
                tr.recording = false
                tr.status = "录音没有开始，请再试一次"
            } else if (tr.recording) {
                tr.status = which === "zh" ? "正在听中文，松开就翻译..." : "正在听" + tr.otherName() + "，松开就翻译..."
            }
        })
    }

    function stopTalk() {
        if (!tr.recording)
            return
        tr.recording = false
        tr.status = "正在翻译..."
        tr.call("tr-stop", tr.dir, function(status, data) {
            tr.busy = false
            tr.showAnswer(status === 200 ? data : null)
        })
    }

    function showAnswer(data) {
        if (data && data.ok && data.text) {
            if (data.heard)
                tr.lastIn = data.heard
            tr.lastOut = data.text
            tr.status = ""
        } else if (!data || data.error === "offline") {
            tr.status = "现在没有网络，连不上大脑"
        } else if (data.error === "no_speech") {
            tr.status = "没有听清，请再说一遍"
        } else if (data.error === "asr_unavailable") {
            tr.status = "这种语言现在听不了，请说中文或英语"
        } else {
            tr.status = "大脑暂时没有回答，请再说一次"
        }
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
            onClicked: tr.goBack()
        }

        Text {
            x: 66
            anchors.verticalCenter: parent.verticalCenter
            text: "对话翻译"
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

    // The pair of languages, as one button for a finger: a tap moves the other
    // language on, the same as a tap on a volume key.
    Rectangle {
        x: 8
        y: 32
        width: 150
        height: 44
        radius: 22
        color: pairArea.pressed ? "#3a2f14" : "#2a2410"
        border.color: "#ffd35e"
        border.width: 1

        Text {
            anchors.centerIn: parent
            text: "中文 ＞ " + tr.otherName()
            font.pixelSize: 16
            font.bold: true
            color: "#ffd35e"
        }

        MouseArea {
            id: pairArea
            anchors.fill: parent
            onClicked: tr.nextLanguage()
        }
    }

    Text {
        x: 166
        y: 32
        width: parent.width - 174
        height: 44
        verticalAlignment: Text.AlignVCenter
        text: "轻按音量键换语言"
        font.pixelSize: 14
        color: "#8b94c8"
        wrapMode: Text.Wrap
    }

    // What was said, and what it is in the other language; the status until then.
    Rectangle {
        x: 8
        y: 80
        width: parent.width - 16
        height: 38
        radius: 8
        color: "#111638"
        border.color: tr.busy ? "#ffd35e" : "#3f4882"
        border.width: 1

        Text {
            x: 8
            y: 2
            width: parent.width - 16
            height: 18
            verticalAlignment: Text.AlignVCenter
            text: tr.status !== "" ? tr.status
                  : (tr.lastIn !== "" ? tr.lastIn : (tr.recording ? "请说话..." : "译文会显示在这里"))
            font.pixelSize: 14
            color: tr.busy || tr.recording ? "#ffd35e" : (tr.lastIn !== "" ? "#8b94c8" : "#c9cff2")
            elide: Text.ElideRight
        }

        Text {
            x: 8
            y: 19
            width: parent.width - 16
            height: 17
            verticalAlignment: Text.AlignVCenter
            text: tr.lastOut
            font.pixelSize: 14
            color: "#fff7df"
            elide: Text.ElideRight
        }
    }

    // The two ways of the talk, each the same as holding its key.
    Row {
        y: 122
        x: 8
        spacing: 8

        Rectangle {
            width: 148
            height: 44
            radius: 22
            color: tr.recording && tr.dir === "zh>" + tr.otherCode() ? "#e5a92e" : (zhTalk.pressed ? "#e5a92e" : "#ffd35e")

            Text {
                anchors.centerIn: parent
                text: "音量减：说中文"
                font.pixelSize: 16
                font.bold: true
                color: "#0a0d22"
            }

            MouseArea {
                id: zhTalk
                anchors.fill: parent
                enabled: !tr.busy || tr.recording
                onPressed: tr.startTalk("zh")
                onReleased: tr.stopTalk()
                onCanceled: tr.stopTalk()
            }
        }

        Rectangle {
            width: 148
            height: 44
            radius: 22
            color: tr.recording && tr.dir === tr.otherCode() + ">zh" ? "#e5a92e" : (otherTalk.pressed ? "#e5a92e" : "#ffd35e")

            Text {
                anchors.centerIn: parent
                text: "音量加：说" + tr.otherName()
                font.pixelSize: 16
                font.bold: true
                color: "#0a0d22"
            }

            MouseArea {
                id: otherTalk
                anchors.fill: parent
                enabled: !tr.busy || tr.recording
                onPressed: tr.startTalk("other")
                onReleased: tr.stopTalk()
                onCanceled: tr.stopTalk()
            }
        }
    }

    VolumeKeys {
        page: tr
        onTalkPressed: tr.startTalk(key === "down" ? "zh" : "other")
        onTalkReleased: tr.stopTalk()
        onTapped: tr.nextLanguage()
        onBack: tr.goBack()
    }
}
