// CastleHome.qml: V2 城堡夜景 as the native home screen of /oem/bin/dicpen.
// Two pages under one status strip. The first holds the castle's nine tiles:
// stock functions open on PenSettings.pageStack with no mode switch; 识图朗读,
// AI 聊天, 语音速记 and 朗读 open our own pages on the same stack. The second
// holds five cards: the recorder first, then the four music plays of
// docs/research/plays/, each opened on the same stack. Every function is a tile
// or a card the size of the others (AGENTS.md, Product rules): a child taps
// this screen with a finger, and the recorder's 34×15 pill was rejected on
// 2026-12-15. A finger dragged along the tiles turns the page, and so does the
// pager at the top; a tap on a tile opens it.
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/components"
import "qrc:/sogou/qmls/settings"
import "qrc:/sogou/qmls/translator"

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

    // key, label, x, y, w, h, fontSize, labelCenterY (relative to tile), actionKind, stockPageId
    readonly property var tiles: [
        ["dict",      "查词典",   0,   0,   130, 82, 20, 24, "stock", PenSettings.page_dictionary_main],
        ["translate", "对话翻译", 130, 0,   95,  82, 16, 71, "stock", PenSettings.page_dialogue_trans],
        ["capture",   "识图朗读", 225, 0,   95,  82, 16, 71, "page",  "CapturePage.qml"],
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
    // a card is never made smaller than the smallest tile, 95×44.
    // page, label, line under the label, x, y, w, h, kind of icon, size of the label
    readonly property var cards: [
        ["RecorderPage.qml", "录音",     "",                          8,   34,  98,  64, "record", 20],
        ["TunerPage.qml",    "调音器",   "",                          111, 34,  98,  64, "needle", 17],
        ["OctaveHome.qml",   "音乐工具箱", "",                         214, 34,  98,  64, "dots",   16],
        ["VoiceFxPage.qml",  "变声魔法", "十三个角色替你说话",        8,   102, 150, 64, "rings",  17],
        ["RadioPage.qml",    "城市电台", "北京 · 上海 · 广州 · 深圳", 162, 102, 150, 64, "tower",  17]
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

    Image {
        anchors.fill: parent
        source: Qt.resolvedUrl("../assets/castle-bg.png")
    }

    // Transparent moonlit status strip at top-right (replaces the opaque stock bar on home).
    Row {
        id: statusStrip
        anchors.top: parent.top
        anchors.topMargin: 2
        anchors.right: parent.right
        anchors.rightMargin: 4
        spacing: 4

        Text {
            text: globalManager.curTime
            font.pixelSize: 11
            font.bold: true
            color: "#dfe3ff"
            style: Text.Outline
            styleColor: "#0a0d22"
            anchors.verticalCenter: parent.verticalCenter
        }

        Item {
            width: 15
            height: 13
            anchors.verticalCenter: parent.verticalCenter

            Image {
                anchors.fill: parent
                source: Qt.resolvedUrl("../assets/wifi.png")
                opacity: home.wifiConnected ? 1.0 : 0.35
            }

            Rectangle {
                width: 4
                height: 4
                radius: 2
                x: 11
                y: 9
                color: globalManager.netAvailable ? "#ffd35e" : "#7ec8ff"
                visible: home.wifiConnected
            }
        }

        Item {
            width: 16
            height: 9
            anchors.verticalCenter: parent.verticalCenter

            Rectangle {
                x: 0
                y: 0
                width: 14
                height: 9
                radius: 2
                color: "transparent"
                border.color: "#dfe3ff"
                border.width: 1

                Rectangle {
                    x: 2
                    y: 2
                    height: 5
                    width: Math.max(1, Math.round(10 * Math.min(100, Math.max(0, globalManager.batPercent)) / 100))
                    radius: 1
                    color: globalManager.batPercent <= 20 ? "#ff6b6b" : "#dfe3ff"
                }
            }

            Rectangle {
                x: 14
                y: 3
                width: 2
                height: 3
                radius: 1
                color: "#dfe3ff"
            }
        }

        Text {
            text: globalManager.batPercent + "%"
            font.pixelSize: 11
            font.bold: true
            color: "#dfe3ff"
            style: Text.Outline
            styleColor: "#0a0d22"
            anchors.verticalCenter: parent.verticalCenter
        }
    }

    // The pager at the top: back, the pages as dots (the one shown is golden,
    // and a tap on a dot shows it), forward. z lifts it above the area that
    // takes a drag on the tiles.
    Row {
        z: 1
        // In the free part of the top strip, right of the 查词典 label and left
        // of the moon and the clock, as wide as that leaves it: the strip is
        // fifteen pixels high above the label, so the buttons were made wide,
        // 24 and not 16.
        x: 106
        y: 3
        height: 15
        spacing: 3

        Rectangle {
            width: 24
            height: 15
            radius: 8
            color: backArea.pressed ? "#303a72" : "#1a214a"
            border.color: "#5b659e"
            border.width: 1
            opacity: home.page > 0 ? 1 : 0.45

            Text {
                anchors.centerIn: parent
                text: "<"
                font.pixelSize: 14
                font.bold: true
                color: "#ffe9ad"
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
                // The dot is small; the thing tapped is this taller strip around it.
                property int which: index
                width: 16
                height: 15

                Rectangle {
                    anchors.centerIn: parent
                    width: 8
                    height: 8
                    radius: 4
                    color: home.page === which ? "#ffd35e" : "#5b659e"
                }

                MouseArea {
                    anchors.fill: parent
                    onClicked: home.goTo(which)
                }
            }
        }

        Rectangle {
            width: 24
            height: 15
            radius: 8
            color: forwardArea.pressed ? "#303a72" : "#1a214a"
            border.color: "#5b659e"
            border.width: 1
            opacity: home.page < home.pageCount - 1 ? 1 : 0.45

            Text {
                anchors.centerIn: parent
                text: ">"
                font.pixelSize: 14
                font.bold: true
                color: "#ffe9ad"
            }

            MouseArea {
                id: forwardArea
                anchors.fill: parent
                enabled: home.page < home.pageCount - 1
                onClicked: home.goTo(home.page + 1)
            }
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

        // The first page: the castle's tiles.
        Repeater {
            model: home.tiles

            Item {
                readonly property var tile: modelData
                x: tile[2]
                y: tile[3]
                width: tile[4]
                height: tile[5]

                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 1
                    radius: 6
                    color: "#ffe9ad"
                    opacity: 0.22
                    visible: home.lit === tile[0]
                    border.color: "#ffe9ad"
                    border.width: 1
                }

                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: Math.round(tile[7] - height / 2)
                    text: tile[1]
                    font.pixelSize: tile[6]
                    font.bold: true
                    color: "#ffe9ad"
                    style: Text.Outline
                    styleColor: "#0a0d22"
                }
            }
        }

        // The second page: the recorder and the four plays, in cards.
        Repeater {
            model: home.cards

            Item {
                readonly property var card: modelData
                // A narrow card, under 120 wide, has no room beside its icon:
                // the icon stands over the label, and there is no line under it.
                readonly property bool narrow: card[5] < 120
                x: home.width + card[3]
                y: card[4]
                width: card[5]
                height: card[6]

                Rectangle {
                    anchors.fill: parent
                    radius: 8
                    color: home.lit === card[0] ? "#1f2756" : "#111638"
                    border.color: home.lit === card[0] ? "#ffd35e" : "#3f4882"
                    border.width: 1
                    opacity: 0.82
                }

                // Original little icons from basic shapes: no art is copied.
                Item {
                    id: icon
                    x: narrow ? Math.round((card[5] - 34) / 2) : 10
                    y: narrow ? 5 : 14
                    width: 34
                    height: 36

                    // recorder: a red disc, the sign of a recording
                    Rectangle {
                        visible: card[7] === "record"
                        x: 3
                        y: 4
                        width: 28
                        height: 28
                        radius: 14
                        color: "#ff5f5f"
                        border.color: "#ffd9d9"
                        border.width: 2
                    }

                    // tuner: a dial and its needle
                    Rectangle {
                        visible: card[7] === "needle"
                        width: 30
                        height: 30
                        radius: 15
                        color: "transparent"
                        border.color: "#ffd35e"
                        border.width: 2
                    }
                    Rectangle {
                        visible: card[7] === "needle"
                        x: 13
                        y: 15
                        width: 2
                        height: 13
                        color: "#7fe08f"
                        transformOrigin: Item.Bottom
                        rotation: -28
                    }

                    // toolbox: nine dots in a grid
                    Grid {
                        visible: card[7] === "dots"
                        columns: 3
                        spacing: 5
                        Repeater {
                            model: 9
                            Rectangle {
                                width: 7
                                height: 7
                                radius: 4
                                color: index === 4 ? "#7fe08f" : "#35d6ff"
                            }
                        }
                    }

                    // voices: three rings around one dot
                    Repeater {
                        model: card[7] === "rings" ? 3 : 0
                        Rectangle {
                            property int k: index
                            x: 16 - k * 6
                            y: 16 - k * 6
                            width: 4 + k * 12
                            height: 4 + k * 12
                            radius: 2 + k * 6
                            color: "transparent"
                            border.color: "#dfe6ff"
                            border.width: 1
                            opacity: 1 - k * 0.3
                        }
                    }

                    // radio: a mast with two waves on each side
                    Rectangle {
                        visible: card[7] === "tower"
                        x: 16
                        y: 8
                        width: 2
                        height: 26
                        color: "#ffd35e"
                    }
                    Repeater {
                        model: card[7] === "tower" ? 4 : 0
                        Rectangle {
                            property int k: index % 2
                            property int side: index < 2 ? -1 : 1
                            x: 17 + side * (4 + k * 6) - (side < 0 ? 2 + k * 2 : 0)
                            y: 16 - k * 5
                            width: 2 + k * 2
                            height: 2 + k * 2
                            radius: 1 + k
                            color: "transparent"
                            border.color: "#35d6ff"
                            border.width: 1
                        }
                    }
                }

                Text {
                    x: narrow ? 0 : 50
                    y: narrow ? 38 : 13
                    width: narrow ? card[5] : 92
                    horizontalAlignment: narrow ? Text.AlignHCenter : Text.AlignLeft
                    text: card[1]
                    font.pixelSize: card[8]
                    font.bold: true
                    color: "#ffe9ad"
                    style: Text.Outline
                    styleColor: "#0a0d22"
                }

                Text {
                    visible: !narrow
                    x: 50
                    y: 38
                    width: 94
                    text: card[2]
                    font.pixelSize: 10
                    color: "#8b94c8"
                    elide: Text.ElideRight
                }
            }
        }
    }

    // One area takes every touch that reaches the tiles: a drag turns the page,
    // a tap opens the tile under it. The pager lies above it (z: 1) and takes
    // its own.
    MouseArea {
        anchors.fill: parent
        onPressed: home.press(mouse.x, mouse.y)
        onPositionChanged: home.move(mouse.x, mouse.y)
        onReleased: home.release(mouse.x, mouse.y)
        onCanceled: home.cancel()
    }
}
