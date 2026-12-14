// OctaveEarPage.qml: 练耳. Three levels to start with, 音程, 和弦 and 音级: a question
// sounds (octave-play, an octave above the keyboard that shows it), the child taps
// a card, and the page says whether it was right, lights what was played, and
// plays it again when it was wrong. A new card opens when the last eight answers
// hold seven right and eight answers have come since the last card: 音程 from
// P8, P5, M3 and m3, 和弦 from the triads, 音级 from 1, 3 and 5. Nothing is kept
// but the streak, the best streak, the last eight and how many were right
// (octave-db, a record a level).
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

    // The 15 chords of design 4.2, as the 和弦 level needs the first nine of them:
    // id, 中文, suffix, the semitones from the root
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
    // A level: its id (the memory's key is ear_ and it), 中文, the cards in the
    // order they open (the first start of them are open from the beginning), each a
    // name, what it says, and its semitones from the root, and how it is played
    property var levels: [
        {"id": "interval", "zh": "音程", "start": 4, "style": "melodic", "root": 60,
         "cards": [["P8", "纯八度", 12], ["P5", "纯五度", 7], ["M3", "大三度", 4], ["m3", "小三度", 3],
                   ["P4", "纯四度", 5], ["M2", "大二度", 2], ["m7", "小七度", 10], ["M6", "大六度", 9],
                   ["d5", "减五度", 6], ["M7", "大七度", 11], ["m2", "小二度", 1], ["m6", "小六度", 8]]},
        {"id": "chord", "zh": "和弦", "start": 4, "style": "harmonic", "root": 48,
         "cards": [["maj", "大三", 0], ["m", "小三", 1], ["dim", "减三", 2], ["aug", "增三", 3],
                   ["dom7", "属七", 8], ["maj7", "大七", 9], ["m7", "小七", 10], ["m7b5", "半减七", 11],
                   ["dim7", "减七", 12]]},
        {"id": "degree", "zh": "音级", "start": 3, "style": "degree", "root": 60,
         "cards": [["1", "1", 0], ["3", "3", 4], ["5", "5", 7], ["2", "2", 2], ["6", "6", 9], ["4", "4", 5],
                   ["7", "7", 11], ["b7", "b7", 10], ["b3", "b3", 3], ["b6", "b6", 8], ["#4", "#4", 6], ["b2", "b2", 1]]}
    ]
    property int level: 0
    property var progress: []
    property string naming: "#"

    // ask: the question sounds and the cards wait. reveal: the answer is in.
    property string phase: "ask"
    property var question: null
    property var lastCard: -1
    property bool wasRight: false
    property int playT0: 0
    property bool playing: false
    property bool unlockedNow: false

    readonly property int latency: 110

    function fresh() {
        return {unlocked: page.levels[page.level].start, hist: [], streak: 0, best: 0, right: 0, total: 0, attempts: 0}
    }

    // The card the question asks, as {name, what it says, semitones or the chord's number}
    function card() {
        var c = page.question ? page.levels[page.level].cards[page.question.card] : null
        return c ? c : ["", "", 0]
    }

    function noteName(midi) {
        var sharp = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
        var flat = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
        var n = Math.round(midi)
        return (page.naming === "b" ? flat : sharp)[((n % 12) + 12) % 12] + (Math.floor(n / 12) - 1)
    }

    // The question sounds an octave above the keyboard (design 3.10)
    function send(events) {
        var up = [], i
        for (i = 0; i < events.length; i++)
            up.push([events[i][0], events[i][1] + 12, events[i][2], events[i][3]])
        Kit.post("octave-play", JSON.stringify({events: up, wave: "piano"}), function(status, data) {
            if (!data || !data.ok)
                return
            page.playT0 = data.t0
            page.playing = true
            check.restart()
        })
    }

    // What a card asks: the events as written, and the keys to light when it is answered
    function make(k) {
        var lv = page.levels[page.level]
        var semi = lv.cards[k][2]
        var root = lv.root + Math.floor(Math.random() * 12)
        if (lv.style === "melodic")
            return {events: [[0, root, 0.5, 0.9], [0.5, root + semi, 0.5, 0.9], [1.3, root, 1.2, 0.8], [1.3, root + semi, 1.2, 0.8]],
                    keys: [root, root + semi]}
        if (lv.style === "harmonic") {
            var set = chords[semi][3], ev = [], keys = [], i
            for (i = 0; i < set.length; i++) {
                ev.push([0, root + set[i], 1.4, 0.85])
                keys.push(root + set[i])
            }
            return {events: ev, keys: keys}
        }
        // 音级: I, IV, V, I, then the note; the chords of the key the tonic names
        var triads = [[0, 4, 7], [5, 9, 12], [7, 11, 14], [0, 4, 7]]
        var ev = [], i, j
        for (i = 0; i < 4; i++)
            for (j = 0; j < 3; j++)
                ev.push([i * 0.5, root + triads[i][j], 0.45, 0.8])
        ev.push([2.1, root + semi, 1, 0.95])
        return {events: ev, keys: [root + semi]}
    }

    // A card among the open ones, never the one just asked when there is a choice
    function pick() {
        var open = page.levels[page.level].cards.length, n = page.progress[page.level].unlocked
        var k = Math.floor(Math.random() * n)
        if (k === page.lastCard && n > 1)
            k = (k + 1) % n
        page.lastCard = k
        return k
    }

    function ask() {
        stopSound()
        page.question = make(pick())
        page.phase = "ask"
        page.wasRight = false
        page.unlockedNow = false
        again.stop()
        send(page.question.events)
    }

    // Tapping a card is the answer
    function answer(k) {
        if (page.phase !== "ask" || !page.question)
            return
        page.phase = "reveal"
        page.wasRight = k === page.question.card
        keep(page.wasRight)
        if (!page.wasRight)
            again.start()
    }

    function keep(good) {
        var p = page.progress[page.level]
        var next = []
        for (var i = 0; i < p.hist.length; i++)
            next.push(p.hist[i])
        next.push(good ? 1 : 0)
        if (next.length > 8)
            next.shift()
        p.hist = next
        p.streak = good ? p.streak + 1 : 0
        p.best = Math.max(p.best, p.streak)
        p.right += good ? 1 : 0
        p.total += 1
        p.attempts += 1
        // A new card: seven of the last eight right, and eight answers since the last one
        var seven = 0
        for (i = 0; i < next.length; i++)
            seven += next[i]
        if (next.length === 8 && seven >= 7 && p.attempts >= 8 && p.unlocked < page.levels[page.level].cards.length) {
            p.unlocked += 1
            p.hist = []
            p.attempts = 0
            page.unlockedNow = true
        }
        page.progress = page.progress.slice()
        save()
    }

    function replay() {
        if (page.question && !page.playing) {
            again.stop()
            send(page.question.events)
        }
    }

    function stopSound() {
        again.stop()
        check.stop()
        page.playing = false
        Kit.post("octave-stop", '{"what":"play"}', function() {})
    }

    function useLevel(i) {
        stopSound()
        page.level = i
        page.lastCard = -1
        ask()
    }

    function save() {
        var set = {}, i
        for (i = 0; i < page.levels.length; i++)
            set["ear_" + page.levels[i].id] = page.progress[i]
        Kit.post("octave-db", JSON.stringify({set: set}), function() {})
    }

    function leave() {
        stopSound()
        PenSettings.pageStack.pop()
    }

    function streakNow() {
        return page.progress.length && page.progress[page.level] ? page.progress[page.level].streak : 0
    }

    function accuracy() {
        var p = page.progress[page.level]
        return p && p.total ? Math.round(100 * p.right / p.total) : 0
    }

    Component.onCompleted: {
        var names = [], i
        for (i = 0; i < page.levels.length; i++)
            names.push("ear_" + page.levels[i].id)
        names.push("settings")
        Kit.post("octave-db", JSON.stringify({get: names}), function(status, data) {
            var loaded = [], p
            for (i = 0; i < page.levels.length; i++) {
                p = data && data.ok ? data.values["ear_" + page.levels[i].id] : null
                loaded.push(p && p.unlocked >= page.levels[i].start ? p : page.fresh())
            }
            page.progress = loaded
            if (data && data.ok && data.values.settings && data.values.settings.naming)
                page.naming = data.values.settings.naming
            ask()
        })
    }

    Component.onDestruction: {
        Kit.post("octave-stop", '{"what":"play"}', function() {})
    }

    // The run says done in its state file; a run that was stopped never answers for the next
    Timer {
        id: check
        interval: 150
        onTriggered: {
            Kit.readState("octave-play", function(frame) {
                if (frame.done && frame.t0 === page.playT0)
                    page.playing = false
                else if (page.playing)
                    check.restart()
            }, function() { if (page.playing) check.restart() })
        }
    }

    // A wrong answer hears the question again
    Timer {
        id: again
        interval: 1500
        onTriggered: page.replay()
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#080c24" }
            GradientStop { position: 1.0; color: "#151b42" }
        }
    }

    // Header: back, the title, and the levels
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
            text: "练耳"
            font.pixelSize: 15
            font.bold: true
            color: "#ffe9ad"
        }

        Row {
            x: 200
            y: 4
            spacing: 4

            Repeater {
                model: page.levels

                Rectangle {
                    property int i: index
                    width: 36
                    height: 20
                    radius: 10
                    color: levelArea.pressed ? "#1f3a35" : "#111638"
                    border.color: index === page.level ? "#43d98a" : "#2a5a48"
                    border.width: index === page.level ? 2 : 1

                    Text {
                        anchors.centerIn: parent
                        text: modelData.zh
                        font.pixelSize: 11
                        font.bold: true
                        color: index === page.level ? "#43d98a" : "#8b94c8"
                    }

                    MouseArea {
                        id: levelArea
                        anchors.fill: parent
                        onClicked: page.useLevel(i)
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

    // The stage: the keyboard from C4 to C6, a white key 15 px
    Repeater {
        model: page.keyboard()

        Rectangle {
            property var key: modelData
            property bool lit: page.phase === "reveal" && page.question && page.question.keys.indexOf(key[0]) >= 0
            x: 6 + key[2]
            y: 36
            width: key[3]
            height: key[1] === 1 ? 34 : 56
            radius: 2
            color: lit ? (page.wasRight ? "#43d98a" : "#ffd35e") : (key[1] === 1 ? "#1a214a" : "#dfe6ff")
            border.color: "#0a0d22"
            border.width: 1

            Text {
                visible: key[4]
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 1
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                text: page.noteName(key[0])
                font.pixelSize: 7
                color: "#0a0d22"
            }
        }
    }

    Text {
        x: 6
        y: 94
        width: 200
        horizontalAlignment: Text.AlignHCenter
        text: page.question && page.levels[page.level].style === "degree" ? "定调  I  IV  V  I  然后一个音" : (page.playing ? "听 ..." : (page.phase === "reveal" ? "刚才的音亮着，比一比" : "听好了，再点一个答案"))
        font.pixelSize: 9
        color: "#8b94c8"
    }

    // The record: the last eight, the streak, the best, how many were right
    Row {
        x: 212
        y: 36
        spacing: 4

        Repeater {
            model: 8

            Rectangle {
                property var hist: page.progress.length > page.level && page.progress[page.level] ? page.progress[page.level].hist : []
                width: 8
                height: 8
                radius: 4
                color: index < hist.length ? (hist[index] === 1 ? "#43d98a" : "#ff6b6b") : "transparent"
                border.color: "#5b659e"
                border.width: 1
            }
        }
    }

    Text {
        x: 212
        y: 48
        width: 104
        text: "连对 " + streakNow() + "  最佳 " + (page.progress.length && page.progress[page.level] ? page.progress[page.level].best : 0) + "  " + page.accuracy() + "%"
        font.pixelSize: 10
        color: "#fff7df"
    }

    Text {
        x: 212
        y: 62
        width: 104
        text: !page.question ? "" : (page.unlockedNow ? "新卡片 " + page.card()[0] + " 打开了" : "卡片 " + page.progress[page.level].unlocked + " / " + page.levels[page.level].cards.length)
        font.pixelSize: 10
        color: "#43d98a"
    }

    Text {
        x: 212
        y: 76
        width: 104
        height: 18
        verticalAlignment: Text.AlignVCenter
        text: page.phase !== "reveal" || !page.question ? "" : (page.wasRight ? "答对了" : "是 " + page.card()[0] + " " + page.card()[1])
        font.pixelSize: 11
        font.bold: true
        color: page.wasRight ? "#43d98a" : "#ff8f8f"
        elide: Text.ElideRight
    }

    Rectangle {
        x: 212
        y: 98
        width: 50
        height: 20
        radius: 10
        color: replayArea.pressed ? "#1f3a35" : "#111638"
        border.color: "#43d98a"
        border.width: 1
        opacity: page.question && !page.playing ? 1 : 0.4

        Text {
            anchors.centerIn: parent
            text: "重放"
            font.pixelSize: 11
            font.bold: true
            color: "#43d98a"
        }

        MouseArea {
            id: replayArea
            anchors.fill: parent
            enabled: page.question !== null && !page.playing
            onClicked: page.replay()
        }
    }

    Rectangle {
        x: 266
        y: 98
        width: 50
        height: 20
        radius: 10
        color: nextArea.pressed ? "#d9d2b8" : "#fff7df"
        opacity: page.phase === "reveal" ? 1 : 0.4

        Text {
            anchors.centerIn: parent
            text: "下一题"
            font.pixelSize: 11
            font.bold: true
            color: "#0a0d22"
        }

        MouseArea {
            id: nextArea
            anchors.fill: parent
            enabled: page.phase === "reveal"
            onClicked: page.ask()
        }
    }

    // The keyboard the question is shown on: C4 to C6, and C3 to C5 for the chords.
    // midi, black?, x, width, the name on the white C keys
    function keyboard() {
        var from = page.levels[page.level].style === "harmonic" ? 48 : 60
        var out = [], whites = 0, m, pc, w, x = 0
        for (m = from; m <= from + 24; m++) {
            pc = m % 12
            if (pc !== 1 && pc !== 3 && pc !== 6 && pc !== 8 && pc !== 10)
                whites++
        }
        w = 200 / whites
        for (m = from; m <= from + 24; m++) {
            pc = m % 12
            if (pc === 1 || pc === 3 || pc === 6 || pc === 8 || pc === 10)
                out.push([m, 1, x - w * 0.3, w * 0.6, false])
            else {
                out.push([m, 0, x, w - 1, pc === 0])
                x += w
            }
        }
        return out
    }

    // The cards: the open ones lit, in rows of six
    Grid {
        x: 4
        y: 116
        columns: 6
        spacing: 2

        Repeater {
            model: page.question ? page.levels[page.level].cards.length : 0

            Rectangle {
                property int k: index
                property bool open: k < page.progress[page.level].unlocked
                width: 51
                height: 16
                radius: 8
                color: !open ? "#0d1230" : (cardArea.pressed ? "#1f3a35" : (page.phase === "reveal" && k === page.question.card ? "#2a4a3a" : "#111638"))
                border.color: !open ? "#252b52" : (page.phase === "ask" ? "#43d98a" : (k === page.question.card ? "#43d98a" : "#2a5a48"))
                border.width: page.phase === "reveal" && k === page.question.card ? 2 : 1

                Text {
                    anchors.centerIn: parent
                    text: open ? page.levels[page.level].cards[k][0] + " " + page.levels[page.level].cards[k][1] : "锁"
                    font.pixelSize: 9
                    font.bold: true
                    color: !open ? "#3f4882" : (page.phase === "reveal" && k === page.question.card ? "#43d98a" : "#fff7df")
                }

                MouseArea {
                    id: cardArea
                    anchors.fill: parent
                    enabled: open && page.phase === "ask"
                    onClicked: page.answer(k)
                }
            }
        }
    }

    // The hint row: a word a role, value cyan, mode green, action white
    Row {
        y: 156
        anchors.horizontalCenter: parent.horizontalCenter
        spacing: 18

        Text {
            text: "听"
            font.pixelSize: 10
            color: "#35d6ff"
        }
        Text {
            text: "级别"
            font.pixelSize: 10
            color: "#43d98a"
        }
        Text {
            text: "点卡片作答"
            font.pixelSize: 10
            color: "#fff7df"
        }
    }
}
