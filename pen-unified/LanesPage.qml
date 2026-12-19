// LanesPage.qml: 节奏大师, two lanes (games.md §6). 音量减 is the left lane and
// 音量加 the right; a note's lane is its register in the tune, and the child
// plays the tune: a note sounds when it is hit and a third as loud when it is
// missed, so the song goes on. The menu is a KeyMenu: the density on its first
// row (a hold changes it), then the songs in the order of games/index.json with
// their best at that density. A round is a count-in of four clicks with 4, 3,
// 2, 1 on the page, then two columns of bars falling to a line, the judged word
// at 28 px and the combo at 24 px and nothing else; with the hint 只听 the bars
// are not drawn. The result is the grade, the score, 最大连击 and where the
// presses were; 音量加 plays again, 音量减 goes back to the list.
// The engine owns the keys while a round runs (it grabs them): the page reads
// its state one read at a time and draws a bar at the beat the ear hears now,
// which the state gives as t and w, so the page needs no constant of its own.
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"

import "PenKit.js" as Kit
import "GameKit.js" as Game

Item {
    id: lanes

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    property bool slidePopEnabled: true
    property bool hideStockStatusBar: true

    // menu: the songs and the density. countin, play: a round. result: its grade.
    property string mode: "menu"
    property var index: []
    // The tunes in the index's order: {id, name, easy, normal, hard} by score id.
    property var songs: []
    property string density: "normal"
    property var best: ({})
    property int latency: 456
    property string hint: "light"
    property string notice: ""
    property string playing: ""
    property var score: ({})
    property var notes: []
    property var frame: ({})
    // Where the song's first beat is on the engine's clock, and the song's beat heard now.
    property int origin: 4
    property bool originSet: false
    property real nowB: 0
    property var falling: []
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

    readonly property int lineY: 150
    readonly property int countin: 4
    readonly property var densities: [["easy", "稀"], ["normal", "中"], ["hard", "密"]]
    readonly property int look: hint === "light" ? 2 : 4
    readonly property int pxPerBeat: (lineY - 46) / look

    function densityName() {
        for (var i = 0; i < densities.length; i++)
            if (densities[i][0] === density)
                return densities[i][1]
        return "中"
    }

    function frameRow(row) {
        menu.at = row
    }

    function bestText(id) {
        var b = best[id]
        return b && b.grade ? "最好 " + b.grade + " · " + b.score : "还没有玩过"
    }

    // The menu: the density, then the songs with their best at that density.
    function menuRows() {
        var rows = [{name: "难度  " + densityName(), sub: "按住换一档：稀  中  密"}]
        for (var i = 0; i < songs.length; i++)
            rows.push({name: songs[i].name, sub: bestText(songs[i][density])})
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
            if (!all || all.length < 20) {
                notice = "歌单没有读到，退回去再进来一次"
                return
            }
            lanes.index = all
            var songs = []
            for (var i = 0; i < all.length; i++) {
                if (all[i].kind !== "lanes")
                    continue
                var last = songs.length ? songs[songs.length - 1] : null
                if (!last || last.id !== all[i].melody)
                    songs.push({id: all[i].melody, name: all[i].name})
                songs[songs.length - 1][all[i].level] = all[i].id
            }
            lanes.songs = songs
            // The rows stand at once, with no best result yet; they fill in once the helper answers.
            menuRows()
            loadPrefs()
        }
        xhr.send()
    }

    // The latency, the hint, the last song and every best result, in one read.
    function loadPrefs() {
        var names = ["latency", "hint", "last:lanes"]
        for (var i = 0; i < index.length; i++)
            if (index[i].kind === "lanes")
                names.push("best:" + index[i].id)
        Kit.post("game-db", JSON.stringify({get: names}), function(status, data) {
            if (!data || !data.ok)
                return
            var v = data.values
            lanes.latency = Game.num(v.latency, 456)
            if (v.hint === "ears" || v.hint === "light" || v.hint === "full")
                lanes.hint = v.hint
            lanes.best = {}
            for (var i = 0; i < index.length; i++)
                if (v["best:" + index[i].id] && typeof v["best:" + index[i].id] === "object")
                    best[index[i].id] = v["best:" + index[i].id]
            menuRows()
            for (var k = 0; k < songs.length; k++)
                if (songs[k].normal === v["last:lanes"] || songs[k].easy === v["last:lanes"] || songs[k].hard === v["last:lanes"])
                    menu.at = k + 1
        })
    }

    function loadScore(id) {
        var xhr = new XMLHttpRequest()
        xhr.open("GET", Qt.resolvedUrl("games/scores/" + id + ".json"), true)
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
            lanes.score = s
            var notes = []
            for (var i = 0; i < s.notes.length; i++)
                if (s.notes[i][6] & 1)
                    notes.push({t: s.notes[i][0], lane: s.notes[i][2], m: s.notes[i][3]})
            lanes.notes = notes
        }
        xhr.send()
    }

    function play(id) {
        if (starting)
            return
        starting = true
        notice = ""
        score = ({})
        notes = []
        loadScore(id)
        Kit.post("game-start", JSON.stringify({id: id, latency: latency, hint: hint}), function(status, data) {
            starting = false
            if (!data)
                data = {ok: false}
            if (data.ok) {
                begin(id)
            } else if (data.error === "busy") {
                // the last round's pipe is still draining: stop it and start again
                Kit.post("game-stop", "", function() { play(id) })
            } else {
                notice = data.error === "no_score" ? "没有这首歌" : "没有开始，再试一次"
            }
        })
    }

    function begin(id) {
        playing = id
        frame = {}
        origin = countin
        originSet = false
        verdictJ = 0
        lastI = -1
        mode = "countin"
        startedAt = Date.now()
        setLit(true)
        read.restart()
        Kit.post("game-db", JSON.stringify({set: {"last:lanes": id}}), function() {})
    }

    function setLit(on) {
        if (on === lit)
            return
        lit = on
        devManager.setScrBrightTimeTimerEnabled(!on)
    }

    // One read at a time: the next follows the answer, so a slow hook is never buried.
    function readOnce() {
        if (mode !== "countin" && mode !== "play")
            return
        Kit.readState("game", function(f) {
            if (f && f.seq === frame.seq && f.w === frame.w) {
                // The engine has written nothing new for two seconds: the round is gone.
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
            else if (mode === "countin" || mode === "play")
                read.restart()
        })
    }

    function take(f) {
        frame = f
        if (!originSet && f.phase !== "countin") {
            origin = Game.originAt(f, countin)
            originSet = true
        }
        if (f.last && f.last.j >= 1 && f.last.j <= 3 && f.last.i !== lastI) {
            verdictJ = f.last.j
            lastI = f.last.i
            fade.restart()
        }
        if (f.ended !== "") {
            finish(f)
        } else {
            if (mode === "countin" && f.phase !== "countin")
                mode = "play"
            read.restart()
        }
    }

    function move() {
        if (!frame.w)
            return
        nowB = Game.nowBeats(frame, Date.now()) - origin
        falling = Game.ahead(notes, nowB, look)
    }

    function stopAll() {
        read.stop()
        move.stop()
        fade.stop()
        setLit(false)
        Kit.post("game-stop", "", function() {})
        forgetKeys()
    }

    // After a round the engine, not the factory app, heard the keys go up:
    // the keys' own memory of what is held is cleared.
    function forgetKeys() {
        keys._downHeld = false
        keys._upHeld = false
    }

    function finish(f) {
        read.stop()
        move.stop()
        setLit(false)
        forgetKeys()
        if (f.ended !== "quit") {
            var keep = Game.record("lanes", f)
            if (Game.better("lanes", best[playing], f)) {
                // a new object, so the menu's rows read it again
                var kept = {}
                for (var k in best)
                    kept[k] = best[k]
                kept[playing] = keep
                best = kept
                var set = {}
                set["best:" + playing] = keep
                Kit.post("game-db", JSON.stringify({set: set}), function() {})
            }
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

    // A key held: the framed row, unless the other key is held too, which is back.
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
        if (index === 0) {
            var at = 0
            for (var i = 0; i < densities.length; i++)
                if (densities[i][0] === density)
                    at = i
            density = densities[(at + 1) % densities.length][0]
            menuRows()
        } else {
            play(songs[index - 1][density])
        }
    }

    Component.onCompleted: {
        menuRows()
        load()
    }

    Component.onDestruction: {
        read.stop()
        move.stop()
        devManager.setScrBrightTimeTimerEnabled(true)
        Kit.post("game-stop", "", function() {})
    }

    Timer {
        id: read
        interval: 83
        onTriggered: lanes.readOnce()
    }

    Timer {
        id: move
        interval: 33
        repeat: true
        running: lanes.mode !== "menu" && lanes.mode !== "result"
        onTriggered: lanes.move()
    }

    Timer {
        id: fade
        interval: 700
        onTriggered: lanes.verdictJ = 0
    }

    // A hold acts once it is known not to be both keys.
    Timer {
        id: both
        interval: 250
        onTriggered: {
            if (lanes.mode === "menu")
                menu.choose()
            held = ""
        }
    }

    VolumeKeys {
        id: keys
        page: lanes
        onTapped: lanes.tapped(key)
        onTalkPressed: lanes.pressed(key)
        onTalkReleased: lanes.released(key)
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#080c24" }
            GradientStop { position: 1.0; color: "#151b42" }
        }
    }

    // The header: back, the title, and where we are in the list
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
            onClicked: lanes.leave()
        }
    }

    Text {
        visible: lanes.mode === "menu"
        x: 66
        y: 0
        height: 44
        verticalAlignment: Text.AlignVCenter
        text: lanes.notice === "" ? "节奏大师" : lanes.notice
        font.pixelSize: 16
        font.bold: true
        color: lanes.notice === "" ? "#ffe9ad" : "#ff8f8f"
        elide: Text.ElideRight
        width: 160
    }

    Text {
        visible: lanes.mode === "menu" && lanes.notice === ""
        x: 226
        y: 0
        width: 90
        height: 44
        horizontalAlignment: Text.AlignRight
        verticalAlignment: Text.AlignVCenter
        // the songs are counted, the row of the density is not
        text: menu.at === 0 ? "" : Game.place(menu.at - 1, songs.length)
        font.pixelSize: 14
        color: "#8b94c8"
    }

    KeyMenu {
        id: menu
        visible: lanes.mode === "menu"
        y: 44
        width: parent.width
        onChosen: lanes.chosen(index)
    }

    // The two lanes, 96 px wide at either side (the words sit between them),
    // and the line the bars fall to
    Rectangle {
        visible: lanes.mode === "countin" || lanes.mode === "play"
        x: 8
        y: lanes.lineY
        width: 304
        height: 2
        radius: 1
        color: "#fff7df"
    }

    Repeater {
        model: 14

        Rectangle {
            property var note: index < lanes.falling.length ? lanes.falling[index] : null

            visible: note !== null && lanes.hint !== "ears" && (lanes.mode === "countin" || lanes.mode === "play")
            x: note && note.lane === 0 ? 12 : 212
            y: note ? lanes.lineY - (note.t - lanes.nowB) * lanes.pxPerBeat - 6 : -40
            width: 96
            height: 12
            radius: 6
            color: note && note.lane === 0 ? "#35d6ff" : "#fff7df"
        }
    }

    // The count-in: 4, 3, 2, 1
    Text {
        visible: lanes.mode === "countin" && lanes.frame.phase === "countin"
        y: 56
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: Game.countLeft(lanes.frame, lanes.countin)
        font.pixelSize: 40
        font.bold: true
        color: "#ffd35e"
    }

    // The judged word and the combo, and nothing else
    Text {
        visible: lanes.verdictJ !== 0
        y: 50
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: Game.verdict(lanes.verdictJ)
        font.pixelSize: 28
        font.bold: true
        color: Game.verdictColor(lanes.verdictJ)
    }

    Text {
        visible: (lanes.mode === "countin" || lanes.mode === "play") && lanes.frame.combo > 1
        y: 92
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: lanes.frame.combo + " 连击"
        font.pixelSize: 24
        font.bold: true
        color: "#fff7df"
    }

    // The result: the grade, the score, 最大连击 and where the presses were
    Text {
        visible: lanes.mode === "result"
        y: 38
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: lanes.frame.grade ? lanes.frame.grade : ""
        font.pixelSize: 44
        font.bold: true
        color: Game.gradeColor(lanes.frame.grade)
    }

    Text {
        visible: lanes.mode === "result"
        y: 86
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: "得分 " + lanes.frame.score
        font.pixelSize: 16
        color: "#fff7df"
    }

    Text {
        visible: lanes.mode === "result"
        y: 104
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: "最大连击 " + lanes.frame.max_combo + " · " + Game.where(lanes.frame)
        font.pixelSize: 14
        color: "#8b94c8"
    }

    Rectangle {
        visible: lanes.mode === "result"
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
            onClicked: lanes.play(lanes.playing)
        }
    }

    Rectangle {
        visible: lanes.mode === "result"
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
            text: "回到歌单"
            font.pixelSize: 14
            font.bold: true
            color: "#ffe9ad"
        }

        MouseArea {
            id: listArea
            anchors.fill: parent
            onClicked: lanes.toList()
        }
    }
}
