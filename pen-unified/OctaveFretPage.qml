// OctaveFretPage.qml: 指法, the twelve roots by the fifteen chords of design 4.2 on
// a guitar and on a ukulele. The shapes come from data/fret_voicings.json, which
// scripts/bake_fret.py bakes on the Mac (design 4.5): dots with the finger that
// holds them (1 食指 to 4 小指), a ring for the root, a bar for a barre, a circle
// for an open string and a cross for a muted one. One tap plays a strum, the next
// an arpeggio; a guitar sounds an octave above what is written, for the small
// speaker. The root, the chord and the instrument are remembered (octave-db).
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

    // The 15 chords of design 4.2: id, 中文, suffix, the semitones from the root
    property var chords: [
        ["maj", "大三", "", [0, 4, 7]],
        ["m", "小三", "m", [0, 3, 7]],
        ["dim", "减三", "dim", [0, 3, 6]],
        ["aug", "增三", "+", [0, 4, 8]],
        ["sus2", "挂二", "sus2", [0, 2, 7]],
        ["sus4", "挂四", "sus4", [0, 5, 7]],
        ["six", "大六", "6", [0, 4, 7, 9]],
        ["m6", "小六", "m6", [0, 3, 7, 9]],
        ["dom7", "属七", "7", [0, 4, 7, 10]],
        ["maj7", "大七", "maj7", [0, 4, 7, 11]],
        ["m7", "小七", "m7", [0, 3, 7, 10]],
        ["m7b5", "半减七", "m7b5", [0, 3, 6, 10]],
        ["dim7", "减七", "dim7", [0, 3, 6, 9]],
        ["add9", "加九", "add9", [0, 4, 7, 14]],
        ["nine", "属九", "9", [0, 4, 7, 10, 14]]
    ]
    property var roots: ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    // 6: what each interval from the root is called
    property var roles: {"0": "1", "1": "b9", "2": "9", "3": "b3", "4": "3", "5": "4", "6": "b5", "7": "5", "8": "b6", "9": "6", "10": "b7", "11": "7"}
    property var styles: ["扫弦", "琶音"]
    property var styleSteps: [0.03, 0.13]

    property int root: 0
    property int idx: 0
    property string inst: "guitar"
    property string hand: "right"
    property string naming: "#"
    property int styleIdx: 0
    property var table: null

    readonly property int latency: 110
    readonly property int neckX: 20
    readonly property int neckY: 36
    readonly property int stringGap: 22
    readonly property int fretGap: 20
    readonly property int fretsShown: 4

    property var seq: []
    property double playT0: 0
    property bool playing: false
    property int sounding: -1
    property real pulse: 0

    function noteName(pc) {
        var sharp = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
        var flat = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
        if (page.naming === "b")
            return flat[pc]
        return sharp[pc]
    }

    function chordName() {
        return noteName(page.root) + page.chords[page.idx][2]
    }

    // The shape as baked: frets and fingers a string, x for a muted string
    function shape() {
        if (!page.table)
            return ["", ""]
        var row = page.table[page.inst].shapes[page.roots[page.root] + "_" + page.chords[page.idx][0]]
        return row ? row : ["", ""]
    }

    // One row a string, the first string first: fret, finger, midi, interval, name, x
    function strings() {
        var out = [], baked = shape(), opens = page.table ? page.table[page.inst].open : []
        var n = opens.length, gap = 132 / n, i, f
        for (i = 0; i < n; i++) {
            f = baked[0].charAt(i) === "x" ? -1 : parseInt(baked[0].charAt(i), 10)
            var midi = opens[i] + f
            var x = page.neckX + gap * (i + 0.5)
            out.push([f, f > 0 ? parseInt(baked[1].charAt(i), 10) : 0, midi, f < 0 ? -1 : (midi - page.root) % 12,
                      f < 0 ? "" : noteName(midi % 12) + (Math.floor(midi / 12) - 1), page.hand === "left" ? page.neckX + 132 - (x - page.neckX) : x])
        }
        return out
    }
    // What is drawn, made again by refresh() when the root, the chord, the
    // instrument, the hand or the table changes
    property var rows: []

    // The fret of the first column: the nut, unless the shape lies above the fourth fret
    function baseFret() {
        var low = 99, i
        for (i = 0; i < page.rows.length; i++)
            if (page.rows[i][0] > 0 && page.rows[i][0] < low)
                low = page.rows[i][0]
        return low > page.fretsShown ? low : 1
    }
    property int base: 1

    // Where a fret is on the neck: between its two lines, the first column being the base
    function fretY(f) {
        return page.neckY + (f - page.base + 0.5) * page.fretGap
    }

    // The strings a barre holds, under one finger: the lowest and the highest with finger 1 on one fret
    function barre() {
        var low = -1, high = -1, fret = -1, i
        for (i = 0; i < page.rows.length; i++) {
            if (page.rows[i][1] !== 1)
                continue
            if (fret < 0) {
                fret = page.rows[i][0]
                low = high = i
            } else if (page.rows[i][0] === fret) {
                high = i
            } else {
                return null
            }
        }
        return low >= 0 && low !== high ? [fret, low, high] : null
    }
    property var bar: null

    function refresh() {
        page.rows = strings()
        page.base = baseFret()
        page.bar = barre()
    }

    // What the strings leave out: the fifth first, then the ninth
    function omitted() {
        var heard = {}, i, text = []
        for (i = 0; i < page.rows.length; i++)
            if (page.rows[i][0] >= 0)
                heard[page.rows[i][3]] = true
        if (!heard[7] && page.chords[page.idx][3].indexOf(7) >= 0)
            text.push("省略五音")
        if (!heard[2] && page.chords[page.idx][3].indexOf(2) >= 0)
            text.push("省略九音")
        return text.length ? "（" + text.join("、") + "）" : ""
    }

    function load() {
        var xhr = new XMLHttpRequest()
        xhr.open("GET", Qt.resolvedUrl("data/fret_voicings.json"), true)
        xhr.onreadystatechange = function() {
            if (xhr.readyState !== XMLHttpRequest.DONE)
                return
            try {
                page.table = JSON.parse(xhr.responseText)
            } catch (e) {
                page.table = null
            }
            page.refresh()
        }
        xhr.send()
    }

    function save() {
        Kit.post("octave-db", JSON.stringify({set: {fret_root: page.root, fret_idx: page.idx}}), function() {})
    }

    function stop() {
        page.playing = false
        page.sounding = -1
        Kit.post("octave-stop", '{"what":"play"}', function() {})
    }

    // A strum runs through the strings; an arpeggio up and back
    function play() {
        if (page.playing) {
            stop()
            return
        }
        var ev = [], i, midi
        var gap = page.styleSteps[page.styleIdx]
        for (i = 0; i < page.rows.length; i++) {
            if (page.rows[i][0] < 0)
                continue
            midi = page.rows[i][2] + (page.inst === "guitar" ? 12 : 0)
            ev.push([ev.length * gap, midi, 0.9, 0.9])
        }
        if (page.styleIdx === 1)
            for (i = page.rows.length - 2; i > 0; i--) {
                if (page.rows[i][0] < 0)
                    continue
                ev.push([ev.length * gap, page.rows[i][2] + (page.inst === "guitar" ? 12 : 0), 0.9, 0.8])
            }
        page.seq = ev
        Kit.post("octave-play", JSON.stringify({events: ev, wave: "guitar"}), function(status, data) {
            if (!data || !data.ok)
                return
            page.playT0 = data.t0
            page.playing = true
            clock.restart()
            check.restart()
            page.styleIdx = (page.styleIdx + 1) % 2
        })
    }

    // The string that is sounding now; the sound starts latency ms after t0
    function tick() {
        var now = (Date.now() - page.playT0 - page.latency) / 1000, k = -1
        for (var i = 0; i < page.seq.length; i++)
            if (page.seq[i][0] <= now && now < page.seq[i][0] + 0.9)
                k = i
        if (k !== page.sounding) {
            page.sounding = k
            page.pulse = k >= 0 ? 1 : 0
        } else {
            page.pulse *= 0.86
        }
    }

    Timer {
        id: clock
        interval: 40
        repeat: true
        running: page.playing
        onTriggered: page.tick()
    }

    // The run says done in its state file; a run that was stopped never answers for the next
    Timer {
        id: check
        interval: 200
        onTriggered: {
            Kit.readState("octave-play", function(frame) {
                if (frame.done && frame.t0 === page.playT0)
                    stop()
                else if (page.playing)
                    check.restart()
            }, function() { if (page.playing) check.restart() })
        }
    }

    // Whether this midi is the one sounding now
    function ringing(midi) {
        return page.sounding >= 0 && page.seq.length > page.sounding && page.seq[page.sounding][1] === midi
    }

    function step(delta) {
        stop()
        page.root = (page.root + delta + 12) % 12
        refresh()
        save()
    }

    function pick(i) {
        stop()
        page.idx = i
        refresh()
        save()
    }

    function use(which) {
        stop()
        page.inst = which
        refresh()
    }

    function leave() {
        stop()
        PenSettings.pageStack.pop()
    }

    Component.onCompleted: {
        Kit.post("octave-db", JSON.stringify({get: ["fret_root", "fret_idx", "settings"]}), function(status, data) {
            if (!data || !data.ok)
                return
            if (data.values.fret_root !== null)
                page.root = data.values.fret_root
            if (data.values.fret_idx !== null && data.values.fret_idx < page.chords.length)
                page.idx = data.values.fret_idx
            var s = data.values.settings
            if (s) {
                if (s.naming)
                    page.naming = s.naming
                if (s.hand === "left")
                    page.hand = "left"
                if (s.instrument === "ukulele")
                    page.inst = "ukulele"
            }
            page.refresh()
        })
        load()
    }

    Component.onDestruction: {
        Kit.post("octave-stop", '{"what":"play"}', function() {})
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#080c24" }
            GradientStop { position: 1.0; color: "#151b42" }
        }
    }

    // Header: back, the title, the chord, and the instrument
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
            text: "指法"
            font.pixelSize: 15
            font.bold: true
            color: "#ffe9ad"
        }

        Text {
            x: 102
            width: 118
            anchors.verticalCenter: parent.verticalCenter
            text: page.table ? page.chordName() + page.chords[page.idx][1] + page.omitted() : "指法表没有找到"
            font.pixelSize: 13
            font.bold: true
            color: "#ffd35e"
            elide: Text.ElideRight
        }

        Repeater {
            model: [["guitar", "吉他"], ["ukulele", "尤克里里"]]

            Rectangle {
                property string which: modelData[0]
                x: modelData[0] === "guitar" ? 224 : 266
                y: 4
                width: modelData[0] === "guitar" ? 40 : 50
                height: 20
                radius: 10
                color: page.inst === which ? "#1f3a35" : "#111638"
                border.color: page.inst === which ? "#43d98a" : "#2a5a48"
                border.width: page.inst === which ? 2 : 1

                Text {
                    anchors.centerIn: parent
                    text: modelData[1]
                    font.pixelSize: 10
                    font.bold: true
                    color: page.inst === which ? "#43d98a" : "#8b94c8"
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

    Item {
        visible: page.table !== null

        // The frets: lines down the neck, the nut a thick one unless the shape lies higher
        Repeater {
            model: page.fretsShown + 1

            Rectangle {
                property int k: index
                x: page.neckX + k * 132 / page.fretsShown - (k === 0 ? 0 : 0.5)
                y: page.neckY
                width: k === 0 && page.base === 1 ? 3 : 1
                height: page.fretGap * page.fretsShown
                color: k === 0 && page.base === 1 ? "#dfe6ff" : "#3f4882"
            }
        }

        // The strings
        Repeater {
            model: page.rows.length

            Rectangle {
                x: page.rows[index][5] - 0.5
                y: page.neckY
                width: 1
                height: page.fretGap * page.fretsShown
                color: page.rows[index][0] < 0 ? "#2a3160" : "#8b94c8"
            }
        }

        // Above the nut: a circle for an open string, a cross for a muted one
        Repeater {
            model: page.rows.length

            Item {
                property var row: page.rows[index]
                x: row[5] - 5
                y: page.neckY - 11
                width: 10
                height: 10

                Rectangle {
                    visible: row[0] === 0
                    anchors.fill: parent
                    radius: 5
                    color: "transparent"
                    border.color: "#dfe6ff"
                    border.width: 1
                }

                Rectangle {
                    visible: row[0] < 0
                    width: 12
                    height: 1.5
                    radius: 1
                    anchors.centerIn: parent
                    rotation: 45
                    color: "#8b94c8"
                }

                Rectangle {
                    visible: row[0] < 0
                    width: 12
                    height: 1.5
                    radius: 1
                    anchors.centerIn: parent
                    rotation: -45
                    color: "#8b94c8"
                }
            }
        }

        // A barre: one finger lying across its strings
        Rectangle {
            property var ends: page.bar !== null ? [page.rows[page.bar[1]][5], page.rows[page.bar[2]][5]] : [0, 0]
            x: Math.min(ends[0], ends[1]) - 8
            y: page.bar !== null ? page.fretY(page.bar[0]) - 8 : 0
            width: Math.abs(ends[1] - ends[0]) + 16
            height: 16
            radius: 8
            color: "#ffd35e"
            border.color: "#fff7df"
            border.width: 1
            visible: page.bar !== null

            Text {
                anchors.centerIn: parent
                text: "1"
                font.pixelSize: 10
                font.bold: true
                color: "#0a0d22"
            }
        }

        // The dots: a finger each, the root in a ring, the sounding one white and a pulse
        Repeater {
            model: page.rows.length

            Item {
                property var row: page.rows[index]
                property bool lit: page.ringing(row[2] + (page.inst === "guitar" ? 12 : 0))
                x: row[5] - 9
                y: page.fretY(row[0]) - 9
                width: 18
                height: 18
                visible: row[0] > 0
                scale: lit ? 1.15 : 1

                Rectangle {
                    anchors.fill: parent
                    radius: 9
                    color: lit ? "#fff7df" : "#ffd35e"
                    border.color: row[3] === 0 ? "#ff9f43" : "transparent"
                    border.width: 2
                }

                Text {
                    anchors.centerIn: parent
                    text: row[1]
                    font.pixelSize: 11
                    font.bold: true
                    color: "#0a0d22"
                }
            }
        }

        // The pulse that fades from a string as it is played
        Repeater {
            model: page.rows.length

            Rectangle {
                property var row: page.rows[index]
                x: row[5] - 13
                y: page.fretY(row[0]) - 13
                width: 26
                height: 26
                radius: 13
                visible: row[0] > 0 && page.pulse > 0.05 && page.sounding >= 0 && page.seq.length > page.sounding && page.seq[page.sounding][1] === row[2] + (page.inst === "guitar" ? 12 : 0)
                opacity: page.pulse
                color: "transparent"
                border.color: "#fff7df"
                border.width: 1
            }
        }

        // Where the first column is, when it is not the nut
        Text {
            x: page.neckX + 36
            y: page.neckY - 12
            width: 30
            text: page.base + "品"
            font.pixelSize: 10
            color: "#35d6ff"
            visible: page.base > 1
        }

        // Under each string: its note, the root in orange, and what it is in the chord
        Repeater {
            model: page.rows.length

            Text {
                property var row: page.rows[index]
                x: row[5] - 12
                y: page.neckY + page.fretGap * page.fretsShown + 4
                width: 24
                horizontalAlignment: Text.AlignHCenter
                text: row[4]
                font.pixelSize: 9
                font.bold: true
                color: row[3] === 0 ? "#ff9f43" : "#dfe6ff"
            }
        }

        Repeater {
            model: page.rows.length

            Text {
                property var row: page.rows[index]
                x: row[5] - 12
                y: page.neckY + page.fretGap * page.fretsShown + 16
                width: 24
                horizontalAlignment: Text.AlignHCenter
                text: row[3] >= 0 ? page.roles[row[3]] : ""
                font.pixelSize: 9
                color: "#8b94c8"
            }
        }
    }

    // The root, and the fifteen kinds of chord
    Text {
        x: 162
        y: 32
        height: 20
        verticalAlignment: Text.AlignVCenter
        text: "根音"
        font.pixelSize: 11
        color: "#35d6ff"
    }

    Repeater {
        model: [-1, 1]

        Rectangle {
            property int delta: modelData
            x: modelData < 0 ? 188 : 240
            y: 32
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

    Text {
        x: 210
        y: 32
        width: 28
        height: 20
        verticalAlignment: Text.AlignVCenter
        horizontalAlignment: Text.AlignHCenter
        text: page.noteName(page.root)
        font.pixelSize: 15
        font.bold: true
        color: "#ffe9ad"
    }

    Grid {
        x: 162
        y: 60
        columns: 5
        spacing: 2

        Repeater {
            model: page.chords

            Rectangle {
                property int i: index
                width: 29
                height: 16
                radius: 8
                color: chipArea.pressed ? "#1f3a35" : "#111638"
                border.color: index === page.idx ? "#43d98a" : "#2a5a48"
                border.width: index === page.idx ? 2 : 1

                Text {
                    anchors.centerIn: parent
                    text: modelData[1]
                    font.pixelSize: modelData[1].length > 2 ? 8 : 9
                    font.bold: true
                    color: index === page.idx ? "#43d98a" : "#8b94c8"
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
        x: 198
        y: 122
        width: 116
        height: 26
        radius: 13
        color: playArea.pressed ? "#e5a92e" : "#ffd35e"
        border.color: page.playing ? "#fff7df" : "#ffd35e"
        border.width: page.playing ? 2 : 1

        Text {
            anchors.centerIn: parent
            text: page.playing ? "停止" : page.styles[page.styleIdx]
            font.pixelSize: 14
            font.bold: true
            color: "#0a0d22"
        }

        MouseArea {
            id: playArea
            anchors.fill: parent
            onClicked: page.play()
        }
    }

    // The hint row: a word a role, value cyan, mode green, action white
    Row {
        y: 158
        anchors.horizontalCenter: parent.horizontalCenter
        spacing: 18

        Text {
            text: "根音"
            font.pixelSize: 10
            color: "#35d6ff"
        }
        Text {
            text: "和弦 · 乐器"
            font.pixelSize: 10
            color: "#43d98a"
        }
        Text {
            text: "扫弦 / 琶音"
            font.pixelSize: 10
            color: "#fff7df"
        }
    }
}
