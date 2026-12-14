// CastleHome.qml: V2 城堡夜景 as the native home screen of /oem/bin/dicpen.
// Every stock function opens directly on PenSettings.pageStack with zero mode switch;
// 识图朗读 opens CapturePage.qml in the same process.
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
    property string noticeText: ""

    // key, label, x, y, w, h, fontSize, labelCenterY (relative to tile), actionKind, stockPageId
    readonly property var tiles: [
        ["dict",      "查词典",   0,   0,   130, 82, 20, 24, "stock",   PenSettings.page_dictionary_main],
        ["translate", "对话翻译", 130, 0,   95,  82, 16, 71, "stock",   PenSettings.page_dialogue_trans],
        ["capture",   "识图朗读", 225, 0,   95,  82, 16, 71, "capture", 0],
        ["chat",      "AI 聊天",  0,   82,  130, 44, 16, 33, "stock",   PenSettings.page_ask_wiki],
        ["memo",      "语音速记", 130, 82,  95,  44, 16, 33, "soon",    0],
        ["read",      "朗读",     225, 82,  95,  44, 16, 33, "soon",    0],
        ["words",     "生词本",   0,   126, 130, 44, 16, 33, "stock",   PenSettings.page_new_words_book],
        ["history",   "历史记录", 130, 126, 95,  44, 16, 33, "stock",   PenSettings.page_history],
        ["settings",  "设置",     225, 126, 95,  44, 16, 33, "stock",   PenSettings.page_sys_settings]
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
                opacity: globalManager.netAvailable ? 1.0 : 0.4
            }

            Rectangle {
                width: 4
                height: 4
                radius: 2
                x: 11
                y: 9
                color: "#ffd35e"
                visible: globalManager.netAvailable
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
                opacity: tile[8] === "soon" ? 0.55 : 1.0
            }

            MouseArea {
                id: pressed
                anchors.fill: parent
                onClicked: {
                    if (tile[8] === "stock") {
                        PenSettings.pageStack.pushPage(tile[9])
                    } else if (tile[8] === "capture") {
                        PenSettings.pageStack.push(Qt.resolvedUrl("CapturePage.qml"))
                    } else {
                        home.noticeText = tile[1] + "：下一步接入，无需切系统"
                        noticeTimer.restart()
                    }
                }
            }
        }
    }

    Rectangle {
        visible: home.noticeText !== ""
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 8
        width: noticeLabel.implicitWidth + 20
        height: 24
        radius: 12
        color: "#ee0a0d22"
        border.color: "#ffd35e"
        border.width: 1

        Text {
            id: noticeLabel
            anchors.centerIn: parent
            text: home.noticeText
            font.pixelSize: 12
            font.bold: true
            color: "#ffe9ad"
        }
    }

    Timer {
        id: noticeTimer
        interval: 2200
        onTriggered: home.noticeText = ""
    }
}
