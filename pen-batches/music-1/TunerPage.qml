// TunerPage.qml: 吉他调音大师 inside /oem/bin/dicpen. The pen's microphone is a
// pitch meter and its speaker gives the reference tone. What the pen hears runs
// through tuner_once.sh (arecord | pentools pitch), which rewrites
// /tmp/vibewand-pen-cmd/tuner.json; this page polls it through GET /state/tuner.
// Four instruments share the page: 半音, 民谣吉他 with its eight tunings,
// 尤克里里 and 小提琴, the string picked by what is played, and 和弦指法 one
// push away. Another page can open it on an instrument (startMode) and with
// OCTAVE's strobe ring in place of the needle (readout: "ring").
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

    // What another page sets when it opens this one: the instrument, and
    // "ring" for OCTAVE's strobe instead of the needle.
    property string startMode: ""
    property string readout: "needle"

    // The instruments (tuner.md 3.6): what the helper calls each, the word on
    // its chip, and its tunings as [key, name, the strings' MIDI numbers from
    // the low string on]. 半音 has no strings: it names whatever it hears.
    readonly property var instruments: [
        ["chromatic", "半音", [["std", "半音", []]]],
        ["guitar", "民谣吉他", [
            ["std", "标准调音", [40, 45, 50, 55, 59, 64]],
            ["ebd", "降半音", [39, 44, 49, 54, 58, 63]],
            ["drd", "降D", [38, 45, 50, 55, 59, 64]],
            ["dad", "DADGAD", [38, 45, 50, 55, 57, 62]],
            ["opd", "D调开放", [38, 45, 50, 54, 57, 62]],
            ["opg", "G调开放", [38, 43, 50, 55, 59, 62]],
            ["ope", "E调开放", [40, 47, 52, 56, 59, 64]],
            ["drc", "降C", [36, 43, 48, 53, 57, 62]]]],
        ["ukulele", "尤克里里", [["std", "标准调音", [67, 60, 64, 69]]]],
        ["violin", "小提琴", [["std", "G D A E", [55, 62, 69, 76]]]]
    ]

    // Where the tuner is, one state at a time: off (nothing runs), starting
    // (the pen is opening the microphone), listen (the meter runs), or tone (a
    // reference tone sounds and the meter is off).
    property string phase: "off"
    property bool failed: false
    property bool begun: false
    property string mode: "guitar"
    property int tuning: 0
    readonly property var instrument: instrumentOf(mode)
    readonly property var current: tuningOf(instrument, tuning)
    readonly property var strings: current[2]
    readonly property bool strobe: readout === "ring"
    property bool polling: false
    property int startSeq: 0

    // What the last frame said, and what the string row makes of it.
    property bool loud: false
    property string note: "--"
    property string hz: "-- Hz"
    property int off: 0
    property int active: 1
    property bool auto: true
    property int cand: -1
    property int candAt: 0
    property int toneMidi: -1

    // The strobe: its angle, how long it has held within 3 cents, and when it
    // last turned.
    property real ringAngle: 0
    property real ringStill: 0
    property real ringAt: 0
    property bool ringLocked: false

    readonly property string title: mode === "chromatic" ? "半音" : (instrument[1] + "·" + current[1])
    readonly property bool inTune: loud && Math.abs(off) <= 5

    readonly property string hint: {
        if (phase === "off")
            return failed ? "麦克风没有打开，点一下乐器再试一次" : "调音器停了"
        if (phase === "starting")
            return "正在打开麦克风..."
        if (phase === "tone")
            return "先听参考音，再拨你的弦"
        if (!loud)
            return strings.length > 0 ? quietHint() : "对着麦克风弹一个音"
        if (inTune)
            return "准了！"
        return off < 0 ? "有点低，拧紧一点" : "有点高，拧松一点"
    }

    function instrumentOf(which) {
        for (var i = 0; i < instruments.length; i++)
            if (instruments[i][0] === which)
                return instruments[i]
        return instruments[1]
    }

    function tuningOf(inst, k) {
        return inst[2][(k >= 0 && k < inst[2].length) ? k : 0]
    }

    // The letter of a string, "A" for the guitar's fifth, without its octave.
    function stringName(k) {
        return Kit.noteName(strings[k]).replace(/[0-9]/g, "")
    }

    function quietHint() {
        var which = (strings.length - active) + " 弦 " + stringName(active)
        if (!auto)
            return "已锁定 " + which + "，点「自动」可以换弦"
        return "拨一下 " + which + "，" + (strobe ? "让圆环停下来变绿" : "把指针调进绿框")
    }

    // How far a note is from a string of its own pitch class, in semitones from
    // -6 to +6: the row and the needle do not care about the octave, so a B
    // under the ukulele's C string still points at that string.
    function delta(midi, target) {
        return ((midi - target + 6) % 12 + 12) % 12 - 6
    }

    function nearest(midi) {
        var best = 0
        var bestD = 7
        for (var i = 0; i < strings.length; i++) {
            var d = Math.abs(delta(midi, strings[i]))
            if (d < bestD) {
                bestD = d
                best = i
            }
        }
        return best
    }

    // restart: the meter of the instrument and tuning shown now. The pen ends
    // whatever ran before it, so this is also how a mode is switched, and how
    // the meter comes back after a tone.
    function restart() {
        var mine = startSeq + 1
        startSeq = mine
        begun = true
        phase = "starting"
        failed = false
        quiet()
        Kit.post("tuner-start", JSON.stringify({ mode: mode, tuning: current[0], a4: 440 }), function(status, data) {
            if (mine !== startSeq)
                return
            if (status !== 200 || !data || !data.ok) {
                phase = "off"
                failed = true
                return
            }
            if (phase === "starting")
                phase = "listen"
        })
    }

    function leave() {
        if (phase === "off")
            return
        phase = "off"
        Kit.post("tuner-stop", "", function() {})
    }

    function switchMode(which) {
        if (which !== mode) {
            tuning = 0
            mode = which
        } else if (phase !== "off") {
            return
        }
        auto = true
        active = 1
        restart()
    }

    function stepTuning(by) {
        var n = instrument[2].length
        if (n < 2)
            return
        tuning = (tuning + by + n) % n
        active = 1
        restart()
    }

    function pick(k) {
        active = k
        auto = false
        cand = -1
    }

    function playTone(body) {
        phase = "tone"
        toneMidi = -1
        Kit.post("tuner-tone", JSON.stringify(body), function(status, data) {
            if (phase === "tone" && (status !== 200 || !data || !data.ok))
                restart()
        })
    }

    // reference: the reference tone of the string being tuned (in 半音, of the
    // note last heard). While a tone sounds the same pill stops it.
    function reference() {
        if (phase !== "listen" && phase !== "tone")
            return
        if (phase === "tone") {
            phase = "starting"
            Kit.post("tuner-tone-stop", "", function() {
                page.restart()
            })
            return
        }
        var name = "A4"
        if (strings.length > 0)
            name = Kit.noteName(strings[active])
        else if (loud && note !== "--")
            name = note
        playTone({ note: name, dur: 2, a4: 440 })
    }

    function allStrings() {
        if (phase !== "listen" || strings.length === 0)
            return
        playTone({ all: current[0], mode: mode, a4: 440 })
    }

    function openChords() {
        leave()
        PenSettings.pageStack.push(Qt.resolvedUrl("ChordPage.qml"))
    }

    function quiet() {
        loud = false
        note = "--"
        hz = "-- Hz"
        off = 0
        cand = -1
    }

    // show: what a frame of the meter says on the page.
    function show(f) {
        if (!f.on) {
            quiet()
            return
        }
        loud = true
        note = (f.note === undefined || f.note === "-") ? "--" : f.note
        hz = Kit.fmt1(f.f) + " Hz"
        if (strings.length > 0) {
            if (auto)
                follow(f)
            off = Math.round(delta(f.midi, strings[active]) * 100)
        } else {
            off = f.cents
        }
        if (strobe)
            turnRing()
    }

    // follow: the string whose pitch class is nearest, once it has stayed the
    // nearest for five frames (a tenth of a second) of a clear note.
    function follow(f) {
        if (f.clar < 0.7) {
            cand = -1
            return
        }
        var best = nearest(f.midi)
        if (best === active) {
            cand = -1
            return
        }
        if (best !== cand) {
            cand = best
            candAt = f.seq
        } else if (f.seq - candAt >= 5) {
            active = best
            cand = -1
        }
    }

    // turnRing: the strobe turns with the error, sharp one way and flat the
    // other, faster the further the note is; held within 3 cents for half a
    // second it stands still and turns green. 100 cents is 288 degrees a second.
    function turnRing() {
        var now = Date.now()
        var dt = ringAt > 0 ? Math.min(0.5, (now - ringAt) / 1000) : 0
        ringAt = now
        ringStill = Math.abs(off) <= 3 ? ringStill + dt : 0
        ringLocked = ringStill >= 0.5
        if (!ringLocked)
            ringAngle = (ringAngle + off * 2.88 * dt) % 360
    }

    // poll: one read of the state file. Nothing is asked again while a read is
    // still out, so a slow answer never piles requests on the pen's server.
    function poll() {
        if (polling)
            return
        polling = true
        Kit.readState("tuner", function(frame) {
            page.polling = false
            page.take(frame)
        }, function() {
            page.polling = false
            page.take(null)
        })
    }

    // take: a frame of the meter while listening; while a tone sounds, which
    // string is sounding, and the end of the tone, which brings the meter back.
    function take(frame) {
        if (phase === "listen") {
            if (frame && frame.seq !== undefined)
                show(frame)
            else
                quiet()
        } else if (phase === "tone" && frame && frame.tone !== undefined) {
            if (frame.tone === 1)
                toneMidi = frame.midi === undefined ? -1 : frame.midi
            else if (frame.tone === 0)
                restart()
        }
    }

    // A page opened with properties is given them just after it is built, so
    // the first start waits one tick for them.
    Component.onCompleted: kick.start()
    onStartModeChanged: {
        if (startMode === instrumentOf(startMode)[0])
            mode = startMode
    }

    Component.onDestruction: {
        if (phase !== "off")
            Kit.post("tuner-stop", "", function() {})
    }

    // The page stack may hide the page for a moment as it pushes it on: the
    // first start is the tick's alone, and coming back into view starts again
    // only after that.
    onVisibleChanged: {
        if (visible) {
            cover.stop()
            if (begun && phase === "off")
                restart()
        } else if (phase !== "off") {
            cover.restart()
        }
    }

    Timer {
        id: kick
        interval: 1
        onTriggered: page.restart()
    }

    // Covered by another page: the meter stops, unless this one is back at once.
    Timer {
        id: cover
        interval: 250
        onTriggered: page.leave()
    }

    Timer {
        interval: 100
        repeat: true
        running: visible && (phase === "listen" || phase === "tone")
        onTriggered: page.poll()
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#080c24" }
            GradientStop { position: 1.0; color: "#151b42" }
        }
    }

    // The header: back, the instrument and its tuning, and the way to the chords.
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
                onClicked: {
                    page.leave()
                    PenSettings.pageStack.pop()
                }
            }
        }

        Text {
            x: page.mode === "guitar" ? 84 : 62
            y: 4
            width: page.mode === "guitar" ? 122 : 178
            height: 20
            text: page.title
            font.pixelSize: 12
            font.bold: true
            color: "#ffe9ad"
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }

        // The tuning before and after: an arrow is two strokes, as the pen's
        // font is not known to have arrow glyphs.
        Rectangle {
            visible: page.mode === "guitar"
            x: 62
            y: 5
            width: 20
            height: 18
            radius: 9
            color: prevArea.pressed ? "#303a72" : "#1a214a"
            border.color: "#5b659e"
            border.width: 1

            Rectangle {
                x: 5
                y: 8
                width: 8
                height: 2
                radius: 1
                color: "#ffe9ad"
                transformOrigin: Item.Left
                rotation: -45
            }
            Rectangle {
                x: 5
                y: 8
                width: 8
                height: 2
                radius: 1
                color: "#ffe9ad"
                transformOrigin: Item.Left
                rotation: 45
            }

            MouseArea {
                id: prevArea
                anchors.fill: parent
                onClicked: page.stepTuning(-1)
            }
        }

        Rectangle {
            visible: page.mode === "guitar"
            x: 208
            y: 5
            width: 20
            height: 18
            radius: 9
            color: nextArea.pressed ? "#303a72" : "#1a214a"
            border.color: "#5b659e"
            border.width: 1

            Rectangle {
                x: 7
                y: 8
                width: 8
                height: 2
                radius: 1
                color: "#ffe9ad"
                transformOrigin: Item.Right
                rotation: 45
            }
            Rectangle {
                x: 7
                y: 8
                width: 8
                height: 2
                radius: 1
                color: "#ffe9ad"
                transformOrigin: Item.Right
                rotation: -45
            }

            MouseArea {
                id: nextArea
                anchors.fill: parent
                onClicked: page.stepTuning(1)
            }
        }

        Rectangle {
            x: 246
            y: 3
            width: 68
            height: 22
            radius: 11
            color: chordsArea.pressed ? "#303a72" : "#1a214a"
            border.color: "#ffd35e"
            border.width: 1

            Text {
                anchors.centerIn: parent
                text: "和弦指法"
                font.pixelSize: 12
                font.bold: true
                color: "#ffe9ad"
            }

            MouseArea {
                id: chordsArea
                anchors.fill: parent
                onClicked: page.openChords()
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

    // The instruments, a chip each; the one in use is gold.
    Repeater {
        model: page.instruments

        Rectangle {
            readonly property var inst: modelData
            readonly property bool chosen: inst[0] === page.mode
            x: 6 + [0, 44, 110, 176][index]
            y: 32
            width: [40, 62, 62, 52][index]
            height: 18
            radius: 9
            color: area.pressed ? "#303a72" : (chosen ? "#2a2f14" : "#1a214a")
            border.color: chosen ? "#ffd35e" : "#5b659e"
            border.width: 1

            Text {
                anchors.centerIn: parent
                text: inst[1]
                font.pixelSize: 11
                font.bold: chosen
                color: chosen ? "#ffd35e" : "#ffe9ad"
            }

            MouseArea {
                id: area
                anchors.fill: parent
                onClicked: page.switchMode(inst[0])
            }
        }
    }

    // 自动: the row picks the string by itself again after a string was locked.
    Rectangle {
        x: 252
        y: 32
        width: 62
        height: 18
        radius: 9
        color: autoArea.pressed ? "#303a72" : (page.auto ? "#123322" : "#1a214a")
        border.color: page.auto ? "#43d98a" : "#5b659e"
        border.width: 1

        Text {
            anchors.centerIn: parent
            text: "自动"
            font.pixelSize: 11
            font.bold: true
            color: page.auto ? "#43d98a" : "#8b94c8"
        }

        MouseArea {
            id: autoArea
            anchors.fill: parent
            onClicked: {
                page.auto = true
                page.cand = -1
            }
        }
    }

    // The note and its frequency, with the needle under them or, in OCTAVE's
    // readout, the strobe ring beside them.
    Rectangle {
        id: notePanel
        x: 6
        y: 54
        width: page.strobe ? 202 : 308
        height: page.strobe ? 38 : 44
        radius: 8
        color: "#111638"
        border.color: "#3f4882"
        border.width: 1

        Text {
            x: 12
            y: 1
            width: page.strobe ? 88 : 120
            height: 28
            text: page.note
            font.pixelSize: 24
            font.bold: true
            color: page.inTune ? "#7fe08f" : "#ffe9ad"
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }

        Text {
            x: page.strobe ? 100 : 132
            y: 5
            width: parent.width - x - 12
            height: 22
            text: page.hz + (page.strobe && page.loud ? "  " + (page.off > 0 ? "+" : "") + page.off : "")
            font.pixelSize: 14
            color: "#35d6ff"
            horizontalAlignment: Text.AlignRight
            verticalAlignment: Text.AlignVCenter
        }

        // The needle: a mark at the centre and at 25 and 50 cents either side,
        // the green box of the 5 cents that count as in tune, and the marker,
        // which eases to where the note is.
        Item {
            visible: !page.strobe
            x: 16
            y: 30
            width: 276
            height: 12

            Text {
                x: -16
                y: 1
                width: 14
                height: 10
                text: "低"
                font.pixelSize: 10
                color: "#8b94c8"
                horizontalAlignment: Text.AlignHCenter
            }

            Text {
                x: 278
                y: 1
                width: 14
                height: 10
                text: "高"
                font.pixelSize: 10
                color: "#8b94c8"
                horizontalAlignment: Text.AlignHCenter
            }

            Rectangle {
                x: 137
                width: 2
                height: 12
                color: "#ffd35e"
            }

            Repeater {
                model: [-118, -59, 59, 118]

                Rectangle {
                    x: 137 + modelData
                    y: 2
                    width: 1
                    height: 8
                    color: "#8b94c8"
                }
            }

            Rectangle {
                x: 125
                width: 24
                height: 12
                radius: 3
                color: "transparent"
                border.color: "#7fe08f"
                border.width: 1
            }

            Rectangle {
                y: 0
                width: 10
                height: 12
                radius: 3
                x: 133 + Math.max(-50, Math.min(50, page.off)) * 2.36
                Behavior on x {
                    NumberAnimation { duration: 80 }
                }
                color: !page.loud ? "#8b94c8" : (Math.abs(page.off) > 20 ? "#ff6b6b" : (Math.abs(page.off) > 5 ? "#ffd35e" : "#7fe08f"))
            }
        }
    }

    // The strobe ring of OCTAVE's TUNE: 24 marks around a circle, and only the
    // ring's turn and size move.
    Item {
        visible: page.strobe
        x: 214
        y: 54
        width: 96
        height: 96
        rotation: page.ringAngle
        scale: page.ringLocked ? 0.9 : 1

        Repeater {
            model: 24

            Rectangle {
                x: 46 + 40 * Math.cos(index * 0.2618)
                y: 44 + 40 * Math.sin(index * 0.2618)
                width: 4
                height: 8
                radius: 2
                rotation: index * 15
                color: page.ringLocked ? "#7fe08f" : (page.loud ? "#35d6ff" : "#8b94c8")
            }
        }

        // The word in the middle stands upright while the ring has stopped.
        Text {
            anchors.centerIn: parent
            width: 60
            height: 16
            rotation: -page.ringAngle
            text: page.ringLocked ? "准了" : ""
            font.pixelSize: 12
            font.bold: true
            color: "#7fe08f"
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
    }

    // The strings of the tuning from the low one to the high one: its letter
    // over its number, the one being tuned lit, the one sounding a tone lit
    // cyan. A tap locks a string.
    Item {
        id: stringRow
        x: 6
        y: page.strobe ? 96 : 102
        width: page.strings.length * (page.strobe ? 33 : 38)
        height: page.strobe ? 32 : 40
        visible: page.strings.length > 0

        Repeater {
            model: page.strings

            Rectangle {
                readonly property bool chosen: index === page.active
                readonly property bool sounding: page.phase === "tone" && modelData === page.toneMidi
                readonly property real cell: stringRow.width / page.strings.length
                x: index * cell
                width: cell - 2
                height: stringRow.height
                radius: 6
                color: sounding ? "#0f3a44" : (chosen ? "#2a2f14" : "#161c44")
                border.color: sounding ? "#35d6ff" : (chosen ? "#ffd35e" : "#3f4882")
                border.width: 1

                Text {
                    y: 1
                    width: parent.width
                    height: page.strobe ? 17 : 22
                    text: Kit.noteName(modelData).replace(/[0-9]/g, "")
                    font.pixelSize: page.strobe ? 15 : 18
                    font.bold: true
                    color: chosen || sounding ? "#ffe9ad" : "#8b94c8"
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }

                Text {
                    y: parent.height - 13
                    width: parent.width
                    height: 12
                    text: page.strings.length - index
                    font.pixelSize: 10
                    color: chosen ? "#ffd35e" : "#8b94c8"
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }

                MouseArea {
                    anchors.fill: parent
                    onClicked: page.pick(index)
                }
            }
        }
    }

    // The reference tones: of the string being tuned, or of every string in
    // turn. While a tone sounds the first pill is the way to stop it.
    Item {
        id: toneBox
        x: page.strobe ? 6 : 244
        y: page.strobe ? 130 : 100
        width: page.strobe ? 202 : 70
        height: 40

        Rectangle {
            width: page.strobe ? 98 : 70
            height: 19
            radius: 9
            color: refArea.pressed ? "#303a72" : (page.phase === "tone" ? "#3a1f2a" : "#1a214a")
            border.color: page.phase === "tone" ? "#ff6b6b" : "#ffd35e"
            border.width: 1

            Text {
                anchors.centerIn: parent
                text: page.phase === "tone" ? "停止" : "参考音"
                font.pixelSize: 11
                font.bold: true
                color: page.phase === "tone" ? "#ff6b6b" : "#ffe9ad"
            }

            MouseArea {
                id: refArea
                anchors.fill: parent
                enabled: page.phase === "listen" || page.phase === "tone"
                onClicked: page.reference()
            }
        }

        Rectangle {
            visible: page.strings.length > 0
            x: page.strobe ? 104 : 0
            y: page.strobe ? 0 : 21
            width: page.strobe ? 98 : 70
            height: 19
            radius: 9
            color: allArea.pressed ? "#303a72" : "#1a214a"
            border.color: "#5b659e"
            border.width: 1
            opacity: page.phase === "listen" ? 1 : 0.5

            Text {
                anchors.centerIn: parent
                text: "全部"
                font.pixelSize: 11
                font.bold: true
                color: "#ffe9ad"
            }

            MouseArea {
                id: allArea
                anchors.fill: parent
                enabled: page.phase === "listen"
                onClicked: page.allStrings()
            }
        }
    }

    Text {
        x: 8
        y: page.strobe ? 151 : 147
        width: 304
        height: 16
        text: page.hint
        font.pixelSize: 12
        color: page.phase === "off" || page.phase === "starting" ? "#ffd35e" : (page.inTune ? "#7fe08f" : "#8b94c8")
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
}
