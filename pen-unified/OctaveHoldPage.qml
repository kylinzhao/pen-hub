// OctaveHoldPage.qml: 长音稳定度. Hold a note for two seconds or more and the engine
// (octave-start, tool hold) scores how steady it was: 偏差 from the target, 抖动,
// 漂移 a minute, and 颤音. The page reads the state file and draws the last six
// seconds of the pitch as a line, green while it is in tune. 目标 follows the note
// sung, or is pinned to one: then only that note counts, and the page says so
// when another is sung. On leave the last twelve takes go into the toolbox's
// memory with the target (octave-db).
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

    property var views: [["track", "轨迹"], ["meter", "仪表"], ["history", "历史"]]
    property string view: "track"
    // -1 is 自动: the target is the note sung. Pinned, it is a note from C2 (36) to C6 (84).
    property int target: -1
    property int a4: 440
    property string naming: "#"
    property bool listening: false
    property var frame: ({})
    property var hist: []
    readonly property int bandTop: 36
    readonly property int bandBottom: 100
    readonly property int centre: 68
    readonly property int semitone: 62

    function noteName(midi) {
        var sharp = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
        var flat = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
        var n = Math.round(midi)
        return (page.naming === "b" ? flat : sharp)[((n % 12) + 12) % 12] + (Math.floor(n / 12) - 1)
    }

    // Whether the note sung is the one that counts
    function onTarget() {
        return page.target < 0 || (page.frame.midi !== undefined && Math.abs(page.frame.midi - page.target) <= 0.5)
    }

    function save() {
        Kit.post("octave-db", JSON.stringify({set: {hold_target: page.target, hold_hist: page.hist}}), function() {})
    }

    function start() {
        Kit.post("octave-start", JSON.stringify({tool: "hold", a4: page.a4}), function(status, data) {
            if (!data || !data.ok)
                return
            page.frame = ({})
            page.listening = true
            readOnce()
        })
    }

    // 停止 freezes: the state stays as the engine last wrote it, with the final score
    function stop() {
        if (page.listening && page.frame.score !== undefined && onTarget())
            keep(page.frame.note, page.frame.score)
        page.listening = false
        Kit.post("octave-stop", '{"what":"capture"}', function() {})
    }

    function toggle() {
        if (page.listening)
            stop()
        else
            start()
    }

    function keep(note, score) {
        var next = page.hist.slice(-11)
        next.push({note: note, score: score})
        page.hist = next
    }

    // One read at a time: the next follows the answer, so a slow hook is never buried
    function readOnce() {
        if (!page.listening)
            return
        Kit.readState("octave-hold", function(frame) {
            page.frame = frame
            track.requestPaint()
            if (page.listening)
                read.restart()
        }, function() { if (page.listening) read.restart() })
    }

    Timer {
        id: read
        interval: 83
        onTriggered: page.readOnce()
    }

    // A point of the track: {t, cents} or [t, cents], whichever the engine writes
    function point(p) {
        return p instanceof Array ? p : [p.t, p.cents]
    }

    // The last take: the score and its stars (three above 90, two above 75, one above 60)
    function stars() {
        var n = page.hist.length
        if (n === 0)
            return 0
        var s = page.hist[n - 1].score
        return s >= 90 ? 3 : (s >= 75 ? 2 : (s >= 60 ? 1 : 0))
    }

    function average() {
        var sum = 0
        for (var i = 0; i < page.hist.length; i++)
            sum += page.hist[i].score
        return page.hist.length ? Math.round(sum / page.hist.length) : 0
    }

    function best() {
        var top = 0
        for (var i = 0; i < page.hist.length; i++)
            top = Math.max(top, page.hist[i].score)
        return top
    }

    // The target stepper: from 自动 to the note sung, then up a semitone a tap,
    // and back to 自动 past the top (and the other way at the bottom)
    function step(delta) {
        if (page.target < 0)
            page.target = page.frame.midi === undefined ? (delta > 0 ? 36 : 84) : Math.round(page.frame.midi)
        else
            page.target += delta
        if (page.target > 84 || page.target < 36)
            page.target = -1
        save()
    }

    function leave() {
        stop()
        save()
        PenSettings.pageStack.pop()
    }

    Component.onCompleted: {
        Kit.post("octave-db", JSON.stringify({get: ["hold_target", "hold_hist", "settings"]}), function(status, data) {
            if (!data || !data.ok)
                return
            if (data.values.hold_target !== null && (data.values.hold_target === -1 || (data.values.hold_target >= 36 && data.values.hold_target <= 84)))
                page.target = data.values.hold_target
            if (data.values.hold_hist instanceof Array)
                page.hist = data.values.hold_hist.slice(-12)
            var s = data.values.settings
            if (s) {
                if (s.a4)
                    page.a4 = s.a4
                if (s.naming)
                    page.naming = s.naming
            }
        })
    }

    Component.onDestruction: {
        Kit.post("octave-stop", '{"what":"capture"}', function() {})
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#080c24" }
            GradientStop { position: 1.0; color: "#151b42" }
        }
    }

    // Header: back, the title, and the target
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
            text: "长音稳定度"
            font.pixelSize: 15
            font.bold: true
            color: "#ffe9ad"
        }

        Text {
            x: 196
            anchors.verticalCenter: parent.verticalCenter
            text: "目标"
            font.pixelSize: 11
            color: "#35d6ff"
        }

        Text {
            x: 222
            width: 48
            anchors.verticalCenter: parent.verticalCenter
            horizontalAlignment: Text.AlignHCenter
            text: page.target < 0 ? "自动" : noteName(page.target)
            font.pixelSize: 14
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

    // 轨迹: the last six seconds of the pitch, and the target as a dashed line
    Canvas {
        id: track
        x: 6
        y: page.bandTop
        width: 308
        height: page.bandBottom - page.bandTop
        visible: page.view === "track"
        onPaint: {
            var ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            ctx.strokeStyle = "#ffd35e"
            ctx.lineWidth = 1
            // The target line, dashed by hand: the Qt 5.9 canvas has no setLineDash
            // (found on the pen on 2026-12-15).
            ctx.beginPath()
            for (var dash = 0; dash < width; dash += 8) {
                ctx.moveTo(dash, page.centre - page.bandTop + 0.5)
                ctx.lineTo(Math.min(dash + 4, width), page.centre - page.bandTop + 0.5)
            }
            ctx.stroke()
            var points = page.frame.track
            if (!(points instanceof Array) || points.length < 2)
                return
            var end = point(points[points.length - 1])[0]
            var last = null
            ctx.lineWidth = 2
            for (var i = 0; i < points.length; i++) {
                var p = point(points[i])
                if (last) {
                    ctx.strokeStyle = Math.abs(p[1]) <= 5 ? "#43d98a" : "#35d6ff"
                    ctx.beginPath()
                    ctx.moveTo((last[0] - end) * width / 6 + width, page.centre - page.bandTop - last[1] * page.semitone / 100)
                    ctx.lineTo((p[0] - end) * width / 6 + width, page.centre - page.bandTop - Math.max(-45, Math.min(45, p[1])) * page.semitone / 100)
                    ctx.stroke()
                }
                last = p
            }
        }
    }

    // 仪表: the four readouts as four bars
    Row {
        x: 16
        y: page.bandTop + 4
        spacing: 42
        visible: page.view === "meter"

        Repeater {
            model: [["偏差", Math.abs(page.frame.off || 0), 50], ["抖动", page.frame.wob || 0, 40], ["漂移", Math.abs(page.frame.drift || 0), 40], ["颤音", page.frame.vib || 0, 50]]

            Item {
                property var gauge: modelData
                width: 30
                height: 60

                Rectangle {
                    x: 11
                    y: 50 - Math.min(1, gauge[1] / gauge[2]) * 50
                    width: 8
                    height: Math.min(1, gauge[1] / gauge[2]) * 50
                    radius: 4
                    color: "#35d6ff"
                }

                Rectangle {
                    x: 10
                    y: 0
                    width: 10
                    height: 50
                    radius: 5
                    color: "transparent"
                    border.color: "#3f4882"
                    border.width: 1
                }

                Text {
                    y: 50
                    width: 30
                    horizontalAlignment: Text.AlignHCenter
                    text: gauge[0]
                    font.pixelSize: 9
                    color: "#8b94c8"
                }
            }
        }
    }

    // 历史: twelve bars, the average as a line, and the best
    Row {
        x: 16
        y: page.bandTop
        height: page.bandBottom - page.bandTop
        visible: page.view === "history"

        Repeater {
            model: page.hist

            Rectangle {
                property real score: modelData.score
                x: index * 24
                y: 60 - score * 0.6
                width: 16
                height: score * 0.6
                radius: 3
                color: score >= 90 ? "#43d98a" : "#ffd35e"

                Text {
                    y: 62
                    width: 16
                    horizontalAlignment: Text.AlignHCenter
                    text: modelData.note
                    font.pixelSize: 7
                    color: "#8b94c8"
                }
            }
        }
    }

    Rectangle {
        visible: page.view === "history" && page.hist.length > 0
        x: 12
        y: page.bandTop + 60 - page.average() * 0.6
        width: 290
        height: 1
        color: "#35d6ff"
    }

    Text {
        visible: page.view === "history" && page.hist.length === 0
        x: 16
        y: 60
        width: 280
        horizontalAlignment: Text.AlignHCenter
        text: "唱完一次长音，分数会留在这里"
        font.pixelSize: 11
        color: "#8b94c8"
    }

    Text {
        visible: page.view === "history" && page.hist.length > 0
        x: 258
        y: page.bandTop
        width: 56
        text: "平均 " + page.average() + "\n最好 " + page.best()
        font.pixelSize: 10
        color: "#35d6ff"
    }

    Text {
        x: 6
        y: 102
        width: 314
        text: page.listening && page.frame.midi !== undefined && !onTarget() ? "目标是 " + noteName(page.target) + "，你在唱 " + page.frame.note : "偏差 " + Kit.fmt1(page.frame.off, true) + "   抖动 " + Kit.fmt1(page.frame.wob) + "   漂移 " + Kit.fmt1(page.frame.drift, true) + " /分   颤音 " + Kit.fmt1(page.frame.vib_hz) + " Hz " + Kit.fmt0(page.frame.vib)
        font.pixelSize: 10
        color: page.listening && page.frame.midi !== undefined && !onTarget() ? "#ff8f8f" : "#fff7df"
    }

    Text {
        x: 6
        y: 115
        text: "(音分)"
        font.pixelSize: 8
        color: "#8b94c8"
    }

    // The three views
    Row {
        x: 6
        y: 126
        spacing: 4

        Repeater {
            model: page.views

            Rectangle {
                property string which: modelData[0]
                width: 38
                height: 18
                radius: 9
                color: viewArea.pressed ? "#1f3a35" : "#111638"
                border.color: which === page.view ? "#43d98a" : "#2a5a48"
                border.width: which === page.view ? 2 : 1

                Text {
                    anchors.centerIn: parent
                    text: modelData[1]
                    font.pixelSize: 10
                    font.bold: true
                    color: which === page.view ? "#43d98a" : "#8b94c8"
                }

                MouseArea {
                    id: viewArea
                    anchors.fill: parent
                    onClicked: page.view = which
                }
            }
        }
    }

    Text {
        x: 140
        y: 126
        width: 60
        height: 18
        verticalAlignment: Text.AlignVCenter
        text: page.frame.score === undefined ? "" : (onTarget() ? "这次 " + page.frame.score : "这次 --")
        font.pixelSize: 12
        font.bold: true
        color: "#ffd35e"
    }

    Row {
        x: 200
        y: 131
        spacing: 4

        Repeater {
            model: 3

            Rectangle {
                width: 8
                height: 8
                radius: 4
                color: index < page.stars() ? "#ffd35e" : "transparent"
                border.color: "#ffd35e"
                border.width: 1
            }
        }
    }

    Text {
        x: 226
        y: 126
        width: 26
        height: 18
        verticalAlignment: Text.AlignVCenter
        text: page.hist.length ? "" + page.hist[page.hist.length - 1].score : "--"
        font.pixelSize: 12
        font.bold: true
        color: "#8b94c8"
    }

    Rectangle {
        x: 258
        y: 123
        width: 58
        height: 24
        radius: 12
        color: playArea.pressed ? "#d9d2b8" : "#fff7df"
        border.color: page.listening ? "#ffd35e" : "#fff7df"
        border.width: page.listening ? 2 : 1

        Text {
            anchors.centerIn: parent
            text: page.listening ? "停止" : "开始"
            font.pixelSize: 14
            font.bold: true
            color: "#0a0d22"
        }

        MouseArea {
            id: playArea
            anchors.fill: parent
            onClicked: page.toggle()
        }
    }

    // The hint row: a word a role, value cyan, mode green, action white
    Row {
        y: 152
        anchors.horizontalCenter: parent.horizontalCenter
        spacing: 18

        Text {
            text: "目标"
            font.pixelSize: 10
            color: "#35d6ff"
        }
        Text {
            text: "视图"
            font.pixelSize: 10
            color: "#43d98a"
        }
        Text {
            text: "开始 / 停止"
            font.pixelSize: 10
            color: "#fff7df"
        }
    }
}
