// OctaveRangePage.qml: 音域, how far a voice reaches. The page listens from the
// moment it opens (octave-start, tool range): a semitone counts once it has been
// held for about a third of a second, and the engine throws out the octave slips
// and the breath. The bar runs from C2 to C6, the capsule from the lowest note to
// the highest, a dot with a bar for the note being held and how close it is to
// counting, and the 声部 once the span is seven semitones or more. 清空 is the
// only reset. On leave the result goes into the toolbox's memory (octave-db) and
// comes back as the pale capsule of the last time.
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

    readonly property int low: 36
    readonly property int high: 84
    readonly property int barX: 40
    readonly property int barTop: 40
    readonly property int barBottom: 150

    property int a4: 440
    property string naming: "#"
    property bool listening: false
    property var frame: ({})
    property var last: null

    function noteName(midi) {
        var sharp = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
        var flat = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
        var n = Math.round(midi)
        return (page.naming === "b" ? flat : sharp)[((n % 12) + 12) % 12] + (Math.floor(n / 12) - 1)
    }

    // Where a note sits on the bar
    function yOf(midi) {
        return page.barBottom - (midi - page.low) * (page.barBottom - page.barTop) / (page.high - page.low)
    }

    function start() {
        Kit.post("octave-start", JSON.stringify({tool: "range", a4: page.a4}), function(status, data) {
            if (!data || !data.ok)
                return
            page.frame = ({})
            page.listening = true
            readOnce()
        })
    }

    // 清空 is a new run: the engine forgets with a new process
    function clear() {
        Kit.post("octave-stop", '{"what":"capture"}', function(status, data) {
            page.start()
        })
    }

    // One read at a time: the next follows the answer, so a slow hook is never buried
    function readOnce() {
        if (!page.listening)
            return
        Kit.readState("octave-range", function(frame) {
            page.frame = frame
            if (page.listening)
                read.restart()
        }, function() { if (page.listening) read.restart() })
    }

    Timer {
        id: read
        interval: 83
        onTriggered: page.readOnce()
    }

    function save() {
        var f = page.frame
        if (f.span > 0)
            Kit.post("octave-db", JSON.stringify({set: {range_last: {lo: f.lo, hi: f.hi, span: f.span, voice: f.voice}}}), function() {})
    }

    function leave() {
        page.listening = false
        save()
        PenSettings.pageStack.pop()
    }

    Component.onCompleted: {
        Kit.post("octave-db", JSON.stringify({get: ["range_last", "settings"]}), function(status, data) {
            if (!data || !data.ok)
                return
            if (data.values.range_last !== null && data.values.range_last.hi > 0)
                page.last = data.values.range_last
            var s = data.values.settings
            if (s) {
                if (s.a4)
                    page.a4 = s.a4
                if (s.naming)
                    page.naming = s.naming
            }
        })
        start()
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

    // Header: back and the title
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
            text: "音域测试"
            font.pixelSize: 15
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

    // The bar from C2 to C6
    Rectangle {
        x: page.barX
        y: page.barTop - 8
        width: 32
        height: page.barBottom - page.barTop + 16
        radius: 8
        color: "#111638"
        border.color: "#3f4882"
        border.width: 1
    }

    Repeater {
        model: [84, 72, 60, 48, 36]

        // The C of every octave: a line on the bar, its name beside it
        Item {
            property int midi: modelData
            x: 0
            y: page.yOf(midi)
            width: 72
            height: 12

            Rectangle {
                x: page.barX
                y: 5.5
                width: 32
                height: 1
                color: "#3f4882"
            }

            Text {
                x: 4
                y: 0
                width: 32
                height: 12
                verticalAlignment: Text.AlignVCenter
                horizontalAlignment: Text.AlignRight
                text: "C" + (midi / 12 - 1)
                font.pixelSize: 9
                color: "#8b94c8"
            }
        }
    }

    // The last time, pale
    Rectangle {
        visible: page.last !== null
        x: page.barX + 8
        y: page.yOf(page.last !== null ? page.last.hi : page.high)
        width: 16
        height: page.yOf(page.last !== null ? page.last.lo : page.low) - y
        radius: 8
        color: "#24406a"
    }

    // This time: the capsule from the lowest note to the highest
    Rectangle {
        visible: page.frame.span > 0 ? true : false
        x: page.barX + 8
        y: page.yOf(page.frame.hi)
        width: 16
        height: page.yOf(page.frame.lo) - y
        radius: 8
        color: "#ffd35e"
        border.color: "#fff7df"
        border.width: 1
    }

    // The note being held: a dot, and a bar that grows as it comes to count
    Rectangle {
        visible: page.frame.cur > 0 ? true : false
        x: page.barX - 12
        y: page.yOf(page.frame.cur) - 5
        width: 10
        height: 10
        radius: 5
        color: "#35d6ff"
    }

    Rectangle {
        visible: page.frame.cur > 0 ? true : false
        x: page.barX + 36
        y: page.yOf(page.frame.cur) - Math.max(4, page.frame.hold * 18)
        width: 5
        height: Math.max(4, page.frame.hold * 18)
        radius: 2
        color: "#35d6ff"
    }

    Text {
        x: 90
        y: 32
        text: "最高 " + (page.frame.hi > 0 ? noteName(page.frame.hi) : "--")
        font.pixelSize: 13
        font.bold: true
        color: "#ffd35e"
    }

    Text {
        x: 208
        y: 32
        text: "最低 " + (page.frame.lo > 0 ? noteName(page.frame.lo) : "--")
        font.pixelSize: 13
        font.bold: true
        color: "#ffd35e"
    }

    Text {
        x: 90
        y: 56
        text: page.frame.cur > 0 ? "正在唱: " + noteName(page.frame.cur) : "正在唱: --"
        font.pixelSize: 13
        color: "#35d6ff"
    }

    Text {
        x: 90
        y: 78
        text: page.frame.span ? "跨度: " + page.frame.span + " 个半音" : "跨度: --"
        font.pixelSize: 12
        color: "#fff7df"
    }

    Text {
        x: 90
        y: 98
        width: 224
        text: page.frame.voice ? "声部: " + page.frame.voice : (page.frame.span >= 7 ? "" : "唱到最低，再唱到最高（相差 7 个半音以上才分声部）")
        font.pixelSize: page.frame.voice ? 13 : 9
        font.bold: page.frame.voice ? true : false
        color: page.frame.voice ? "#fff7df" : "#8b94c8"
        elide: Text.ElideRight
    }

    Text {
        x: 90
        y: 114
        width: 224
        visible: page.last !== null && page.frame.span > 0 && page.frame.span > page.last.span
        text: page.last !== null ? "比上次宽了 " + (page.frame.span - page.last.span) + " 个半音" : ""
        font.pixelSize: 10
        color: "#43d98a"
    }

    Rectangle {
        x: 214
        y: 124
        width: 100
        height: 26
        radius: 13
        color: clearArea.pressed ? "#d9d2b8" : "#fff7df"
        border.color: "#fff7df"
        border.width: 1

        Text {
            anchors.centerIn: parent
            text: "清空重测"
            font.pixelSize: 14
            font.bold: true
            color: "#0a0d22"
        }

        MouseArea {
            id: clearArea
            anchors.fill: parent
            onClicked: page.clear()
        }
    }

    // The hint row: a word a role, value cyan, mode green, action white
    Row {
        y: 156
        x: 90
        spacing: 18

        Text {
            text: "唱"
            font.pixelSize: 10
            color: "#35d6ff"
        }
        Text {
            text: "—"
            font.pixelSize: 10
            color: "#43d98a"
        }
        Text {
            text: "清空"
            font.pixelSize: 10
            color: "#fff7df"
        }
    }
}
