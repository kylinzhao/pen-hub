// OctaveHome.qml: 音乐工具箱 OCTAVE, the toolbox of the music room. Eleven tools and
// 设置 as a grid of tiles; a tap opens the tool on the same page stack. The tile
// used last keeps a gold border (octave-db, home_last). Nothing runs while the
// page rests.
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"
import "PenKit.js" as Kit

Item {
    id: home

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    property bool slidePopEnabled: true
    property bool hideStockStatusBar: true

    // "" opens the toolbox; a tool's name opens that tool at once
    property string startMode: ""

    // page, label, tool name, and the tile's picture: small rectangles
    // [ring?, x, y, w, h, ink, turn]; original shapes, nothing copied
    readonly property var tiles: [
        ["TunerPage.qml",   "调音",   "tune",   [[1, 3, 3, 20, 20, "g"], [0, 12, 7, 2, 9, "m", -30]]],
        ["OctaveHoldPage.qml",   "长音", "hold",   [[0, 2, 12, 22, 2, "m"], [0, 10, 9, 6, 6, "g"]]],
        ["OctaveScalePage.qml",  "音阶", "scale",  [[0, 2, 16, 4, 8, "c"], [0, 8, 11, 4, 13, "c"], [0, 14, 6, 4, 18, "c"], [0, 20, 1, 4, 23, "c"]]],
        ["OctaveChordPage.qml",  "和弦", "chord",  [[0, 5, 10, 4, 14, "g"], [0, 11, 4, 4, 20, "g"], [0, 17, 8, 4, 16, "g"]]],
        ["OctaveFretPage.qml",   "指法", "fret",   [[0, 4, 3, 18, 2, "g"], [0, 4, 9, 18, 1, "c"], [0, 4, 15, 18, 1, "c"], [0, 14, 6, 5, 5, "g"], [0, 7, 12, 5, 5, "g"]]],
        ["OctaveBeatPage.qml",   "节拍", "beat",   [[0, 12, 13, 2, 11, "g", 28], [0, 10, 22, 6, 6, "c"]]],
        ["OctaveTapPage.qml",    "敲击", "tap",    [[1, 3, 3, 20, 20, "c"], [0, 9, 9, 8, 8, "g"]]],
        ["OctaveRangePage.qml",  "音域", "range",  [[1, 8, 1, 10, 24, "g"], [0, 10, 14, 6, 6, "c"]]],
        ["OctaveScopePage.qml",  "频谱", "scope",  [[0, 1, 14, 3, 10, "c"], [0, 6, 8, 3, 16, "m"], [0, 11, 3, 3, 21, "g"], [0, 16, 10, 3, 14, "c"], [0, 21, 6, 3, 18, "m"]]],
        ["OctaveEarPage.qml",    "练耳", "ear",    [[0, 2, 16, 5, 5, "m"], [0, 10, 10, 5, 5, "g"], [0, 18, 4, 5, 5, "c"]]],
        ["OctaveDronePage.qml",  "持续音", "drone", [[1, 1, 1, 24, 24, "c"], [1, 6, 6, 14, 14, "g"], [0, 10, 10, 6, 6, "g"]]],
        ["OctaveSettingsPage.qml", "设置", "settings", [[1, 4, 4, 18, 18, "g"], [0, 11, 1, 4, 4, "g"], [0, 11, 21, 4, 4, "g"], [0, 1, 11, 4, 4, "g"], [0, 21, 11, 4, 4, "g"]]]
    ]
    property string last: ""

    // Eleven colours, one bar a tool
    readonly property var inks: ["#ffd35e", "#35d6ff", "#43d98a", "#fff7df", "#ff8fb1", "#9fd0ff", "#ffe08a", "#7fe08f", "#c9b6ff", "#ffb27a", "#8b94c8"]

    function ink(code) {
        if (code === "g")
            return "#ffd35e"
        if (code === "c")
            return "#35d6ff"
        if (code === "m")
            return "#43d98a"
        return "#fff7df"
    }

    function open(tile) {
        if (tile[2] === "settings") {
            PenSettings.pageStack.push(Qt.resolvedUrl(tile[0]))
            return
        }
        Kit.post("octave-db", JSON.stringify({set: {home_last: tile[2]}}), function() {})
        home.last = tile[2]
        if (tile[2] === "tune")
            PenSettings.pageStack.push(Qt.resolvedUrl("TunerPage.qml"), {"readout": "ring"})
        else
            PenSettings.pageStack.push(Qt.resolvedUrl(tile[0]))
    }

    Component.onCompleted: {
        Kit.post("octave-db", JSON.stringify({get: ["home_last"]}), function(status, data) {
            if (data && data.ok)
                home.last = data.values.home_last === null ? "" : data.values.home_last
        })
        if (startMode !== "") {
            Qt.callLater(function() {
                for (var i = 0; i < home.tiles.length; i++)
                    if (home.tiles[i][2] === home.startMode) {
                        home.open(home.tiles[i])
                        return
                    }
            })
        }
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#080c24" }
            GradientStop { position: 1.0; color: "#151b42" }
        }
    }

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
            text: "音乐工具箱 OCTAVE"
            font.pixelSize: 15
            font.bold: true
            color: "#ffe9ad"
        }

        Text {
            anchors.right: parent.right
            anchors.rightMargin: 8
            anchors.verticalCenter: parent.verticalCenter
            text: "十一合一 · 离线"
            font.pixelSize: 10
            color: "#8b94c8"
        }

        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: 1
            color: "#38417a"
        }
    }

    // The equalizer of the splash: eleven bars, one a tool
    Row {
        x: 66
        y: 22
        spacing: 2

        Repeater {
            model: home.inks

            Rectangle {
                width: 4
                height: 3
                radius: 1
                color: modelData
            }
        }
    }

    Grid {
        x: 2
        y: 32
        columns: 4
        spacing: 4

        Repeater {
            model: home.tiles

            Item {
                id: tile
                property var spec: modelData
                width: 74
                height: 38

                Rectangle {
                    anchors.fill: parent
                    radius: 8
                    color: area.pressed ? "#1f2756" : "#111638"
                    border.color: home.last === tile.spec[2] ? "#ffd35e" : (area.pressed ? "#ffd35e" : "#3f4882")
                    border.width: home.last === tile.spec[2] ? 2 : 1
                }

                Repeater {
                    model: tile.spec[3]

                    Rectangle {
                        property var part: modelData
                        x: 7 + part[1]
                        y: 6 + part[2]
                        width: part[3]
                        height: part[4]
                        radius: part[4] / 2
                        color: part[0] === 1 ? "transparent" : home.ink(part[5])
                        border.color: home.ink(part[5])
                        border.width: part[0] === 1 ? 2 : 0
                        transformOrigin: part.length > 6 ? Item.Bottom : Item.Center
                        rotation: part.length > 6 ? part[6] : 0
                    }
                }

                Text {
                    x: 36
                    width: 36
                    anchors.verticalCenter: parent.verticalCenter
                    horizontalAlignment: Text.AlignHCenter
                    text: tile.spec[1]
                    font.pixelSize: 12
                    font.bold: true
                    color: "#ffe9ad"
                }

                MouseArea {
                    id: area
                    anchors.fill: parent
                    onClicked: home.open(tile.spec)
                }
            }
        }
    }

    Text {
        y: 154
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: "口袋里的音乐工具箱"
        font.pixelSize: 10
        color: "#8b94c8"
    }
}
