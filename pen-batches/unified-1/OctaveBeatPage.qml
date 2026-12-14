// OctaveBeatPage.qml: 节拍器, 20 to 300 BPM, the seven signatures and the four
// subdivisions of design 4.4. 开始 runs pentools' metronome through octave-start and
// the page reads its state file: a pill a beat, the accent in gold. The pendulum
// never runs on its own clock: each time the state says a new beat has begun, the
// arm's phase is set anew from that moment, so the start of the sound and the
// drift of the timers are both left behind. The tempo, the signature and the
// subdivision are remembered (octave-db), and 敲击 hands its tempo over the same way.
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

    // opened by 敲击 with the tempo it measured, or by the toolbox with none
    property int startBpm: 0

    // The 7 signatures of design 4.4: the beats a bar (pills on the page) and
    // the accent of each: 2 strong, 1 medium, 0 weak
    property var signatures: {"2/4": [2, [2, 0]], "3/4": [3, [2, 0, 0]], "4/4": [4, [2, 0, 1, 0]], "5/4": [5, [2, 0, 0, 1, 0]], "6/8": [2, [2, 2]], "7/8": [7, [2, 0, 2, 0, 2, 0, 0]], "12/8": [4, [2, 2, 2, 2]]}
    property var signatureNames: ["2/4", "3/4", "4/4", "5/4", "6/8", "7/8", "12/8"]
    // The 4 subdivisions of design 4.4: the clicks a beat, their name, and whether
    // a beat split in three is offered (on x/4 meters only)
    property var subdivisions: [[1, "四分"], [2, "八分"], [3, "三连"], [4, "十六"]]

    property int bpm: 100
    property string sig: "4/4"
    property int sub: 1

    readonly property int pipeMs: 150
    readonly property int swing: 28
    readonly property int arm: 100
    readonly property int pivotX: 73
    readonly property int pivotY: 148

    property bool running: false
    property int beat: -1
    property int seq: -1
    property double snapAt: 0
    property real angle: 0
    property int holdDir: 0
    property int holdBpm: 0

    function beats() {
        return page.signatures[page.sig][0]
    }
    function accents() {
        return page.signatures[page.sig][1]
    }

    function save() {
        Kit.post("octave-db", JSON.stringify({set: {beat_bpm: page.bpm, beat_sig: page.sig, beat_sub: page.sub}}), function() {})
    }

    function start() {
        Kit.post("octave-start", JSON.stringify({tool: "metro", bpm: page.bpm, sig: page.sig, sub: page.sub}), function(status, data) {
            if (!data || !data.ok)
                return
            page.running = true
            page.beat = -1
            page.seq = -1
            page.angle = 0
            swing.start()
            readOnce()
        })
    }

    function stop() {
        read.stop()
        swing.stop()
        page.running = false
        page.angle = 0
        Kit.post("octave-stop", '{"what":"metro"}', function() {})
    }

    function toggle() {
        if (page.running)
            stop()
        else
            start()
    }

    // A change while the metronome runs starts it again on the new setting
    function restart() {
        save()
        if (page.running)
            start()
    }

    // One read at a time: the next follows the answer, so a slow hook is never buried
    function readOnce() {
        if (!page.running)
            return
        Kit.readState("octave-metro", function(frame) {
            if (frame.seq !== page.seq) {
                page.seq = frame.seq
                page.beat = frame.beat
                // The beat began in the sound pipeMs before it is heard
                page.snapAt = Date.now() - page.pipeMs
            }
            if (page.running)
                read.restart()
        }, function() { if (page.running) read.restart() })
    }

    // The arm: from one side to the other between two beats, at the side when
    // the click comes; still until the first beat is seen
    function swingTick() {
        if (page.beat < 0) {
            page.angle = 0
            return
        }
        var period = 60000 / page.bpm
        var phase = ((Date.now() - page.snapAt) / period) % 1
        if (phase < 0)
            phase += 1
        var side = page.beat % 2 === 0 ? 1 : -1
        page.angle = side * page.swing * Math.cos(Math.PI * phase)
    }

    Timer {
        id: read
        interval: 40
        onTriggered: page.readOnce()
    }

    Timer {
        id: swing
        interval: 10
        repeat: true
        onTriggered: page.swingTick()
    }

    function nudge(delta) {
        page.bpm = Math.max(20, Math.min(300, page.bpm + delta))
    }

    // A tap is one step; holding the pill keeps stepping, 400 ms, then every 80 ms
    function hold(dir) {
        page.holdDir = dir
        page.holdBpm = page.bpm
        nudge(dir)
        repeat.start()
    }

    function release() {
        repeat.stop()
        if (page.holdDir === 0)
            return
        if (page.holdBpm !== page.bpm)
            restart()
        page.holdDir = 0
    }

    Timer {
        id: repeat
        interval: 400
        onTriggered: {
            page.nudge(page.holdDir)
            repeat.interval = 80
            repeat.start()
        }
    }

    function pickSig(name) {
        page.sig = name
        // A beat split in three is for x/4 meters
        if (page.sig.charAt(page.sig.length - 1) !== "4" && page.sub === 3)
            page.sub = 1
        restart()
    }

    function pickSub(i) {
        page.sub = page.subdivisions[i][0]
        restart()
    }

    function leave() {
        stop()
        PenSettings.pageStack.pop()
    }

    Component.onCompleted: {
        Kit.post("octave-db", JSON.stringify({get: ["beat_bpm", "beat_sig", "beat_sub"]}), function(status, data) {
            if (!data || !data.ok)
                return
            var v = data.values
            if (v.beat_bpm !== null)
                page.bpm = Math.max(20, Math.min(300, v.beat_bpm))
            if (v.beat_sig !== null && page.signatures[v.beat_sig] !== undefined)
                page.sig = v.beat_sig
            if (v.beat_sub !== null && v.beat_sub >= 1 && v.beat_sub <= 4)
                page.sub = v.beat_sub
            if (page.startBpm >= 20 && page.startBpm <= 300)
                page.bpm = page.startBpm
        })
    }

    Component.onDestruction: {
        Kit.post("octave-stop", '{"what":"metro"}', function() {})
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#080c24" }
            GradientStop { position: 1.0; color: "#151b42" }
        }
    }

    // Header: back, the title, and the tempo with its two steps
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
            text: "节拍器"
            font.pixelSize: 15
            font.bold: true
            color: "#ffe9ad"
        }

        Repeater {
            model: [-1, 1]

            Rectangle {
                property int delta: modelData
                x: modelData < 0 ? 222 : 294
                y: 4
                width: 22
                height: 20
                radius: 10
                color: stepArea.pressed ? "#303a72" : "#1a214a"
                border.color: "#35d6ff"
                border.width: 1

                Text {
                    anchors.centerIn: parent
                    text: modelData < 0 ? "-" : "+"
                    font.pixelSize: 13
                    font.bold: true
                    color: "#35d6ff"
                }

                MouseArea {
                    id: stepArea
                    anchors.fill: parent
                    onPressed: page.hold(delta)
                    onReleased: page.release()
                    onCanceled: page.release()
                }
            }
        }

        Text {
            x: 246
            y: 0
            width: 46
            height: 28
            verticalAlignment: Text.AlignVCenter
            horizontalAlignment: Text.AlignHCenter
            text: page.bpm
            font.pixelSize: 20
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

    // The gates the arm reaches at each side
    Repeater {
        model: [-1, 1]

        Rectangle {
            property real a: modelData * page.swing * Math.PI / 180
            x: page.pivotX + modelData * page.arm * Math.sin(a) - 2
            y: page.pivotY - page.arm * Math.cos(a) - 6
            width: 4
            height: 12
            radius: 2
            color: "#3f4882"
        }
    }

    // The pendulum: one item, turned about its pivot
    Item {
        x: page.pivotX
        y: page.pivotY
        rotation: page.angle

        Rectangle {
            x: -1
            y: -page.arm
            width: 2
            height: page.arm
            color: page.running ? "#dfe6ff" : "#8b94c8"
        }

        Rectangle {
            x: -10
            y: -page.arm - 8
            width: 20
            height: 20
            radius: 10
            color: page.running ? "#ffd35e" : "#5b659e"
        }
    }

    Rectangle {
        x: page.pivotX - 5
        y: page.pivotY - 5
        width: 10
        height: 10
        radius: 5
        color: "#8b94c8"
    }

    // The tempo, large
    Text {
        x: 146
        y: 28
        width: 170
        text: page.bpm + " BPM"
        font.pixelSize: 26
        font.bold: true
        color: "#ffd35e"
    }

    // The signatures, then the subdivisions
    Row {
        x: 146
        y: 62
        spacing: 3

        Repeater {
            model: page.signatureNames

            Rectangle {
                property string name: modelData
                width: 22
                height: 16
                radius: 8
                color: sigArea.pressed ? "#1f3a35" : "#111638"
                border.color: name === page.sig ? "#43d98a" : "#2a5a48"
                border.width: name === page.sig ? 2 : 1

                Text {
                    anchors.centerIn: parent
                    text: name
                    font.pixelSize: 8
                    font.bold: true
                    color: name === page.sig ? "#43d98a" : "#8b94c8"
                }

                MouseArea {
                    id: sigArea
                    anchors.fill: parent
                    onClicked: page.pickSig(name)
                }
            }
        }
    }

    Row {
        x: 146
        y: 82
        spacing: 4

        Repeater {
            model: page.subdivisions

            Rectangle {
                property int i: index
                width: 38
                height: 16
                radius: 8
                color: subArea.pressed ? "#1f3a35" : "#111638"
                visible: modelData[0] !== 3 || page.sig.charAt(page.sig.length - 1) === "4"
                border.color: modelData[0] === page.sub ? "#43d98a" : "#2a5a48"
                border.width: modelData[0] === page.sub ? 2 : 1

                Text {
                    anchors.centerIn: parent
                    text: modelData[1]
                    font.pixelSize: 9
                    font.bold: true
                    color: modelData[0] === page.sub ? "#43d98a" : "#8b94c8"
                }

                MouseArea {
                    id: subArea
                    anchors.fill: parent
                    onClicked: page.pickSub(i)
                }
            }
        }
    }

    Text {
        x: 146
        y: 102
        height: 14
        verticalAlignment: Text.AlignVCenter
        text: "拍号 " + page.sig + " · 细分 " + page.sub + " 下"
        font.pixelSize: 9
        color: "#8b94c8"
    }

    // A pill a beat: the accent in gold, the medium one paler, the one sounding now white
    Row {
        x: 146
        y: 120
        spacing: 3

        Repeater {
            model: page.beats()

            Rectangle {
                property int accent: page.accents()[index]
                property bool now: index === page.beat
                width: 22
                height: 10
                radius: 5
                color: now ? "#fff7df" : (accent === 2 ? "#ffd35e" : (accent === 1 ? "#8a7440" : "#3f4882"))
            }
        }
    }

    Rectangle {
        x: 226
        y: 140
        width: 88
        height: 24
        radius: 12
        color: playArea.pressed ? "#e5a92e" : "#ffd35e"
        border.color: page.running ? "#fff7df" : "#ffd35e"
        border.width: page.running ? 2 : 1

        Text {
            anchors.centerIn: parent
            text: page.running ? "停止" : "开始"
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
        y: 146
        x: 8
        spacing: 16

        Text {
            text: "速度"
            font.pixelSize: 10
            color: "#35d6ff"
        }
        Text {
            text: "拍号 / 细分"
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
