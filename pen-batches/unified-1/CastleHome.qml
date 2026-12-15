// CastleHome.qml: the spell home screen of /oem/bin/dicpen.
// Two pages under one header. The first holds the nine tiles of the brief,
// each with its sigil: stock functions open on PenSettings.pageStack with no
// mode switch; 识图朗读, AI 聊天, 语音速记 and 朗读 open our own pages on the same
// stack. The second holds the four music plays of docs/research/plays/. A
// finger dragged along the tiles turns the page, and so does the pager in the
// header; a tap on a tile opens it.
//
// The art is one of three looks (SpellLook.js), drawn into
// pen-ui/assets/spells/<look>/ by scripts/build_spell_assets.py and shipped to
// /userdata/vibewand/assets/spells/<look>/. The header carries the way into the
// recorder, the pager, and the clock, the Wi-Fi mark and the battery.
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

    // The look the pen ships with; the other two stay as prototypes to choose from.
    property string look: "night"
    readonly property var pal: Look.palette(home.look)
    readonly property string art: "../assets/spells/" + home.look + "/"

    // key, label, x, y, w, h, fontSize, labelCenterY (relative to tile), actionKind, stockPageId
    readonly property var tiles: [
        ["dict",      "查词典",   0,   0,   130, 82, 17, 69, "stock", PenSettings.page_dictionary_main],
        ["translate", "对话翻译", 130, 0,   95,  82, 17, 69, "stock", PenSettings.page_dialogue_trans],
        ["capture",   "识图朗读", 225, 0,   95,  82, 17, 69, "page",  "CapturePage.qml"],
        ["chat",      "AI 聊天",  0,   82,  130, 44, 15, 33, "page",  "ChatPage.qml"],
        ["memo",      "语音速记", 130, 82,  95,  44, 15, 33, "page",  "MemoPage.qml"],
        ["read",      "朗读",     225, 82,  95,  44, 15, 33, "page",  "ReadaloudPage.qml"],
        ["words",     "生词本",   0,   126, 130, 44, 15, 33, "stock", PenSettings.page_new_words_book],
        ["history",   "历史记录", 130, 126, 95,  44, 15, 33, "stock", PenSettings.page_history],
        ["settings",  "设置",     225, 126, 95,  44, 15, 33, "stock", PenSettings.page_sys_settings]
    ]

    // The second page: the four music plays, each opened on the same stack, and
    // each with a back pill of its own that returns here.
    // page, label, line under the label, x, y, kind of sigil
    readonly property var plays: [
        ["TunerPage.qml",   "调音器",     "吉他·尤克里里·小提琴", 8,   34,  "tuner"],
        ["OctaveHome.qml",  "音乐工具箱", "节拍·和弦·练耳·音域", 162, 34,  "octave"],
        ["VoiceFxPage.qml", "变声魔法",   "十三个角色替你说话",       8,   102, "voicefx"],
        ["RadioPage.qml",   "城市电台",   "北京·上海·广州·深圳", 162, 102, "radio"]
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
            for (i = 0; i < home.plays.length; i++) {
                tile = home.plays[i]
                if (px >= tile[3] && px < tile[3] + 150 && py >= tile[4] && py < tile[4] + 64)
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
        for (i = 0; i < home.plays.length; i++) {
            if (home.plays[i][0] === key) {
                PenSettings.pageStack.push(Qt.resolvedUrl(home.plays[i][0]))
                return
            }
        }
    }

    Image {
        anchors.fill: parent
        source: Qt.resolvedUrl(home.art + "bg.png")
        // The ground is the look's: a new look must not show the last one's sky.
        cache: false
    }

    // The header, over the rule the ground draws at y 17.
    // The way into the recorder: a seal with its name. It is declared before the
    // area that takes a drag on the tiles, and a later sibling would take the
    // tap first: z lifts it.
    Item {
        z: 1
        x: 6
        y: 0
        width: 44
        height: 18

        Image {
            x: 0
            y: 2
            width: 14
            height: 14
            source: Qt.resolvedUrl(home.art + "sigil-recorder.png")
        }

        Text {
            x: 19
            anchors.verticalCenter: parent.verticalCenter
            text: "录音"
            font.family: home.pal.sans
            font.pixelSize: 11
            font.letterSpacing: 1
            color: recorderArea.pressed ? home.pal.lit : home.pal.label
        }

        MouseArea {
            id: recorderArea
            anchors.fill: parent
            onClicked: PenSettings.pageStack.push(Qt.resolvedUrl("RecorderPage.qml"))
        }
    }

    // The pager in the middle of the header: back, the pages as diamonds (the
    // one shown is bright, and a tap on a diamond shows it), forward. z lifts it
    // above the area that takes a drag on the tiles.
    Row {
        z: 1
        anchors.horizontalCenter: parent.horizontalCenter
        y: 1
        height: 16
        spacing: 6

        // The chevrons are small; the thing tapped is the whole strip they sit in.
        Item {
            width: 10
            height: 16

            Text {
                anchors.fill: parent
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                text: "<"
                font.family: home.pal.sans
                font.pixelSize: 12
                color: backArea.pressed || home.page === 0 ? home.pal.dim : home.pal.label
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
                width: 10
                height: 16

                Rectangle {
                    anchors.centerIn: parent
                    width: 6
                    height: 6
                    rotation: 45
                    color: home.page === which ? home.pal.lit : home.pal.dim
                }

                MouseArea {
                    anchors.fill: parent
                    onClicked: home.goTo(which)
                }
            }
        }

        Item {
            width: 10
            height: 16

            Text {
                anchors.fill: parent
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                text: ">"
                font.family: home.pal.sans
                font.pixelSize: 12
                color: forwardArea.pressed || home.page === home.pageCount - 1 ? home.pal.dim : home.pal.label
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
        anchors.top: parent.top
        anchors.topMargin: 1
        anchors.right: parent.right
        anchors.rightMargin: 8
        spacing: 5

        Text {
            text: globalManager.curTime
            font.family: home.pal.digits
            font.pixelSize: 12
            color: home.pal.label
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
            font.pixelSize: 12
            color: globalManager.batPercent <= 20 ? home.pal.low : home.pal.label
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
                pal: home.pal
                look: home.look
                lit: home.lit === tile[0]
                x: tile[2]
                y: tile[3]
                width: tile[4]
                height: tile[5]
            }
        }

        // The second page: the four plays, in cards.
        Repeater {
            model: home.plays

            SpellCard {
                play: modelData
                pal: home.pal
                look: home.look
                lit: home.lit === play[0]
                x: home.width + play[3]
                y: play[4]
                width: 150
                height: 64
            }
        }
    }

    // One area takes every touch that reaches the tiles: a drag turns the page,
    // a tap opens the tile under it. The pager, the recorder and the status
    // strip lie above it (z: 1) and take their own.
    MouseArea {
        anchors.fill: parent
        onPressed: home.press(mouse.x, mouse.y)
        onPositionChanged: home.move(mouse.x, mouse.y)
        onReleased: home.release(mouse.x, mouse.y)
        onCanceled: home.cancel()
    }
}
