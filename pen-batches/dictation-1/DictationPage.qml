// DictationPage.qml: 听写, the first page, inside /oem/bin/dicpen. Three states
// of one page (docs/research/dictation.md 6.1): the sources — 生词本, 错词 and
// every word book the parent imported —, then the scope, then how the pen reads
// and how fast; 开始听写 opens DictationRunPage.qml with what it left in
// Dictation.js. A round that waits is the first row, 继续上次听写.
// The pen syncs with the hub when the page opens (dict-sync) and again when the
// run page is left; the line under the title says whether that is done, still
// going, or the hub is away. The counts are the pen's own where the hub is not
// heard: the last thirty lookups and the wrong words are counted all the same.
// A tap of 音量− is the back key here; 音量+ is taken and does nothing, so that
// the factory does not move the volume.
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"

import "PenKit.js" as Kit
import "Dictation.js" as Round

Item {
    id: page

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    property bool slidePopEnabled: true
    property bool hideStockStatusBar: true

    // "sources", "scope" or "setup"
    property string view: "sources"
    // What dict-sources answered last: words {today, 3d, 7d, r50, r100, all},
    // wrong, books [{id, name, updated, count, wrong}], mode, gap, sync, running.
    property var counts: ({})
    property var rows: []
    property bool busy: false
    // Said on the line under the title for three seconds in place of the sync's word.
    property string notice: ""
    // What was picked: a source ("words", "wrong" or "book:<id>"), its scope
    // ("" unless the source is words) and how many words the round will hold;
    // and how the pen reads, the last round's choices until they are changed.
    property string source: ""
    property string sourceName: ""
    property string scope: ""
    property int wordsInRound: 0
    property string mode: "en"
    property int gap: 10
    property bool running: false
    property string sync: "never"

    readonly property var scopeNames: ({"today": "当天", "3d": "三天", "7d": "七天", "r50": "随机 50", "r100": "随机 100"})

    // The line under the title: a notice for a moment, else how the sync stands.
    property string status: notice !== "" ? notice
                                   : running ? "正在更新…"
                                   : sync === "done" ? "已更新"
                                   : sync === "away" ? "连不上家里服务器，先按笔上的来"
                                   : sync === "lost" ? "读不出来，请返回再进一次"
                                   : "还没有同步过"

    function post(verb, body, onDone) {
        Kit.post(verb, body === null ? "" : JSON.stringify(body), onDone)
    }

    // flash <text>: the line under the title says it for three seconds.
    function flash(text) {
        page.notice = text
        noticeTimer.restart()
    }

    // take <data>: what dict-sources answered becomes what the page shows.
    function take(data) {
        if (!data || !data.ok)
            return false
        page.counts = data
        page.running = data.running === true
        page.sync = data.sync || "never"
        page.mode = data.mode === "zh" ? "zh" : "en"
        page.gap = data.gap === 15 || data.gap === 20 ? data.gap : 10
        page.rows = makeRows(data)
        return true
    }

    function refresh() {
        page.post("dict-sources", null, function(status, data) {
            if (status === 200 && page.take(data))
                return
            page.rows = []
            page.notice = ""
            noticeTimer.stop()
            page.sync = "lost"
        })
    }

    function makeRows(data) {
        var out = []
        if (data.frame && data.frame.sid)
            out.push({key: "resume", name: "继续上次听写", line: waitingLine(data.frame), dim: false})
        var w = data.words
        out.push({
            key: "words",
            name: "生词本",
            line: "今天 " + w.today + " · 三天 " + w["3d"] + " · 七天 " + w["7d"] + " · 共 " + w.all,
            dim: false,
        })
        out.push({
            key: "wrong",
            name: "错词",
            line: data.wrong > 0 ? data.wrong + " 个词" : "还没有错词",
            dim: !(data.wrong > 0),
        })
        var books = data.books || []
        for (var i = 0; i < books.length; i++)
            out.push({
                key: "book:" + books[i].id,
                name: books[i].name,
                line: books[i].count + " 词" + (books[i].wrong > 0 ? " · 错过 " + books[i].wrong : ""),
                dim: false,
            })
        return out
    }

    function waitingLine(frame) {
        if (frame.phase === "done")
            return "对了 " + frame.right + " 个"
        var where = (frame.pos + 1) + " / " + frame.count
        return frame.phase === "marking" ? "对答案 " + where : where + " · 听写中"
    }

    // roundTitle <frame>: what the round is, as its header names it.
    function roundTitle(frame) {
        var name = frame.source === "words" ? "生词本" : frame.source === "wrong" ? "错词" : bookName(frame.source.slice(5))
        return frame.scope ? name + " " + page.scopeNames[frame.scope] : name
    }

    function bookName(id) {
        var books = page.counts.books || []
        for (var i = 0; i < books.length; i++) {
            if (books[i].id === id)
                return books[i].name
        }
        return "词书"
    }

    // pick <row>: a row of the sources was tapped.
    function pick(row) {
        if (!row || row.dim)
            return
        if (row.key === "resume") {
            Round.sid = page.counts.frame.sid
            Round.fresh = false
            Round.frame = null
            Round.title = page.roundTitle(page.counts.frame)
            PenSettings.pageStack.push(Qt.resolvedUrl("DictationRunPage.qml"))
            return
        }
        page.source = row.key
        page.sourceName = row.key === "words" ? "生词本" : row.key === "wrong" ? "错词" : row.name
        page.view = "scope"
    }

    function countWords(key) {
        if (page.source === "words")
            return page.counts.words ? page.counts.words[key] || 0 : 0
        if (page.source === "wrong")
            return page.counts.wrong || 0
        var books = page.counts.books || []
        for (var i = 0; i < books.length; i++) {
            if (books[i].id === page.source.slice(5))
                return books[i].count
        }
        return 0
    }

    function countNote(key) {
        return page.countWords(key) + " 个词"
    }

    // takeScope <key>: a scope was tapped; "" is the whole of 错词 or of a book.
    function takeScope(key) {
        var count = page.countWords(key)
        if (count === 0) {
            flash(page.source === "words" ? "这里还没有生词" : "这里还没有能听写的词")
            return
        }
        page.scope = key
        page.wordsInRound = count
        page.view = "setup"
    }

    // start: 开始听写. The round opens and the run page shows it.
    function start() {
        if (page.busy || page.wordsInRound === 0)
            return
        page.busy = true
        page.post("dict-open", {source: page.source, scope: page.scope, mode: page.mode, gap: page.gap}, function(status, data) {
            page.busy = false
            if (status === 200 && data && data.ok) {
                Round.sid = data.sid
                Round.fresh = true
                Round.frame = data
                Round.title = page.roundTitle(data)
                PenSettings.pageStack.push(Qt.resolvedUrl("DictationRunPage.qml"))
            } else {
                flash(data && data.error === "no_words" ? "这里没有能听写的词" : "没有开始，请再试一次")
            }
        })
    }

    // howLong: the words of the round and the time they will take.
    function howLong() {
        var seconds = page.wordsInRound * page.gap
        return page.wordsInRound + " 个词，" + (seconds < 60 ? "不到 1 分钟" : "大约 " + Math.ceil(seconds / 60) + " 分钟")
    }

    function goBack() {
        if (page.view === "sources") {
            PenSettings.pageStack.pop()
            return
        }
        page.view = page.view === "setup" ? "scope" : "sources"
    }

    Component.onCompleted: {
        page.post("dict-sync", null, function() {})
        page.refresh()
        watch.polls = 0
        watch.start()
    }

    // Shown again, after the run page: the counts are read again, and a round
    // that waits is the first thing to show.
    onVisibleChanged: {
        if (!visible)
            return
        if (Round.sid !== "" && page.view === "setup")
            page.view = "sources"
        page.refresh()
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
            text: page.view === "sources" ? "听写"
                 : page.view === "scope" ? (page.source === "words" ? "生词本 · 选范围" : page.sourceName)
                 : "怎么读"
            font.pixelSize: 16
            font.bold: true
            color: "#ffe9ad"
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

    // The line under the title, 13 px: not tappable.
    Text {
        visible: page.view === "sources"
        x: 8
        y: 44
        width: 304
        height: 14
        verticalAlignment: Text.AlignVCenter
        text: page.status
        font.pixelSize: 13
        color: "#8b94c8"
        elide: Text.ElideRight
    }

    // The sources: a row 304 by 48, 4 between. The window shows two rows whole,
    // and settles on a row when a finger lets go.
    ListView {
        visible: page.view === "sources"
        x: 8
        y: 60
        width: 304
        height: 104
        clip: true
        spacing: 4
        snapMode: ListView.SnapToItem
        boundsBehavior: Flickable.StopAtBounds
        model: page.rows
        // The last row ends 4 short of the next place, as every row does, so
        // that every place the list can settle on is a row's start.
        footer: Item { width: 1; height: 4 }

        delegate: Rectangle {
            width: 304
            height: 48
            radius: 8
            color: rowArea.pressed ? "#303a72" : "#161c44"
            border.width: 1
            border.color: modelData.key === "resume" ? "#ffd35e" : "#3f4882"

            Text {
                x: 8
                y: 5
                width: 288
                height: 22
                verticalAlignment: Text.AlignVCenter
                text: modelData.name
                font.pixelSize: 16
                font.bold: true
                color: modelData.dim ? "#777ea8" : "#fff7df"
                elide: Text.ElideRight
            }

            Text {
                x: 8
                y: 27
                width: 288
                height: 16
                verticalAlignment: Text.AlignVCenter
                text: modelData.line
                font.pixelSize: 12
                color: modelData.dim ? "#777ea8" : "#8b94c8"
                elide: Text.ElideRight
            }

            MouseArea {
                id: rowArea

                anchors.fill: parent
                enabled: !modelData.dim
                onClicked: page.pick(modelData)
            }
        }
    }

    // The scope of 生词本: five buttons.
    DictButton {
        id: todayButton
        visible: page.view === "scope" && page.source === "words"
        x: 8
        y: 52
        width: 96
        height: 44
        label: "当天"
        note: page.countNote("today")
        onClicked: page.takeScope("today")
    }

    DictButton {
        id: threeDayButton
        visible: page.view === "scope" && page.source === "words"
        x: 116
        y: 52
        width: 96
        height: 44
        label: "三天"
        note: page.countNote("3d")
        onClicked: page.takeScope("3d")
    }

    DictButton {
        id: sevenDayButton
        visible: page.view === "scope" && page.source === "words"
        x: 224
        y: 52
        width: 96
        height: 44
        label: "七天"
        note: page.countNote("7d")
        onClicked: page.takeScope("7d")
    }

    DictButton {
        id: random50Button
        visible: page.view === "scope" && page.source === "words"
        x: 8
        y: 104
        width: 150
        height: 44
        label: "随机 50"
        note: page.countNote("r50")
        onClicked: page.takeScope("r50")
    }

    DictButton {
        id: random100Button
        visible: page.view === "scope" && page.source === "words"
        x: 162
        y: 104
        width: 150
        height: 44
        label: "随机 100"
        note: page.countNote("r100")
        onClicked: page.takeScope("r100")
    }

    // 错词 and a book are dictated whole.
    DictButton {
        id: wholeButton
        visible: page.view === "scope" && page.source !== "words"
        x: 8
        y: 52
        width: 304
        height: 44
        label: "全部"
        note: page.countNote("")
        onClicked: page.takeScope("")
    }

    // How the pen reads, how fast, and the start.
    DictButton {
        id: englishButton
        visible: page.view === "setup"
        x: 8
        y: 52
        width: 64
        height: 44
        label: "听英文"
        picked: page.mode === "en"
        onClicked: page.mode = "en"
    }

    DictButton {
        id: chineseButton
        visible: page.view === "setup"
        x: 78
        y: 52
        width: 64
        height: 44
        label: "听中文"
        picked: page.mode === "zh"
        onClicked: page.mode = "zh"
    }

    DictButton {
        id: tenSecondButton
        visible: page.view === "setup"
        x: 154
        y: 52
        width: 48
        height: 44
        label: "10 秒"
        size: 14
        picked: page.gap === 10
        onClicked: page.gap = 10
    }

    DictButton {
        id: fifteenSecondButton
        visible: page.view === "setup"
        x: 208
        y: 52
        width: 48
        height: 44
        label: "15 秒"
        size: 14
        picked: page.gap === 15
        onClicked: page.gap = 15
    }

    DictButton {
        id: twentySecondButton
        visible: page.view === "setup"
        x: 262
        y: 52
        width: 48
        height: 44
        label: "20 秒"
        size: 14
        picked: page.gap === 20
        onClicked: page.gap = 20
    }

    DictButton {
        id: startButton
        visible: page.view === "setup"
        x: 8
        y: 104
        width: 304
        height: 44
        label: page.busy ? "正在开始…" : "开始听写"
        gold: true
        dim: page.busy || page.wordsInRound === 0
        onClicked: page.start()
    }

    Text {
        visible: page.view === "setup"
        x: 8
        y: 152
        width: 304
        height: 16
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        text: page.howLong()
        font.pixelSize: 13
        color: "#8b94c8"
    }

    Timer {
        id: noticeTimer
        interval: 3000
        onTriggered: page.notice = ""
    }

    // While a sync runs the counts are read again every two seconds until it is
    // done; three looks at least, so that one started with the page is seen.
    Timer {
        id: watch
        interval: 2000
        repeat: true
        property int polls: 0
        onTriggered: {
            polls += 1
            if ((polls >= 3 && !page.running) || polls > 30) {
                polls = 0
                stop()
                return
            }
            page.refresh()
        }
    }

    VolumeKeys {
        page: page
        onTapped: if (key === "down") page.goBack()
        onBack: page.goBack()
    }
}
