// CastleMusic.qml: the music room behind the castle home. The four plays of
// docs/research/plays/ open here, each on the same stock page stack; their own
// back pill returns to this room, and this one's returns to the castle.
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"

Item {
    id: room

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    property bool slidePopEnabled: true
    property bool hideStockStatusBar: true

    // page, label, line under the label, x, y, kind of icon
    readonly property var plays: [
        ["TunerPage.qml",   "调音器",     "吉他 · 尤克里里 · 小提琴", 8,   34,  "needle"],
        ["OctaveHome.qml",  "音乐工具箱", "节拍 · 和弦 · 练耳 · 音域", 162, 34,  "dots"],
        ["VoiceFxPage.qml", "变声魔法",   "十三个角色替你说话",       8,   102, "rings"],
        ["RadioPage.qml",   "城市电台",   "北京 · 上海 · 广州 · 深圳", 162, 102, "tower"]
    ]

    Image {
        anchors.fill: parent
        source: Qt.resolvedUrl("../assets/castle-bg.png")
    }

    // The header the other pages have: a back pill and a title.
    Item {
        id: header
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
                font.pixelSize: 13
                font.bold: true
                color: "#ffe9ad"
            }

            MouseArea {
                id: backArea
                anchors.fill: parent
                onClicked: PenSettings.pageStack.pop()
            }
        }

        Text {
            x: 66
            anchors.verticalCenter: parent.verticalCenter
            text: "魔法音乐屋"
            font.pixelSize: 15
            font.bold: true
            color: "#ffe9ad"
            style: Text.Outline
            styleColor: "#0a0d22"
        }

        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: 1
            color: "#38417a"
        }
    }

    Repeater {
        model: room.plays

        Item {
            readonly property var play: modelData
            x: play[3]
            y: play[4]
            width: 150
            height: 64

            Rectangle {
                anchors.fill: parent
                radius: 8
                color: area.pressed ? "#1f2756" : "#111638"
                border.color: area.pressed ? "#ffd35e" : "#3f4882"
                border.width: 1
                opacity: area.pressed ? 0.9 : 0.82
            }

            // Original little icons from basic shapes: no art is copied.
            Item {
                id: icon
                x: 10
                y: 14
                width: 34
                height: 36

                // tuner: a dial and its needle
                Rectangle {
                    visible: play[5] === "needle"
                    width: 30
                    height: 30
                    radius: 15
                    color: "transparent"
                    border.color: "#ffd35e"
                    border.width: 2
                }
                Rectangle {
                    visible: play[5] === "needle"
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
                    visible: play[5] === "dots"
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
                    model: play[5] === "rings" ? 3 : 0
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
                    visible: play[5] === "tower"
                    x: 16
                    y: 8
                    width: 2
                    height: 26
                    color: "#ffd35e"
                }
                Repeater {
                    model: play[5] === "tower" ? 4 : 0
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
                x: 50
                y: 13
                width: 92
                text: play[1]
                font.pixelSize: 17
                font.bold: true
                color: "#ffe9ad"
                style: Text.Outline
                styleColor: "#0a0d22"
            }

            Text {
                x: 50
                y: 38
                width: 94
                text: play[2]
                font.pixelSize: 10
                color: "#8b94c8"
                elide: Text.ElideRight
            }

            MouseArea {
                id: area
                anchors.fill: parent
                onClicked: PenSettings.pageStack.push(Qt.resolvedUrl(play[0]))
            }
        }
    }
}
