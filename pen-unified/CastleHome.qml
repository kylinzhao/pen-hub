// CastleHome.qml: the spell home screen of /oem/bin/dicpen.
// Two pages under one header. The first holds the nine tiles of the brief,
// each with its sigil: stock functions open on PenSettings.pageStack with no
// mode switch; 识图朗读, AI 聊天, 语音速记 and 朗读 open our own pages on the same
// stack. The second holds five cards: the recorder first, then the four music
// plays of docs/research/plays/, each opened on the same stack. Every function
// is a tile or a card the size of the others (AGENTS.md, Product rules). A
// finger dragged along the tiles turns the page, and so does the pager in the
// header; a tap on a tile opens it.
//
// The screen is a gilded object on midnight blue (SpellLook.js): its art is
// drawn by scripts/build_home_art.py into pen-ui/assets/home/, shipped to
// /userdata/vibewand/assets/home/. The header carries the pager, the clock, the
// Wi-Fi mark and the battery.
//
// The melody: when the home first stands (at boot, and at every later start of
// the app) it plays the opening of Hedwig's Theme once, pen-ui/assets/boot-chime.mp3,
// and anything opened from the home silences it. The factory app plays its
// silence.mp3 as it starts, six seconds before the home appears, so the pen's
// sound is free by then. At volume zero nothing is heard, as nothing else is.
import QtMultimedia 5.9
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/components"
import "qrc:/sogou/qmls/settings"
import "qrc:/sogou/qmls/translator"

import "SpellLook.js" as Look

Item {
    id: home

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    // Only the page shown is inside the home: the other one is slid out of it.
    clip: true
    property bool slidePopEnabled: false
    property bool hideStockStatusBar: true
    // globalManager.netAvailable only checks tr.teemo.cn (which points at home 203),
    // so away from home on a phone hotspot it stays false even when Wi-Fi is online.
    readonly property bool wifiConnected: (wifiManager.connectSsid !== "") || globalManager.netAvailable

    readonly property var pal: Look.palette
    readonly property string art: "../assets/home/"

    // key, label, x, y, w, h, fontSize, labelCenterY (relative to tile), actionKind, stockPageId
    readonly property var tiles: [
        ["dict",      "查词典",   0,   0,   130, 82, 17, 69, "stock", PenSettings.page_dictionary_main],
        ["translate", "对话翻译", 130, 0,   95,  82, 17, 69, "stock", PenSettings.page_dialogue_trans],
        ["capture",   "识图朗读", 225, 0,   95,  82, 17, 69, "page",  "CapturePage.qml"],
        ["chat",      "AI 聊天",  0,   82,  130, 44, 16, 33, "page",  "ChatPage.qml"],
        ["memo",      "语音速记", 130, 82,  95,  44, 16, 33, "page",  "MemoPage.qml"],
        ["read",      "朗读",     225, 82,  95,  44, 16, 33, "page",  "ReadaloudPage.qml"],
        ["words",     "生词本",   0,   126, 130, 44, 16, 33, "stock", PenSettings.page_new_words_book],
        ["history",   "历史记录", 130, 126, 95,  44, 16, 33, "stock", PenSettings.page_history],
        ["settings",  "设置",     225, 126, 95,  44, 16, 33, "stock", PenSettings.page_sys_settings]
    ]

    // The second page: five cards, the recorder first, then the four music
    // plays, each opened on the same stack, and each with a back pill of its
    // own that returns here. Three narrow cards stand over two wide ones: at
    // the height of a tile the screen has no room for five of one width, and
    // a card is never made smaller than the smallest tile, 95×44. A narrow
    // card has no room for a line under its name.
    // page, label, line under the label, x, y, w, h, kind of sigil, size of the label
    readonly property var cards: [
        ["RecorderPage.qml", "录音",       "",           8,   34,  98,  64, "record",    20],
        ["TunerPage.qml",    "调音器",     "",           111, 34,  98,  64, "tuner",    17],
        ["OctaveHome.qml",   "音乐工具箱", "",           214, 34,  98,  64, "octave",   16],
        ["VoiceFxPage.qml",  "变声魔法",   "十三种嗓音", 8,   102, 150, 64, "voicefx",  17],
        ["RadioPage.qml",    "城市电台",   "四座城市",   162, 102, 150, 64, "radio",    17]
    ]

    // The page shown; where a finger went down and how far it has carried the
    // pages from their place; and the tile under the finger, which lights while
    // the finger rests on it.
    readonly property int pageCount: 2
    property int page: 0
    property real pressX: 0
    property real dragX: 0
    property bool dragging: false
    property string lit: ""

    // The tile of the page shown that lies under a point of the home, "" when none does.
    function tileAt(px, py) {
        var i, tile
        if (home.page === 0) {
            for (i = 0; i < home.tiles.length; i++) {
                tile = home.tiles[i]
                if (px >= tile[2] && px < tile[2] + tile[4] && py >= tile[3] && py < tile[3] + tile[5])
                    return tile[0]
            }
        } else {
            for (i = 0; i < home.cards.length; i++) {
                tile = home.cards[i]
                if (px >= tile[3] && px < tile[3] + tile[5] && py >= tile[4] && py < tile[4] + tile[6])
                    return tile[0]
            }
        }
        return ""
    }

    function press(px, py) {
        home.pressX = px
        home.dragX = 0
        home.dragging = false
        home.lit = home.tileAt(px, py)
    }

    // A finger that has moved 12 pixels along carries the pages with it. One that
    // drags past the first or the last page meets resistance, a third of its way.
    function move(px, py) {
        var dx = px - home.pressX
        if (!home.dragging && Math.abs(dx) < 12)
            return
        home.dragging = true
        home.lit = ""
        if ((home.page === 0 && dx > 0) || (home.page === home.pageCount - 1 && dx < 0))
            dx = dx / 3
        home.dragX = dx
    }

    // Let go: a drag of 40 pixels or more turns the page; anything else was a tap.
    function release(px, py) {
        var dx = px - home.pressX
        var key = home.lit
        home.lit = ""
        if (home.dragging) {
            home.dragging = false
            home.dragX = 0
            if (dx < -40 && home.page < home.pageCount - 1)
                home.page++
            else if (dx > 40 && home.page > 0)
                home.page--
            return
        }
        if (key !== "")
            home.open(key)
    }

    function cancel() {
        home.lit = ""
        home.dragging = false
        home.dragX = 0
    }

    function goTo(which) {
        home.page = Math.max(0, Math.min(home.pageCount - 1, which))
    }

    function open(key) {
        var i, tile
        chime.stop()
        for (i = 0; i < home.tiles.length; i++) {
            tile = home.tiles[i]
            if (tile[0] === key) {
                if (tile[8] === "stock") {
                    PenSettings.pageStack.pushPage(tile[9])
                } else {
                    PenSettings.pageStack.push(Qt.resolvedUrl(tile[9]))
                }
                return
            }
        }
        for (i = 0; i < home.cards.length; i++) {
            if (home.cards[i][0] === key) {
                PenSettings.pageStack.push(Qt.resolvedUrl(home.cards[i][0]))
                return
            }
        }
    }

    // The ground: midnight blue, lighter at the top; the frame and its stars over it.
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop {
                position: 0
                color: "#1a2350"
            }
            GradientStop {
                position: 1
                color: "#0a0e24"
            }
        }
    }

    // A soft light from the top middle: drawn a quarter of the size and stretched.
    Image {
        anchors.fill: parent
        smooth: true
        source: Qt.resolvedUrl(home.art + "light.png")
    }

    Image {
        anchors.fill: parent
        source: Qt.resolvedUrl(home.art + "frame.png")
    }

    Audio {
        id: chime
        source: Qt.resolvedUrl("../assets/boot-chime.mp3")
    }

    Component.onCompleted: chime.play()

    // The pager in the middle of the header: back, the pages as diamonds (the
    // one shown is bright, and a tap on a diamond shows it), forward. The strip
    // is eighteen pixels high, so the buttons are made wide, 24 and not 12. z
    // lifts it above the area that takes a drag on the tiles.
    Row {
        z: 1
        anchors.horizontalCenter: parent.horizontalCenter
        y: 3
        height: 15
        spacing: 2

        // The chevron is small; the thing tapped is the whole strip it sits in.
        Item {
            width: 24
            height: 16

            Text {
                anchors.fill: parent
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                text: "<"
                font.family: home.pal.digits
                font.pixelSize: 14
                color: backArea.pressed || home.page === 0 ? home.pal.dim : home.pal.goldLight
            }

            MouseArea {
                id: backArea
                anchors.fill: parent
                enabled: home.page > 0
                onClicked: home.goTo(home.page - 1)
            }
        }

        Repeater {
            model: home.pageCount

            Item {
                // The diamond is small; the thing tapped is this taller strip around it.
                property int which: index
                width: 16
                height: 16

                Rectangle {
                    anchors.centerIn: parent
                    width: 7
                    height: 7
                    rotation: 45
                    color: home.page === which ? home.pal.goldLight : home.pal.dim
                }

                MouseArea {
                    anchors.fill: parent
                    onClicked: home.goTo(which)
                }
            }
        }

        Item {
            width: 24
            height: 16

            Text {
                anchors.fill: parent
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                text: ">"
                font.family: home.pal.digits
                font.pixelSize: 14
                color: forwardArea.pressed || home.page === home.pageCount - 1 ? home.pal.dim : home.pal.goldLight
            }

            MouseArea {
                id: forwardArea
                anchors.fill: parent
                enabled: home.page < home.pageCount - 1
                onClicked: home.goTo(home.page + 1)
            }
        }
    }

    // The clock, the Wi-Fi mark and the battery, at the right of the header.
    Row {
        z: 1
        // Clear of the scroll in the corner of the frame, which reaches 19 pixels in.
        anchors.top: parent.top
        anchors.topMargin: 4
        anchors.right: parent.right
        anchors.rightMargin: 27
        spacing: 5

        Text {
            text: globalManager.curTime
            font.family: home.pal.digits
            font.pixelSize: 13
            font.letterSpacing: 1
            color: home.pal.cream
            anchors.verticalCenter: parent.verticalCenter
        }

        Item {
            width: 15
            height: 16
            anchors.verticalCenter: parent.verticalCenter

            Image {
                x: 1
                y: 1
                width: 14
                height: 14
                source: Qt.resolvedUrl(home.art + "sigil-wifi.png")
                opacity: home.wifiConnected ? 1.0 : 0.35
            }

            Rectangle {
                width: 4
                height: 4
                radius: 2
                x: 11
                y: 10
                color: globalManager.netAvailable ? home.pal.hub : home.pal.away
                visible: home.wifiConnected
            }
        }

        Item {
            width: 17
            height: 16
            anchors.verticalCenter: parent.verticalCenter

            Rectangle {
                x: 0
                y: 3.5
                width: 15
                height: 9
                radius: 2
                color: "transparent"
                border.color: home.pal.line
                border.width: 1

                Rectangle {
                    x: 2
                    y: 2
                    height: 5
                    width: Math.max(1, Math.round(10 * Math.min(100, Math.max(0, globalManager.batPercent)) / 100))
                    radius: 1
                    color: globalManager.batPercent <= 20 ? home.pal.low : home.pal.line
                }
            }

            Rectangle {
                x: 15
                y: 6.5
                width: 2
                height: 3
                radius: 1
                color: home.pal.line
            }
        }

        Text {
            text: globalManager.batPercent + "%"
            font.family: home.pal.digits
            font.pixelSize: 13
            font.letterSpacing: 1
            color: globalManager.batPercent <= 20 ? home.pal.low : home.pal.cream
            anchors.verticalCenter: parent.verticalCenter
        }
    }

    // The two pages side by side. One item moves, and only when a page is turned
    // or a finger carries it: nothing of the GPU is asked for at rest.
    Item {
        id: pages
        y: 0
        x: -home.page * home.width + home.dragX
        width: home.width * home.pageCount
        height: home.height

        Behavior on x {
            // While a finger carries the pages they follow it at once.
            enabled: !home.dragging
            NumberAnimation {
                duration: 160
                easing.type: Easing.OutCubic
            }
        }

        // The first page: the nine tiles, each with its sigil.
        Repeater {
            model: home.tiles

            SpellTile {
                tile: modelData
                lit: home.lit === tile[0]
                x: tile[2]
                y: tile[3]
                width: tile[4]
                height: tile[5]
            }
        }

        // The second page: the recorder and the four plays, in cards.
        Repeater {
            model: home.cards

            SpellCard {
                card: modelData
                lit: home.lit === card[0]
                x: home.width + card[3]
                y: card[4]
                width: card[5]
                height: card[6]
            }
        }
    }

    // One area takes every touch that reaches the tiles: a drag turns the page,
    // a tap opens the tile under it. The pager and the status strip lie above it
    // (z: 1) and take their own.
    MouseArea {
        anchors.fill: parent
        onPressed: home.press(mouse.x, mouse.y)
        onPositionChanged: home.move(mouse.x, mouse.y)
        onReleased: home.release(mouse.x, mouse.y)
        onCanceled: home.cancel()
    }
}
