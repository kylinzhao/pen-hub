// MentalSumsPage.qml: 听算口算 inside /oem/bin/dicpen (docs/research/plays/games.md 9).
// The pen reads a sum; the child holds 音量减 and says the answer; the pen says 对了 or
// the right one, and the sum stands large on the screen. A round is ten sums of one of
// four grades, made on the pen by sums_once.sh, with no clock; the wrong ones are asked
// again. Outside a round a tap of 音量加 is the next row and of 音量减 the previous, a
// hold of either key begins the framed row, and both held or 返回 goes back. In a round
// a tap reads the sum again; 音量减 held is speak and releasing it is done (as AI 聊天
// talks), and both held goes back. What was heard is judged here (VoiceKit.js), in characters or
// in digits. The screen stays lit while a round runs and nothing runs at rest.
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

    // "menu", "ask" (the sum is read, the child answers), "said" (the verdict), "done"
    property string view: "menu"
    property var items: []
    property int framed: 0
    readonly property var window: Voice.menu(page.framed, page.items.length)

    property int grade: 0
    property var sums: []
    property int pos: 0
    property int good: 0      // answered right in this pass (right is an Item's own word)
    property int bad: 0
    property var again: []
    property var stillWrong: []
    property bool second: false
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

    readonly property var grades: [
        {name: "表内乘除", note: "像 7 乘 8、42 除以 7"},
        {name: "两位数乘一位数", note: "像 38 乘 9"},
        {name: "几百几十加减", note: "像 340 加 520"},
        {name: "除数是一位数的除法", note: "像 105 除以 7"}]
    readonly property var sum: page.sums[page.pos] || {q: "", a: 0}

    Component.onCompleted: page.showMenu()

    // ---- what the menu shows

    function showMenu() {
        page.view = "menu"
        page.items = page.grades
        page.framed = Math.min(page.framed, page.items.length - 1)
    }

    function finish() {
        var all = page.stillWrong.length === 0
        page.view = "done"
        page.items = all
                ? [{name: "再来一轮", note: "十道新题"}, {name: "回到菜单", note: ""}]
                : [{name: "再练一遍", note: "错的 " + page.stillWrong.length + " 个"}, {name: "回到菜单", note: ""}]
        page.framed = 0
        setLit(false)
        say(page.scoreLine(), "zh-CN")
    }

    function headerTitle() {
        if (page.view === "menu")
            return "听算口算"
        if (page.view === "ask" || page.view === "said")
            return "听算 · " + page.grades[page.grade].name
        return "听算 · 这一轮"
    }

    function headerRight() {
        if (page.view === "menu" || page.view === "done")
            return page.window.place
        return (page.second ? "再来 " : "") + (page.pos + 1) + " / " + page.sums.length
    }

    function scoreLine() {
        return "对了 " + page.good + " 个，错了 " + page.bad + " 个"
    }

    function choose(row) {
        if (page.view === "menu") {
            start(row)
        } else if (page.view === "done") {
            if (row === 0 && page.stillWrong.length > 0)
                begin(page.stillWrong, true)
            else if (row === 0)
                start(page.grade)
            else
                showMenu()
        }
    }

    // ---- the round

    function start(grade) {
        Kit.post("sums-open", JSON.stringify({grade: grade + 1}), function(status, data) {
            if (status !== 200 || !data || !data.ok) {
                flash("没有开始，请再试一次")
                return
            }
            page.grade = grade
            begin(data.sums, false)
        })
    }

    // begin <sums> <again>: a pass over these sums; again says it is the pass over the wrong ones
    function begin(sums, again) {
        page.sums = sums
        page.pos = 0
        // The score is the whole round's: the pass over the wrong ones adds to it.
        if (!again) {
            page.good = 0
            page.bad = 0
        }
        page.again = []
        page.second = again
        ask()
    }

    function ask() {
        page.view = "ask"
        page.notice = ""
        setLit(true)
        readAgain()
    }

    function readAgain() {
        if (page.view === "ask")
            say(Voice.saySum(page.sum), "zh-CN")
    }

    // heard <text>: what the ear heard of the answer; the number in it is judged
    function heard(text) {
        page.waiting = -1
        var value = Voice.number(text)
        var ok = value !== null && value === page.sum.a
        if (ok) {
            page.good += 1
            page.verdict = "对了"
            say("对了", "zh-CN")
        } else {
            page.bad += 1
            page.again.push(page.sum)
            page.verdict = "不对"
            say("不对，是" + Voice.sayNumber(page.sum.a), "zh-CN")
        }
        page.answer = Voice.showSum(page.sum) + " " + page.sum.a
        page.view = "said"
        next.restart()
    }

    function goOn() {
        if (page.view !== "said")
            return
        if (page.pos + 1 < page.sums.length) {
            page.pos += 1
            ask()
        } else if (!page.second && page.again.length > 0) {
            page.stillWrong = page.again.slice()
            begin(page.again, true)
        } else {
            if (page.second)
                page.stillWrong = page.again.slice()
            finish()
        }
    }

    // ---- the ear, as AI 聊天 talks: 音量减 held opens the microphone, releasing it hears

    function press() {
        page.listening = true
        page.mic = false
        ttsManager.stop()
        Kit.post("sums-hear", "", function(status, data) {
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
        Kit.post("sums-done", "", function(status, data) {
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
        Kit.readState("sums", function(frame) {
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

    // notHeard <why>: the answer did not arrive; the sum stays and can be answered again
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
        ear.stop()
        page.listening = false
        page.mic = false
        page.waiting = -1
        ttsManager.stop()
        setLit(false)
        Kit.post("sums-stop", "", function() {})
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

    // flash <text>: the status line says it for three seconds.
    function flash(text) {
        page.notice = text
        noticeTimer.restart()
    }

    // What the status line says while a sum waits for its answer: the page says it
    // listens only once the microphone is really open, as ChatPage does.
    function statusLine() {
        if (page.notice !== "")
            return page.notice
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


    // ---- the menu and the end of a round: three rows 44 high, the framed one gold, and a
    // row cut off at the foot when more follow (the shape of KeyMenu.qml, until it is here).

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


    // ---- a sum waits for its answer

    Item {
        visible: page.view === "ask"

        // The sum, large.
        Text {
            x: 8
            y: 50
            width: 304
            height: 64
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: Voice.showSum(page.sum)
            color: "#fff7df"
            font.pixelSize: 44
            font.bold: true
            fontSizeMode: Text.Fit
            minimumPixelSize: 24
        }

        // What is happening.
        Text {
            x: 8
            y: 118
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
            y: 146
            width: 304
            height: 20
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: "按住 音量减 说话，松开就答 · 轻按 再读一遍"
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
            height: 60
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: page.verdict
            font.pixelSize: 44
            font.bold: true
            color: page.verdict === "对了" ? "#ffd35e" : "#fff7df"
        }

        Text {
            x: 8
            y: 108
            width: 304
            height: 30
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: page.answer
            font.pixelSize: 22
            font.bold: true
            color: "#ffe9ad"
            elide: Text.ElideRight
        }
    }

    // The result of a hearing: one read at a time, every quarter of a second.
    Timer {
        id: ear

        interval: 250
        onTriggered: page.poll()
    }

    // How long a verdict stays before the next sum is read.
    Timer {
        id: next

        interval: 1800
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
        Kit.post("sums-stop", "", function() {})
    }

    VolumeKeys {
        page: page
        onTapped: page.keyTapped(key)
        onTalkPressed: page.keyHeld(key)
        onTalkReleased: page.keyReleased(key)
        onBack: page.goBack()
    }
}

