// ChordPage.qml: 和弦指法 of 吉他调音大师. One chord at a time, big: its shape
// on the fretboard for the guitar (six strings) or for the ukulele (four), with
// the finger that holds each string, and a strummed preview through
// tuner_once.sh (POST /tuner-tone, read back from GET /state/tuner). The 18
// chords of each are in data/chords.json, the table OCTAVE's FRET reads too.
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

    // The chords of data/chords.json, of the instrument shown, in the file's order.
    property var table: []
    property string inst: "guitar"
    property int at: 0
    property string missing: ""

    // idle (nothing sounds), asking (the tone is being started), or playing.
    property string phase: "idle"
    property int playSeq: 0
    property real playAt: 0
    property bool polling: false

    readonly property var rows: table.filter(function(row) { return row.inst === inst })
    readonly property var chord: ((at >= 0 && at < rows.length) ? rows[at] : { name: "", frets: [], fingers: [] })
    // The open strings from the low one on. A guitar chord is played an octave
    // up: the pen's speaker has no use for its low E.
    readonly property var open: inst === "guitar" ? [40, 45, 50, 55, 59, 64] : [67, 60, 64, 69]
    readonly property int count: chord.frets.length
    readonly property int colW: 26
    readonly property real gridX: 132 - count * colW / 2
    readonly property int gridY: 48
    readonly property int rowH: 20
    // The grid shows the first four frets, unless the chord reaches past the
    // fourth: then four from the lowest fret it holds, and a label names it.
    readonly property int first: firstFret()
    readonly property bool barred: chord.barre !== undefined
    readonly property int barFrom: barEdge(false)
    readonly property int barTo: barEdge(true)

    function firstFret() {
        var low = 99
        var high = 0
        for (var i = 0; i < chord.frets.length; i++) {
            if (chord.frets[i] >= 1 && chord.frets[i] < low)
                low = chord.frets[i]
            if (chord.frets[i] > high)
                high = chord.frets[i]
        }
        return (high > 4 && low < 99) ? low : 1
    }

    // The first (or the last) string that the index finger holds at the barre.
    function barEdge(last) {
        var found = -1
        if (!barred)
            return found
        for (var i = 0; i < chord.frets.length; i++)
            if (chord.fingers[i] === 1 && chord.frets[i] === chord.barre) {
                if (found < 0)
                    found = i
                else if (last)
                    found = i
            }
        return found
    }

    // The notes of the chord as the preview plays them, muted strings left out.
    function notes() {
        var found = []
        for (var i = 0; i < chord.frets.length; i++)
            if (chord.frets[i] >= 0)
                found.push(open[i] + chord.frets[i] + (inst === "guitar" ? 12 : 0))
        return found.join(",")
    }

    function load() {
        var xhr = new XMLHttpRequest()
        xhr.open("GET", Qt.resolvedUrl("data/chords.json"), true)
        xhr.onreadystatechange = function() {
            if (xhr.readyState !== XMLHttpRequest.DONE)
                return
            var all = null
            try {
                all = JSON.parse(xhr.responseText)
            } catch (e) {
                all = null
            }
            if (all && all.length > 0)
                page.table = all
            else
                page.missing = "和弦表没有读到，退回去再进来一次"
        }
        xhr.send()
    }

    function step(by) {
        if (rows.length === 0)
            return
        stop()
        at = (at + by + rows.length) % rows.length
    }

    function play() {
        if (phase === "asking" || phase === "playing") {
            stop()
            return
        }
        if (rows.length === 0)
            return
        var mine = playSeq + 1
        playSeq = mine
        phase = "asking"
        Kit.post("tuner-tone", JSON.stringify({ notes: notes(), a4: 440 }), function(status, data) {
            if (mine !== playSeq)
                return
            if (status !== 200 || !data || !data.ok) {
                phase = "idle"
                return
            }
            if (phase === "asking") {
                phase = "playing"
                playAt = Date.now()
            }
        })
    }

    function stop() {
        if (phase === "idle")
            return
        phase = "idle"
        Kit.post("tuner-tone-stop", "", function() {})
    }

    // poll: one read of the state file; the tone has ended when it says so.
    function poll() {
        if (polling)
            return
        polling = true
        Kit.readState("tuner", function(frame) {
            page.polling = false
            if (page.phase === "playing" && frame && frame.tone === 0)
                page.phase = "idle"
        }, function() {
            page.polling = false
            if (page.phase === "playing" && Date.now() - page.playAt > 6000)
                page.phase = "idle"
        })
    }

    Component.onCompleted: load()

    Component.onDestruction: {
        if (phase !== "idle")
            Kit.post("tuner-tone-stop", "", function() {})
    }

    property real pressedX: 0

    Timer {
        interval: 100
        repeat: true
        running: visible && phase === "playing"
        onTriggered: page.poll()
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#080c24" }
            GradientStop { position: 1.0; color: "#151b42" }
        }
    }

    // The header: back, which chord of how many, and the instrument.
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
                    page.stop()
                    PenSettings.pageStack.pop()
                }
            }
        }

        Rectangle {
            x: 64
            y: 3
            width: 44
            height: 22
            radius: 11
            color: "#2a2f14"
            border.color: "#ffd35e"
            border.width: 1

            Text {
                anchors.centerIn: parent
                text: page.chord.name
                font.pixelSize: 14
                font.bold: true
                color: "#ffd35e"
            }
        }

        Text {
            x: 114
            y: 4
            width: 90
            height: 20
            text: "第 " + (page.rows.length > 0 ? page.at + 1 : 0) + "/" + page.rows.length + " 个"
            font.pixelSize: 12
            color: "#8b94c8"
            verticalAlignment: Text.AlignVCenter
        }

        Repeater {
            model: [["guitar", "吉他", 218, 42], ["ukulele", "尤克里里", 264, 50]]

            Rectangle {
                readonly property var chip: modelData
                readonly property bool chosen: chip[0] === page.inst
                x: chip[2]
                y: 4
                width: chip[3]
                height: 20
                radius: 10
                color: chipArea.pressed ? "#303a72" : (chosen ? "#2a2f14" : "#1a214a")
                border.color: chosen ? "#ffd35e" : "#5b659e"
                border.width: 1

                Text {
                    anchors.centerIn: parent
                    text: chip[1]
                    font.pixelSize: 11
                    font.bold: chosen
                    color: chosen ? "#ffd35e" : "#ffe9ad"
                }

                MouseArea {
                    id: chipArea
                    anchors.fill: parent
                    onClicked: page.inst = chip[0]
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

    // The fretboard: the nut and the frets under it (four of them), a line for
    // each string from the low one on the left, the open and the muted strings
    // over the nut, and the numbers of the strings under the last fret.
    Item {
        id: board
        x: 30
        y: 30
        width: 190
        height: 114

        Repeater {
            model: 5

            Rectangle {
                x: page.gridX - board.x
                y: page.gridY - board.y + index * page.rowH
                width: page.count * page.colW
                height: index === 0 ? 3 : 1
                color: index === 0 && page.first === 1 ? "#ffd35e" : "#5b659e"
            }
        }

        Repeater {
            model: page.count

            Rectangle {
                x: page.gridX - board.x + index * page.colW + page.colW / 2
                y: page.gridY - board.y
                width: 1
                height: 4 * page.rowH
                color: "#5b659e"
            }
        }

        Repeater {
            model: page.count

            Text {
                x: page.gridX - board.x + index * page.colW
                y: 100
                width: page.colW
                height: 13
                text: page.count - index
                font.pixelSize: 10
                color: "#8b94c8"
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
            }
        }

        Repeater {
            model: page.chord.frets

            Item {
                readonly property int fret: modelData
                readonly property int finger: page.chord.fingers[index]
                readonly property bool underBarre: page.barred && finger === 1 && fret === page.chord.barre
                x: page.gridX - board.x + index * page.colW
                y: 0
                width: page.colW
                height: board.height

                // Above the nut: an open string sounds (o), a muted one does not (x).
                Text {
                    y: 1
                    width: parent.width
                    height: 14
                    text: parent.fret < 0 ? "x" : (parent.fret === 0 ? "o" : "")
                    font.pixelSize: 13
                    font.bold: true
                    color: parent.fret < 0 ? "#8b94c8" : "#7fe08f"
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }

                // Below it: the finger that holds the string, on its fret.
                Rectangle {
                    visible: parent.fret >= 1 && !parent.underBarre
                    x: (parent.width - 18) / 2
                    y: page.gridY - board.y + (parent.fret - page.first) * page.rowH + 1
                    width: 18
                    height: 18
                    radius: 9
                    color: "#ffd35e"

                    Text {
                        anchors.centerIn: parent
                        text: parent.parent.finger
                        font.pixelSize: 11
                        font.bold: true
                        color: "#0a0d22"
                    }
                }
            }
        }

        // The barre: the index finger across the strings it holds at one fret.
        Rectangle {
            visible: page.barred && page.barFrom >= 0
            x: page.gridX - board.x + page.barFrom * page.colW + page.colW / 2 - 9
            y: page.barred ? page.gridY - board.y + (page.chord.barre - page.first) * page.rowH + 1 : 0
            width: (page.barTo - page.barFrom) * page.colW + 18
            height: 18
            radius: 9
            color: "#ffd35e"

            Text {
                x: 0
                width: 18
                height: 18
                text: "1"
                font.pixelSize: 11
                font.bold: true
                color: "#0a0d22"
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
            }
        }

        // Which fret the top row is, when the chord is not in the first position.
        Text {
            visible: page.first > 1
            x: page.gridX - board.x + page.count * page.colW + 4
            y: page.gridY - board.y + 2
            width: 30
            height: 16
            text: page.first + "品"
            font.pixelSize: 11
            color: "#35d6ff"
        }

        // A sweep to the left or the right over the board changes the chord.
        MouseArea {
            anchors.fill: parent
            onPressed: page.pressedX = mouse.x
            onReleased: {
                if (mouse.x - page.pressedX > 40)
                    page.step(-1)
                else if (page.pressedX - mouse.x > 40)
                    page.step(1)
            }
        }
    }

    // Which finger is which: the numbers in the dots.
    Column {
        x: 244
        y: 40
        width: 70
        spacing: 4

        Repeater {
            model: ["1 食指", "2 中指", "3 无名指", "4 小指"]

            Text {
                width: 70
                height: 16
                text: modelData
                font.pixelSize: 12
                color: "#ffe9ad"
            }
        }
    }

    Text {
        x: 236
        y: 118
        width: 78
        height: 14
        text: "x 不弹，o 空弦"
        font.pixelSize: 10
        color: "#8b94c8"
    }

    // 上一个, 试听·扫弦 (the way to stop it while it sounds), 下一个. The
    // arrows are two strokes each, as the pen's font is not known to have them.
    Rectangle {
        x: 6
        y: 146
        width: 76
        height: 18
        radius: 9
        color: prevArea.pressed ? "#303a72" : (page.rows.length > 0 ? "#1a214a" : "#111638")
        border.color: page.rows.length > 0 ? "#5b659e" : "#3f4882"
        border.width: 1
        opacity: page.rows.length > 0 ? 1 : 0.5

        Rectangle {
            x: 9
            y: 8
            width: 8
            height: 2
            radius: 1
            color: "#ffe9ad"
            transformOrigin: Item.Left
            rotation: -45
        }
        Rectangle {
            x: 9
            y: 8
            width: 8
            height: 2
            radius: 1
            color: "#ffe9ad"
            transformOrigin: Item.Left
            rotation: 45
        }

        Text {
            x: 22
            y: 0
            width: 48
            height: 18
            text: "上一个"
            font.pixelSize: 12
            font.bold: true
            color: "#ffe9ad"
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }

        MouseArea {
            id: prevArea
            anchors.fill: parent
            enabled: page.rows.length > 0
            onClicked: page.step(-1)
        }
    }

    Rectangle {
        x: 122
        y: 146
        width: 76
        height: 18
        radius: 9
        color: playArea.pressed ? "#303a72" : (page.phase === "playing" ? "#3a1f2a" : "#fff7df")
        border.color: page.phase === "playing" ? "#ff6b6b" : "#fff7df"
        border.width: 1
        opacity: page.rows.length > 0 ? 1 : 0.5

        Text {
            anchors.centerIn: parent
            text: page.phase === "idle" ? "试听·扫弦" : (page.phase === "asking" ? "正在响..." : "停止")
            font.pixelSize: 12
            font.bold: true
            color: page.phase === "playing" ? "#ff6b6b" : (page.phase === "asking" ? "#8b94c8" : "#0a0d22")
        }

        MouseArea {
            id: playArea
            anchors.fill: parent
            enabled: page.rows.length > 0
            onClicked: page.play()
        }
    }

    Rectangle {
        x: 238
        y: 146
        width: 76
        height: 18
        radius: 9
        color: nextArea.pressed ? "#303a72" : (page.rows.length > 0 ? "#1a214a" : "#111638")
        border.color: page.rows.length > 0 ? "#5b659e" : "#3f4882"
        border.width: 1
        opacity: page.rows.length > 0 ? 1 : 0.5

        Text {
            x: 6
            y: 0
            width: 48
            height: 18
            text: "下一个"
            font.pixelSize: 12
            font.bold: true
            color: "#ffe9ad"
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }

        Rectangle {
            x: 59
            y: 8
            width: 8
            height: 2
            radius: 1
            color: "#ffe9ad"
            transformOrigin: Item.Right
            rotation: 45
        }
        Rectangle {
            x: 59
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
            enabled: page.rows.length > 0
            onClicked: page.step(1)
        }
    }

    Text {
        visible: page.missing !== ""
        x: 8
        y: 60
        width: 220
        height: 16
        text: page.missing
        font.pixelSize: 12
        color: "#ff6b6b"
    }
}
