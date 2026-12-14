// OctaveScalePage.qml: 音阶, the fourteen scales and modes of design 4.1 on the
// chromatic circle, as degrees, and on a two-octave keyboard. 播放 runs the tonic
// up to its octave and back (octave-play), and the circle and the keys light the
// note that is sounding. The tonic and the scale are remembered (octave-db).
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

    // The 14 scales of design 4.1: id, 中文, English, the semitones from the tonic
    property var scales: [
        ["major", "大调", "Major", [0, 2, 4, 5, 7, 9, 11]],
        ["natmin", "自然小调", "Natural minor", [0, 2, 3, 5, 7, 8, 10]],
        ["harmin", "和声小调", "Harmonic minor", [0, 2, 3, 5, 7, 8, 11]],
        ["melmin", "旋律小调", "Melodic minor", [0, 2, 3, 5, 7, 9, 11]],
        ["dorian", "多利亚", "Dorian", [0, 2, 3, 5, 7, 9, 10]],
        ["phrygian", "弗里几亚", "Phrygian", [0, 1, 3, 5, 7, 8, 10]],
        ["lydian", "利底亚", "Lydian", [0, 2, 4, 6, 7, 9, 11]],
        ["mixolydian", "混合利底亚", "Mixolydian", [0, 2, 4, 5, 7, 9, 10]],
        ["locrian", "洛克里亚", "Locrian", [0, 1, 3, 5, 6, 8, 10]],
        ["majpent", "大调五声", "Major pentatonic", [0, 2, 4, 7, 9]],
        ["minpent", "小调五声", "Minor pentatonic", [0, 3, 5, 7, 10]],
        ["blues", "布鲁斯", "Blues", [0, 3, 5, 6, 7, 10]],
        ["wholetone", "全音阶", "Whole tone", [0, 2, 4, 6, 8, 10]],
        ["chromatic", "半音阶", "Chromatic", [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]]
    ]
    // What a chip says: the design's three characters a scale
    property var shorts: ["大调", "自然小", "和声小", "旋律小", "多利亚", "弗里几", "利底亚", "混合利", "洛克里", "大五声", "小五声", "布鲁斯", "全音阶", "半音阶"]

    property int root: 0
    property int idx: 0
    property string naming: "#"

    // The circle: where each of the twelve pitch classes sits
    readonly property int cx: 68
    readonly property int cy: 68
    readonly property int cr: 32
    readonly property int latency: 110
    readonly property int stepMs: 330

    property var seq: []
    property double playT0: 0
    property bool playing: false
    property int sounding: -1

    function member(pc) {
        var set = page.scales[page.idx][3]
        for (var i = 0; i < set.length; i++)
            if ((page.root + set[i]) % 12 === pc)
                return true
        return false
    }

    function dot(pc) {
        var a = (pc * 30 - 90) * Math.PI / 180
        return [page.cx + page.cr * Math.cos(a), page.cy + page.cr * Math.sin(a)]
    }

    // The polygon through the members of the scale, tonic included, closed
    function links() {
        var set = page.scales[page.idx][3], out = [], i, a, b
        for (i = 0; i < set.length; i++) {
            a = dot((page.root + set[i]) % 12)
            b = dot((page.root + set[(i + 1) % set.length]) % 12)
            out.push([a[0], a[1], b[0] - a[0], b[1] - a[1], Math.atan2(b[1] - a[1], b[0] - a[0]) * 180 / Math.PI])
        }
        return out
    }
    property var polygon: links()

    // A degree as a child writes it: the number, then # or b as 音名写法 says.
    // A seventh note has a letter of its own (the seventh of C minor harmonic is B,
    // sharp); a shorter scale takes the nearest letter.
    function degreeName(pc, place) {
        var L = [0, 2, 4, 5, 7, 9, 11], best = -1, bestD = 9, k, d
        var tonic = "CDEFGAB".indexOf(noteName(page.root).charAt(0))
        var sharp = page.naming === "#" || (page.naming === "auto" && [2, 4, 6, 7, 9, 11].indexOf(page.root) >= 0)
        for (k = 0; k < 7; k++) {
            if (page.scales[page.idx][3].length === 7 && k !== place)
                continue
            d = (pc - L[(tonic + k) % 7] + 24) % 12
            if (d > 6)
                d -= 12
            if (Math.abs(d) > 2)
                continue
            if (Math.abs(d) < Math.abs(bestD) || (Math.abs(d) === Math.abs(bestD) && sharp === (d > 0) && d !== bestD)) {
                best = k
                bestD = d
            }
        }
        if (best < 0)
            return ""
        return (best + 1) + (bestD === 0 ? "" : (bestD > 0 ? "#" : "b"))
    }
    function degrees() {
        var set = page.scales[page.idx][3], out = []
        if (set.length > 7)
            return [set.length + " 个半音"]
        for (var i = 0; i < set.length; i++)
            out.push(degreeName((page.root + set[i]) % 12, i))
        return out
    }
    property var degreeRow: degrees()

    // The tonic's name
    function noteName(pc) {
        var sharp = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
        var flat = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
        if (page.naming === "#")
            return sharp[pc]
        if (page.naming === "b")
            return flat[pc]
        // 自动: the names of the common keys
        return ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"][pc]
    }

    // The two-octave keyboard from the tonic: midi, black?, x, width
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

    // Tonic up to the octave, then back down
    function sequence() {
        var set = page.scales[page.idx][3], up = [], i
        for (i = 0; i < set.length; i++)
            up.push(60 + page.root + set[i])
        up.push(72 + page.root)
        for (i = set.length - 1; i >= 0; i--)
            up.push(60 + page.root + set[i])
        return up
    }

    function save() {
        Kit.post("octave-db", JSON.stringify({set: {scale_root: page.root, scale_idx: page.idx}}), function() {})
    }

    function stop() {
        page.playing = false
        page.sounding = -1
        Kit.post("octave-stop", '{"what":"play"}', function() {})
    }

    function play() {
        if (page.playing) {
            stop()
            return
        }
        page.seq = sequence()
        var events = [], i
        for (i = 0; i < page.seq.length; i++)
            events.push([i * page.stepMs / 1000, page.seq[i], 0.28, 0.9])
        Kit.post("octave-play", JSON.stringify({events: events, wave: "piano"}), function(status, data) {
            if (!data || !data.ok)
                return
            page.playT0 = data.t0
            page.playing = true
            clock.restart()
            check.restart()
        })
    }

    // The note that is sounding now: the sound starts latency ms after t0
    function tick() {
        var k = Math.floor((Date.now() - page.playT0 - page.latency) / page.stepMs)
        page.sounding = (k >= 0 && k < page.seq.length) ? k : -1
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
                if (frame.done && frame.t0 === page.playT0) {
                    page.playing = false
                    page.sounding = -1
                } else if (page.playing) {
                    check.restart()
                }
            }, function() { if (page.playing) check.restart() })
        }
    }

    function blip() {
        stop()
        save()
        Kit.post("octave-play", JSON.stringify({events: [[0, 60 + page.root, 0.25, 0.8]], wave: "pluck"}), function() {})
    }

    function step(delta) {
        page.root = (page.root + delta + 12) % 12
        blip()
    }

    function pick(i) {
        stop()
        page.idx = i
        save()
    }

    function leave() {
        stop()
        PenSettings.pageStack.pop()
    }

    Component.onCompleted: {
        Kit.post("octave-db", JSON.stringify({get: ["scale_root", "scale_idx", "settings"]}), function(status, data) {
            if (!data || !data.ok)
                return
            if (data.values.scale_root !== null)
                page.root = data.values.scale_root
            if (data.values.scale_idx !== null && data.values.scale_idx < page.scales.length)
                page.idx = data.values.scale_idx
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

    // Header: back, the title, and the tonic stepper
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
            text: "音阶与调式"
            font.pixelSize: 15
            font.bold: true
            color: "#ffe9ad"
        }

        Text {
            x: 214
            anchors.verticalCenter: parent.verticalCenter
            text: "主音"
            font.pixelSize: 11
            color: "#35d6ff"
        }

        Text {
            id: tonic
            x: 268
            width: 26
            anchors.verticalCenter: parent.verticalCenter
            horizontalAlignment: Text.AlignHCenter
            text: page.noteName(page.root)
            font.pixelSize: 15
            font.bold: true
            color: "#ffe9ad"
        }

        Repeater {
            model: [-1, 1]

            Rectangle {
                property int delta: modelData
                x: modelData < 0 ? 246 : 294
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

    // The chromatic circle and the polygon of the scale
    Repeater {
        model: page.polygon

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
            property int pc: index
            property bool inScale: page.member(index)
            property var at: page.dot(index)
            x: at[0] - width / 2
            y: at[1] - height / 2
            width: inScale ? (page.sounding >= 0 && page.seq.length > 0 && page.seq[page.sounding] % 12 === index ? 14 : 10) : 6
            height: width
            radius: width / 2
            color: inScale ? (page.sounding >= 0 && page.seq.length > 0 && page.seq[page.sounding] % 12 === index ? "#fff7df" : "#ffd35e") : "#3f4882"
            border.color: index === page.root ? "#fff7df" : "transparent"
            border.width: index === page.root ? 1 : 0
        }
    }

    Text {
        x: page.cx - 10
        y: page.cy - 8
        width: 20
        horizontalAlignment: Text.AlignHCenter
        text: page.noteName(page.root)
        font.pixelSize: 12
        font.bold: true
        color: "#8b94c8"
    }

    // Degrees, the scale's name, and 播放
    Text {
        x: 128
        y: 33
        text: "级数"
        font.pixelSize: 10
        color: "#8b94c8"
    }

    Text {
        x: 160
        y: 31
        width: 156
        text: page.degreeRow.join(" ")
        font.pixelSize: 12
        font.bold: true
        color: "#ffe9ad"
    }

    Text {
        x: 128
        y: 52
        text: page.scales[page.idx][1]
        font.pixelSize: 17
        font.bold: true
        color: "#ffd35e"
    }

    Text {
        x: 128
        y: 74
        text: page.scales[page.idx][2]
        font.pixelSize: 10
        color: "#8b94c8"
    }

    Rectangle {
        x: 226
        y: 54
        width: 88
        height: 26
        radius: 13
        color: playArea.pressed ? "#e5a92e" : "#ffd35e"
        border.color: page.playing ? "#fff7df" : "#ffd35e"
        border.width: page.playing ? 2 : 1

        Text {
            anchors.centerIn: parent
            text: page.playing ? "停止" : "播放"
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

    // The two-octave keyboard: members of the scale in gold
    Repeater {
        model: page.keyList

        Rectangle {
            property var key: modelData
            property bool lit: page.member(key[0] % 12)
            x: key[2]
            y: 100
            width: key[3]
            height: key[1] === 1 ? 14 : 24
            radius: 2
            color: page.sounding >= 0 && page.seq.length > 0 && page.seq[page.sounding] === key[0] ? "#fff7df" : (lit ? "#ffd35e" : (key[1] === 1 ? "#1a214a" : "#dfe6ff"))
            border.color: "#0a0d22"
            border.width: 1
        }
    }

    // Fourteen scales in two rows
    Grid {
        x: 6
        y: 128
        columns: 7
        spacing: 2

        Repeater {
            model: page.shorts

            Rectangle {
                property int i: index
                width: 43
                height: 14
                radius: 7
                color: chipArea.pressed ? "#1f3a35" : "#111638"
                border.color: index === page.idx ? "#43d98a" : "#2a5a48"
                border.width: index === page.idx ? 2 : 1

                Text {
                    anchors.centerIn: parent
                    text: modelData
                    font.pixelSize: 9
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
            text: "音阶"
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
