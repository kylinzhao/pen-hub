// CastleHome.qml: the gilt home screen of /oem/bin/dicpen.
// Six pages under one header, so that every name has room round it (the owner,
// 2026-12-15: not a screenful of buttons, and nothing cut off). The first page,
// 常用, holds three tall cards: the three the child reaches for most (the owner,
// 2026-12-17: “首页 3 个，查词典、AI 聊天、录音”, and every other page four cards,
// grouped). 说与听 has four wide cards: the three pages that talk and read
// (朗读 left them on 2026-12-17: the owner found it of no use) and 我的音乐
// last, the music library. 记录与设置 has four wide cards, the book of new words
// beside its 听写, the history and 设置 — 设置 opens our own VolumePage, a
// dedicated volume adjuster (the owner, 2026-12-19: “设置里面增加一个专门的调节
// 音量的功能”), with the stock settings one tap deeper under 更多设置; 音乐 the
// four plays of docs/research/plays/; 游戏 the rhythm games and 听算口算; 背一背
// the three that are learnt by ear (docs/research/plays/games.md).
// Stock functions open on PenSettings.pageStack with no mode switch; our own
// pages (对话翻译 and 听写 among them) on the same stack.
// A finger dragged along the cards turns the page, and so does the pager at the
// foot; a tap on a card opens it. Every card is at least 95 by 44.
//
// The screen is a gilded object on midnight blue (SpellLook.js): its art is
// drawn by scripts/build_home_art.py into pen-ui/assets/home/, shipped to
// /userdata/vibewand/assets/home/. The header carries the name of the page, the
// clock, the Wi-Fi mark and the battery.
//
// The melody: when the home first stands (at boot, and at every later start of
// the app) it plays the opening of Hedwig's Theme once,
// pen-ui/assets/boot-chime.mp3, and anything opened from the home silences it.
// The factory app plays its silence.mp3 as it starts, six seconds before the
// home appears, so the pen's sound is free by then. At volume zero nothing is
// heard, as nothing else is.
import QtMultimedia 5.9
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/components"
import "qrc:/sogou/qmls/settings"
import "qrc:/sogou/qmls/translator"

import "SpellLook.js" as Look
import "PenKit.js" as Kit

Item {
    id: home

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    // Only the page shown is inside the home: the other ones are slid out of it.
    clip: true
    property bool slidePopEnabled: false
    property bool hideStockStatusBar: true
    // The Wi-Fi mark reads our own minute probe first: housekeeping.sh writes
    // /tmp/vibewand-pen-cmd/net.json and the hook serves it at /state/net. The
    // factory's own signals stay empty at boot — it fills connectSsid and
    // netAvailable only inside its manual connect-Wi-Fi flow (measured on the
    // pen 2026-12-19: the mark sat dim for days while Wi-Fi was up) — so they
    // are the fallback, not the source: a connect made in the stock settings
    // lights the mark at once, and globalManager.netAvailable only checks
    // tr.teemo.cn (which points at home 203), so away from home on a phone
    // hotspot it stays false even when Wi-Fi is online.
    readonly property bool wifiConnected: netUp || (wifiManager.connectSsid !== "") || globalManager.netAvailable
    // hubSeen is the hub's healthz answer from the same probe; the dot beside
    // the mark is gold when the home hub is reachable, the away colour when
    // only Wi-Fi is. The factory signal stays as the fallback for the same
    // reason as above.
    readonly property bool hubUp: hubSeen || globalManager.netAvailable
    property bool netUp: false
    property bool hubSeen: false

    // One read a minute, starting with the first: the file is whatever the last
    // minute's housekeeping wrote, so the mark is never older than two minutes.
    Timer {
        interval: 60000
        running: true
        repeat: true
        triggeredOnStart: true
        onTriggered: Kit.readState("net", function(frame) {
            home.netUp = frame.wifi === 1 || frame.wifi === true
            home.hubSeen = frame.hub === 1 || frame.hub === true
        })
    }

    readonly property var pal: Look.palette
    readonly property string art: "../assets/home/"

    // key, name, page, x, y, w, h, kind of sigil, actionKind, target. No card says more
    // than its name (the owner, 2026-12-15: nothing needs explaining).
    readonly property var tiles: [
        // 常用: three tall cards, the three the child reaches for most.
        ["dict",   "查词典",   0, 10,  24, 96, 124, "dict",   "stock", PenSettings.page_dictionary_main],
        ["chat",   "AI 聊天", 0, 112, 24, 96, 124, "chat",   "page",  "ChatPage.qml"],
        ["record", "录音",   0, 214, 24, 96, 124, "record", "page",  "RecorderPage.qml"],
        // 说与听: four wide cards, the last one the music library (the owner,
        // 2026-12-16: “音乐播放放到第二页最后一个”; 朗读, the texts the owner pushed,
        // left on 2026-12-17). Nothing moves to another page.
        ["translate", "对话翻译", 1, 8,   24, 148, 58, "translate", "page",  "TranslatePage.qml"],
        ["memo",      "语音速记", 1, 160, 24, 148, 58, "memo",      "page",  "MemoPage.qml"],
        ["capture",   "识图朗读", 1, 8,   88, 148, 58, "capture",   "page",  "CapturePage.qml"],
        ["library",   "我的音乐", 1, 160, 88, 148, 58, "library",   "page",  "LibraryPage.qml"],
        // 记录与设置: four wide cards, the book of new words beside its 听写.
        ["words",     "生词本",   2, 8,   24, 148, 58, "words",     "stock", PenSettings.page_new_words_book],
        ["dictation", "听写",  2, 160, 24, 148, 58, "dictation", "page",  "DictationPage.qml"],
        ["history",   "历史记录", 2, 8,   88, 148, 58, "history",   "stock", PenSettings.page_history],
        ["settings",  "设置",  2, 160, 88, 148, 58, "settings",  "page",  "VolumePage.qml"],
        // 音乐: four wide cards, the plays.
        ["tuner",   "调音器", 3, 8,   24, 148, 58, "tuner",   "page", "TunerPage.qml"],
        ["octave",  "音乐工具箱", 3, 160, 24, 148, 58, "octave",  "page", "OctaveHome.qml"],
        ["voicefx", "变声魔法", 3, 8,   88, 148, 58, "voicefx", "page", "VoiceFxPage.qml"],
        ["radio",   "城市电台",    3, 160, 88, 148, 58, "radio",   "page", "RadioPage.qml"],
        // 游戏: four wide cards, the games of keys and ears.
        ["copycat", "节奏闯关", 4, 8,   24, 148, 58, "copycat", "page", "CopycatPage.qml"],
        ["lanes",   "节奏大师", 4, 160, 24, 148, 58, "lanes",   "page", "LanesPage.qml"],
        ["line",    "跳舞的线", 4, 8,   88, 148, 58, "line",    "page", "DancingLinePage.qml"],
        ["sums",    "听算口算", 4, 160, 88, 148, 58, "sums",    "page", "MentalSumsPage.qml"],
        // 背一背: three tall cards, the ones learnt by ear.
        ["cards", "单词卡",   5, 10,  24, 96, 124, "cards", "page", "WordCardsPage.qml"],
        ["poem",  "古诗接句", 5, 112, 24, 96, 124, "poem",  "page", "PoemChainPage.qml"],
        ["idiom", "成语接龙", 5, 214, 24, 96, 124, "idiom", "page", "IdiomChainPage.qml"]
    ]

    // The page shown; where a finger went down and how far it has carried the
    // pages from their place; and the card under the finger, which lights while
    // the finger rests on it.
    readonly property int pageCount: 6
    property int page: 0
    property real pressX: 0
    property real dragX: 0
    property bool dragging: false
    property string lit: ""
    // How much of a hold of a side key has gone by (0 when none holds one).
    property real hold: 0

    // The card of the page shown that lies under a point of the home, "" when none does.
    function tileAt(px, py) {
        var i, tile
        for (i = 0; i < home.tiles.length; i++) {
            tile = home.tiles[i]
            if (tile[2] === home.page && px >= tile[3] && px < tile[3] + tile[5]
                    && py >= tile[4] && py < tile[4] + tile[6])
                return tile[0]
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

    // The page of the home a card stands on, -1 when no card of that name is.
    function pageOf(key) {
        var i
        for (i = 0; i < home.tiles.length; i++)
            if (home.tiles[i][0] === key)
                return home.tiles[i][2]
        return -1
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
    }

    // A hold opens the page AND the function begins at once (the owner,
    // 2026-12-19: 进入功能直接开始录音，不是只是进入功能的快捷键): the page
    // the card opens is told to begin, once the stack has put it on top.
    // A page without a beginByKey (the stock pages, a tap) is opened only.
    function openAndBegin(key) {
        home.open(key)
        Qt.callLater(function () {
            var top = PenSettings.pageStack.currentItem
            if (top && top.beginByKey)
                top.beginByKey()
        })
    }

    // The ground: midnight blue, lighter at the top; a soft light, and the frame
    // with its stars, over it.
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

    // The name of the page, at the left of the header, clear of the scroll in
    // the corner of the frame.
    Image {
        x: 28
        y: 5
        source: Qt.resolvedUrl(home.art + "title-" + home.page + ".png")
    }

    // The clock, the Wi-Fi mark and the battery, at the right of the header and
    // clear of its corner scroll, which reaches 19 pixels in.
    Row {
        z: 1
        anchors.top: parent.top
        anchors.topMargin: 2
        anchors.right: parent.right
        anchors.rightMargin: 30
        spacing: 4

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
                source: Qt.resolvedUrl(home.art + "sig-wifi.png")
                opacity: home.wifiConnected ? 1.0 : 0.35
            }

            Rectangle {
                width: 4
                height: 4
                radius: 2
                x: 11
                y: 10
                color: home.hubUp ? home.pal.hub : home.pal.away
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

    // The pages side by side. One item moves, and only when a page is turned or
    // a finger carries it: nothing of the GPU is asked for at rest.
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

        Repeater {
            model: home.tiles

            HomeTile {
                tile: modelData
                lit: home.lit === tile[0]
                hold: home.lit === tile[0] ? home.hold : 0
                x: home.width * tile[2] + tile[3]
                y: tile[4]
                width: tile[5]
                height: tile[6]
            }
        }
    }

    // The pager at the foot, in the middle: back, the pages as diamonds (the
    // one shown is bright, and a tap on a diamond shows it), forward. The strip
    // is sixteen pixels high, so the buttons are made wide, 24 and not 12. z
    // lifts it above the area that takes a drag on the cards.
    Row {
        z: 1
        anchors.horizontalCenter: parent.horizontalCenter
        y: 150
        height: 16
        spacing: 6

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
                width: 12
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

    // The pen's side keys on the home: 音量加 held three seconds opens
    // 语音速记 already listening, 音量减 held five the 录音 already recording
    // (the owner, 2026-12-19: 进入功能直接开始录音). The hold turns to the
    // page of the card it opens and lights it, so the child sees what is
    // coming and how much is left; released early, nothing opens.
    // A tap keeps the factory's volume, as on the home today.
    HomeKeys {
        id: homeKeys
        page: home

        onMemoRequested: home.openAndBegin("memo")
        onRecordRequested: home.openAndBegin("record")
        onHoldStarted: {
            home.goTo(home.pageOf(homeKeys.targetOf(key)))
            home.lit = homeKeys.targetOf(key)
        }
        onHoldMoved: home.hold = part
        onHoldEnded: {
            home.hold = 0
            home.lit = ""
        }
    }

    // One area takes every touch that reaches the cards: a drag turns the page,
    // a tap opens the card under it. The pager and the status strip lie above it
    // (z: 1) and take their own.
    MouseArea {
        anchors.fill: parent
        onPressed: home.press(mouse.x, mouse.y)
        onPositionChanged: home.move(mouse.x, mouse.y)
        onReleased: home.release(mouse.x, mouse.y)
        onCanceled: home.cancel()
    }
}
