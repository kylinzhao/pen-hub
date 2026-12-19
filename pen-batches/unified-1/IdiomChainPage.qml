// IdiomChainPage.qml: 成语接龙 inside /oem/bin/dicpen (docs/research/plays/games.md 9).
// The pen says an idiom; the child holds 音量减 and answers with one that begins with its
// last character or a sound like it; the pen says 接上了 and reads it, and the chain goes
// on from there. With no answer in ten seconds the pen gives one itself and goes on; a
// chain that has no next idiom starts a new one. The idioms are games/idioms.json, in
// three shelves by how common they are, and the child picks a shelf; their sounds are in
// games/pinyin.json. Outside a round a tap of 音量加 is the next row and of 音量减 the
// previous, a hold of either key begins the framed row, and both held or 返回 goes back.
// In a round a tap reads the idiom again, 音量减 held is speak and releasing it is done
// (as AI 聊天 talks), and both held goes back. The answer is matched here (VoiceKit.js):
// an idiom of the pen's by its four sounds, and any four characters by their first. The
// screen stays lit while a round runs and nothing runs at rest.
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"

import "PenKit.js" as Kit
import "VoiceKit.js" as Voice

Item {
    id: page

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    // A finger that drifts must not leave a round.
    property bool slidePopEnabled: page.view === "menu"
    property bool hideStockStatusBar: true

    // "menu" (the shelves), "ask" (the idiom is said, the child answers), "said" (the verdict)
    property string view: "menu"
    property var items: []
    property int framed: 0
    readonly property var window: Voice.menu(page.framed, page.items.length)

    property var shelves: []
    // Every idiom of every shelf as [text, first sound, last sound], and the same with
    // the sounds of its four characters, for the match.
    property var all: []
    property var prepared: []
    property var sounds: ({})
    property int shelf: 0
    // The idiom in place, as one of the entries of all.
    property var current: ["", "", ""]
    property int score: 0
    // The idiom in place was said a moment ago (接上了，X; 接，X): it is not said again.
    property bool cueSaid: false
    property string verdict: ""
    property string answer: ""
    property string notice: ""

    // The ear: 音量减 is held, the microphone is open, and the hearing whose result is awaited.
    property bool listening: false
    property bool mic: false
    property int waiting: -1
    property int polls: 0
    property var held: ({down: false, up: false})
    property bool lit: false

    Component.onCompleted: page.load()

    function headerTitle() {
        if (page.notice !== "")
            return page.notice
        if (page.view === "menu")
            return "成语接龙"
        return "接龙 · " + page.shelves[page.shelf].name
    }

    function headerRight() {
        if (page.view === "menu")
            return page.window.place
        return "接上 " + page.score + " 个"
    }

    // ---- the idioms

    // read <file> <onDone>: a table beside the page, as ChordPage reads its chords
    function read(file, onDone) {
        var xhr = new XMLHttpRequest()
        xhr.open("GET", Qt.resolvedUrl("games/" + file), true)
        xhr.onreadystatechange = function() {
            if (xhr.readyState !== XMLHttpRequest.DONE)
                return
            var data = null
            try {
                data = JSON.parse(xhr.responseText)
            } catch (e) {
                data = null
            }
            onDone(data)
        }
        xhr.send()
    }

    function load() {
        read("idioms.json", function(book) {
            if (!book || !book.shelves) {
                flash("成语没有读到，退回去再进来一次")
                return
            }
            page.shelves = book.shelves
            page.all = [].concat.apply([], page.shelves.map(function(s) { return s.idioms }))
            read("pinyin.json", function(table) {
                page.sounds = table ? Voice.sounds(table) : ({})
                page.prepared = Voice.idiomSounds(page.all, page.sounds)
                showMenu()
            })
        })
    }

    // ---- what the menu shows

    function showMenu() {
        page.view = "menu"
        page.items = page.shelves.map(function(s) { return {name: s.name, note: s.idioms.length + " 个成语"} })
        page.framed = Math.max(0, Math.min(page.framed, page.items.length - 1))
    }

    function choose(row) {
        if (page.view !== "menu")
            return
        page.shelf = row
        page.score = 0
        page.current = pick(page.shelves[row].idioms)
        page.verdict = ""
        page.answer = ""
        ask(false)
    }

    // pick <idioms>: one of them
    function pick(idioms) {
        return idioms[Math.floor(Math.random() * idioms.length)]
    }

    // ---- the round

    // ask <again>: the idiom in place is the cue; it is read unless it was just said.
    function ask(again) {
        page.view = "ask"
        setLit(true)
        if (!page.cueSaid || again)
            say(page.current[0], "zh-CN")
        page.cueSaid = false
        wait.restart()
    }

    function readAgain() {
        if (page.view !== "ask")
            return
        say(page.current[0], "zh-CN")
        wait.restart()
    }

    // heard <text>: the idiom the child answered with
    function heard(text) {
        page.waiting = -1
        wait.stop()
        var hit = Voice.idiomMatch(text, page.current[2], page.prepared, page.sounds)
        if (hit === null || !hit.ok || hit.text === page.current[0]) {
            page.verdict = "没接上"
            page.answer = hit === null ? "" : hit.text
            page.view = "said"
            say(hit === null ? "没有听清，再想一想" : "接不上，再想一想", "zh-CN")
            next.restart()
            return
        }
        page.score += 1
        page.verdict = "接上了"
        page.answer = hit.text
        page.current = [hit.text, page.current[2], hit.last]
        page.cueSaid = true
        page.view = "said"
        say("接上了，" + hit.text, "zh-CN")
        next.restart()
    }

    function goOn() {
        if (page.view !== "said")
            return
        ask(false)
    }

    // give: ten seconds and no answer: the pen gives one and the chain goes on from it
    function give() {
        var options = Voice.chain(page.current[2], page.all).filter(function(x) { return x[0] !== page.current[0] })
        if (options.length === 0) {
            page.verdict = "接不下去啦"
            page.answer = ""
            page.current = pick(page.shelves[page.shelf].idioms)
            say("接不下去啦，换一个，" + page.current[0], "zh-CN")
        } else {
            var one = pick(options)
            page.verdict = "接"
            page.answer = one[0]
            page.current = [one[0], one[1], one[2]]
            say("接，" + one[0], "zh-CN")
        }
        page.cueSaid = true
        page.view = "ask"
        wait.restart()
    }

    // ---- the ear, as AI 聊天 talks: 音量减 held opens the microphone, releasing it hears

    function press() {
        wait.stop()
        page.listening = true
        page.mic = false
        ttsManager.stop()
        Kit.post("recite-hear", "", function(status, data) {
            if (!page.listening)
                return
            if (status === 200 && data && data.ok)
                page.mic = true
            else
                notHeard("no_mic")
        })
    }

    function release() {
        page.listening = false
        page.mic = false
        Kit.post("recite-done", "", function(status, data) {
            if (status === 200 && data && data.ok) {
                page.waiting = data.n
                page.polls = 0
                ear.restart()
            } else {
                notHeard("no_speech")
            }
        })
    }

    // poll: one read of the state file at a time, until this hearing's number is there
    function poll() {
        page.polls += 1
        if (page.polls > 60) {
            notHeard("never")
            return
        }
        Kit.readState("recite", function(frame) {
            if (frame.n === page.waiting && frame.phase === "done") {
                if (frame.ok)
                    heard(frame.heard)
                else
                    notHeard(frame.error)
            } else {
                ear.restart()
            }
        }, function() { ear.restart() })
    }

    // notHeard <why>: the answer did not arrive; the idiom stays and can be answered again
    function notHeard(why) {
        page.listening = false
        page.mic = false
        page.waiting = -1
        if (page.view !== "ask")
            return
        if (why === "no_speech")
            say("没有听清，请再说一次", "zh-CN")
        else if (why === "offline")
            say("连不上家里服务器", "zh-CN")
        else if (why === "no_mic")
            say("麦克风没有打开，再试一次", "zh-CN")
        else
            say("没有听到，回家再试", "zh-CN")
        wait.restart()
    }

    // ---- the keys

    function keyTapped(key) {
        if (page.view === "menu")
            page.framed = Voice.step(page.framed, key === "up" ? 1 : -1, page.items.length)
        else if (page.view === "ask")
            readAgain()
        else if (page.view === "said")
            nextAtOnce()
    }

    function keyHeld(key) {
        if (page.held[key])
            return
        page.held[key] = true
        var other = key === "down" ? "up" : "down"
        if (page.held[other]) {
            page.held[other] = false
            page.held[key] = false
            goBack()
            return
        }
        if (page.view === "menu")
            choose(page.framed)
        else if (page.view === "ask")
            key === "down" ? press() : readAgain()
    }

    function keyReleased(key) {
        page.held[key] = false
        if (key === "down" && page.listening)
            release()
    }

    function nextAtOnce() {
        next.stop()
        ttsManager.stop()
        goOn()
    }

    function leaveRound() {
        next.stop()
        wait.stop()
        ear.stop()
        page.listening = false
        page.mic = false
        page.waiting = -1
        ttsManager.stop()
        setLit(false)
        Kit.post("recite-stop", "", function() {})
        showMenu()
    }

    function goBack() {
        if (page.view === "menu")
            PenSettings.pageStack.pop()
        else
            leaveRound()
    }

    function setLit(on) {
        if (on === page.lit)
            return
        page.lit = on
        devManager.setScrBrightTimeTimerEnabled(!on)
    }

    function say(text, lang) {
        ttsManager.stop()
        ttsManager.play(text, lang)
    }

    // flash <text>: the title line says it for three seconds.
    function flash(text) {
        page.notice = text
        noticeTimer.restart()
    }

    // What the status line says while an idiom waits for the next one.
    function statusLine() {
        if (page.listening)
            return page.mic ? "正在听，请说…" : "正在打开麦克风…"
        if (page.waiting >= 0)
            return "等一等…"
        return ""
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#080c24" }
            GradientStop { position: 1.0; color: "#151b42" }
        }
    }


    // Header bar; the back key's target is 56 by 44, the pill only its picture.
    Item {
        x: 0
        y: 0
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
                font.pixelSize: 14
                font.bold: true
                color: "#ffe9ad"
            }
        }

        MouseArea {
            id: backArea
            z: 1
            x: 0
            y: 0
            width: 56
            height: 44
            onClicked: page.goBack()
        }

        Text {
            x: 66
            width: parent.width - 74
            anchors.verticalCenter: parent.verticalCenter
            text: page.headerTitle()
            font.pixelSize: 16
            font.bold: true
            color: "#ffe9ad"
            elide: Text.ElideRight
        }

        // The place in the round, or in the menu.
        Text {
            x: 190
            width: 122
            height: parent.height
            horizontalAlignment: Text.AlignRight
            verticalAlignment: Text.AlignVCenter
            text: page.headerRight()
            font.pixelSize: 16
            font.bold: true
            color: "#fff7df"
            elide: Text.ElideRight
        }

        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: 1
            color: "#38417a"
        }
    }


    Item {
        visible: page.view === "menu" || page.view === "done"
        x: 0
        y: page.view === "done" ? 62 : 30
        width: parent.width
        height: page.view === "done" ? 100 : 140

        // A row cut off at the foot: there is more below the third.
        Rectangle {
            visible: page.window.more && page.view !== "done"
            x: 8
            y: page.view === "done" ? 94 : 132
            width: 304
            height: 8
            radius: 4
            color: "#161c44"
            border.width: 1
            border.color: "#3f4882"
        }

        Repeater {
            model: 3

            delegate: Rectangle {
                id: row

                readonly property int at: page.window.rows[index]
                readonly property bool on: at === page.framed
                readonly property var entry: at >= 0 ? page.items[at] : {name: "", note: ""}

                x: 8
                y: 44 * index
                width: 304
                height: 44
                radius: 8
                visible: at >= 0
                color: on ? "#3a2f14" : area.pressed ? "#303a72" : "#161c44"
                border.width: on ? 2 : 1
                border.color: on ? "#ffd35e" : "#3f4882"

                // The mark of the framed row, a bar of gold on its left.
                Rectangle {
                    visible: row.on
                    x: 0
                    y: 8
                    width: 6
                    height: 28
                    radius: 3
                    color: "#ffd35e"
                }

                Text {
                    x: 14
                    y: 4
                    width: 282
                    height: 24
                    verticalAlignment: Text.AlignVCenter
                    text: row.entry.name
                    font.pixelSize: 16
                    font.bold: true
                    color: row.on ? "#ffd35e" : "#fff7df"
                    elide: Text.ElideRight
                }

                Text {
                    visible: row.entry.note !== ""
                    x: 14
                    y: 27
                    width: 282
                    height: 15
                    verticalAlignment: Text.AlignVCenter
                    text: row.entry.note
                    font.pixelSize: 12
                    color: row.on ? "#ffe9ad" : "#8b94c8"
                    elide: Text.ElideRight
                }

                MouseArea {
                    id: area

                    anchors.fill: parent
                    onClicked: if (row.at >= 0) page.choose(row.at)
                }
            }
        }
    }


    // ---- an idiom is said; the child answers with one that begins with its last sound.
    // The last character is gold: it is the sound to begin with.

    Item {
        visible: page.view === "ask"

        Text {
            x: 8
            y: 44
            width: 304
            height: 60
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: "<font color=\"#fff7df\">" + page.current[0].slice(0, 3) + "</font><font color=\"#ffd35e\">" + page.current[0].charAt(3) + "</font>"
            font.pixelSize: 40
            font.bold: true
        }

        // What is happening.
        Text {
            x: 8
            y: 116
            width: 304
            height: 24
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: page.statusLine()
            font.pixelSize: 16
            font.bold: true
            color: page.listening ? "#ffd35e" : "#8b94c8"
            elide: Text.ElideRight
        }

        // How to answer.
        Text {
            x: 8
            y: 144
            width: 304
            height: 20
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: "用金色的字开头接一个成语 · 按住音量减 说话"
            font.pixelSize: 14
            color: "#8b94c8"
            elide: Text.ElideRight
        }
    }

    // ---- the verdict

    Item {
        visible: page.view === "said"

        Text {
            x: 8
            y: 40
            width: 304
            height: 56
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: page.verdict
            font.pixelSize: 40
            font.bold: true
            color: page.verdict === "接上了" ? "#ffd35e" : "#fff7df"
        }

        Text {
            visible: page.answer !== ""
            x: 8
            y: 104
            width: 304
            height: 38
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: page.answer
            font.pixelSize: 26
            font.bold: true
            color: "#ffe9ad"
        }
    }

    // The result of a hearing: one read at a time, every quarter of a second.
    Timer {
        id: ear

        interval: 250
        onTriggered: page.poll()
    }

    // Ten seconds for an answer; then the pen gives one.
    Timer {
        id: wait

        interval: 10000
        onTriggered: page.give()
    }

    // How long a verdict stays before the next idiom is asked for.
    Timer {
        id: next

        interval: 2000
        onTriggered: page.goOn()
    }

    Timer {
        id: noticeTimer

        interval: 3000
        onTriggered: page.notice = ""
    }


    Component.onDestruction: {
        next.stop()
        wait.stop()
        ear.stop()
        noticeTimer.stop()
        ttsManager.stop()
        setLit(false)
        Kit.post("recite-stop", "", function() {})
    }

    VolumeKeys {
        page: page
        onTapped: page.keyTapped(key)
        onTalkPressed: page.keyHeld(key)
        onTalkReleased: page.keyReleased(key)
        onBack: page.goBack()
    }
}

