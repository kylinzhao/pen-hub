// DictationRunPage.qml: one round of 听写 inside /oem/bin/dicpen, in three
// states (docs/research/dictation.md 6.2): the reading — the pen reads a word
// at the start of every slot and the child writes it on paper —, the marking —
// 对了 or 错了 for every word — and the score. DictationPage.qml opens it with
// what it left in Dictation.js.
// The slot timer is this page's own Timer: at the end of every slot it calls
// dict-next. English is read by the factory's ttsManager, the way the word page
// reads a scanned word; Chinese by dict-say, the plan's voice or the pen's own.
// A round that comes back is paused, with 继续 on the screen: the child says
// when it goes on. The screen's timer is held off while the pen reads and runs
// again when the round is paused or over and when the page is left.
// A tap of 音量− is 再读 and of 音量+ is 提示 while the pen reads; they are 上一个
// and 再读 in the marking. The back key leaves (dict-leave): a reading waits on
// the first page, a marking keeps what was marked. The edge swipe is off here:
// a finger that drifts must not leave a round.
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"

import "PenKit.js" as Kit
import "Dictation.js" as Round

Item {
    id: run

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    property bool slidePopEnabled: false
    property bool hideStockStatusBar: true

    // The frame of the round in place, as every verb answers it.
    property var frame: ({})
    property string sid: ""
    // 上一个 was asked and its answer is not in yet.
    property bool backPending: false
    // The page is going by its own will: being hidden is no reason to pause.
    property bool leaving: false
    // The screen's timer is held off.
    property bool lit: false
    property string notice: ""
    readonly property bool reading: frame.phase === "reading" && !frame.paused

    // The verbs that move the round on: the frame they bring begins a slot.
    readonly property var movers: ["dict-open", "dict-resume", "dict-next", "dict-continue", "dict-again"]

    // post <verb> <fields>: a verb of the round with the sid; its frame is taken.
    function post(verb, fields) {
        var body = {sid: run.sid}
        for (var key in fields)
            body[key] = fields[key]
        Kit.post(verb, JSON.stringify(body), function(status, data) {
            if (status === 0 || !data || !data.ok) {
                if (verb === "dict-resume")
                    run.goBack()
                else
                    run.flash("没有成功，请再试一次")
                return
            }
            run.take(verb, data)
            if (verb === "dict-back")
                run.backPending = false
        })
    }

    function rank(phase) {
        return phase === "done" ? 2 : phase === "marking" ? 1 : 0
    }

    // take <verb> <frame>: the frame becomes what the page shows, unless it is
    // stale or of a moment the page is past (a reply that came late). A reading
    // that is not paused begins its slot when the verb moved the round on.
    function take(verb, f) {
        if (f.stale)
            return
        var was = run.frame
        if (was.sid === f.sid) {
            if (f.round < was.round || (f.round === was.round && rank(f.phase) < rank(was.phase)))
                return
            if (f.round === was.round && f.phase === was.phase && f.pos < was.pos && !run.backPending)
                return
        }
        run.frame = f
        if (f.phase === "reading") {
            if (f.paused) {
                rest()
                setLit(false)
            } else if (run.movers.indexOf(verb) >= 0) {
                beginSlot()
            }
        } else if (verb !== "dict-say" && verb !== "dict-hint") {
            rest()
            if (f.phase === "done")
                setLit(false)
        }
    }

    // beginSlot: the word in place is read and the slot timer starts over.
    function beginSlot() {
        hush()
        setLit(true)
        say()
        slot.interval = run.frame.gap * 1000
        slot.restart()
        drain.restart()
    }

    function say() {
        // Chinese is the helper's to read (dict_once.sh says it twice); English
        // is the factory speaker's, as the word page reads a scanned word. A
        // word with no Chinese is read in English in a Chinese round.
        if (run.frame.mode === "zh" && run.frame.zh !== "")
            post("dict-say", {pos: run.frame.pos})
        else
            speak()
    }

    // speak: the English word, and again two seconds and a half after.
    function speak() {
        ttsManager.stop()
        ttsManager.play(run.frame.text, "en-US")
        second.restart()
    }

    // hush: whatever is set to sound or to move is stopped.
    function hush() {
        drain.stop()
        second.stop()
        slot.stop()
        ttsManager.stop()
    }

    // rest: the reading is over for now: nothing sounds, nothing moves, the bar is whole.
    function rest() {
        hush()
        bar.width = 304
    }

    // setLit <on>: the screen's timer held off while the pen reads, as the
    // factory's pages that run long hold it (autosleepmanager: two minutes).
    function setLit(on) {
        if (on === run.lit)
            return
        run.lit = on
        devManager.setScrBrightTimeTimerEnabled(!on)
    }

    // readAgain: 再读. The word in place again; its slot starts over, so that
    // the word is heard whole to its end. In the marking the English word is
    // read, the answer the child checks against.
    function readAgain() {
        if (run.reading) {
            slot.restart()
            drain.restart()
            say()
        } else if (run.frame.phase === "marking") {
            ttsManager.stop()
            ttsManager.play(run.frame.text, "en-US")
        }
    }

    // hint: 提示, once a word; its slot starts over, for the hint is to be used.
    function hint() {
        if (!run.reading || run.frame.hinted)
            return
        slot.restart()
        drain.restart()
        post("dict-hint", {pos: run.frame.pos})
    }

    function togglePause() {
        if (run.frame.phase !== "reading")
            return
        if (run.frame.paused) {
            post("dict-continue", {})
        } else {
            rest()
            setLit(false)
            post("dict-pause", {})
        }
    }

    function end() {
        if (run.frame.phase !== "reading")
            return
        rest()
        post("dict-end", {})
    }

    function mark(ok) {
        if (run.frame.phase !== "marking")
            return
        post("dict-mark", {pos: run.frame.pos, ok: ok ? 1 : 0})
    }

    function back() {
        if (run.frame.phase !== "marking" || run.frame.pos === 0)
            return
        run.backPending = true
        post("dict-back", {pos: run.frame.pos})
    }

    function again() {
        if (run.frame.phase !== "done" || run.frame.wrong === 0)
            return
        post("dict-again", {})
    }

    function scoreLine() {
        var hint = run.frame.hinted_n > 0 ? " · 用了提示 " + run.frame.hinted_n + " 个" : ""
        return run.frame.wrong > 0 ? "错了 " + run.frame.wrong + " 个" + hint : "全都对了" + hint
    }

    // The hint line while the pen reads: the hint when asked for, the notice
    // when the word has no Chinese, and nothing else.
    function hintText() {
        if (run.frame.hinted)
            return run.frame.hint
        if (run.frame.paused)
            return "已暂停"
        if (run.frame.mode === "zh" && run.frame.zh === "")
            return "没有中文释义，读的是英文"
        return run.notice
    }

    // The Chinese line in the marking, or the notice in its place.
    function markText() {
        if (run.frame.zh !== "")
            return run.frame.zh
        return run.frame.mode === "zh" ? "没有中文释义" : ""
    }

    // leave <verb>: the page goes. dict-close is the score page's way out and
    // ends the round; dict-leave keeps a reading waiting and a marking's marks.
    function leave(verb) {
        run.leaving = true
        rest()
        setLit(false)
        Round.sid = verb === "dict-close" ? "" : run.sid
        Kit.post(verb, JSON.stringify({sid: run.sid}), function() {})
        PenSettings.pageStack.pop()
    }

    function goBack() {
        leave(run.frame.phase === "done" ? "dict-close" : "dict-leave")
    }

    function keyTapped(key) {
        if (run.reading) {
            if (key === "down")
                run.readAgain()
            else
                run.hint()
        } else if (run.frame.phase === "marking") {
            if (key === "down")
                run.back()
            else
                run.readAgain()
        }
    }

    // flash <text>: the hint line says it for three seconds.
    function flash(text) {
        run.notice = text
        noticeTimer.restart()
    }

    // open: what the first page left — a round just opened, or one that waits.
    function open() {
        run.sid = Round.sid
        if (Round.fresh && Round.frame) {
            Round.fresh = false
            take("dict-open", Round.frame)
        } else if (run.sid !== "") {
            post("dict-resume", {})
        } else {
            PenSettings.pageStack.pop()
        }
    }

    Component.onCompleted: run.open()

    Component.onDestruction: {
        hush()
        setLit(false)
    }

    // Hidden — the screen gone dark, a page over this one — a reading waits: paused.
    onVisibleChanged: {
        if (visible || run.leaving || !run.reading)
            return
        run.togglePause()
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
            onClicked: run.goBack()
        }
    }

    // ---- the reading ----

    Item {
        visible: run.frame.phase === "reading"

        Text {
            x: 64
            y: 0
            width: 180
            height: 44
            verticalAlignment: Text.AlignVCenter
            text: "听写 · " + Round.title
            font.pixelSize: 13
            color: "#8b94c8"
            elide: Text.ElideRight
        }

        Text {
            x: 244
            y: 0
            width: 68
            height: 44
            horizontalAlignment: Text.AlignRight
            verticalAlignment: Text.AlignVCenter
            text: (run.frame.pos + 1) + " / " + run.frame.count
            font.pixelSize: 16
            font.bold: true
            color: "#fff7df"
        }

        // The bar of the gap: it empties over the slot and fills again at the next word.
        Rectangle {
            x: 8
            y: 46
            width: 304
            height: 6
            radius: 3
            color: "#1a214a"
        }

        Rectangle {
            id: bar

            x: 8
            y: 46
            width: 304
            height: 6
            radius: 3
            color: "#ffd35e"

            NumberAnimation on width {
                id: drain
                from: 304
                to: 0
                duration: 10000
                running: false
            }
        }

        DictButton {
            id: againButton
            x: 8
            y: 60
            width: 96
            height: 44
            label: "再读"
            dim: run.frame.paused
            onClicked: run.readAgain()
        }

        DictButton {
            id: hintButton
            x: 112
            y: 60
            width: 96
            height: 44
            label: "提示"
            dim: run.frame.paused || run.frame.hinted
            onClicked: run.hint()
        }

        DictButton {
            id: pauseButton
            x: 216
            y: 60
            width: 96
            height: 44
            label: run.frame.paused ? "继续" : "暂停"
            onClicked: run.togglePause()
        }

        Text {
            x: 8
            y: 112
            width: 224
            height: 40
            verticalAlignment: Text.AlignVCenter
            text: run.hintText()
            color: "#fff7df"
            font.pixelSize: 16
            fontSizeMode: Text.Fit
            minimumPixelSize: 12
            maximumPixelSize: 16
            wrapMode: Text.WordWrap
            maximumLineCount: 2
        }

        DictButton {
            id: endButton
            x: 240
            y: 112
            width: 72
            height: 44
            label: "结束"
            onClicked: run.end()
        }
    }

    // ---- the marking ----

    Item {
        visible: run.frame.phase === "marking"

        Text {
            x: 64
            y: 0
            width: 90
            height: 44
            verticalAlignment: Text.AlignVCenter
            text: "对答案"
            font.pixelSize: 13
            color: "#8b94c8"
        }

        Text {
            x: 154
            y: 0
            width: 70
            height: 44
            verticalAlignment: Text.AlignVCenter
            text: (run.frame.pos + 1) + " / " + run.frame.count
            font.pixelSize: 16
            font.bold: true
            color: "#fff7df"
        }

        // From the second word: the one before can have its mark changed.
        DictButton {
            id: prevButton
            visible: run.frame.pos > 0
            x: 248
            y: 0
            width: 64
            height: 44
            label: "上一个"
            size: 14
            onClicked: run.back()
        }

        // The word, centred: 28 px, smaller and in two lines when it is long.
        Text {
            x: 8
            y: 52
            width: 240
            height: 40
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: run.frame.text
            color: "#fff7df"
            font.pixelSize: 28
            font.bold: true
            fontSizeMode: Text.Fit
            minimumPixelSize: 16
            maximumPixelSize: 28
            wrapMode: Text.WordWrap
            maximumLineCount: 2
        }

        Text {
            x: 8
            y: 94
            width: 240
            height: 36
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: run.markText()
            color: "#ffe9ad"
            font.pixelSize: 16
            fontSizeMode: Text.Fit
            minimumPixelSize: 14
            maximumPixelSize: 16
            wrapMode: Text.WordWrap
            maximumLineCount: 2
        }

        DictButton {
            id: sayButton
            x: 256
            y: 52
            width: 56
            height: 44
            label: "再读"
            size: 14
            onClicked: run.readAgain()
        }

        DictButton {
            id: rightButton
            x: 8
            y: 118
            width: 146
            height: 44
            label: "对了"
            onClicked: run.mark(true)
        }

        DictButton {
            id: wrongButton
            x: 166
            y: 118
            width: 146
            height: 44
            label: "错了"
            onClicked: run.mark(false)
        }
    }

    // ---- the score ----

    Item {
        visible: run.frame.phase === "done"

        Text {
            x: 8
            y: 44
            width: 304
            height: 32
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: "对了 " + run.frame.right + " 个"
            font.pixelSize: 24
            font.bold: true
            color: "#ffd35e"
        }

        Text {
            x: 8
            y: 82
            width: 304
            height: 22
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: run.scoreLine()
            font.pixelSize: 16
            color: "#fff7df"
        }

        DictButton {
            id: encoreButton
            visible: run.frame.wrong > 0
            x: 8
            y: 118
            width: 196
            height: 44
            label: "错的再听一遍"
            onClicked: run.again()
        }

        DictButton {
            id: homeButton
            visible: run.frame.wrong > 0
            x: 212
            y: 118
            width: 100
            height: 44
            label: "回到听写"
            onClicked: run.leave("dict-close")
        }

        DictButton {
            id: homeWideButton
            visible: run.frame.wrong === 0
            x: 8
            y: 118
            width: 304
            height: 44
            label: "回到听写"
            onClicked: run.leave("dict-close")
        }
    }

    // The slot: its length is the gap; at its end the next word is asked for.
    Timer {
        id: slot
        onTriggered: if (run.reading) run.post("dict-next", {pos: run.frame.pos})
    }

    // The second reading of an English word: two seconds and a half after the
    // first call, whatever isPlaying says.
    Timer {
        id: second
        interval: 2500
        onTriggered: if (run.reading) ttsManager.play(run.frame.text, "en-US")
    }

    Timer {
        id: noticeTimer
        interval: 3000
        onTriggered: run.notice = ""
    }

    VolumeKeys {
        page: run
        onTapped: run.keyTapped(key)
        onBack: run.goBack()
    }
}
