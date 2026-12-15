// OctaveTapPage.qml: 敲击, the tempo of your taps. 敲 一下 or a clap (the microphone,
// through octave-start) feeds one list of moments: an interval joins the last
// eight only when it is within a quarter of their median, one off by two fifths
// starts again, and three seconds without a tap starts again too. The ring
// closes as the intervals agree; at nine tenths of a match, with five or more of
// them, it locks green and flashes at the tempo. 交给节拍器 saves the tempo and
// opens 节拍器 on it.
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

    readonly property int dots: 24
    readonly property int ringX: 80
    readonly property int ringY: 96
    readonly property int ringR: 42
    readonly property int latency: 110

    property string mode: "key"
    property var gaps: []
    property double last: 0
    property real bpm: 0
    property real stability: 0
    property bool locked: false
    property int trim: 0
    property int hit: -1
    property bool clapping: false
    property real flash: 0

    function shown() {
        return page.bpm > 0 ? Math.round((page.bpm + page.trim) * 10) / 10 : 0
    }

    function median(sorted) {
        var n = sorted.length
        return n % 2 === 1 ? sorted[(n - 1) / 2] : (sorted[n / 2 - 1] + sorted[n / 2]) / 2
    }

    // One moment more: the gap before it joins the list, or starts a new one
    function tap(at) {
        if (page.last > 0) {
            var gap = at - page.last
            if (gap >= 50 && gap <= 4000)
                addGap(gap)
        }
        page.last = at
        idle.restart()
        page.glow = true
        press.restart()
    }

    function addGap(gap) {
        var sorted = page.gaps.slice().sort(function(a, b) { return a - b })
        if (sorted.length >= 2) {
            var m = median(sorted)
            if (gap > m * 1.4 || gap < m * 0.6)
                page.gaps = []
            else if (gap > m * 1.25 || gap < m * 0.75)
                return
        }
        page.gaps.push(gap)
        if (page.gaps.length > 8)
            page.gaps.shift()
        page.gaps = page.gaps.slice()
        measure()
    }

    function measure() {
        var sorted = page.gaps.slice().sort(function(a, b) { return a - b })
        if (sorted.length < 2) {
            page.bpm = 0
            page.stability = 0
            setLocked(false)
            return
        }
        var m = median(sorted)
        var q1 = sorted[Math.floor((sorted.length - 1) * 0.25)]
        var q3 = sorted[Math.floor((sorted.length - 1) * 0.75)]
        page.bpm = 60000 / m
        page.stability = Math.max(0, 1 - (q3 - q1) / m)
        setLocked(page.stability >= 0.9 && page.gaps.length >= 5)
    }

    function setLocked(value) {
        if (value && !page.locked)
            beat.restart()
        if (!value)
            beat.stop()
        page.locked = value
    }

    function reset() {
        page.gaps = []
        page.last = 0
        page.bpm = 0
        page.stability = 0
        page.trim = 0
        setLocked(false)
    }

    function status() {
        if (page.locked)
            return "已锁定"
        if (page.bpm > 0)
            return "再敲几下，保持一样快"
        if (page.mode === "clap")
            return "跟着节拍拍手"
        return "跟着节拍敲按钮"
    }

    function nudge(delta) {
        page.trim += delta
    }

    function use(which) {
        page.mode = which
        reset()
        if (which === "clap")
            Kit.post("octave-start", JSON.stringify({tool: "tap"}), function(status, data) {
                if (!data || !data.ok)
                    return
                page.clapping = true
                page.hit = -1
                readOnce()
            })
        else
            stopClap()
    }

    function stopClap() {
        clapRead.stop()
        page.clapping = false
        Kit.post("octave-stop", '{"what":"capture"}', function() {})
    }

    // The scope counts a transient a clap: every new count is a tap
    function readOnce() {
        if (!page.clapping)
            return
        Kit.readState("octave-tap", function(frame) {
            if (frame.hit !== page.hit) {
                if (page.hit >= 0)
                    page.tap(Date.now() - page.latency)
                page.hit = frame.hit
            }
            if (page.clapping)
                clapRead.restart()
        }, function() { if (page.clapping) clapRead.restart() })
    }

    Timer {
        id: clapRead
        interval: 60
        onTriggered: page.readOnce()
    }

    // Three seconds without a tap and the list starts again
    Timer {
        id: idle
        interval: 3000
        onTriggered: page.reset()
    }

    // The flash fires at the measured tempo
    Timer {
        id: beat
        interval: 500
        onTriggered: {
            page.flash = 1
            decay.restart()
            beat.interval = 60000 / page.bpm
            beat.restart()
        }
    }

    Timer {
        id: decay
        interval: 40
        repeat: true
        onTriggered: {
            page.flash *= 0.85
            if (page.flash < 0.05)
                decay.stop()
        }
    }

    // The big button lights for a moment when a tap lands
    property bool glow: false

    Timer {
        id: press
        interval: 140
        onTriggered: page.glow = false
    }

    function handOver() {
        Kit.post("octave-db", JSON.stringify({set: {tap_bpm: page.shown(), beat_bpm: page.shown()}}), function() {})
        stopClap()
        PenSettings.pageStack.push(Qt.resolvedUrl("OctaveBeatPage.qml"), {"startBpm": Math.round(page.shown())})
    }

    function leave() {
        stopClap()
        PenSettings.pageStack.pop()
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

    // Header: back, the title, and the two ways to tap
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
            text: "敲测速度"
            font.pixelSize: 15
            font.bold: true
            color: "#ffe9ad"
        }

        Repeater {
            model: [["key", "敲键"], ["clap", "拍手"]]

            Rectangle {
                property string which: modelData[0]
                x: modelData[0] === "key" ? 228 : 272
                y: 4
                width: 40
                height: 20
                radius: 10
                color: page.mode === which ? "#1f3a35" : "#111638"
                border.color: page.mode === which ? "#43d98a" : "#2a5a48"
                border.width: page.mode === which ? 2 : 1

                Text {
                    anchors.centerIn: parent
                    text: modelData[1]
                    font.pixelSize: 11
                    font.bold: true
                    color: page.mode === which ? "#43d98a" : "#8b94c8"
                }

                MouseArea {
                    anchors.fill: parent
                    onClicked: page.use(which)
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

    // The ring closes as the intervals agree: a dot a twenty-fourth of it
    Repeater {
        model: page.dots

        Rectangle {
            property real a: (index * 15 - 90) * Math.PI / 180
            property bool lit: index < Math.round(page.stability * page.dots)
            x: page.ringX + page.ringR * Math.cos(a) - 4
            y: page.ringY + page.ringR * Math.sin(a) - 4
            width: lit ? 8 : 5
            height: width
            radius: width / 2
            color: page.locked ? "#43d98a" : (lit ? "#35d6ff" : "#3f4882")
        }
    }

    // The flash: one ring whose opacity falls, at the tempo
    Rectangle {
        x: page.ringX - page.ringR - 6
        y: page.ringY - page.ringR - 6
        width: page.ringR * 2 + 12
        height: page.ringR * 2 + 12
        radius: page.ringR + 6
        color: "transparent"
        border.color: "#fff7df"
        border.width: 2
        opacity: page.locked ? page.flash : 0
    }

    Text {
        x: page.ringX - 44
        y: page.ringY - 22
        width: 88
        horizontalAlignment: Text.AlignHCenter
        text: page.shown() > 0 ? page.shown().toFixed(1) : "--"
        font.pixelSize: 24
        font.bold: true
        color: "#ffd35e"
    }

    Text {
        x: page.ringX - 44
        y: page.ringY + 4
        width: 88
        horizontalAlignment: Text.AlignHCenter
        text: "BPM"
        font.pixelSize: 10
        color: "#8b94c8"
    }

    Text {
        x: page.ringX - 56
        y: page.ringY + 18
        width: 112
        horizontalAlignment: Text.AlignHCenter
        text: page.status()
        font.pixelSize: 10
        color: page.locked ? "#43d98a" : "#8b94c8"
    }

    // The trim: a BPM either way once the ring has closed
    Text {
        x: 150
        y: 36
        height: 20
        verticalAlignment: Text.AlignVCenter
        text: "微调"
        font.pixelSize: 11
        color: "#35d6ff"
    }

    Repeater {
        model: [-1, 1]

        Rectangle {
            property int delta: modelData
            x: modelData < 0 ? 184 : 240
            y: 36
            width: 20
            height: 20
            radius: 10
            color: stepArea.pressed ? "#303a72" : "#1a214a"
            border.color: "#35d6ff"
            border.width: 1

            Text {
                anchors.centerIn: parent
                text: modelData < 0 ? "-" : "+"
                font.pixelSize: 12
                font.bold: true
                color: "#35d6ff"
            }

            MouseArea {
                id: stepArea
                anchors.fill: parent
                onClicked: page.nudge(delta)
            }
        }
    }

    Text {
        x: 208
        y: 36
        width: 28
        height: 20
        verticalAlignment: Text.AlignVCenter
        horizontalAlignment: Text.AlignHCenter
        text: (page.trim > 0 ? "+" : "") + page.trim
        font.pixelSize: 13
        font.bold: true
        color: "#ffe9ad"
    }

    // The big button: a tap
    Rectangle {
        x: 150
        y: 64
        width: 164
        height: 44
        radius: 22
        color: tapArea.pressed || page.glow ? "#fff7df" : "#d9d2b8"
        border.color: "#fff7df"
        border.width: 2

        Text {
            anchors.centerIn: parent
            text: "敲 一下"
            font.pixelSize: 17
            font.bold: true
            color: "#0a0d22"
        }

        MouseArea {
            id: tapArea
            anchors.fill: parent
            onClicked: page.tap(Date.now())
        }
    }

    Text {
        x: 150
        y: 112
        width: 164
        horizontalAlignment: Text.AlignHCenter
        text: page.gaps.length > 0 ? "最近 " + page.gaps.length + " 下" : ""
        font.pixelSize: 9
        color: "#8b94c8"
    }

    Rectangle {
        x: 150
        y: 126
        width: 164
        height: 26
        radius: 13
        visible: page.locked
        color: handArea.pressed ? "#e5a92e" : "#ffd35e"
        border.color: "#ffd35e"
        border.width: 1

        Text {
            anchors.centerIn: parent
            text: "交给节拍器"
            font.pixelSize: 14
            font.bold: true
            color: "#0a0d22"
        }

        MouseArea {
            id: handArea
            anchors.fill: parent
            onClicked: page.handOver()
        }
    }

    // The hint row: a word a role, value cyan, mode green, action white
    Row {
        y: 158
        x: 150
        spacing: 16

        Text {
            text: "微调"
            font.pixelSize: 10
            color: "#35d6ff"
        }
        Text {
            text: "交给"
            font.pixelSize: 10
            color: "#43d98a"
        }
        Text {
            text: "敲击 / 拍手"
            font.pixelSize: 10
            color: "#fff7df"
        }
    }
}
