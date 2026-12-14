// OctaveScopePage.qml: 声音可视化, six pictures of what the microphone hears
// (octave-start, tool scope, the state file read twelve times a second). 绽放: 64
// petals from the 32 bands. 频谱: 32 bars with falling caps. 波形: the wave. 火花:
// particles at every onset. 音级: the twelve pitch classes on a circle, and the
// key. 电平: decibels and the last eight seconds. 灵敏度 is the engine's gain,
// 冻结 stops the reading, and 减弱闪烁 (the settings) keeps the sparks off. The
// mode and the sensitivity are remembered (octave-db).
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

    // The six modes of design 3.9
    property var modes: ["绽放", "频谱", "波形", "火花", "音级", "电平"]
    // The pitch classes on the circle of fifths, and how a key is written
    property var fifths: ["C", "G", "D", "A", "E", "B", "F#", "Db", "Ab", "Eb", "Bb", "F"]
    property var sparks: ["#ffd35e", "#35d6ff", "#43d98a", "#ff8fb1"]

    property int mode: 0
    property int gain: 0
    property int a4: 440
    property bool calm: false
    property bool frozen: false
    property var frame: ({})
    property int hit: -1
    property var particles: []

    readonly property int panelX: 6
    readonly property int panelY: 32
    readonly property int panelW: 200
    readonly property int panelH: 96
    readonly property int centreX: 106
    readonly property int centreY: 80

    function band(i) {
        var b = page.frame.b
        return b && b.length > i ? b[i] : 0
    }

    // The key the engine hears: its root is a pitch class from C (0) to B (11)
    function keyName() {
        var r = page.frame.root
        if (r === undefined || r === null || r === "")
            return "--"
        var name = typeof r === "number" ? ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"][r] : r
        return name + (page.frame.minor === 1 ? " 小调" : " 大调") + (page.frame.conf < 0.6 ? "?" : "")
    }

    // The pitch class a note name stands for (the engine's chroma runs C to B)
    function pitchClass(name) {
        var pc = "CDEFGAB".indexOf(name.charAt(0))
        if (name.charAt(1) === "#")
            pc++
        else if (name.charAt(1) === "b")
            pc--
        return pc
    }

    // How loud it is on a scale from silence (0) to full (1)
    function loudness() {
        var db = page.frame.db === undefined ? -60 : page.frame.db
        return Math.max(0, Math.min(1, (db + 60) / 60))
    }

    function cap(i) {
        var p = page.frame.p
        return p && p.length > i ? p[i] : 0
    }

    function save() {
        Kit.post("octave-db", JSON.stringify({set: {scope_mode: page.mode, scope_gain: page.gain}}), function() {})
    }

    function start() {
        Kit.post("octave-start", JSON.stringify({tool: "scope", gain: page.gain, a4: page.a4}), function(status, data) {
            if (!data || !data.ok)
                return
            page.frame = ({})
            page.hit = -1
            page.particles = []
            if (!page.frozen)
                readOnce()
        })
    }

    function stop() {
        Kit.post("octave-stop", '{"what":"capture"}', function() {})
    }

    // One read at a time: the next follows the answer, so a slow hook is never buried
    function readOnce() {
        Kit.readState("octave-scope", function(frame) {
            if (page.frozen)
                return
            page.frame = frame
            draw()
            read.restart()
        }, function() { if (!page.frozen) read.restart() })
    }

    Timer {
        id: read
        interval: 83
        onTriggered: page.readOnce()
    }

    // What a new frame sets moving: the sparks, the canvases
    function draw() {
        if (page.frame.hit !== undefined && page.frame.hit !== page.hit) {
            if (page.hit >= 0 && !page.calm)
                burst()
            page.hit = page.frame.hit
        }
        move()
        wave.requestPaint()
        history.requestPaint()
    }

    // 火花: six particles where the sound is, their colour from where it is
    function burst() {
        var at = page.frame.cent === undefined ? 0.5 : page.frame.cent
        var next = page.particles.slice(-18)
        for (var i = 0; i < 6; i++)
            next.push({x: at * page.panelW, y: 60, vx: (Math.random() - 0.5) * 3, vy: -Math.random() * 2.4 - 0.4, life: 1, ink: page.sparks[Math.floor(at * 4) % 4]})
        page.particles = next
    }

    function move() {
        var out = []
        for (var i = 0; i < page.particles.length; i++) {
            var p = page.particles[i]
            p.x += p.vx
            p.y += p.vy
            p.vy += 0.12
            p.life -= 0.05
            if (p.life > 0 && p.x > -6 && p.x < page.panelW + 6 && p.y < page.panelH + 6)
                out.push(p)
        }
        page.particles = out
    }

    function freeze() {
        page.frozen = !page.frozen
        if (!page.frozen)
            readOnce()
    }

    function setGain(delta) {
        page.gain = Math.max(-6, Math.min(30, page.gain + delta))
        save()
        start()
    }

    function pick(i) {
        page.mode = i
        save()
    }

    function leave() {
        page.frozen = true
        stop()
        PenSettings.pageStack.pop()
    }

    Component.onCompleted: {
        Kit.post("octave-db", JSON.stringify({get: ["scope_mode", "scope_gain", "settings"]}), function(status, data) {
            if (!data || !data.ok)
                return
            if (data.values.scope_mode !== null && data.values.scope_mode < page.modes.length)
                page.mode = data.values.scope_mode
            if (data.values.scope_gain !== null)
                page.gain = Math.max(-6, Math.min(30, data.values.scope_gain))
            var s = data.values.settings
            if (s) {
                if (s.a4)
                    page.a4 = s.a4
                page.calm = s.flicker === "reduced"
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

    // Header: back, the title, and the sensitivity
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
            text: "声音可视化"
            font.pixelSize: 15
            font.bold: true
            color: "#ffe9ad"
        }

        Text {
            x: 148
            anchors.verticalCenter: parent.verticalCenter
            text: "灵敏度"
            font.pixelSize: 10
            color: "#35d6ff"
        }

        Text {
            x: 234
            width: 54
            anchors.verticalCenter: parent.verticalCenter
            horizontalAlignment: Text.AlignHCenter
            text: (page.gain > 0 ? "+" : "") + page.gain + " dB"
            font.pixelSize: 13
            font.bold: true
            color: "#ffe9ad"
        }

        Repeater {
            model: [-3, 3]

            Rectangle {
                property int delta: modelData
                x: modelData < 0 ? 212 : 292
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
                    onClicked: page.setGain(delta)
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

    // The panel the picture lives in
    Rectangle {
        x: page.panelX
        y: page.panelY
        width: page.panelW
        height: page.panelH
        radius: 8
        color: "#0a0f2c"
        border.color: "#3f4882"
        border.width: 1
        clip: true
    }

    // 绽放: thirty-two petals and their mirror, as long as their band is loud
    Item {
        visible: page.mode === 0
        anchors.fill: parent

        Repeater {
            model: 32

            Item {
                // On 减弱闪烁 the petals answer with half their length
                property real reach: (page.calm ? 17 : 34) * page.band(index) / 99
                x: page.centreX
                y: page.centreY
                rotation: index * 11.25

                Rectangle {
                    x: 8
                    y: -1
                    width: 6 + reach
                    height: 2
                    radius: 1
                    color: index % 2 === 0 ? "#ffd35e" : "#35d6ff"
                    opacity: 0.35 + reach / 34 * 0.65
                }

                Rectangle {
                    x: -14 - reach
                    y: -1
                    width: 6 + reach
                    height: 2
                    radius: 1
                    color: index % 2 === 0 ? "#ffd35e" : "#35d6ff"
                    opacity: 0.35 + reach / 34 * 0.65
                }
            }
        }

        Text {
            x: page.centreX - 30
            y: page.centreY - 10
            width: 60
            horizontalAlignment: Text.AlignHCenter
            text: page.frame.on === 1 ? page.frame.note : "--"
            font.pixelSize: 14
            font.bold: true
            color: "#fff7df"
        }
    }

    // 频谱: thirty-two bars and their falling caps
    Item {
        visible: page.mode === 1
        anchors.fill: parent

        Repeater {
            model: 32

            Item {
                x: page.panelX + 4 + index * 6
                y: page.panelY + 4
                width: 5
                height: page.panelH - 8

                Rectangle {
                    y: parent.height - parent.height * page.band(index) / 99
                    width: 5
                    height: parent.height * page.band(index) / 99
                    radius: 2
                    color: "#35d6ff"
                }

                Rectangle {
                    y: Math.max(0, parent.height - parent.height * page.cap(index) / 99 - 2)
                    width: 5
                    height: 2
                    radius: 1
                    color: "#ffd35e"
                }
            }
        }
    }

    // 波形: the last wave, drawn again with every frame
    Canvas {
        id: wave
        visible: page.mode === 2
        x: page.panelX
        y: page.panelY
        width: page.panelW
        height: page.panelH
        onPaint: {
            var ctx = getContext("2d")
            var w = page.frame.w
            ctx.clearRect(0, 0, width, height)
            ctx.strokeStyle = "#43d98a"
            ctx.lineWidth = 1.5
            ctx.beginPath()
            for (var i = 0; i < 64; i++) {
                var y = height / 2 - (w && w.length > i ? w[i] : 0) / 127 * height * 0.45
                if (i === 0)
                    ctx.moveTo(0, y)
                else
                    ctx.lineTo(i * width / 63, y)
            }
            ctx.stroke()
        }
    }

    // 火花: particles that rise and fade; off on 减弱闪烁
    Item {
        visible: page.mode === 3
        anchors.fill: parent

        Repeater {
            model: page.particles

            Rectangle {
                property var spark: modelData
                x: page.panelX + spark.x - 2
                y: page.panelY + spark.y - 2
                width: 4
                height: 4
                radius: 2
                color: spark.ink
                opacity: spark.life
            }
        }

        Text {
            visible: page.calm
            x: page.panelX
            y: page.panelY + 40
            width: page.panelW
            horizontalAlignment: Text.AlignHCenter
            text: "设置了减弱闪烁，火花不亮"
            font.pixelSize: 10
            color: "#8b94c8"
        }
    }

    // 音级: the twelve pitch classes on the circle of fifths, bright as they sound
    Item {
        visible: page.mode === 4
        anchors.fill: parent

        Repeater {
            model: 12

            Item {
                property int pc: page.pitchClass(page.fifths[index])
                property real a: (index * 30 - 90) * Math.PI / 180
                property real chroma: page.frame.c && page.frame.c.length === 12 ? page.frame.c[pc] / 99 : 0
                x: page.centreX + 36 * Math.cos(a)
                y: page.centreY + 36 * Math.sin(a)

                Rectangle {
                    x: -8
                    y: -8
                    width: 16
                    height: 16
                    radius: 8
                    color: "#43d98a"
                    opacity: 0.2 + parent.chroma * 0.8
                }

                Text {
                    x: -12
                    y: 9
                    width: 24
                    horizontalAlignment: Text.AlignHCenter
                    text: page.fifths[index]
                    font.pixelSize: 8
                    color: "#8b94c8"
                }
            }
        }

        Text {
            x: page.centreX - 34
            y: page.centreY - 10
            width: 68
            horizontalAlignment: Text.AlignHCenter
            text: page.keyName()
            font.pixelSize: 12
            font.bold: true
            color: "#ffd35e"
        }
    }

    // 电平: the decibels, a meter, and the last eight seconds
    Item {
        visible: page.mode === 5
        anchors.fill: parent

        Text {
            x: page.panelX + 8
            y: page.panelY + 8
            text: page.frame.db !== undefined ? Math.round(page.frame.db) : "--"
            font.pixelSize: 26
            font.bold: true
            color: "#ffd35e"
        }

        Text {
            x: page.panelX + 66
            y: page.panelY + 22
            text: "dB"
            font.pixelSize: 11
            color: "#8b94c8"
        }

        Rectangle {
            x: page.panelX + 8
            y: page.panelY + 44
            width: page.panelW - 16
            height: 8
            radius: 4
            color: "#1a214a"
        }

        Rectangle {
            x: page.panelX + 8
            y: page.panelY + 44
            width: page.loudness() * (page.panelW - 16)
            height: 8
            radius: 4
            color: "#35d6ff"
        }

        Canvas {
            id: history
            x: page.panelX
            y: page.panelY + 56
            width: page.panelW
            height: 36
            onPaint: {
                var ctx = getContext("2d")
                var h = page.frame.h
                ctx.clearRect(0, 0, width, height)
                ctx.strokeStyle = "#ffd35e"
                ctx.lineWidth = 1
                ctx.beginPath()
                for (var i = 0; i < 80; i++) {
                    var db = h && h.length > i ? h[i] : -60
                    var y = height - 4 - Math.max(0, Math.min(1, (db + 60) / 60)) * (height - 8)
                    if (i === 0)
                        ctx.moveTo(0, y)
                    else
                        ctx.lineTo(i * width / 79, y)
                    }
                ctx.stroke()
            }
        }
    }

    // The six modes, two a row, and 冻结
    Grid {
        x: 212
        y: 32
        columns: 2
        spacing: 4

        Repeater {
            model: page.modes

            Rectangle {
                property int i: index
                width: 50
                height: 18
                radius: 9
                color: modeArea.pressed ? "#1f3a35" : "#111638"
                border.color: index === page.mode ? "#43d98a" : "#2a5a48"
                border.width: index === page.mode ? 2 : 1

                Text {
                    anchors.centerIn: parent
                    text: modelData
                    font.pixelSize: 10
                    font.bold: true
                    color: index === page.mode ? "#43d98a" : "#8b94c8"
                }

                MouseArea {
                    id: modeArea
                    anchors.fill: parent
                    onClicked: page.pick(i)
                }
            }
        }
    }

    Rectangle {
        x: 212
        y: 102
        width: 104
        height: 24
        radius: 12
        color: freezeArea.pressed ? "#d9d2b8" : (page.frozen ? "#ffd35e" : "#fff7df")
        border.color: "#fff7df"
        border.width: 1

        Text {
            anchors.centerIn: parent
            text: page.frozen ? "已冻结" : "冻结"
            font.pixelSize: 13
            font.bold: true
            color: "#0a0d22"
        }

        MouseArea {
            id: freezeArea
            anchors.fill: parent
            onClicked: page.freeze()
        }
    }

    // What the engine hears: the note, and how loud
    Text {
        x: 6
        y: 132
        width: 200
        text: "听到 " + (page.frame.on === 1 ? page.frame.note : "--") + "   " + (page.frame.db !== undefined ? Math.round(page.frame.db) + " dB" : "")
        font.pixelSize: 11
        color: "#fff7df"
    }

    // The hint row: a word a role, value cyan, mode green, action white
    Row {
        y: 154
        x: 6
        spacing: 16

        Text {
            text: "灵敏度"
            font.pixelSize: 10
            color: "#35d6ff"
        }
        Text {
            text: "模式"
            font.pixelSize: 10
            color: "#43d98a"
        }
        Text {
            text: "冻结 / 继续"
            font.pixelSize: 10
            color: "#fff7df"
        }
    }
}
