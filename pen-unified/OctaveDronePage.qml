// OctaveDronePage.qml: 持续音, a root with its fifth and its octave that sounds until
// it is stopped (octave-start, tool drone). Four timbres of the engine: 坦布拉,
// 管风琴, 弦乐, 正弦. The key or the timbre changes by starting again, which the
// engine fades in; stopping fades out. 跟唱测一下 stops the drone, listens for four
// seconds the way 长音 does, and shows how far the voice was from the root and
// how it vibrated; one tap brings the drone back. The key and the timbre are
// remembered (octave-db).
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"
import "PenKit.js" as Kit

Item {
    id: page

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    property bool slidePopEnabled: true
    property bool hideStockStatusBar: true

    // The four timbres of design 3.11: the engine's word, and the Chinese
    property var timbres: [["tanpura", "坦布拉"], ["organ", "管风琴"], ["string", "弦乐"], ["sine", "正弦"]]

    property int key: 0
    property int timbre: 0
    property int a4: 440
    property string naming: "#"
    property bool calm: false
    property bool sounding: false
    property bool listening: false
    property string verdict: ""
    property real phase: 0
    property double listenAt: 0

    readonly property int rootMidi: 48
    readonly property int listenMs: 4000

    function noteName(pc) {
        var sharp = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
        var flat = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
        return (page.naming === "b" ? flat : sharp)[pc]
    }

    function hz(midi) {
        return page.a4 * Math.pow(2, (midi - 69) / 12)
    }

    function save() {
        Kit.post("octave-db", JSON.stringify({set: {drone_key: page.key, drone_timbre: page.timbre}}), function() {})
    }

    function start() {
        Kit.post("octave-start", JSON.stringify({tool: "drone", root: page.rootMidi + page.key, timbre: page.timbres[page.timbre][0], a4: page.a4}), function(status, data) {
            if (data && data.ok)
                page.sounding = true
        })
    }

    function stop() {
        pulse.stop()
        page.sounding = false
        Kit.post("octave-stop", '{"what":"drone"}', function() {})
    }

    function toggle() {
        if (page.sounding)
            stop()
        else
            start()
    }

    // A new key or timbre is a new start, which the engine fades in
    function again() {
        save()
        if (page.sounding)
            start()
    }

    function step(delta) {
        page.key = (page.key + delta + 12) % 12
        again()
    }

    function pick(i) {
        page.timbre = i
        again()
    }

    // 跟唱: the drone stops, the microphone listens for four seconds, the drone returns on a tap
    function singAlong() {
        stop()
        page.listening = true
        page.verdict = ""
        page.listenAt = Date.now()
        Kit.post("octave-start", JSON.stringify({tool: "hold", a4: page.a4}), function(status, data) {
            if (data && data.ok)
                heard.restart()
        })
    }

    // Four seconds of song, then the last state is the verdict
    function finish() {
        if (Date.now() - page.listenAt < page.listenMs) {
            heard.restart()
            return
        }
        Kit.readState("octave-hold", function(frame) {
            page.listening = false
            Kit.post("octave-stop", '{"what":"capture"}', function() {})
            if (frame.phase !== "sing" && frame.off === undefined) {
                page.verdict = "没有听到声音，再试一次"
                return
            }
            page.verdict = "偏差 " + (frame.off > 0 ? "+" : "") + Math.round(frame.off) + " 音分 · 颤音 "
                    + Kit.fmt1(frame.vib_hz) + " Hz " + Kit.fmt0(frame.vib) + " 音分"
        }, function() {
            page.listening = false
            page.verdict = "没有听到声音，再试一次"
        })
    }

    Timer {
        id: heard
        interval: 100
        onTriggered: page.finish()
    }

    // The rings breathe while the drone sounds: opacity only, and not at all on 减弱
    Timer {
        id: pulse
        interval: 90
        repeat: true
        running: page.sounding && !page.calm && page.visible
        onTriggered: page.phase = (page.phase + 0.07) % (Math.PI * 2)
    }

    function leave() {
        stop()
        if (page.listening)
            Kit.post("octave-stop", '{"what":"capture"}', function() {})
        PenSettings.pageStack.pop()
    }

    Component.onCompleted: {
        Kit.post("octave-db", JSON.stringify({get: ["drone_key", "drone_timbre", "settings"]}), function(status, data) {
            if (!data || !data.ok)
                return
            if (data.values.drone_key !== null)
                page.key = data.values.drone_key % 12
            if (data.values.drone_timbre !== null && data.values.drone_timbre < 4)
                page.timbre = data.values.drone_timbre
            var s = data.values.settings
            if (s) {
                if (s.a4)
                    page.a4 = s.a4
                if (s.naming)
                    page.naming = s.naming
                page.calm = s.flicker === "reduced"
            }
        })
    }

    Component.onDestruction: {
        Kit.post("octave-stop", '{"what":"drone"}', function() {})
        if (page.listening)
            Kit.post("octave-stop", '{"what":"capture"}', function() {})
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#080c24" }
            GradientStop { position: 1.0; color: "#151b42" }
        }
    }

    // Header: back, the title, and the key
    Item {
        id: header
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
                font.pixelSize: 13
                font.bold: true
                color: "#ffe9ad"
            }

            MouseArea {
                id: backArea
                anchors.fill: parent
                onClicked: page.leave()
            }
        }

        Text {
            x: 66
            anchors.verticalCenter: parent.verticalCenter
            text: "持续音"
            font.pixelSize: 15
            font.bold: true
            color: "#ffe9ad"
        }

        Text {
            x: 222
            anchors.verticalCenter: parent.verticalCenter
            text: "调"
            font.pixelSize: 11
            color: "#35d6ff"
        }

        Text {
            x: 240
            width: 28
            anchors.verticalCenter: parent.verticalCenter
            horizontalAlignment: Text.AlignHCenter
            text: page.noteName(page.key)
            font.pixelSize: 15
            font.bold: true
            color: "#ffe9ad"
        }

        Repeater {
            model: [-1, 1]

            Rectangle {
                property int delta: modelData
                x: modelData < 0 ? 272 : 296
                y: 4
                width: 20
                height: 20
                radius: 10
                color: stepArea.pressed ? "#303a72" : "#1a214a"
                border.color: "#35d6ff"
                border.width: 1

                Text {
                    anchors.centerIn: parent
                    text: modelData < 0 ? "<" : ">"
                    font.pixelSize: 12
                    font.bold: true
                    color: "#35d6ff"
                }

                MouseArea {
                    id: stepArea
                    anchors.fill: parent
                    onClicked: page.step(delta)
                }
            }
        }

        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: 1
            color: "#38417a"
        }
    }

    // Three rings about the root: they breathe while the drone sounds
    Repeater {
        model: [30, 22, 14]

        Rectangle {
            property int k: index
            x: 80 - modelData
            y: 94 - modelData
            width: modelData * 2
            height: modelData * 2
            radius: modelData
            color: "transparent"
            border.color: page.sounding ? "#ffd35e" : "#5b659e"
            border.width: 2
            opacity: page.sounding && !page.calm ? 0.55 + 0.45 * Math.sin(page.phase - k * 1.1) : 1
        }
    }

    Text {
        x: 62
        y: 86
        width: 36
        horizontalAlignment: Text.AlignHCenter
        text: page.noteName(page.key) + "3"
        font.pixelSize: 12
        font.bold: true
        color: "#ffe9ad"
    }

    Text {
        x: 146
        y: 34
        width: 170
        text: page.hz(page.rootMidi + page.key).toFixed(1) + " Hz"
        font.pixelSize: 17
        font.bold: true
        color: "#ffd35e"
    }

    Text {
        x: 146
        y: 56
        width: 170
        text: page.noteName(page.key) + "3 + " + page.noteName((page.key + 7) % 12) + "3 + " + page.noteName(page.key) + "4"
        font.pixelSize: 10
        color: "#8b94c8"
    }

    Row {
        x: 146
        y: 74
        spacing: 4

        Repeater {
            model: page.timbres

            Rectangle {
                property int i: index
                width: 39
                height: 17
                radius: 8
                color: chipArea.pressed ? "#1f3a35" : "#111638"
                border.color: index === page.timbre ? "#43d98a" : "#2a5a48"
                border.width: index === page.timbre ? 2 : 1

                Text {
                    anchors.centerIn: parent
                    text: modelData[1]
                    font.pixelSize: 9
                    font.bold: true
                    color: index === page.timbre ? "#43d98a" : "#8b94c8"
                }

                MouseArea {
                    id: chipArea
                    anchors.fill: parent
                    onClicked: page.pick(i)
                }
            }
        }
    }

    Rectangle {
        x: 146
        y: 102
        width: 78
        height: 30
        radius: 15
        color: playArea.pressed ? "#e3dcc4" : "#fff7df"
        border.color: page.sounding ? "#ffd35e" : "#fff7df"
        border.width: page.sounding ? 2 : 1

        Text {
            anchors.centerIn: parent
            text: page.sounding ? "停止" : "播放"
            font.pixelSize: 15
            font.bold: true
            color: "#0a0d22"
        }

        MouseArea {
            id: playArea
            anchors.fill: parent
            onClicked: page.toggle()
        }
    }

    Rectangle {
        x: 232
        y: 102
        width: 84
        height: 30
        radius: 15
        color: singArea.pressed ? "#e5a92e" : "#ffd35e"
        border.color: "#ffd35e"
        border.width: 1

        Text {
            anchors.centerIn: parent
            text: "跟唱测一下"
            font.pixelSize: 12
            font.bold: true
            color: "#0a0d22"
        }

        MouseArea {
            id: singArea
            anchors.fill: parent
            onClicked: page.singAlong()
        }
    }

    Text {
        x: 146
        y: 138
        width: 170
        height: 18
        verticalAlignment: Text.AlignVCenter
        text: page.listening ? "跟着唱 " + Math.max(0, Math.ceil((page.listenMs - (Date.now() - page.listenAt)) / 1000)) + " 秒" : page.verdict
        font.pixelSize: 11
        color: page.listening ? "#35d6ff" : "#fff7df"
        elide: Text.ElideRight
    }

    // The hint row: a word a role, value cyan, mode green, action white
    Row {
        y: 158
        anchors.horizontalCenter: parent.horizontalCenter
        spacing: 18

        Text {
            text: "调"
            font.pixelSize: 10
            color: "#35d6ff"
        }
        Text {
            text: "音色"
            font.pixelSize: 10
            color: "#43d98a"
        }
        Text {
            text: "播放 / 跟唱"
            font.pixelSize: 10
            color: "#fff7df"
        }
    }
}
