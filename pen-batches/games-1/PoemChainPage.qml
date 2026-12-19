// PoemChainPage.qml: 古诗接句 inside /oem/bin/dicpen (docs/research/plays/games.md 9).
// The pen reads a line of a poem; the child holds 音量减 and says the next; the pen says
// 接上了 and goes on from that line, or reads the right one and goes on. The poems are
// games/poems.json, read beside the page: the 75 of the curriculum standard and the
// 统编版 textbooks up to grade 4, each line with its sounds. Outside a round a tap of
// 音量加 is the next row and of 音量减 the previous, a hold of either key begins the
// framed row (a book, then one of its poems), and both held or 返回 goes back a step. In
// a round a tap reads the cue again, 音量减 held is speak and releasing it is done (as
// AI 聊天 talks), a hold of 音量加 gives the line, and both held goes back. The line is
// matched here (VoiceKit.js) by its sounds, with room for the microphone. The screen
// stays lit while a round runs and nothing runs at rest.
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
    property bool slidePopEnabled: page.view === "menu" || page.view === "done"
    property bool hideStockStatusBar: true

    // "menu" (the books, then the poems of one), "ask" (the cue is read, the child says
    // the next line), "said" (the verdict), "done"
    property string view: "menu"
    // The menu's step: 1 the books, 2 the poems of the book framed before.
    property int level: 1
    property var items: []
    property int framed: 0
    readonly property var window: Voice.menu(page.framed, page.items.length)

    property var poems: []
    property var books: []
    property var sounds: ({})
    property int book: -1
    property var poem: ({title: "", author: "", lines: []})
    // The line asked for; the cue is the one before it, or the title for the first.
    property int at: 0
    property int good: 0
    property int missed: 0
    // The cue was read a moment ago as the right line given: it is not read again.
    property bool given: false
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
            return page.level === 1 ? "古诗接句" : "古诗 · " + page.bookName()
        return "《" + page.poem.title + "》"
    }

    function headerRight() {
        if (page.view === "menu" || page.view === "done")
            return page.window.place
        return (page.at + 1) + " / " + page.poem.lines.length
    }

    function bookName() {
        return page.book >= 0 && page.books[page.book] ? page.books[page.book].name : ""
    }

    // ---- the poems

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
        read("poems.json", function(poems) {
            if (!poems || !poems.poems) {
                flash("古诗没有读到，退回去再进来一次")
                return
            }
            page.poems = poems.poems
            page.books = Voice.books(page.poems)
            read("pinyin.json", function(table) {
                page.sounds = table ? Voice.sounds(table) : ({})
                showMenu(1)
            })
        })
    }

    // ---- what the menu shows

    function showMenu(level) {
        page.level = level
        page.view = "menu"
        if (level === 1) {
            page.items = page.books.map(function(b) { return {name: b.name, note: b.ids.length + " 首"} })
        } else {
            var ids = page.book >= 0 && page.books[page.book] ? page.books[page.book].ids : []
            page.items = ids.map(function(i) {
                var poem = page.poems[i]
                return {name: poem.title, note: (poem.author !== "" ? poem.author + " · " : "") + poem.lines[0][0]}
            })
        }
        page.framed = Math.max(0, Math.min(page.framed, page.items.length - 1))
    }

    function choose(row) {
        if (page.view === "menu" && page.level === 1) {
            page.book = row
            page.framed = 0
            showMenu(2)
        } else if (page.view === "menu") {
            begin(page.poems[page.books[page.book].ids[row]])
        } else if (page.view === "done") {
            if (row === 0)
                begin(page.poem)
            else
                showMenu(2)
        }
    }

    // ---- the round

    // begin <poem>: the title is the first cue, then every line is the cue to the next
    function begin(poem) {
        page.poem = poem
        page.at = 0
        page.good = 0
        page.missed = 0
        page.given = false
        ask()
    }

    function ask() {
        page.view = "ask"
        page.notice = ""
        setLit(true)
        if (!page.given)
            readAgain()
    }

    function readAgain() {
        if (page.view !== "ask")
            return
        if (page.at === 0)
            say("《" + page.poem.title + "》，" + (page.poem.author !== "" ? page.poem.author + "。" : ""), "zh-CN")
        else
            say(page.poem.lines[page.at - 1][0] + "。", "zh-CN")
    }

    // The cue on the screen: the title, or the line before the one asked for.
    function cueText() {
        return page.at === 0 ? "《" + page.poem.title + "》" : page.poem.lines[page.at - 1][0]
    }

    // heard <text>: what the ear heard of the next line, matched by its sounds
    function heard(text) {
        page.waiting = -1
        if (Voice.lineMatch(page.poem.lines[page.at], text, page.sounds).ok) {
            page.good += 1
            page.verdict = "接上了"
            page.answer = ""
            // The line the child said is read again as the next cue.
            page.given = false
            say("接上了", "zh-CN")
        } else {
            give()
            return
        }
        page.view = "said"
        next.restart()
    }

    // give: the right line is read, and is the next cue
    function give() {
        if (page.view !== "ask")
            return
        page.missed += 1
        page.verdict = "下一句是"
        page.answer = page.poem.lines[page.at][0]
        // The line is read here, as the answer: as the next cue it is not read again.
        page.given = true
        page.view = "said"
        say("下一句是，" + page.answer, "zh-CN")
        next.restart()
    }

    function goOn() {
        if (page.view !== "said")
            return
        page.at += 1
        // After a line was given, that line is the cue and was just heard: not read again.
        if (page.at >= page.poem.lines.length)
            finish()
        else
            ask()
    }

    function finish() {
        page.view = "done"
        page.items = [{name: "再背一遍", note: "还是这首"}, {name: "换一首", note: "回到 " + page.bookName()}]
        page.framed = 0
        setLit(false)
        say(page.good === page.poem.lines.length ? "全接上了，真棒" : "接上了 " + page.good + " 句", "zh-CN")
    }

    function scoreLine() {
        return page.good === page.poem.lines.length ? "全都接上了" : "接上了 " + page.good + " 句，没接上 " + page.missed + " 句"
    }

    // ---- the ear, as AI 聊天 talks: 音量减 held opens the microphone, releasing it hears

    function press() {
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

    // notHeard <why>: the answer did not arrive; the line stays and can be answered again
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
    }

    // ---- the keys

    function keyTapped(key) {
        if (page.view === "menu" || page.view === "done")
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
        if (page.view === "menu" || page.view === "done")
            choose(page.framed)
        else if (page.view === "ask")
            key === "down" ? press() : give()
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
        ear.stop()
        page.listening = false
        page.mic = false
        page.waiting = -1
        ttsManager.stop()
        setLit(false)
        Kit.post("recite-stop", "", function() {})
        showMenu(2)
    }

    function goBack() {
        if (page.view !== "menu") {
            leaveRound()
            return
        }
        if (page.level === 2)
            showMenu(1)
        else
            PenSettings.pageStack.pop()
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

    // What the status line says while a line waits for the next one.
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


    // ---- the end of a poem

    Text {
        visible: page.view === "done"
        x: 8
        y: 32
        width: 304
        height: 24
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        text: page.scoreLine()
        font.pixelSize: 18
        font.bold: true
        color: "#ffd35e"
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


    // ---- a cue is read; the child says the next line

    Item {
        visible: page.view === "ask"

        Text {
            x: 8
            y: 40
            width: 304
            height: 56
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: page.cueText()
            color: "#fff7df"
            font.pixelSize: 36
            font.bold: true
            fontSizeMode: Text.Fit
            minimumPixelSize: 20
        }

        // Who wrote it, under the title.
        Text {
            visible: page.at === 0 && page.poem.author !== ""
            x: 8
            y: 96
            width: 304
            height: 24
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: page.poem.author
            font.pixelSize: 18
            color: "#8b94c8"
            elide: Text.ElideRight
        }

        // What is happening.
        Text {
            x: 8
            y: 122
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
            y: 148
            width: 304
            height: 20
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: "按住音量减 接下一句 · 轻按 再读一遍"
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
            fontSizeMode: Text.Fit
            minimumPixelSize: 18
        }
    }

    // The result of a hearing: one read at a time, every quarter of a second.
    Timer {
        id: ear

        interval: 250
        onTriggered: page.poll()
    }

    // How long a verdict stays before the next line is asked for.
    Timer {
        id: next

        interval: 1600
        onTriggered: page.goOn()
    }

    Timer {
        id: noticeTimer

        interval: 3000
        onTriggered: page.notice = ""
    }


    Component.onDestruction: {
        next.stop()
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

