// CopycatPage.qml: 节奏闯关, echo with two keys (games.md §7). A level is four
// phrases: the engine plays each phrase (listen) and the child answers it
// (answer) with 音量减 and 音量加. The menu is a KeyMenu: the hint on its first
// row (a hold changes it), the sixteen levels of 切开, 补第三拍, 高低对唱 and
// 混合, the five tiers of one song, and the calibration on the last row.
// A round is drawn under the three hints: with 全图 the phrase's blocks and a
// mark that walks the beats, and in the answer the child's marks under the
// demo's; with 亮灯 a lamp a beat; with 只听 nothing but the words. The result
// is 过了 when seven notes in ten were hit, else 再试一次; 音量加 replays,
// 音量减 goes back to the list. The calibration clicks for ten seconds while
// the child taps along, then says 很准 or how many milliseconds early or late,
// and 保存 keeps it as the latency.
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"

import "PenKit.js" as Kit
import "GameKit.js" as Game

Item {
    id: echo

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    property bool slidePopEnabled: true
    property bool hideStockStatusBar: true

    // menu: the levels. countin, listen, answer: a round. result: 过了 or not.
    // calib: the click plays. calibrated: its answer.
    property string mode: "menu"
    property var index: []
    property var levels: []
    property string hint: "light"
    property var best: ({})
    property int latency: 150
    property int bias: 0
    property bool calibrated: false
    property string notice: ""
    property string playing: ""
    property var score: ({})
    // The demo's notes of a phrase and the child's, as {t, lane, m} from the song's first beat.
    property var demo: []
    property var mine: []
    property int span: 8
    property var frame: ({})
    property int origin: 4
    property bool originSet: false
    property real nowB: 0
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
    property double calibAt: 0
    property var calib: ({})

    readonly property int countin: 4
    readonly property int stripY: 144
    readonly property int stripW: 288
    readonly property real beatW: stripW / span

    function frameRow(row) {
        menu.at = row
    }

    function bestText(id) {
        var b = best[id]
        if (!b || !b.grade)
            return "还没有玩过"
        return b.passed ? "最好 过了 · " + b.score : "最好 再试一次 · " + b.score
    }

    function menuRows() {
        var rows = [{name: "提示  " + Game.hintName(hint), sub: "按住换一档：只听  亮灯  全图"}]
        for (var i = 0; i < levels.length; i++)
            rows.push({name: levels[i].name, sub: bestText(levels[i].id)})
        rows.push({name: "校准", sub: calibrated ? Game.biasText(bias) + " · 延迟 " + latency + " 毫秒" : "跟着节拍按十秒，量出你的延迟"})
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
                notice = "关卡没有读到，退回去再进来一次"
                return
            }
            echo.index = all
            var levels = []
            for (var i = 0; i < all.length; i++)
                if (all[i].kind === "echo")
                    levels.push(all[i])
            echo.levels = levels
            // The rows stand at once, with no best result yet; they fill in once the helper answers.
            menuRows()
            loadPrefs()
        }
        xhr.send()
    }

    function loadPrefs() {
        var names = ["latency", "hint", "last:echo"]
        for (var i = 0; i < levels.length; i++)
            names.push("best:" + levels[i].id)
        Kit.post("game-db", JSON.stringify({get: names}), function(status, data) {
            if (!data || !data.ok)
                return
            var v = data.values
            latency = Game.num(v.latency, 150)
            calibrated = v.latency !== null && v.latency !== undefined
            if (v.hint === "ears" || v.hint === "light" || v.hint === "full")
                hint = v.hint
            best = {}
            for (var i = 0; i < levels.length; i++)
                if (typeof v["best:" + levels[i].id] === "object")
                    best[levels[i].id] = v["best:" + levels[i].id]
            menuRows()
            for (var k = 0; k < levels.length; k++)
                if (levels[k].id === v["last:echo"])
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
            echo.score = s
            var demo = []
            var mine = []
            for (var i = 0; i < s.notes.length; i++) {
                var n = s.notes[i]
                if (n[6] & 2)
                    demo.push({t: n[0], lane: n[2], m: n[3]})
                else if (n[6] & 1)
                    mine.push({t: n[0], lane: n[2], m: n[3]})
            }
            echo.demo = demo
            echo.mine = mine
            // A phrase's length: from the first listen to the first answer.
            echo.span = s.phases.length > 2 ? s.phases[2][0] - s.phases[1][0] : 8
        }
        xhr.send()
    }

    function play(id) {
        if (starting)
            return
        starting = true
        notice = ""
        score = ({})
        demo = []
        mine = []
        loadScore(id)
        Kit.post("game-start", JSON.stringify({id: id, latency: latency, hint: hint}), function(status, data) {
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
        origin = countin
        originSet = false
        verdictJ = 0
        lastI = -1
        mode = "countin"
        startedAt = Date.now()
        setLit(true)
        read.restart()
        Kit.post("game-db", JSON.stringify({set: {"last:echo": id}}), function() {})
    }

    function setLit(on) {
        if (on === lit)
            return
        lit = on
        devManager.setScrBrightTimeTimerEnabled(!on)
    }

    function readOnce() {
        if (mode !== "countin" && mode !== "listen" && mode !== "answer")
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
            return
        }
        if (f.phase === "listen" || f.phase === "answer")
            mode = f.phase
        tick()
        read.restart()
    }

    // The song's beat heard now: the strip and the lamp are bound to it.
    function tick() {
        if (frame.w)
            nowB = Game.nowBeats(frame, Date.now()) - origin
    }

    // Where in its phrase a beat is: 0 to span in the listen, span to twice that in the answer.
    function phraseStart() {
        return Math.floor(Math.max(0, nowB) / (2 * span)) * 2 * span
    }

    // The demo's notes of the phrase being heard or answered.
    function phraseDemo() {
        var start = phraseStart()
        var out = []
        for (var i = 0; i < demo.length; i++)
            if (demo[i].t >= start && demo[i].t < start + span)
                out.push(demo[i])
        return out
    }

    // The child's marks of the answer being played, from the last twelve hits.
    function phraseMarks() {
        var start = phraseStart() + span
        var out = []
        var hits = frame.hits || []
        for (var i = 0; i < hits.length; i++)
            if (hits[i] >= start && hits[i] < start + span)
                out.push(hits[i] - start)
        return out
    }

    function stopAll() {
        read.stop()
        fade.stop()
        lamp.stop()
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
        setLit(false)
        forgetKeys()
        if (f.ended !== "quit") {
            var keep = Game.record("echo", f)
            if (Game.better("echo", best[playing], f)) {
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

    // The calibration: ten seconds of clicks, then the answer in the state file.
    function calibrate() {
        if (starting)
            return
        starting = true
        notice = ""
        Kit.post("game-calib", JSON.stringify({bpm: 100, seconds: 10, latency: latency}), function(status, data) {
            starting = false
            if (!data || !data.ok)
                return
            calib = {}
            calibAt = Date.now()
            mode = "calib"
            setLit(true)
            calibRead.restart()
            lamp.restart()
        })
    }

    function readCalib() {
        Kit.readState("game-calib", function(f) {
            if (f && f.done) {
                calib = f
                mode = "calibrated"
                setLit(false)
                forgetKeys()
            } else if (mode === "calib") {
                if (Date.now() - calibAt > 14000) {
                    mode = "menu"
                    setLit(false)
                    notice = "没有量出来，再试一次"
                } else {
                    calibRead.restart()
                }
            }
        }, function() {
            if (mode === "calib")
                calibRead.restart()
        })
    }

    function saveBias() {
        var at = latency + Game.num(calib.mean, 0)
        if (at < -300)
            at = -300
        if (at > 600)
            at = 600
        latency = at
        bias = Game.num(calib.mean, 0)
        calibrated = true
        Kit.post("game-db", JSON.stringify({set: {latency: at}}), function() {})
        toList()
    }

    function tapped(key) {
        if (mode === "menu") {
            menu.step(key === "up" ? 1 : -1)
        } else if (mode === "result" || mode === "calibrated") {
            if (key === "up")
                mode === "result" ? play(playing) : saveBias()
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
        if (index === 0) {
            var at = 0
            for (var i = 0; i < Game.HINTS.length; i++)
                if (Game.HINTS[i][0] === hint)
                    at = i
            hint = Game.HINTS[(at + 1) % Game.HINTS.length][0]
            Kit.post("game-db", JSON.stringify({set: {hint: hint}}), function() {})
            menuRows()
        } else if (index <= levels.length) {
            play(levels[index - 1].id)
        } else {
            calibrate()
        }
    }

    Component.onCompleted: {
        menuRows()
        load()
    }

    Component.onDestruction: {
        read.stop()
        calibRead.stop()
        lamp.stop()
        devManager.setScrBrightTimeTimerEnabled(true)
        Kit.post("game-stop", "", function() {})
    }

    Timer {
        id: read
        interval: 83
        onTriggered: echo.readOnce()
    }

    Timer {
        id: calibRead
        interval: 250
        onTriggered: echo.readCalib()
    }

    // The lamp and the mark: thirty times a second while a round or a calibration runs
    Timer {
        id: lamp
        interval: 33
        repeat: true
        running: echo.mode === "countin" || echo.mode === "listen" || echo.mode === "answer"
        onTriggered: echo.tick()
    }

    Timer {
        id: fade
        interval: 700
        onTriggered: echo.verdictJ = 0
    }

    Timer {
        id: both
        interval: 250
        onTriggered: {
            if (echo.mode === "menu")
                menu.choose()
            held = ""
        }
    }

    VolumeKeys {
        id: keys
        page: echo
        onTapped: echo.tapped(key)
        onTalkPressed: echo.pressed(key)
        onTalkReleased: echo.released(key)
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
            onClicked: echo.leave()
        }
    }

    Text {
        visible: echo.mode === "menu"
        x: 66
        y: 0
        height: 44
        width: 160
        verticalAlignment: Text.AlignVCenter
        text: echo.notice === "" ? "节奏闯关" : echo.notice
        font.pixelSize: 16
        font.bold: true
        color: echo.notice === "" ? "#ffe9ad" : "#ff8f8f"
        elide: Text.ElideRight
    }

    Text {
        visible: echo.mode === "menu" && echo.notice === ""
        x: 226
        y: 0
        width: 90
        height: 44
        horizontalAlignment: Text.AlignRight
        verticalAlignment: Text.AlignVCenter
        // the levels are counted, the hint and the calibration are not
        text: menu.at === 0 || menu.at > echo.levels.length ? "" : Game.place(menu.at - 1, echo.levels.length)
        font.pixelSize: 14
        color: "#8b94c8"
    }

    KeyMenu {
        id: menu
        visible: echo.mode === "menu"
        y: 44
        width: parent.width
        onChosen: echo.chosen(index)
    }

    // The hints row: the three words, the one in use in gold
    Repeater {
        model: Game.HINTS

        Item {
            visible: echo.mode === "countin" || echo.mode === "listen" || echo.mode === "answer"
            x: 1 + index * 106
            y: 44
            width: 106
            height: 24

            Text {
                anchors.centerIn: parent
                text: modelData[1]
                font.pixelSize: 14
                font.bold: modelData[0] === echo.hint
                color: modelData[0] === echo.hint ? "#ffd35e" : "#8b94c8"
            }
        }
    }

    // The count-in: 4, 3, 2, 1
    Text {
        visible: echo.mode === "countin" && echo.frame.phase === "countin"
        y: 74
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: Game.countLeft(echo.frame, echo.countin)
        font.pixelSize: 40
        font.bold: true
        color: "#ffd35e"
    }

    // Who is to play, then the judged word and the combo
    Text {
        visible: echo.mode === "listen" || echo.mode === "answer"
        y: 68
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: Game.phaseWord(echo.frame.phase)
        font.pixelSize: 16
        color: "#8b94c8"
    }

    Text {
        visible: echo.verdictJ !== 0
        y: 82
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: Game.verdict(echo.verdictJ)
        font.pixelSize: 28
        font.bold: true
        color: Game.verdictColor(echo.verdictJ)
    }

    Text {
        visible: (echo.mode === "listen" || echo.mode === "answer") && echo.frame.combo > 1
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        y: 116
        text: echo.frame.combo + " 连击"
        font.pixelSize: 24
        font.bold: true
        color: "#fff7df"
    }

    // The phrase, drawn under the words with 全图: the demo's blocks (high
    // above, low below, either in the middle), the child's marks under them,
    // and a mark that walks the beats. With 亮灯 a lamp a beat.
    Rectangle {
        visible: echo.mode === "countin" || ((echo.mode === "listen" || echo.mode === "answer") && echo.hint !== "ears")
        x: 16
        y: echo.stripY + 10
        width: echo.stripW
        height: 1
        color: "#3f4882"
    }

    Repeater {
        model: echo.hint === "full" ? echo.phraseDemo() : 0

        Rectangle {
            property var note: modelData

            visible: echo.mode === "listen" || echo.mode === "answer"
            x: 16 + (note.t - echo.phraseStart()) * echo.beatW - 4
            y: echo.stripY + (note.lane === 1 ? 0 : (note.lane === 0 ? 11 : 5))
            width: 9
            height: 9
            radius: 2
            color: note.lane === 1 ? "#ffd35e" : (note.lane === 0 ? "#35d6ff" : "#fff7df")
        }
    }

    Repeater {
        model: echo.hint === "full" && echo.mode === "answer" ? echo.phraseMarks() : 0

        Rectangle {
            x: 16 + modelData * echo.beatW - 2
            y: echo.stripY + 21
            width: 5
            height: 5
            radius: 2
            color: "#43d98a"
        }
    }

    Rectangle {
        visible: echo.hint === "full" && (echo.mode === "listen" || echo.mode === "answer")
        x: 16 + (echo.nowB - echo.phraseStart() - (echo.mode === "answer" ? echo.span : 0)) * echo.beatW
        y: echo.stripY - 2
        width: 2
        height: 30
        color: "#fff7df"
    }

    Repeater {
        model: echo.hint === "light" && (echo.mode === "listen" || echo.mode === "answer") ? 4 : 0

        Rectangle {
            property int beat: index
            property real inBar: echo.nowB - Math.floor(echo.nowB / 4) * 4

            x: 24 + index * 80 - 8
            y: echo.stripY + 4
            width: 16
            height: 16
            radius: 8
            color: Math.floor(inBar) === beat ? (beat === 0 ? "#ffd35e" : "#fff7df") : "#1f2a5a"
        }
    }

    // The result: 过了 or 再试一次, the score, and the two ways on
    Text {
        visible: echo.mode === "result"
        y: 38
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: Game.passed(echo.frame) ? "过了" : "再试一次"
        font.pixelSize: 28
        font.bold: true
        color: Game.passed(echo.frame) ? "#43d98a" : "#ff8f8f"
    }

    Text {
        visible: echo.mode === "result"
        y: 84
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: "得分 " + echo.frame.score + " · " + (echo.frame.grade ? echo.frame.grade : "")
        font.pixelSize: 16
        color: "#fff7df"
    }

    Text {
        visible: echo.mode === "result"
        y: 104
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: bestText(echo.playing)
        font.pixelSize: 14
        color: "#8b94c8"
    }

    // The calibration: the click plays; then its answer
    Text {
        visible: echo.mode === "calib"
        y: 70
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: "跟着节拍按"
        font.pixelSize: 28
        font.bold: true
        color: "#fff7df"
    }

    Text {
        visible: echo.mode === "calib"
        y: 108
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: Math.max(0, Math.ceil(10 - (Date.now() - echo.calibAt) / 1000)) + " 秒"
        font.pixelSize: 24
        color: "#ffd35e"
    }

    Text {
        visible: echo.mode === "calibrated"
        y: 60
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: Game.biasText(Game.num(echo.calib.mean, 0))
        font.pixelSize: 28
        font.bold: true
        color: "#fff7df"
    }

    Text {
        visible: echo.mode === "calibrated"
        y: 98
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: "保存后，延迟改为 " + (echo.latency + Game.num(echo.calib.mean, 0)) + " 毫秒"
        font.pixelSize: 14
        color: "#8b94c8"
    }

    Rectangle {
        visible: echo.mode === "result" || echo.mode === "calibrated"
        x: 12
        y: 126
        width: 140
        height: 44
        radius: 12
        color: againArea.pressed ? "#e5a92e" : "#ffd35e"

        Text {
            anchors.centerIn: parent
            text: echo.mode === "result" ? "再来一次" : "保存"
            font.pixelSize: 14
            font.bold: true
            color: "#0a0d22"
        }

        MouseArea {
            id: againArea
            anchors.fill: parent
            onClicked: {
                if (echo.mode === "result")
                    echo.play(echo.playing)
                else
                    echo.saveBias()
            }
        }
    }

    Rectangle {
        visible: echo.mode === "result" || echo.mode === "calibrated"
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
            text: echo.mode === "result" ? "回到关卡" : "不保存"
            font.pixelSize: 14
            font.bold: true
            color: "#ffe9ad"
        }

        MouseArea {
            id: listArea
            anchors.fill: parent
            onClicked: echo.toList()
        }
    }
}
