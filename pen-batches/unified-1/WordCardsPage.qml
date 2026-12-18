// WordCardsPage.qml: 单词自测卡 inside /oem/bin/dicpen (docs/research/plays/games.md 9).
// The pen says an English word of a word book the child chose; the child says or writes
// what it means; a tap of a key shows and says the Chinese; then 音量加 is 会了 and
// 音量减 is 没记住, and a 没记住 word comes back in the same round. The books are the
// parent's word books of 听写 (dict-sources); their words come read only, fifty at a
// time (cards-book). Outside a round a tap of 音量加 is the next row and of 音量减 the
// previous, a hold of either key begins the framed row, and both held or 返回 goes back.
// A round is twenty words at most, in another order each time. The screen stays lit
// while a round runs and nothing runs at rest.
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

    // "menu" (the word books), "ask" (the word is said), "grade" (the Chinese is shown
    // and a key grades it), "done"
    property string view: "menu"
    property var items: []
    property int framed: 0
    readonly property var window: Voice.menu(page.framed, page.items.length)

    property var books: []
    property int book: -1
    property var words: []
    property var queue: []
    property var marks: ({})
    // How many words have been graded: a map changed in place tells no binding, this does.
    property int marked: 0
    property var card: ({text: "", zh: ""})
    // A key counts only once the answer has been on screen a moment: the press that
    // showed it must not grade it too.
    property bool armed: false
    property string notice: ""
    property var held: ({down: false, up: false})
    property bool lit: false

    readonly property int roundSize: 20

    Component.onCompleted: page.loadBooks()

    function headerTitle() {
        if (page.notice !== "")
            return page.notice
        if (page.view === "menu")
            return "单词自测卡"
        return "单词卡 · " + (page.book >= 0 && page.books[page.book] ? page.books[page.book].name : "")
    }

    function headerRight() {
        var graded = page.marked
        if (page.view === "menu" || page.view === "done")
            return page.window.place
        var done = 0
        for (var text in page.marks)
            done += 1
        return done + " / " + (done + page.queue.length)
    }

    // ---- what the menu shows

    function showMenu() {
        page.view = "menu"
        page.items = page.books.length > 0
                ? page.books.map(function(b) { return {name: b.name, note: b.count + " 个词"} })
                : [{name: "还没有词书", note: "请家长在后台导入"}]
        // The book just played stays framed.
        page.framed = Math.max(0, Math.min(page.book >= 0 ? page.book : page.framed, page.items.length - 1))
    }

    function loadBooks() {
        Kit.post("dict-sources", "", function(status, data) {
            if (status === 200 && data && data.ok && data.books)
                page.books = data.books
            else
                page.books = []
            page.showMenu()
        })
    }

    function choose(row) {
        if (page.view === "menu") {
            if (page.books.length === 0)
                return
            page.book = row
            loadWords(page.books[row].id, 0, [])
        } else if (page.view === "done") {
            if (row === 0 && page.missed().length > 0)
                begin(page.missed(), true)
            else if (row === 0)
                loadWords(page.books[page.book].id, 0, [])
            else
                showMenu()
        }
    }

    // loadWords <id> <at> <so far>: a book's words, a page at a time until the helper
    // says there is no next page.
    function loadWords(id, at, far) {
        Kit.post("cards-book", JSON.stringify({id: id, at: at}), function(status, data) {
            if (status !== 200 || !data || !data.ok) {
                flash("词书没有读到，请再试一次")
                return
            }
            var all = far.concat(data.words)
            if (data.next !== null && data.next !== undefined) {
                loadWords(id, data.next, all)
                return
            }
            if (all.length === 0) {
                flash("这本词书里没有能读的词")
                return
            }
            page.words = all
            begin(all, false)
        })
    }

    // ---- the round

    // begin <words> <in order>: a round of twenty words at most, in another order each
    // time; the missed ones come back in their order.
    function begin(words, inOrder) {
        page.queue = inOrder ? words.slice() : Voice.shuffle(words).slice(0, page.roundSize)
        page.marks = ({})
        page.marked = 0
        page.framed = 0
        next()
    }

    // next: the card in front of the queue is asked.
    function next() {
        if (page.queue.length === 0) {
            finish()
            return
        }
        page.card = page.queue[0]
        page.view = "ask"
        page.armed = false
        setLit(true)
        say(page.card.text, "en-US")
    }

    // reveal: the Chinese is shown and said; then a key grades the word.
    function reveal() {
        if (page.view !== "ask")
            return
        page.view = "grade"
        page.armed = false
        arm.restart()
        if (page.card.zh !== "")
            say(page.card.zh, "zh-CN")
        else
            ttsManager.stop()
    }

    // grade <ok>: 会了 or 没记住; a 没记住 word goes to the end of the queue once.
    function grade(ok) {
        if (page.view !== "grade" || !page.armed)
            return
        var card = page.queue.shift()
        page.marks[card.text] = ok
        if (!ok && !card.again) {
            card.again = true
            page.queue.push(card)
        }
        page.marked += 1
        next()
    }

    // missed: the words whose last mark is 没记住, in the order they were marked
    function missed() {
        page.marked
        var out = []
        for (var i = 0; i < page.words.length; i++)
            if (page.marks[page.words[i].text] === false)
                out.push(page.words[i])
        return out
    }

    function finish() {
        var missed = page.missed()
        page.view = "done"
        page.items = missed.length > 0
                ? [{name: "没记住的再来一遍", note: missed.length + " 个词"}, {name: "回到词书", note: ""}]
                : [{name: "再来一轮", note: "还是这本书"}, {name: "回到词书", note: ""}]
        page.framed = 0
        setLit(false)
        say(page.scoreLine(), "zh-CN")
    }

    function scoreLine() {
        page.marked
        var good = 0
        var bad = 0
        for (var i = 0; i < page.words.length; i++) {
            if (page.marks[page.words[i].text] === true)
                good += 1
            else if (page.marks[page.words[i].text] === false)
                bad += 1
        }
        return "会了 " + good + " 个，没记住 " + bad + " 个"
    }

    // missedLine: the words to look at again, as one line
    function missedLine() {
        page.marked
        var missed = page.missed()
        var out = []
        for (var i = 0; i < missed.length; i++)
            out.push(missed[i].text)
        return out.length > 0 ? "没记住：" + out.join("、") : "全都记住了"
    }

    // ---- the keys

    function keyTapped(key) {
        if (page.view === "menu" || page.view === "done")
            page.framed = Voice.step(page.framed, key === "up" ? 1 : -1, page.items.length)
        else if (page.view === "ask")
            reveal()
        else if (page.view === "grade")
            grade(key === "up")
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
            reveal()
        else if (page.view === "grade")
            grade(key === "up")
    }

    function keyReleased(key) {
        page.held[key] = false
    }

    function goBack() {
        if (page.view === "menu") {
            PenSettings.pageStack.pop()
            return
        }
        arm.stop()
        ttsManager.stop()
        setLit(false)
        showMenu()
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


    // ---- the end of a round: the score, then two rows (再练一遍, 回到词书), and the words
    // to look at again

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

    Text {
        visible: page.view === "done"
        x: 8
        y: 152
        width: 304
        height: 16
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        text: page.missedLine()
        font.pixelSize: 14
        color: "#8b94c8"
        elide: Text.ElideRight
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


    // ---- a word is said; a tap shows what it means

    Item {
        visible: page.view === "ask"

        Text {
            x: 8
            y: 52
            width: 304
            height: 64
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: page.card.text
            color: "#fff7df"
            font.pixelSize: 40
            font.bold: true
            fontSizeMode: Text.Fit
            minimumPixelSize: 22
        }

        Text {
            x: 8
            y: 146
            width: 304
            height: 20
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: "它是什么意思？轻按一下看答案"
            font.pixelSize: 14
            color: "#8b94c8"
            elide: Text.ElideRight
        }
    }

    // ---- the meaning is shown, and a key grades the word

    Item {
        visible: page.view === "grade"

        Text {
            x: 8
            y: 30
            width: 304
            height: 32
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: page.card.text
            font.pixelSize: 22
            font.bold: true
            color: "#fff7df"
            elide: Text.ElideRight
        }

        Text {
            x: 8
            y: 66
            width: 304
            height: 52
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: page.card.zh !== "" ? page.card.zh : "（没有释义）"
            font.pixelSize: 30
            font.bold: true
            color: page.card.zh !== "" ? "#ffd35e" : "#8b94c8"
            fontSizeMode: Text.Fit
            minimumPixelSize: 18
        }

        // The two keys and what each says.
        Rectangle {
            x: 8
            y: 122
            width: 148
            height: 44
            radius: 22
            color: "#1f2756"
            border.color: "#43d98a"
            border.width: 1

            Text {
                anchors.fill: parent
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                text: "音量加 会了"
                font.pixelSize: 16
                font.bold: true
                color: "#43d98a"
            }

            MouseArea {
                anchors.fill: parent
                onClicked: page.grade(true)
            }
        }

        Rectangle {
            x: 164
            y: 122
            width: 148
            height: 44
            radius: 22
            color: "#1f2756"
            border.color: "#3f4882"
            border.width: 1

            Text {
                anchors.fill: parent
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                text: "音量减 没记住"
                font.pixelSize: 16
                font.bold: true
                color: "#ffe9ad"
            }

            MouseArea {
                anchors.fill: parent
                onClicked: page.grade(false)
            }
        }
    }

    // How long the answer is shown before a press grades it.
    Timer {
        id: arm

        interval: 500
        onTriggered: page.armed = true
    }

    Timer {
        id: noticeTimer

        interval: 3000
        onTriggered: page.notice = ""
    }


    Component.onDestruction: {
        arm.stop()
        noticeTimer.stop()
        ttsManager.stop()
        setLit(false)
    }

    VolumeKeys {
        page: page
        onTapped: page.keyTapped(key)
        onTalkPressed: page.keyHeld(key)
        onTalkReleased: page.keyReleased(key)
        onBack: page.goBack()
    }
}

