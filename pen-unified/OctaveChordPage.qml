// OctaveChordPage.qml: 和弦与进行. 和弦 picks one of the fifteen chords of design
// 4.2 on any root and plays it 柱式, 扫弦 or 琶音 (octave-play), the style stepping on
// after each play. 进行 runs one of the six progressions of design 4.3 with its
// numeral track, and a new key applies from the next chord. The root, the chord
// and the style are remembered (octave-db).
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
    // The 6 progressions of design 4.3, root-agnostic: id, 中文, the numerals,
    // the chords in C, the roots and the kinds, bpm, and the pattern
    property var progressions: [
        {"id": "canon", "zh": "卡农", "deg": "I V vi iii IV I IV V", "inC": "C G Am Em F C F G", "roots": [0, 7, 9, 4, 5, 0, 5, 7], "kinds": ["maj", "maj", "m", "m", "maj", "maj", "maj", "maj"], "bpm": 80, "pattern": "arp"},
        {"id": "pop", "zh": "流行", "deg": "I V vi IV", "inC": "C G Am F", "roots": [0, 7, 9, 5], "kinds": ["maj", "maj", "m", "maj"], "bpm": 96, "pattern": "block"},
        {"id": "jazz", "zh": "爵士", "deg": "ii7 V7 Imaj7", "inC": "Dm7 G7 Cmaj7", "roots": [2, 7, 0], "kinds": ["m7", "dom7", "maj7"], "bpm": 110, "pattern": "swing"},
        {"id": "fifties", "zh": "五十年代", "deg": "I vi IV V", "inC": "C Am F G", "roots": [0, 9, 5, 7], "kinds": ["maj", "m", "maj", "maj"], "bpm": 100, "pattern": "block"},
        {"id": "blues", "zh": "布鲁斯", "deg": "I7 I7 I7 I7 IV7 IV7 I7 I7 V7 IV7 I7 V7", "inC": "C7 C7 C7 C7 F7 F7 C7 C7 G7 F7 C7 G7", "roots": [0, 0, 0, 0, 5, 5, 0, 0, 7, 5, 0, 7], "kinds": ["dom7", "dom7", "dom7", "dom7", "dom7", "dom7", "dom7", "dom7", "dom7", "dom7", "dom7", "dom7"], "bpm": 100, "pattern": "swing"},
        {"id": "sensitive", "zh": "感人", "deg": "vi IV I V", "inC": "Am F C G", "roots": [9, 5, 0, 7], "kinds": ["m", "maj", "maj", "maj"], "bpm": 88, "pattern": "block"}
    ]
    property var styles: ["柱式", "扫弦", "琶音"]
    property var styleIds: ["block", "strum", "arp"]
    property var patternNames: {"arp": "琶音", "swing": "摆动扫弦", "block": "柱式"}

    property int root: 0
    property int idx: 0
    property int styleIdx: 0
    property int prog: 0
    property string view: "chord"
    property string naming: "#"

    readonly property int cx: 68
    readonly property int cy: 68
    readonly property int cr: 32
    readonly property int latency: 110

    property var seq: []
    property var marks: []
    property double playT0: 0
    property bool playing: false
    property int current: -1
    property int sounding: -1
    property int nextChord: 0

    function kindSet(kind) {
        for (var i = 0; i < page.chords.length; i++)
            if (page.chords[i][0] === kind)
                return page.chords[i][3]
        return [0, 4, 7]
    }

    function noteName(pc) {
        var sharp = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
        var flat = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
        if (page.naming === "b")
            return flat[((pc % 12) + 12) % 12]
        return sharp[((pc % 12) + 12) % 12]
    }

    function chordName(pc, kind) {
        var suffix = ""
        for (var i = 0; i < page.chords.length; i++)
            if (page.chords[i][0] === kind)
                suffix = page.chords[i][2]
        return noteName(pc) + suffix
    }

    // The chord the circle and the keyboard show: the one picked, or the one sounding
    function shown() {
        var p = page.progressions[page.prog], i = page.current >= 0 ? page.current : 0
        if (page.view === "prog")
            return [page.root + p.roots[i], kindSet(p.kinds[i])]
        return [page.root, kindSet(page.chords[page.idx][0])]
    }
    property var shownChord: shown()

    function member(pc) {
        var set = page.shownChord[1], base = page.shownChord[0]
        for (var i = 0; i < set.length; i++)
            if ((base + set[i]) % 12 === pc)
                return true
        return false
    }

    function dot(pc) {
        var a = (pc * 30 - 90) * Math.PI / 180
        return [page.cx + page.cr * Math.cos(a), page.cy + page.cr * Math.sin(a)]
    }

    // Lines from the root to each of the other tones
    function links() {
        var set = page.shownChord[1], base = page.shownChord[0], out = [], i, a, b
        a = dot(base % 12)
        for (i = 1; i < set.length; i++) {
            if (set[i] >= 12)
                continue
            b = dot((base + set[i]) % 12)
            out.push([a[0], a[1], b[0] - a[0], b[1] - a[1], Math.atan2(b[1] - a[1], b[0] - a[0]) * 180 / Math.PI])
        }
        return out
    }
    property var spokes: links()

    // The two-octave keyboard from the root: midi, black?, x, width
    function keys() {
        var out = [], whites = 0, m, pc, w, x = 6
        for (m = 0; m <= 24; m++) {
            pc = (page.root + m) % 12
            if (pc !== 1 && pc !== 3 && pc !== 6 && pc !== 8 && pc !== 10)
                whites++
        }
        w = 308 / whites
        for (m = 0; m <= 24; m++) {
            pc = (page.root + m) % 12
            if (pc === 1 || pc === 3 || pc === 6 || pc === 8 || pc === 10)
                out.push([60 + page.root + m, 1, x - w * 0.3, w * 0.6])
            else {
                out.push([60 + page.root + m, 0, x, w - 1])
                x += w
            }
        }
        return out
    }
    property var keyList: keys()

    // One chord from t seconds: 柱式 together, 扫弦 low to high, 琶音 up and back down
    function chordEvents(t, midi, kind, style, dur) {
        var set = kindSet(kind), ev = [], i
        if (style === "strum") {
            for (i = 0; i < set.length; i++)
                ev.push([t + i * 0.03, midi + set[i], dur, 0.9])
        } else if (style === "arp") {
            for (i = 0; i < set.length; i++)
                ev.push([t + i * 0.13, midi + set[i], dur + 0.13, 0.85])
            for (i = set.length - 2; i >= 0; i--)
                ev.push([t + (2 * set.length - 2 - i) * 0.13, midi + set[i], dur + 0.13, 0.85])
        } else {
            for (i = 0; i < set.length; i++)
                ev.push([t, midi + set[i], dur, 0.9])
        }
        return ev
    }

    // A progression from its chord number from: the events, and when each begins
    function progressionFrom(from) {
        var p = page.progressions[page.prog], ev = [], marks = [], i, j, k
        var beat = 60 / p.bpm, sec = p.pattern === "block" ? 2 : 4 * beat, t = 0
        for (i = 0; i < p.roots.length; i++) {
            var midi = 60 + page.root + p.roots[i], set = kindSet(p.kinds[i])
            if (i < from) {
                t += sec
                continue
            }
            marks.push(t)
            if (p.pattern === "arp") {
                var up = set.length === 3 ? [0, 1, 2, 3, 2, 1, 0, 1] : [0, 1, 2, 3, 3, 2, 1, 0]
                for (j = 0; j < 8; j++)
                    ev.push([t + j * beat / 2, midi + (up[j] === set.length ? 12 : set[up[j]]), beat, 0.85])
            } else if (p.pattern === "swing") {
                for (k = 0; k < 8; k++) {
                    var at = t + Math.floor(k / 2) * beat + (k % 2 === 1 ? 0.58 * beat : 0)
                    for (j = 0; j < set.length; j++)
                        ev.push([at + j * 0.03, midi + set[j], 0.4, 0.75])
                }
            } else {
                ev = ev.concat(chordEvents(t, midi, p.kinds[i], "block", sec - 0.08))
            }
            t += sec
        }
        return {events: ev, marks: marks}
    }

    function send(events, after) {
        Kit.post("octave-play", JSON.stringify({events: events, wave: "guitar"}), function(status, data) {
            if (!data || !data.ok)
                return
            page.playT0 = data.t0
            page.playing = true
            clock.restart()
            check.restart()
            if (after)
                after()
        })
    }

    function play() {
        if (page.playing) {
            stop()
            return
        }
        page.sounding = -1
        page.current = -1
        if (page.view === "prog") {
            var run = progressionFrom(0)
            page.marks = run.marks
            page.seq = []
            send(run.events, null)
        } else {
            var style = page.styleIds[page.styleIdx]
            var ev = chordEvents(0, 60 + page.root, page.chords[page.idx][0], style, 0.9)
            page.seq = ev
            send(ev, function() { page.styleIdx = (page.styleIdx + 1) % 3; save() })
        }
    }

    function stop() {
        rekey.stop()
        page.playing = false
        page.current = -1
        page.sounding = -1
        Kit.post("octave-stop", '{"what":"play"}', function() {})
    }

    // What is sounding now: the sound starts latency ms after t0
    function tick() {
        var now = (Date.now() - page.playT0 - page.latency) / 1000
        if (page.view === "prog") {
            var k = -1
            for (var i = 0; i < page.marks.length; i++)
                if (page.marks[i] <= now)
                    k = i
            page.current = k
        } else {
            var s = -1
            for (var j = 0; j < page.seq.length; j++)
                if (page.seq[j][0] <= now && now < page.seq[j][0] + page.seq[j][2] + 0.3)
                    s = j
            page.sounding = s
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

    // The rest of the progression starts again at the next chord, in the new key
    Timer {
        id: rekey
        onTriggered: {
            var run = progressionFrom(page.nextChord)
            page.marks = run.marks
            send(run.events, null)
        }
    }

    function step(delta) {
        page.root = (page.root + delta + 12) % 12
        if (page.view === "prog" && page.playing) {
            var now = (Date.now() - page.playT0 - page.latency) / 1000, next = -1
            for (var i = 0; i < page.marks.length; i++)
                if (page.marks[i] > now + 0.2)
                    next = next < 0 ? i : next
            if (next >= 0) {
                page.nextChord = next
                rekey.interval = Math.max(1, (page.marks[next] - now) * 1000 - page.latency - 30)
                rekey.start()
            }
        } else {
            Kit.post("octave-play", JSON.stringify({events: [[0, 60 + page.root, 0.25, 0.8]], wave: "pluck"}), function() {})
        }
        save()
    }

    function save() {
        Kit.post("octave-db", JSON.stringify({set: {chord_root: page.root, chord_idx: page.idx, chord_style: page.styleIdx}}), function() {})
    }

    function leave() {
        stop()
        PenSettings.pageStack.pop()
    }

    Component.onCompleted: {
        Kit.post("octave-db", JSON.stringify({get: ["chord_root", "chord_idx", "chord_style", "settings"]}), function(status, data) {
            if (!data || !data.ok)
                return
            if (data.values.chord_root !== null)
                page.root = data.values.chord_root
            if (data.values.chord_idx !== null && data.values.chord_idx < page.chords.length)
                page.idx = data.values.chord_idx
            if (data.values.chord_style !== null)
                page.styleIdx = data.values.chord_style % 3
            if (data.values.settings && data.values.settings.naming)
                page.naming = data.values.settings.naming
        })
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

    // Header: back, the title, and the 和弦 | 进行 pair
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
            text: "和弦与进行"
            font.pixelSize: 15
            font.bold: true
            color: "#ffe9ad"
        }

        Repeater {
            model: ["chord", "prog"]

            Rectangle {
                property string which: modelData
                x: modelData === "chord" ? 228 : 272
                y: 4
                width: 40
                height: 20
                radius: 10
                color: page.view === which ? "#1f3a35" : "#111638"
                border.color: page.view === which ? "#43d98a" : "#2a5a48"
                border.width: page.view === which ? 2 : 1

                Text {
                    anchors.centerIn: parent
                    text: which === "chord" ? "和弦" : "进行"
                    font.pixelSize: 11
                    font.bold: true
                    color: page.view === which ? "#43d98a" : "#8b94c8"
                }

                MouseArea {
                    anchors.fill: parent
                    onClicked: {
                        page.stop()
                        page.view = which
                    }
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

    // The chromatic circle with the chord's tones
    Repeater {
        model: page.spokes

        Item {
            property var link: modelData
            x: link[0]
            y: link[1]

            Rectangle {
                x: 0
                y: -1
                width: Math.sqrt(link[2] * link[2] + link[3] * link[3])
                height: 2
                radius: 1
                color: "#43d98a"
                transformOrigin: Item.Left
                rotation: link[4]
            }
        }
    }

    Repeater {
        model: 12

        Rectangle {
            property bool lit: page.member(index)
            property var at: page.dot(index)
            x: at[0] - width / 2
            y: at[1] - height / 2
            width: lit ? 10 : 6
            height: width
            radius: width / 2
            color: lit ? "#ffd35e" : "#3f4882"
        }
    }

    Text {
        x: page.cx - 30
        y: page.cy - 8
        width: 60
        horizontalAlignment: Text.AlignHCenter
        text: page.chordName(page.shownChord[0], page.view === "prog" ? page.progressions[page.prog].kinds[page.current >= 0 ? page.current : 0] : page.chords[page.idx][0])
        font.pixelSize: 12
        font.bold: true
        color: "#8b94c8"
    }

    // 和弦: the fifteen kinds; 进行: the six progressions and their tempo
    Grid {
        x: 128
        y: 33
        columns: page.view === "chord" ? 5 : 3
        spacing: 2
        visible: page.view === "chord"

        Repeater {
            model: page.chords

            Rectangle {
                property int i: index
                width: 36
                height: 16
                radius: 8
                color: chipArea.pressed ? "#1f3a35" : "#111638"
                border.color: index === page.idx ? "#43d98a" : "#2a5a48"
                border.width: index === page.idx ? 2 : 1

                Text {
                    anchors.centerIn: parent
                    text: modelData[1]
                    font.pixelSize: 10
                    font.bold: true
                    color: index === page.idx ? "#43d98a" : "#8b94c8"
                }

                MouseArea {
                    id: chipArea
                    anchors.fill: parent
                    onClicked: {
                        page.stop()
                        page.idx = i
                        save()
                    }
                }
            }
        }
    }

    Grid {
        x: 128
        y: 36
        columns: 3
        spacing: 4
        visible: page.view === "prog"

        Repeater {
            model: page.progressions

            Rectangle {
                property int i: index
                width: 59
                height: 18
                radius: 9
                color: progArea.pressed ? "#1f3a35" : "#111638"
                border.color: index === page.prog ? "#43d98a" : "#2a5a48"
                border.width: index === page.prog ? 2 : 1

                Text {
                    anchors.centerIn: parent
                    text: modelData.zh
                    font.pixelSize: 10
                    font.bold: true
                    color: index === page.prog ? "#43d98a" : "#8b94c8"
                }

                MouseArea {
                    id: progArea
                    anchors.fill: parent
                    onClicked: {
                        page.stop()
                        page.prog = i
                    }
                }
            }
        }
    }

    Text {
        x: 128
        y: 80
        width: 186
        visible: page.view === "prog"
        text: page.progressions[page.prog].bpm + " BPM · " + page.patternNames[page.progressions[page.prog].pattern]
        font.pixelSize: 10
        color: "#8b94c8"
    }

    // 和弦: the keyboard with the chord's tones in gold
    Repeater {
        model: page.view === "chord" ? page.keyList : 0

        Rectangle {
            property var key: modelData
            x: key[2]
            y: 100
            width: key[3]
            height: key[1] === 1 ? 14 : 24
            radius: 2
            color: page.sounding >= 0 && page.seq.length > 0 && page.seq[page.sounding][1] === key[0] ? "#fff7df" : (page.member(key[0] % 12) ? "#ffd35e" : (key[1] === 1 ? "#1a214a" : "#dfe6ff"))
            border.color: "#0a0d22"
            border.width: 1
        }
    }

    // 进行: the numeral track, the chord that sounds in white
    Row {
        x: 6
        y: 100
        width: 308
        spacing: 2
        visible: page.view === "prog"

        Repeater {
            model: page.view === "prog" ? page.progressions[page.prog].deg.split(" ") : 0

            Item {
                property int i: index
                width: page.progressions[page.prog].deg.split(" ").length > 8 ? 24 : (page.progressions[page.prog].deg.split(" ").length > 4 ? 37 : 74)
                height: 24

                Rectangle {
                    anchors.fill: parent
                    radius: 4
                    color: page.current === i ? "#2a3a6a" : "transparent"
                    border.color: page.current === i ? "#fff7df" : "transparent"
                    border.width: 1
                }

                Text {
                    y: 1
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    text: modelData
                    font.pixelSize: 11
                    font.bold: true
                    color: page.current === i ? "#fff7df" : "#ffd35e"
                }

                Text {
                    y: 12
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    text: page.chordName(page.root + page.progressions[page.prog].roots[i], page.progressions[page.prog].kinds[i])
                    font.pixelSize: 9
                    color: "#8b94c8"
                }
            }
        }
    }

    // The root (the key in 进行), the style, and 播放
    Text {
        x: 6
        y: 132
        height: 20
        verticalAlignment: Text.AlignVCenter
        text: page.view === "prog" ? "调" : "根音"
        font.pixelSize: 11
        color: "#35d6ff"
    }

    Repeater {
        model: [-1, 1]

        Rectangle {
            property int delta: modelData
            x: modelData < 0 ? 30 : 82
            y: 132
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
        x: 52
        y: 132
        width: 30
        height: 20
        verticalAlignment: Text.AlignVCenter
        horizontalAlignment: Text.AlignHCenter
        text: page.noteName(page.root)
        font.pixelSize: 15
        font.bold: true
        color: "#ffe9ad"
    }

    Text {
        x: 112
        y: 132
        width: 82
        height: 20
        verticalAlignment: Text.AlignVCenter
        visible: page.view === "chord"
        text: "弹法 " + page.styles[page.styleIdx]
        font.pixelSize: 11
        color: "#43d98a"
    }

    Rectangle {
        x: 196
        y: 130
        width: 118
        height: 24
        radius: 12
        color: playArea.pressed ? "#e5a92e" : "#ffd35e"
        border.color: page.playing ? "#fff7df" : "#ffd35e"
        border.width: page.playing ? 2 : 1

        Text {
            anchors.centerIn: parent
            text: page.playing ? "停止" : (page.view === "prog" ? "播放进行" : "播放 " + page.chordName(page.root, page.chords[page.idx][0]) + page.chords[page.idx][1])
            font.pixelSize: 13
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
            text: page.view === "prog" ? "调" : "根音"
            font.pixelSize: 10
            color: "#35d6ff"
        }
        Text {
            text: "和弦 / 进行"
            font.pixelSize: 10
            color: "#43d98a"
        }
        Text {
            text: "播放 / 停止"
            font.pixelSize: 10
            color: "#fff7df"
        }
    }
}
