// CastleHome.qml: V2 城堡夜景 as the native home screen of /oem/bin/dicpen.
// Stock functions open on PenSettings.pageStack with no mode switch; 识图朗读,
// AI 聊天, 语音速记 and 朗读 open our own pages on the same stack. The music
// room (CastleMusic.qml) sits behind the small 音乐 pill at the top left.
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/components"
import "qrc:/sogou/qmls/settings"
import "qrc:/sogou/qmls/translator"

Item {
    id: home

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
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

    // The way into the recorder. The nine tiles fill the grid, so this small
    // pill sits in the free strip at the top left, inside the 查词典 tile's
    // area. It is declared before the tiles so both branches that add a pill
    // merge cleanly, and a later sibling would take the tap first: z lifts it.
    Rectangle {
        x: 42
        y: 3
        z: 1
        width: 34
        height: 15
        radius: 7
        color: recorderArea.pressed ? "#303a72" : "#1a214a"
        border.color: "#5b659e"
        border.width: 1

        Text {
            anchors.centerIn: parent
            text: "录音"
            font.pixelSize: 10
            font.bold: true
            color: "#ffe9ad"
        }

        MouseArea {
            id: recorderArea
            anchors.fill: parent
            onClicked: PenSettings.pageStack.push(Qt.resolvedUrl("RecorderPage.qml"))
        }
    }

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
                visible: pressed.containsPress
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

            MouseArea {
                id: pressed
                anchors.fill: parent
                onClicked: {
                    if (tile[8] === "stock") {
                        PenSettings.pageStack.pushPage(tile[9])
                    } else {
                        PenSettings.pageStack.push(Qt.resolvedUrl(tile[9]))
                    }
                }
            }
        }
    }

    // The way into the music room. The nine tiles fill the grid, so this small
    // pill sits in the free corner above 查词典 and is declared last, on top.
    Rectangle {
        x: 4
        y: 3
        width: 34
        height: 15
        radius: 7
        color: musicArea.pressed ? "#303a72" : "#1a214a"
        border.color: "#5b659e"
        border.width: 1

        Text {
            anchors.centerIn: parent
            text: "音乐"
            font.pixelSize: 10
            font.bold: true
            color: "#ffe9ad"
        }

        MouseArea {
            id: musicArea
            anchors.fill: parent
            onClicked: PenSettings.pageStack.push(Qt.resolvedUrl("CastleMusic.qml"))
        }
    }
}
