// RecorderPage.qml: 录音笔 inside /oem/bin/dicpen. Tap a volume key (or the
// big button) once to start, talk, tap again to stop: the sound is an MP3 on
// the pen, listed for the phone and the computer. Under 传到手机 the page shows the address a phone opens in its browser
// once it shares the pen's Wi-Fi. Where no Wi-Fi is shared, the pen becomes a
// hotspot of its own and the page shows its name, its password and the address.
// Leaving the page does not end a recording.
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"

Item {
    id: recorder

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    property bool slidePopEnabled: !recorder.shareOn
    property bool hideStockStatusBar: true

    property bool busy: false
    property bool recording: false
    property bool stopping: false
    property int sec: 0
    property int count: 0
    property int totalBytes: 0
    property int freeBytes: 0
    property bool shareOn: false
    property string shareUrl: ""
    property string shareError: ""
    property string notice: ""
    property bool apOn: false          // the pen is a hotspot of its own
    property bool apBusy: false        // a hotspot is being opened
    property string apSsid: ""
    property string apPass: ""

    function call(verb, onDone) {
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
            recorder.busy = false
            recorder.notice = "等太久了，请再试一次"
        }
        xhr.send("")
    }

    function clock(total) {
        var m = Math.floor(total / 60)
        var s = total % 60
        return (m < 10 ? "0" + m : "" + m) + ":" + (s < 10 ? "0" + s : "" + s)
    }

    function sizeText(bytes) {
        return bytes >= 1048576 ? (bytes / 1048576).toFixed(1) + " MB" : Math.round(bytes / 1024) + " KB"
    }

    function showState(data) {
        if (!data || !data.ok)
            return
        if (recorder.recording && data.rec !== true && !recorder.stopping)
            recorder.notice = "录音停了，已经存下"
        recorder.recording = data.rec === true
        recorder.sec = data.sec
        recorder.count = data.count
        recorder.totalBytes = data.bytes
        recorder.freeBytes = data.free
        recorder.shareOn = data.share && data.share.on === true
        recorder.shareUrl = data.share && data.share.url ? data.share.url : ""
        recorder.shareError = data.share && data.share.error ? data.share.error : ""
    }

    function showAp(data) {
        if (!data || !data.ok)
            return
        recorder.apOn = data.ap && data.ap.on === true
        recorder.apSsid = data.ap && data.ap.ssid ? data.ap.ssid : ""
        recorder.apPass = data.ap && data.ap.pass ? data.ap.pass : ""
    }

    // What one tap on 传到手机 asks for. The hotspot is the road where no
    // Wi-Fi is shared with the pen; with one, the recordings are shared on it.
    function shareVerb() {
        if (recorder.apOn)
            return "ap-off"
        if (recorder.shareOn)
            return "rec-share-off"
        if (recorder.shareError === "no_wifi")
            return "ap-on"
        return "rec-share-on"
    }

    function goBack() {
        if (recorder.shareOn || recorder.apOn) {
            recorder.toggleShare()
            return
        }
        PenSettings.pageStack.pop()
    }

    // A hold of a side key on the home opened the page: the recorder begins
    // at once (the owner, 2026-12-19: the hold goes into the function already
    // recording, not merely into the page). A tap of either key or of the
    // page's own button ends it, as ever.
    function beginByKey() {
        recorder.toggle()
    }

    function toggle() {
        if (recorder.busy || recorder.shareOn)
            return
        recorder.busy = true
        recorder.notice = ""
        recorder.stopping = recorder.recording
        recorder.call(recorder.recording ? "rec-stop" : "rec-start", function(status, data) {
            recorder.busy = false
            recorder.stopping = false
            if (data && data.error === "low_space")
                recorder.notice = "笔快满了，先把录音传到手机或电脑，再删掉几条"
            else if (data && data.error === "no_mic")
                recorder.notice = "麦克风正被别的功能用着，关掉它再按一次"
            else if (status !== 200 || !data || !data.ok)
                recorder.notice = "没有成功，请再按一次"
            else
                recorder.showState(data)
            recorder.refresh()
        })
    }

    function toggleShare() {
        if (recorder.busy)
            return
        recorder.busy = true
        recorder.notice = ""
        var opening = recorder.shareVerb() === "ap-on"
        recorder.apBusy = opening
        recorder.call(recorder.shareVerb(), function(status, data) {
            recorder.busy = false
            recorder.apBusy = false
            if (data && data.ap) {
                // The hotspot answers with its own state; the share server it
                // started is read by the next refresh.
                recorder.showAp(data)
                if (status !== 200 || !data.ok)
                    recorder.notice = opening ? "开热点没有成功，请再按一次" : "没有关掉热点，请再按一次"
            } else if (status === 200 && data && data.ok && data.share) {
                recorder.shareOn = data.share.on === true
                recorder.shareUrl = data.share.url || ""
            }
            recorder.refresh()
        })
    }

    function refresh() {
        // The hotspot's name and password come from its own helper, and only
        // while it runs or the pen has no Wi-Fi to share on.
        if (recorder.apOn || recorder.shareError === "no_wifi") {
            recorder.call("ap-state", function(status, data) {
                if (status === 200)
                    recorder.showAp(data)
            })
        }
        recorder.call("rec-state", function(status, data) {
            if (status === 200)
                recorder.showState(data)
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
            onClicked: recorder.goBack()
        }

        Text {
            x: 66
            anchors.verticalCenter: parent.verticalCenter
            text: "录音笔"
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
        text: recorder.notice !== "" ? recorder.notice
              : (recorder.busy ? "请稍等..."
                 : (recorder.recording ? "正在录音 " + recorder.clock(recorder.sec)
                    : (recorder.count > 0 ? "笔上存着 " + recorder.count + " 条录音 · " + recorder.sizeText(recorder.totalBytes)
                       : "按音量键或下面的按钮，开始录音")))
        font.pixelSize: 14
        font.bold: true
        color: recorder.recording ? "#ff9b8f" : "#8b94c8"
        elide: Text.ElideRight
    }

    Rectangle {
        x: 8
        y: 54
        width: 132
        height: 44
        radius: 22
        color: recorder.recording ? (recordArea.pressed ? "#c94b4b" : "#e5675f")
                                  : (recordArea.pressed ? "#e5a92e" : "#ffd35e")
        border.color: recorder.recording ? "#fff7df" : "#ffd35e"
        border.width: 1

        Text {
            anchors.centerIn: parent
            text: recorder.recording ? "停止录音" : "开始录音"
            font.pixelSize: 17
            font.bold: true
            color: "#0a0d22"
        }

        // One small breath while it records; nothing else moves on this page.
        Rectangle {
            visible: recorder.recording
            x: 14
            y: 18
            width: 8
            height: 8
            radius: 4
            color: "#fff7df"
            NumberAnimation on opacity { from: 1.0; to: 0.15; duration: 700; loops: Animation.Infinite }
        }

        MouseArea {
            id: recordArea
            anchors.fill: parent
            enabled: !recorder.busy
            onClicked: recorder.toggle()
        }
    }

    Rectangle {
        x: 148
        y: 54
        width: 164
        height: 44
        radius: 8
        color: "#111638"
        border.color: "#3f4882"
        border.width: 1

        Text {
            anchors.fill: parent
            anchors.margins: 4
            text: "剩余 " + recorder.sizeText(recorder.freeBytes) + "\n约还能录 " + Math.floor(recorder.freeBytes / 245760) + " 分钟"
            font.pixelSize: 14
            color: "#8b94c8"
            verticalAlignment: Text.AlignVCenter
            horizontalAlignment: Text.AlignHCenter
        }
    }

    Rectangle {
        x: 8
        y: 104
        width: 110
        height: 44
        radius: 22
        color: shareArea.pressed ? "#303a72" : "#1a214a"
        border.color: recorder.shareOn ? "#ffd35e" : "#5b659e"
        border.width: recorder.shareOn ? 2 : 1

        Text {
            anchors.centerIn: parent
            text: recorder.apOn ? "关闭热点" : "传到手机"
            font.pixelSize: 16
            font.bold: true
            color: "#ffe9ad"
        }

        MouseArea {
            id: shareArea
            anchors.fill: parent
            enabled: !recorder.busy
            onClicked: recorder.toggleShare()
        }
    }

    Text {
        x: 126
        y: 104
        width: parent.width - 134
        height: 20
        visible: recorder.apOn
        text: "Wi-Fi  " + recorder.apSsid
        font.pixelSize: 14
        color: "#8b94c8"
        verticalAlignment: Text.AlignVCenter
    }

    Text {
        x: 126
        y: 124
        width: parent.width - 134
        height: 20
        visible: recorder.apOn
        text: "密码  " + recorder.apPass
        font.pixelSize: 14
        color: "#8b94c8"
        verticalAlignment: Text.AlignVCenter
    }

    Text {
        x: 126
        y: 144
        width: parent.width - 134
        height: 20
        visible: recorder.apOn
        text: recorder.shareUrl.replace("http://", "")
        font.pixelSize: 14
        color: "#ffd35e"
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
    }

    Text {
        x: 126
        y: 104
        width: parent.width - 134
        height: 44
        verticalAlignment: Text.AlignVCenter
        visible: !recorder.shareOn
        text: recorder.apBusy ? "正在开热点，请稍等..."
              : (recorder.shareError === "no_wifi" ? "笔没有连 Wi-Fi：点传到手机，笔会自己开热点"
                 : (recorder.shareError === "no_server" ? "笔上还没有传输功能" : "笔和手机连同一个 Wi-Fi，再点传到手机"))
        font.pixelSize: 14
        color: "#fff7df"
        wrapMode: Text.Wrap
    }

    ShareQrPanel {
        anchors.fill: parent
        z: 1
        // With the hotspot on, the page itself shows what to join: the phone
        // has to be on the pen's Wi-Fi before the address in the code opens.
        visible: recorder.shareOn && recorder.shareUrl !== "" && !recorder.apOn
        address: visible ? recorder.shareUrl : ""
        onCloseRequested: recorder.toggleShare()
    }

    Timer {
        id: poll
        interval: 1000
        repeat: true
        running: recorder.visible
        onTriggered: {
            // Every second while it records, every two the rest of the time.
            poll.interval = recorder.recording ? 1000 : 2000
            if (!recorder.busy)
                recorder.refresh()
        }
    }

    Component.onCompleted: refresh()

    VolumeKeys {
        page: recorder
        onTalkPressed: recorder.toggle()
        onTapped: recorder.toggle()
        onBack: recorder.goBack()
    }
}
