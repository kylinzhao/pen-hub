// VoicesPage.qml: 音色, the Chinese voice the pen speaks with. The voices stand
// four on a page, two on a row, in pages like the home's (the owner, 2026-12-16:
// “一共就四种音效吗”, of a page that showed four and said nothing of the six
// below a fold): a finger dragged along the tiles turns the page, and so does
// the pager at the foot, back, a diamond for each page and forward. A tap on a
// tile makes that voice the pen's and plays a sample of it (voices_once.sh
// voices-pick): the last one tapped is the one every Chinese answer, reading
// and translation is spoken in, at home and away, until another is tapped. The
// sample comes from the plan alone; with no network the choice is kept all the
// same and the line below says so. English, Japanese and French keep their
// own voices.
// A tap on a volume key moves to the next voice or back to the one before it,
// and does the same as a tap on its tile.
// One area takes every touch that reaches the tiles: a drag turns the page, a
// tap picks the tile under it (as the home does); no tile has an area of its
// own. The pager and the back key lie above it (z: 1) and take their own.
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"

import "SpellLook.js" as Look

Item {
    id: page

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    // Only the page shown is inside: the other ones are slid out of it.
    clip: true
    property bool slidePopEnabled: true
    property bool hideStockStatusBar: true

    readonly property var pal: Look.palette

    // Four tiles on a page, two on a row: each 148 by 44 in its place.
    readonly property int perPage: 4
    readonly property var slots: [[8, 32], [164, 32], [8, 80], [164, 80]]
    readonly property int tileWidth: 148
    readonly property int tileHeight: 44
    // The pager at the foot: its glyphs are the last twenty pixels; the thing a
    // finger touches is 44 high, from under the tiles down to the foot.
    readonly property int pagerY: 126
    readonly property int pagerHeight: 44

    // The voices offered, each {id, name, sex}; the page shown; the one in use
    // and the one last saved by the pen; what the line says; a sample being played.
    property var voices: []
    property int shown: 0
    readonly property int pageCount: Math.max(1, Math.ceil(page.voices.length / page.perPage))
    property string current: ""
    property string saved: ""
    property string note: "点一下试听并选中，左右滑看更多"
    property bool busy: false

    // Where a finger went down and how far it has carried the pages from their
    // place; and the tile under the finger, which lights while the finger rests on it.
    property real pressX: 0
    property real dragX: 0
    property bool dragging: false
    property int lit: -1

    function call(verb, body, onDone) {
        var xhr = new XMLHttpRequest()
        xhr.open("POST", "http://127.0.0.1:18791/" + verb, true)
        xhr.timeout = 40000
        xhr.onreadystatechange = function() {
            if (xhr.readyState !== XMLHttpRequest.DONE)
                return
            var data = null
            try {
                data = JSON.parse(xhr.responseText)
            } catch (e) {
                data = null
            }
            onDone(xhr.status, data)
        }
        xhr.ontimeout = function() {
            page.busy = false
            page.current = page.saved
            page.note = "等太久了，请再试一次"
        }
        xhr.send(body)
    }

    function goBack() {
        page.call("stop-tts", "", function() {})
        PenSettings.pageStack.pop()
    }

    function indexOf(id) {
        for (var i = 0; i < page.voices.length; i++) {
            if (page.voices[i].id === id)
                return i
        }
        return -1
    }

    // The line under a name: the sex, unless the name says it already.
    function tag(name, sex) {
        if (name.slice(-2) === "女声" || name.slice(-2) === "男声")
            return ""
        return sex === "男" ? "男声" : "女声"
    }

    // pick(id, name): the voice becomes the pen's and a sample of it is played.
    function pick(id, name) {
        if (page.busy)
            return
        page.busy = true
        page.current = id
        page.note = "正在试听：" + name
        page.call("voices-pick", id, function(status, data) {
            page.busy = false
            if (status === 200 && data && data.ok) {
                page.saved = id
                page.note = data.heard ? "正在用：" + name : "没网络，听不到试听，但已经选上"
            } else {
                page.current = page.saved
                page.note = "没有选上，请再试一次"
            }
        })
    }

    // by: 1 for the voice after the one in use, -1 for the one before. Its page
    // is brought into the window.
    function step(by) {
        if (page.busy || page.voices.length === 0)
            return
        var at = page.indexOf(page.current)
        // Nothing in use yet: on from the first, back from the last.
        if (at < 0)
            at = by > 0 ? -1 : 0
        at = (at + by + page.voices.length) % page.voices.length
        page.goTo(Math.floor(at / page.perPage))
        page.pick(page.voices[at].id, page.voices[at].name)
    }

    // The tile of the page shown that lies under a point, as an index into the
    // voices; -1 when none does.
    function tileAt(px, py) {
        var i, at, slot
        for (i = 0; i < page.perPage; i++) {
            at = page.shown * page.perPage + i
            if (at >= page.voices.length)
                break
            slot = page.slots[i]
            if (px >= slot[0] && px < slot[0] + page.tileWidth
                    && py >= slot[1] && py < slot[1] + page.tileHeight)
                return at
        }
        return -1
    }

    function press(px, py) {
        page.pressX = px
        page.dragX = 0
        page.dragging = false
        page.lit = page.tileAt(px, py)
    }

    // A finger that has moved 12 pixels along carries the pages with it. One that
    // drags past the first or the last page meets resistance, a third of its way.
    function move(px, py) {
        var dx = px - page.pressX
        if (!page.dragging && Math.abs(dx) < 12)
            return
        page.dragging = true
        page.lit = -1
        if ((page.shown === 0 && dx > 0) || (page.shown === page.pageCount - 1 && dx < 0))
            dx = dx / 3
        page.dragX = dx
    }

    // Let go: a drag of 40 pixels or more turns the page; anything else was a tap.
    function release(px, py) {
        var dx = px - page.pressX
        var at = page.lit
        page.lit = -1
        if (page.dragging) {
            page.dragging = false
            page.dragX = 0
            if (dx < -40 && page.shown < page.pageCount - 1)
                page.shown++
            else if (dx > 40 && page.shown > 0)
                page.shown--
            return
        }
        if (at >= 0)
            page.pick(page.voices[at].id, page.voices[at].name)
    }

    function cancel() {
        page.lit = -1
        page.dragging = false
        page.dragX = 0
    }

    function goTo(which) {
        page.shown = Math.max(0, Math.min(page.pageCount - 1, which))
    }

    Component.onCompleted: page.call("voices", "", function(status, data) {
        if (status === 200 && data && data.ok) {
            page.voices = data.voices
            page.current = data.current
            page.saved = data.current
        } else {
            page.note = "音色清单读不出来"
        }
    })

    // The ground, as the home's: midnight blue.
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

        // Above the area that takes a drag on the tiles, which is declared last
        // and reaches up to here: the lower part of this target lies over the
        // first tile, and a tap meant for 返回 must go back.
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
            anchors.verticalCenter: parent.verticalCenter
            text: "音色"
            font.pixelSize: 16
            font.bold: true
            color: "#ffe9ad"
        }

        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: 1
            color: "#38417a"
        }
    }

    // The pages side by side. One item moves, and only when the page is turned or
    // a finger carries it: nothing of the GPU is asked for at rest.
    Item {
        id: pages

        y: 0
        x: -page.shown * page.width + page.dragX
        width: page.width * page.pageCount
        height: page.height

        Behavior on x {
            // While a finger carries the pages they follow it at once.
            enabled: !page.dragging
            NumberAnimation {
                duration: 160
                easing.type: Easing.OutCubic
            }
        }

        Repeater {
            model: page.voices

            Rectangle {
                // Its page and its place on it.
                property int slot: index % page.perPage
                property bool chosen: page.current === modelData.id
                // The line under the name: nothing when the name says the sex itself.
                property string tag: page.tag(modelData.name, modelData.sex)
                x: Math.floor(index / page.perPage) * page.width + page.slots[slot][0]
                y: page.slots[slot][1]
                width: page.tileWidth
                height: page.tileHeight
                radius: 8
                color: chosen ? page.pal.hub : (page.lit === index ? "#303a72" : "#141a3c")
                border.width: 1
                border.color: chosen ? "#fff3c9" : "#5b659e"

                // The name alone stands in the middle of the tile.
                Text {
                    x: 8
                    y: tag === "" ? 11 : 2
                    width: parent.width - 16
                    height: tag === "" ? 22 : 21
                    verticalAlignment: Text.AlignVCenter
                    text: modelData.name
                    font.pixelSize: 16
                    font.bold: true
                    color: chosen ? "#1a1405" : page.pal.cream
                    elide: Text.ElideRight
                }

                Text {
                    x: 8
                    y: 23
                    width: parent.width - 16
                    height: 18
                    verticalAlignment: Text.AlignVCenter
                    text: tag
                    font.pixelSize: 14
                    color: chosen ? "#4a3a10" : page.pal.dim
                }
            }
        }
    }

    // The line under the tiles: what a tap does, the voice being played, the one
    // in use. It keeps clear of the two keys of the pager, which reach up to here.
    Text {
        x: 32
        y: 126
        width: 256
        height: 22
        verticalAlignment: Text.AlignVCenter
        text: page.note
        font.pixelSize: 14
        color: page.busy ? page.pal.hub : page.pal.dim
        wrapMode: Text.Wrap
    }

    // The pager at the foot, in the manner of the home's: back, the pages as
    // diamonds (the one shown is bright), forward. z lifts it above the area
    // that takes a drag on the tiles.
    Item {
        id: pager

        z: 1
        x: 0
        y: page.pagerY
        width: page.width
        height: page.pagerHeight

        // The chevron is small; the thing tapped is 44 high and 24 wide.
        Item {
            id: backKey

            x: 4
            y: 0
            width: 24
            height: 44

            Text {
                x: 0
                y: 24
                width: 24
                height: 20
                verticalAlignment: Text.AlignVCenter
                horizontalAlignment: Text.AlignHCenter
                text: "<"
                font.family: page.pal.digits
                font.pixelSize: 14
                color: backPager.pressed || page.shown === 0 ? page.pal.dim : page.pal.goldLight
            }

            MouseArea {
                id: backPager
                anchors.fill: parent
                enabled: page.shown > 0
                onClicked: page.goTo(page.shown - 1)
            }
        }

        Row {
            x: (parent.width - width) / 2
            y: 24
            height: 20
            spacing: 10

            Repeater {
                model: page.pageCount

                Item {
                    // The diamond is small; nothing is tapped here: it only says how many pages there are.
                    property int which: index
                    width: 10
                    height: 20

                    Rectangle {
                        anchors.centerIn: parent
                        width: 7
                        height: 7
                        rotation: 45
                        color: page.shown === which ? page.pal.goldLight : page.pal.dim
                    }
                }
            }
        }

        Item {
            id: forwardKey

            x: 292
            y: 0
            width: 24
            height: 44

            Text {
                x: 0
                y: 24
                width: 24
                height: 20
                verticalAlignment: Text.AlignVCenter
                horizontalAlignment: Text.AlignHCenter
                text: ">"
                font.family: page.pal.digits
                font.pixelSize: 14
                color: forwardPager.pressed || page.shown === page.pageCount - 1 ? page.pal.dim : page.pal.goldLight
            }

            MouseArea {
                id: forwardPager
                anchors.fill: parent
                enabled: page.shown < page.pageCount - 1
                onClicked: page.goTo(page.shown + 1)
            }
        }
    }

    // One area takes every touch that reaches the tiles: a drag turns the page,
    // a tap picks the tile under it. The pager lies above it (z: 1).
    MouseArea {
        x: 0
        y: 28
        width: 320
        height: 98
        onPressed: page.press(mouse.x, mouse.y)
        onPositionChanged: page.move(mouse.x, mouse.y)
        onReleased: page.release(mouse.x, mouse.y)
        onCanceled: page.cancel()
    }

    VolumeKeys {
        page: page
        onTapped: page.step(key === "down" ? 1 : -1)
        onBack: page.goBack()
    }
}
