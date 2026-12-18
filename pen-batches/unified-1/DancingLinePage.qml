// DancingLinePage.qml: 跳舞的线, one key (games.md §8). A line runs along a
// track, a cell of 14 px a beat, and at each corner the child turns it with
// either key; a 叮 sounds a beat before the turn and a 咚 at the landing; only
// a whole beat missed crashes. The track is in games/index.json for each stage,
// laid out by the bake, and the line's place is the state's x. The menu is a
// KeyMenu: the four stages at three speeds with the farthest they went. The
// round shows the whole track, the part gone over in green, the next corner
// pulsing in gold, the judged word at 28 px and the combo at 24 px. The result
// is the distance, 撞了 when it crashed, and the best distance; 音量加 plays
// again, 音量减 goes back to the list.
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"

import "PenKit.js" as Kit
import "GameKit.js" as Game

Item {
    id: line

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    property bool slidePopEnabled: true
    property bool hideStockStatusBar: true

    // menu: the stages. countin, play: a run. result: how far it went.
    property string mode: "menu"
    property var index: []
    property var stages: []
    property var best: ({})
    property int latency: 150
    property string notice: ""
    property string playing: ""
    // The stage's track as the page draws it: the cell, the grid, a cell a beat.
    property var track: ({cells: [], cell: 14, cols: 22, rows: 9})
    property var turns: []
    property var frame: ({})
    property int xOrigin: 0
    property bool originSet: false
    // The line's place in beats, on the page's own clock between two frames.
    property real xNow: 0
    property int verdictJ: 0
    property int lastI: -1
    property string held: ""
    property bool lit: false
    property bool starting: false
    // When the round began: no first line from the engine in two seconds and
    // half, and it is gone (it may exit before any line when it cannot start).
    property double startedAt: 0
    // The menu's framed row, for a test to read.
    readonly property int framed: menu.at

    readonly property int countin: 4
    readonly property int trackX: (width - track.cols * track.cell) / 2
    readonly property int trackY: 44
    readonly property int reached: Math.max(0, Math.min(track.cells.length - 1, Math.floor(xNow)))
    // The next corner, or -1 when the run is over
    readonly property int nextTurn: {
        for (var i = 0; i < turns.length; i++)
            if (turns[i] >= reached)
                return turns[i]
        return -1
    }
    // Where the head is: between the cell it is in and the next one
    readonly property var head: {
        var cells = track.cells
        if (!cells || cells.length < 2)
            return {x: -40, y: -40}
        var k = Math.min(cells.length - 2, Math.max(0, Math.floor(xNow)))
        var f = Math.max(0, Math.min(1, xNow - k))
        return {x: trackX + (cells[k][0] + (cells[k + 1][0] - cells[k][0]) * f) * track.cell + track.cell / 2,
                y: trackY + (cells[k][1] + (cells[k + 1][1] - cells[k][1]) * f) * track.cell + track.cell / 2}
    }

    function frameRow(row) {
        menu.at = row
    }

    function bestText(id) {
        var b = best[id]
        if (!b || b.x === undefined)
            return "还没有玩过"
        return "最远 " + b.x + " 拍" + (b.grade ? " · " + b.grade : "")
    }

    function menuRows() {
        var rows = []
        for (var i = 0; i < stages.length; i++)
            rows.push({name: stages[i].name + " " + stages[i].zh, sub: bestText(stages[i].id)})
        menu.rows = rows
    }

    function load() {
        var xhr = new XMLHttpRequest()
        xhr.open("GET", Qt.resolvedUrl("games/index.json"), true)
        xhr.onreadystatechange = function() {
            if (xhr.readyState !== XMLHttpRequest.DONE)
                return
            var all = null
            try {
                all = JSON.parse(xhr.responseText)
            } catch (e) {
                all = null
            }
            if (!all || all.length < 10) {
                notice = "关卡没有读到，退回去再进来一次"
                return
            }
            line.index = all
            var stages = []
            for (var i = 0; i < all.length; i++)
                if (all[i].kind === "line")
                    stages.push(all[i])
            line.stages = stages
            // The rows stand at once, with no best result yet; they fill in once the helper answers.
            menuRows()
            loadPrefs()
        }
        xhr.send()
    }

    function loadPrefs() {
        var names = ["latency", "last:line"]
        for (var i = 0; i < stages.length; i++)
            names.push("best:" + stages[i].id)
        Kit.post("game-db", JSON.stringify({get: names}), function(status, data) {
            if (!data || !data.ok)
                return
            var v = data.values
            latency = Game.num(v.latency, 150)
            best = {}
            for (var i = 0; i < stages.length; i++)
                if (typeof v["best:" + stages[i].id] === "object")
                    best[stages[i].id] = v["best:" + stages[i].id]
            menuRows()
            for (var k = 0; k < stages.length; k++)
                if (stages[k].id === v["last:line"])
                    menu.at = k
        })
    }

    function loadScore(entry) {
        var xhr = new XMLHttpRequest()
        xhr.open("GET", Qt.resolvedUrl("games/scores/" + entry.id + ".json"), true)
        xhr.onreadystatechange = function() {
            if (xhr.readyState !== XMLHttpRequest.DONE)
                return
            var s = null
            try {
                s = JSON.parse(xhr.responseText)
            } catch (e) {
                s = null
            }
            if (!s || !s.notes)
                return
            // The turns are the judged notes
            var turns = []
            for (var i = 0; i < s.notes.length; i++)
                if (s.notes[i][6] & 1)
                    turns.push(s.notes[i][0])
            line.turns = turns
            line.track = entry.track
        }
        xhr.send()
    }

    function play(id) {
        if (starting)
            return
        starting = true
        notice = ""
        turns = []
        var entry = null
        for (var i = 0; i < stages.length; i++)
            if (stages[i].id === id)
                entry = stages[i]
        if (!entry) {
            starting = false
            return
        }
        loadScore(entry)
        Kit.post("game-start", JSON.stringify({id: id, latency: latency, hint: "full"}), function(status, data) {
            starting = false
            if (!data)
                data = {ok: false}
            if (data.ok) {
                begin(id)
            } else if (data.error === "busy") {
                Kit.post("game-stop", "", function() { play(id) })
            } else {
                notice = data.error === "no_score" ? "没有这一关" : "没有开始，再试一次"
            }
        })
    }

    function begin(id) {
        playing = id
        frame = {}
        xOrigin = 0
        originSet = false
        verdictJ = 0
        lastI = -1
        mode = "countin"
        startedAt = Date.now()
        setLit(true)
        read.restart()
        Kit.post("game-db", JSON.stringify({set: {"last:line": id}}), function() {})
    }

    function setLit(on) {
        if (on === lit)
            return
        lit = on
        devManager.setScrBrightTimeTimerEnabled(!on)
    }

    function readOnce() {
        if (mode !== "countin" && mode !== "play")
            return
        Kit.readState("game", function(f) {
            if (f && f.seq === frame.seq && f.w === frame.w) {
                if (!f.ended && Date.now() - f.w > 2000)
                    lost("这一轮断了，再试一次")
                else
                    read.restart()
                return
            }
            take(f)
        }, function() {
            // no line at all since the round began: the engine never started
            if (!frame.w && Date.now() - startedAt > 2500)
                lost("没有开始，再试一次")
            else
                read.restart()
        })
    }

    function take(f) {
        frame = f
        if (!originSet && f.phase !== "countin") {
            // As with t: whether x counts the count-in is read off the first frame after it.
            xOrigin = Game.num(f.x, 0) < countin * 0.5 ? 0 : countin
            originSet = true
        }
        if (f.last && f.last.j >= 1 && f.last.j <= 3 && f.last.i !== lastI) {
            verdictJ = f.last.j
            lastI = f.last.i
            fade.restart()
        }
        if (f.ended !== "") {
            finish(f)
            return
        }
        if (f.phase === "play")
            mode = "play"
        move()
        read.restart()
    }

    function move() {
        if (frame.w)
            xNow = Math.max(0, Game.num(frame.x, 0) - xOrigin + (Date.now() - frame.w) / 1000)
    }

    function stopAll() {
        read.stop()
        clock.stop()
        fade.stop()
        setLit(false)
        Kit.post("game-stop", "", function() {})
        forgetKeys()
    }

    function forgetKeys() {
        keys._downHeld = false
        keys._upHeld = false
    }

    function finish(f) {
        read.stop()
        clock.stop()
        setLit(false)
        forgetKeys()
        if (f.ended !== "quit") {
            var keep = Game.record("line", f)
            if (Game.better("line", best[playing], f)) {
                // a new object, so what is bound to best reads it again
                var kept = {}
                for (var k in best)
                    kept[k] = best[k]
                kept[playing] = keep
                best = kept
                var set = {}
                set["best:" + playing] = keep
                Kit.post("game-db", JSON.stringify({set: set}), function() {})
            }
            xNow = keep.x
            mode = "result"
        } else {
            toList()
        }
    }

    // lost <why>: the round is gone (it never began, or the engine fell silent)
    function lost(why) {
        stopAll()
        notice = why
        mode = "menu"
    }

    function toList() {
        mode = "menu"
        menuRows()
    }

    function leave() {
        stopAll()
        PenSettings.pageStack.pop()
    }

    function tapped(key) {
        if (mode === "menu") {
            menu.step(key === "up" ? 1 : -1)
        } else if (mode === "result") {
            if (key === "up")
                play(playing)
            else
                toList()
        }
    }

    function pressed(key) {
        if (held !== "" && held !== key) {
            both.stop()
            held = ""
            leave()
            return
        }
        held = key
        if (mode === "menu")
            both.restart()
    }

    function released(key) {
        if (held === key)
            held = ""
    }

    function chosen(index) {
        play(stages[index].id)
    }

    Component.onCompleted: {
        menuRows()
        load()
    }

    Component.onDestruction: {
        read.stop()
        clock.stop()
        devManager.setScrBrightTimeTimerEnabled(true)
        Kit.post("game-stop", "", function() {})
    }

    Timer {
        id: read
        interval: 83
        onTriggered: line.readOnce()
    }

    Timer {
        id: clock
        interval: 33
        repeat: true
        running: line.mode === "countin" || line.mode === "play"
        onTriggered: line.move()
    }

    Timer {
        id: fade
        interval: 700
        onTriggered: line.verdictJ = 0
    }

    // A hold acts once it is known not to be both keys.
    Timer {
        id: both
        interval: 250
        onTriggered: {
            held = ""
            if (line.mode === "menu")
                menu.choose()
        }
    }

    VolumeKeys {
        id: keys
        page: line
        onTapped: line.tapped(key)
        onTalkPressed: line.pressed(key)
        onTalkReleased: line.released(key)
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#080c24" }
            GradientStop { position: 1.0; color: "#151b42" }
        }
    }

    Rectangle {
        x: 0
        y: 0
        width: 56
        height: 44
        radius: 12
        color: backArea.pressed ? "#303a72" : "#1a214a"
        border.color: "#5b659e"
        border.width: 1

        Text {
            anchors.centerIn: parent
            text: "返回"
            font.pixelSize: 14
            font.bold: true
            color: "#ffe9ad"
        }

        MouseArea {
            id: backArea
            anchors.fill: parent
            onClicked: line.leave()
        }
    }

    Text {
        visible: line.mode === "menu"
        x: 66
        y: 0
        height: 44
        width: 160
        verticalAlignment: Text.AlignVCenter
        text: line.notice === "" ? "跳舞的线" : line.notice
        font.pixelSize: 16
        font.bold: true
        color: line.notice === "" ? "#ffe9ad" : "#ff8f8f"
        elide: Text.ElideRight
    }

    Text {
        visible: line.mode === "menu" && line.notice === ""
        x: 226
        y: 0
        width: 90
        height: 44
        horizontalAlignment: Text.AlignRight
        verticalAlignment: Text.AlignVCenter
        text: menu.place()
        font.pixelSize: 14
        color: "#8b94c8"
    }

    KeyMenu {
        id: menu
        visible: line.mode === "menu"
        y: 44
        width: parent.width
        onChosen: line.chosen(index)
    }

    // The track, drawn from the index: a cell a beat, the part gone over in
    // green, the next corner in gold
    Repeater {
        model: line.track.cells.length

        Rectangle {
            // A Repeater over a number gives its delegate the index, not the cell
            property var cell: line.track.cells[index]

            visible: line.mode !== "menu" && cell !== undefined
            x: line.trackX + cell[0] * line.track.cell + 1
            y: line.trackY + cell[1] * line.track.cell + 1
            width: line.track.cell - 2
            height: line.track.cell - 2
            radius: 3
            color: line.mode !== "menu" && (index < line.reached || (line.mode === "result" && index <= line.reached)) ? "#43d98a" : "#3d4a8c"
        }
    }

    Rectangle {
        visible: line.mode === "countin" || line.mode === "play"
        x: line.head.x - 6
        y: line.head.y - 6
        width: 12
        height: 12
        radius: 6
        color: "#fff7df"
        border.color: "#0a0e24"
        border.width: 1
    }

    // The next corner, in gold under the pulsing cell
    Rectangle {
        visible: line.mode === "play" && line.nextTurn >= 0
        property var corner: line.nextTurn >= 0 && line.track.cells.length > line.nextTurn ? line.track.cells[line.nextTurn] : [0, 0]
        x: line.trackX + corner[0] * line.track.cell + 4
        y: line.trackY + corner[1] * line.track.cell + 4
        width: line.track.cell - 8
        height: line.track.cell - 8
        radius: 2
        color: "#ffd35e"

        // the pulse: this one item's opacity, nothing else of the track
        SequentialAnimation on opacity {
            running: line.mode === "play"
            loops: Animation.Infinite
            NumberAnimation { to: 0.2; duration: 400 }
            NumberAnimation { to: 1; duration: 400 }
        }
    }

    // The count-in: 4, 3, 2, 1
    Text {
        visible: line.mode === "countin" && line.frame.phase === "countin"
        y: 56
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: Game.countLeft(line.frame, line.countin)
        font.pixelSize: 40
        font.bold: true
        color: "#ffd35e"
    }

    // The judged word and the combo, on a panel over the middle of the track
    Rectangle {
        visible: line.mode === "play" && (line.verdictJ !== 0 || line.frame.combo > 1)
        x: 60
        y: 46
        width: 200
        height: line.verdictJ !== 0 && line.frame.combo > 1 ? 76 : 44
        radius: 10
        color: "#0a0e24"
        opacity: 0.85
    }

    Text {
        visible: line.mode === "play" && line.verdictJ !== 0
        y: 50
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: Game.verdict(line.verdictJ)
        font.pixelSize: 28
        font.bold: true
        color: Game.verdictColor(line.verdictJ)
    }

    Text {
        visible: line.mode === "play" && line.frame.combo > 1
        y: line.verdictJ !== 0 ? 86 : 56
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: line.frame.combo + " 连击"
        font.pixelSize: 24
        font.bold: true
        color: "#fff7df"
    }

    // The result, on a panel over the track: how far, 撞了 when it crashed, and the best
    Rectangle {
        visible: line.mode === "result"
        x: 40
        y: 32
        width: 240
        height: 92
        radius: 10
        color: "#0a0e24"
        opacity: 0.94
    }

    Text {
        visible: line.mode === "result"
        y: 38
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: line.frame.ended === "crash" ? "撞了" : (line.frame.grade ? line.frame.grade : "")
        font.pixelSize: 28
        font.bold: true
        color: line.frame.ended === "crash" ? "#ff8f8f" : Game.gradeColor(line.frame.grade)
    }

    Text {
        visible: line.mode === "result"
        y: 84
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: "走了 " + Math.floor(line.xNow) + " 拍"
        font.pixelSize: 16
        color: "#fff7df"
    }

    Text {
        visible: line.mode === "result"
        y: 104
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: bestText(line.playing)
        font.pixelSize: 14
        color: "#8b94c8"
    }

    Rectangle {
        visible: line.mode === "result"
        x: 12
        y: 126
        width: 140
        height: 44
        radius: 12
        color: againArea.pressed ? "#e5a92e" : "#ffd35e"

        Text {
            anchors.centerIn: parent
            text: "再来一次"
            font.pixelSize: 14
            font.bold: true
            color: "#0a0d22"
        }

        MouseArea {
            id: againArea
            anchors.fill: parent
            onClicked: line.play(line.playing)
        }
    }

    Rectangle {
        visible: line.mode === "result"
        x: 168
        y: 126
        width: 140
        height: 44
        radius: 12
        color: listArea.pressed ? "#303a72" : "#1a214a"
        border.color: "#5b659e"
        border.width: 1

        Text {
            anchors.centerIn: parent
            text: "回到关卡"
            font.pixelSize: 14
            font.bold: true
            color: "#ffe9ad"
        }

        MouseArea {
            id: listArea
            anchors.fill: parent
            onClicked: line.toList()
        }
    }
}
